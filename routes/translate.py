"""
Translation streaming and custom provider connection testing routes.
"""

import json
from flask import Blueprint, request, jsonify, Response, stream_with_context
from config import GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, is_openrouter_model, is_groq_model
from services.search import assemble_research_dossier
from services.morphology import compress_repeated_lines_and_blocks, enrich_with_local_morphology
from services.prompts import build_lean_prompt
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

    # 1. Local Pre-Processing: Compression
    disable_compression = req_data.get('disableCompression', False)
    if disable_compression:
        compressed_lyrics, lines_saved = lyrics, 0
    else:
        compressed_lyrics, lines_saved = compress_repeated_lines_and_blocks(lyrics)

    enable_context = req_data.get('enableCulturalContext', True)
    use_wiki = req_data.get('useWikipedia', True)
    use_ddg = req_data.get('useDdg', True)

    custom_endpoint = req_data.get('customEndpoint', '').strip()
    custom_api_key = req_data.get('customApiKey', '').strip()
    custom_model = req_data.get('customModel', '').strip()

    is_custom_provider = bool(custom_endpoint) or model in ['ollama_local', 'lmstudio_local', 'custom_endpoint']

    def generate_events():
        # Research Grounding Phase
        research_dossier = ""
        if enable_context:
            if use_wiki or use_ddg:
                sources_str = "Wikipedia & DuckDuckGo" if (use_wiki and use_ddg) else ("Wikipedia" if use_wiki else "DuckDuckGo")
                yield f"data: {json.dumps({'type': 'status', 'message': f'Researching historical & cultural background on {sources_str}...' })}\n\n"
                try:
                    research_dossier = assemble_research_dossier(artist, song_title, lyrics, language, use_wiki=use_wiki, use_ddg=use_ddg)
                except Exception as r_err:
                    print(f"! Research dossier error: {r_err}")
            else:
                yield f"data: {json.dumps({'type': 'status', 'message': 'Synthesizing cultural context with deep parametric AI knowledge...' })}\n\n"
        else:
            yield f"data: {json.dumps({'type': 'status', 'message': 'Cultural context generation disabled by user.' })}\n\n"

        prompt = build_lean_prompt(
            compressed_lyrics,
            song_title,
            artist,
            language,
            research_dossier=research_dossier,
            enable_cultural_context=enable_context
        )

        model_display = custom_model if (is_custom_provider and custom_model) else model
        msg = f'Calling {model_display}...' if disable_compression else f'Deduplication: saved {lines_saved} duplicate lines. Calling {model_display}...'
        yield f"data: {json.dumps({'type': 'status', 'message': msg})}\n\n"

        full_text = ""
        error_encountered = False

        # Select stream generator
        if is_custom_provider:
            endpoint = custom_endpoint
            c_model = custom_model
            if model == 'ollama_local':
                endpoint = endpoint or 'http://localhost:11434/v1'
                c_model = c_model or 'llama3.2'
            elif model == 'lmstudio_local':
                endpoint = endpoint or 'http://localhost:1234/v1'
                c_model = c_model or 'local-model'

            generator = stream_custom_provider(endpoint, c_model, custom_api_key, prompt)
        elif (is_openrouter_model(model) or (not GEMINI_API_KEY and not GROQ_API_KEY and OPENROUTER_API_KEY)) and OPENROUTER_API_KEY:
            generator = stream_openrouter(model, OPENROUTER_API_KEY, prompt)
        elif is_groq_model(model) and GROQ_API_KEY:
            generator = stream_groq(model, GROQ_API_KEY, prompt)
        else:
            generator = stream_gemini(model, GEMINI_API_KEY, prompt)

        for event in generator:
            e_type = event.get('type')
            if e_type == 'chunk':
                yield f"data: {json.dumps(event)}\n\n"
            elif e_type == 'status':
                yield f"data: {json.dumps(event)}\n\n"
            elif e_type == 'done':
                full_text = event.get('full_text', '')
            elif e_type == 'error':
                yield f"data: {json.dumps(event)}\n\n"
                error_encountered = True
                return

        if full_text and not error_encountered:
            try:
                parsed = repair_and_parse_json(full_text)
                parsed['_linesSaved'] = lines_saved
                if song_title:
                    parsed.setdefault('songTitle', {})['orig'] = song_title
                if artist:
                    parsed.setdefault('artist', {})['orig'] = artist

                # Local Morphology & Grammar Enrichment
                yield f"data: {json.dumps({'type': 'status', 'message': 'Annotating local morphology & case glossary with pymorphy3...'})}\n\n"
                enriched = enrich_with_local_morphology(parsed, language)

                yield f"data: {json.dumps({'type': 'complete', 'data': enriched})}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': f'JSON parsing error: {e}', 'raw': full_text[:400]})}\n\n"
        elif not error_encountered:
            yield f"data: {json.dumps({'type': 'error', 'message': 'Failed to stream response from model. Please verify API keys or select another model.'})}\n\n"

    return Response(stream_with_context(generate_events()), mimetype='text/event-stream')
