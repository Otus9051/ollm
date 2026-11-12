"""
Translation streaming and custom provider connection testing routes.
"""

import json
from flask import Blueprint, request, jsonify, Response, stream_with_context
from config import GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, is_openrouter_model, is_groq_model
from services.search import assemble_research_dossier
from services.morphology import enrich_with_local_morphology, has_morphology_analyzer
from services.lyrics import prepare_lyrics, format_lyrics_for_prompt, rehydrate
from services.prompts import build_lean_prompt, build_response_schema, PROMPT_VERSION
from services.cache import make_cache_key, cache_get, cache_put
from services.providers import (
    stream_custom_provider,
    stream_openrouter,
    stream_groq,
    stream_gemini,
    test_custom_provider,
    repair_and_parse_json
)

translate_bp = Blueprint('translate', __name__)


@translate_bp.route('/api/test-provider', methods=['POST'])
def test_provider_endpoint():
    """Test connection to a custom OpenAI-compatible or Ollama provider."""
    req_data = request.get_json() or {}
    endpoint = req_data.get('endpoint', '').strip()
    api_key = req_data.get('apiKey', '').strip()
    model_name = req_data.get('model', 'llama3').strip()

    result = test_custom_provider(endpoint, api_key, model_name)
    status_code = result.pop('status_code', 200)
    return jsonify(result), status_code


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@translate_bp.route('/api/translate-stream', methods=['POST'])
def translate_stream():
    """Unified SSE streaming translation endpoint for Custom Providers, Ollama, OpenRouter, Groq, and Gemini."""
    req_data = request.get_json() or {}
    lyrics = req_data.get('lyrics', '').strip()
    song_title = req_data.get('songTitle', '').strip()
    artist = req_data.get('artist', '').strip()
    language = req_data.get('language', 'Russian').strip()
    model = req_data.get('model', 'gemini-3.5-flash-lite').strip()

    if not lyrics:
        return jsonify({"error": "Please provide lyrics."}), 400

    # 1. Local Pre-Processing: stanza split, line IDs, and repeat deduplication
    disable_compression = bool(req_data.get('disableCompression', False))
    plan = prepare_lyrics(lyrics, dedupe=not disable_compression)
    if not plan.stanzas:
        return jsonify({"error": "Please provide lyrics."}), 400
    lines_saved = plan.lines_saved

    enable_context = bool(req_data.get('enableCulturalContext', True))
    use_wiki = bool(req_data.get('useWikipedia', True))
    use_ddg = bool(req_data.get('useDdg', True))
    force_refresh = bool(req_data.get('forceRefresh', False))

    custom_endpoint = req_data.get('customEndpoint', '').strip()
    custom_api_key = req_data.get('customApiKey', '').strip()
    custom_model = req_data.get('customModel', '').strip()

    is_custom_provider = model in ['ollama_local', 'lmstudio_local', 'custom_endpoint']

    # Grammar tags, lemmas, and the case glossary come from pymorphy3 for Russian,
    # so the model is not asked (or billed) for them.
    local_morphology = language.lower() in ('russian', 'ru') and has_morphology_analyzer()

    cache_key = make_cache_key(
        v=PROMPT_VERSION,
        lyrics=lyrics,
        title=song_title,
        artist=artist,
        language=language,
        model=model,
        custom=[custom_endpoint, custom_model] if is_custom_provider else None,
        dedupe=not disable_compression,
        context=enable_context,
        wiki=enable_context and use_wiki,
        ddg=enable_context and use_ddg,
        local_morphology=local_morphology
    )

    def generate_events():
        if not force_refresh:
            cached = cache_get(cache_key)
            if cached:
                cached['_cached'] = True
                yield _sse({'type': 'status', 'message': 'Loaded from the local translation cache (no tokens used).'})
                yield _sse({'type': 'complete', 'data': cached})
                return

        # Research Grounding Phase
        research_dossier = ""
        if enable_context:
            if use_wiki or use_ddg:
                sources_str = "Wikipedia & DuckDuckGo" if (use_wiki and use_ddg) else ("Wikipedia" if use_wiki else "DuckDuckGo")
                yield _sse({'type': 'status', 'message': f'Researching historical & cultural background on {sources_str}...'})
                try:
                    research_dossier = assemble_research_dossier(artist, song_title, lyrics, language, use_wiki=use_wiki, use_ddg=use_ddg)
                except Exception as r_err:
                    print(f"! Research dossier error: {r_err}")
            else:
                yield _sse({'type': 'status', 'message': 'Synthesizing cultural context with deep parametric AI knowledge...'})
        else:
            yield _sse({'type': 'status', 'message': 'Cultural context generation disabled by user.'})

        prompt = build_lean_prompt(
            format_lyrics_for_prompt(plan),
            song_title,
            artist,
            language,
            research_dossier=research_dossier,
            enable_cultural_context=enable_context,
            local_morphology=local_morphology,
            stanza_count=len(plan.stanzas)
        )

        model_display = custom_model if (is_custom_provider and custom_model) else model
        if lines_saved:
            msg = f'Deduplication: {plan.unique_count} unique lines sent instead of {plan.total_lines}. Calling {model_display}...'
        else:
            msg = f'Calling {model_display}...'
        yield _sse({'type': 'status', 'message': msg})

        # Select stream generator
        if is_custom_provider:
            endpoint = custom_endpoint
            c_model = custom_model
            if model == 'ollama_local':
                endpoint = 'http://localhost:11434/v1'
                c_model = c_model or 'llama3.2'
            elif model == 'lmstudio_local':
                endpoint = 'http://localhost:1234/v1'
                c_model = c_model or 'local-model'

            if not endpoint:
                yield _sse({'type': 'error', 'message': 'No custom endpoint configured. Open the Custom Provider settings and set a Base URL.'})
                return
            generator = stream_custom_provider(endpoint, c_model, custom_api_key, prompt)
        elif (is_openrouter_model(model) or (not GEMINI_API_KEY and not GROQ_API_KEY and OPENROUTER_API_KEY)) and OPENROUTER_API_KEY:
            generator = stream_openrouter(model, OPENROUTER_API_KEY, prompt)
        elif is_groq_model(model) and GROQ_API_KEY:
            generator = stream_groq(model, GROQ_API_KEY, prompt)
        else:
            schema = build_response_schema(enable_cultural_context=enable_context, local_morphology=local_morphology)
            generator = stream_gemini(model, GEMINI_API_KEY, prompt, response_schema=schema)

        full_text = ""
        usage = None
        for event in generator:
            e_type = event.get('type')
            if e_type in ('chunk', 'status', 'reset'):
                yield _sse(event)
            elif e_type == 'usage':
                usage = {k: v for k, v in event.items() if k != 'type'}
                yield _sse(event)
            elif e_type == 'done':
                full_text = event.get('full_text', '')
            elif e_type == 'error':
                yield _sse(event)
                return

        if not full_text:
            yield _sse({'type': 'error', 'message': 'Failed to stream response from model. Please verify API keys or select another model.'})
            return

        try:
            parsed = repair_and_parse_json(full_text)
            parsed = rehydrate(parsed, plan)
            parsed['_linesSaved'] = lines_saved
            parsed['language'] = language
            if usage:
                parsed['_usage'] = usage
            if not isinstance(parsed.get('songTitle'), dict):
                parsed['songTitle'] = {}
            if not isinstance(parsed.get('artist'), dict):
                parsed['artist'] = {}
            if song_title:
                parsed['songTitle']['orig'] = song_title
            if artist:
                parsed['artist']['orig'] = artist

            # Local Morphology & Grammar Enrichment
            if local_morphology:
                yield _sse({'type': 'status', 'message': 'Annotating local morphology & case glossary with pymorphy3...'})
            enriched = enrich_with_local_morphology(parsed, language)

            # Incomplete results (e.g. truncated output) are shown but never cached.
            if not enriched.get('_missingLines'):
                cache_put(cache_key, enriched)

            yield _sse({'type': 'complete', 'data': enriched})
        except Exception as e:
            yield _sse({'type': 'error', 'message': f'JSON parsing error: {e}', 'raw': full_text[:400]})

    return Response(stream_with_context(generate_events()), mimetype='text/event-stream')
