"""
Translation streaming and custom provider connection testing routes.
"""

import json
from flask import Blueprint, request, jsonify, Response, stream_with_context
from config import (
    GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, NVBUILD_API_KEY,
    is_openrouter_model, is_groq_model, is_nvbuild_model
)
from services.search import assemble_research_dossier
from services.morphology import enrich_with_local_morphology, finalize_stanza_result, enrich_line, get_analyzer
from services.linguistics import get_profile, tokenize_line, romanize_line
from services.lyrics import (
    prepare_lyrics, format_lyrics_for_prompt, rehydrate, build_line, build_skeleton,
    find_gloss_mismatches, apply_gloss_repair, count_missing_lines, LineStreamParser,
    extract_stream_meta, clean_summary, clean_themes,
    stanza_numbers, format_stanzas_for_prompt, build_stanza, rehydrate_stanzas, count_missing_stanzas,
    find_untranslated, apply_translation_fixes
)
from services.prompts import (
    build_lean_prompt, build_stanza_prompt, build_repair_prompt, build_translation_fix_prompt,
    build_response_schema, build_stanza_schema, PROMPT_VERSION
)
from services.cache import make_cache_key, cache_get, cache_put
from services.providers import (
    stream_custom_provider,
    stream_openrouter,
    stream_groq,
    stream_nvidia,
    stream_gemini,
    test_custom_provider,
    repair_and_parse_json,
    load_groq_model_ids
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

    # 1. Local Pre-Processing: stanza split, line IDs, repeat deduplication, and
    #    (where the language allows it) local word splitting / morphology
    # Stanza mode: each stanza is translated and explained as a whole instead of
    # being glossed line by line, so no word splitting is needed.
    stanza_mode = str(req_data.get('mode') or '').strip().lower() == 'stanza'

    profile = get_profile(language)
    # (Stanza mode still splits words when the pronunciation line is built locally from them.)
    needs_tokens = profile.tokens_local and (not stanza_mode or profile.romanization == 'local')
    tokenizer = (lambda text: tokenize_line(text, language)) if needs_tokens else None
    romanizer = None
    if profile.romanization == 'local':
        romanizer = lambda text, tokens: romanize_line(text, tokens, language)
    elif profile.romanization == 'none':
        romanizer = lambda text, tokens: ''

    disable_compression = bool(req_data.get('disableCompression', False))
    plan = prepare_lyrics(lyrics, dedupe=not disable_compression, tokenizer=tokenizer)
    if not plan.stanzas:
        return jsonify({"error": "Please provide lyrics."}), 400
    lines_saved = plan.lines_saved

    enable_context = bool(req_data.get('enableCulturalContext', True))
    use_wiki = bool(req_data.get('useWikipedia', True))
    use_ddg = bool(req_data.get('useDdg', True))
    force_refresh = bool(req_data.get('forceRefresh', False))
    # Benchmarks need the answer from the requested model or an error, never a stand-in.
    allow_fallback = not bool(req_data.get('disableFallback', False))

    custom_endpoint = req_data.get('customEndpoint', '').strip()
    custom_api_key = req_data.get('customApiKey', '').strip()
    custom_model = req_data.get('customModel', '').strip()

    is_custom_provider = model in ['ollama_local', 'lmstudio_local', 'custom_endpoint']

    prompt_flags = dict(
        enable_cultural_context=enable_context,
        tokens_local=profile.tokens_local,
        morph_local=profile.morph_local,
        rom_from_model=profile.romanization == 'model',
        grammar_notes=profile.grammar_notes
    )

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
        profile=profile.as_dict(),
        mode='stanza' if stanza_mode else 'line'
    )

    analyzer = get_analyzer(language)
    detect_language = language.lower() in ('other', '')
    stanza_nums = stanza_numbers(plan)
    unit_total = len(set(stanza_nums)) if stanza_mode else plan.unique_count

    def response_schema():
        if stanza_mode:
            return build_stanza_schema(enable_cultural_context=enable_context, grammar_notes=not analyzer,
                                       detect_language=detect_language,
                                       rom_from_model=profile.romanization == 'model')
        return build_response_schema(detect_language=detect_language, **prompt_flags)

    def generate_events():
        if not force_refresh:
            cached = cache_get(cache_key)
            if cached:
                cached['_cached'] = True
                yield _sse({'type': 'status', 'message': 'Loaded from the local translation cache (no tokens used).'})
                yield _sse({'type': 'complete', 'data': cached})
                return

        # First thing on the wire: the song's own text, so the browser can draw the
        # lyrics immediately and fill each line in as research and the model finish.
        yield _sse({'type': 'skeleton', 'language': language, 'mode': 'stanza' if stanza_mode else 'line',
                    'sections': build_skeleton(plan)})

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

        if stanza_mode:
            prompt = build_stanza_prompt(
                format_stanzas_for_prompt(plan),
                song_title,
                artist,
                language,
                research_dossier=research_dossier,
                enable_cultural_context=enable_context,
                grammar_notes=not analyzer,
                rom_from_model=profile.romanization == 'model',
                stanza_count=len(plan.stanzas)
            )
        else:
            prompt = build_lean_prompt(
                format_lyrics_for_prompt(plan),
                song_title,
                artist,
                language,
                research_dossier=research_dossier,
                stanza_count=len(plan.stanzas),
                **prompt_flags
            )

        model_display = custom_model if (is_custom_provider and custom_model) else model
        if stanza_mode:
            msg = f'Stanza mode: {unit_total} distinct stanza(s) of {len(plan.stanzas)}. Calling {model_display}...'
        elif lines_saved:
            msg = f'Deduplication: {plan.unique_count} unique lines sent instead of {plan.total_lines}. Calling {model_display}...'
        else:
            msg = f'Calling {model_display}...'
        yield _sse({'type': 'status', 'message': msg})

        def open_stream(prompt_text, schema=None):
            """Picks the provider for the selected model and returns its event generator (or an error string)."""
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
                    return None, 'No custom endpoint configured. Open the Custom Provider settings and set a Base URL.'
                return stream_custom_provider(endpoint, c_model, custom_api_key, prompt_text), None
            if '/' in model and not is_nvbuild_model(model) and not is_groq_model(model):
                load_groq_model_ids()   # make sure Groq's catalog is known before "vendor/model" falls through to OpenRouter
            if (is_openrouter_model(model) or (not GEMINI_API_KEY and not GROQ_API_KEY and OPENROUTER_API_KEY)) and OPENROUTER_API_KEY:
                return stream_openrouter(model, OPENROUTER_API_KEY, prompt_text), None
            if is_nvbuild_model(model):
                if not NVBUILD_API_KEY:
                    return None, 'NVBUILD_API_KEY is not set in environment or .env file.'
                return stream_nvidia(model, NVBUILD_API_KEY, prompt_text), None
            if is_groq_model(model) and GROQ_API_KEY:
                return stream_groq(model, GROQ_API_KEY, prompt_text), None
            return stream_gemini(model, GEMINI_API_KEY, prompt_text, response_schema=schema, allow_fallback=allow_fallback), None

        generator, setup_error = open_stream(prompt, response_schema())
        if setup_error:
            yield _sse({'type': 'error', 'message': setup_error})
            return

        line_texts = {line_id: text for stanza in plan.stanzas for line_id, text, _r in stanza.items}
        line_parser = LineStreamParser('stanzas' if stanza_mode else 'lines')

        # A reply missing most of the song (a stream that died early, or a model that
        # stopped after a line or two) is asked for once more before it is shown.
        parsed = None
        parse_error = None
        for attempt in (1, 2):
            if attempt == 2:
                generator, setup_error = open_stream(prompt, response_schema())
                if setup_error:
                    break
                line_parser.reset()
                yield _sse({'type': 'reset'})
            full_text = ""
            usage = None
            head_text = ""
            meta_sent = False
            for event in generator:
                e_type = event.get('type')
                if e_type == 'chunk':
                    yield _sse(event)
                    # The summary and themes come before the lines: show them as soon as they are complete.
                    if not meta_sent:
                        head_text += event.get('text', '')
                        meta = extract_stream_meta(head_text)
                        if meta.get('summary') and (meta.get('themes') or '"lines"' in head_text or '"stanzas"' in head_text):
                            meta_sent = True
                            yield _sse(dict(meta, type='meta'))
                    for entry in line_parser.feed(event.get('text', '')):
                        if stanza_mode:
                            try:
                                number = int(str(entry.get('s')).strip())
                            except (TypeError, ValueError):
                                continue
                            if not 1 <= number <= len(plan.stanzas):
                                continue
                            yield _sse({
                                'type': 'stanza',
                                # every position in the song where this stanza is sung
                                'indexes': [i for i, n in enumerate(stanza_nums) if n == number],
                                'section': build_stanza(entry, plan.stanzas[number - 1], plan, romanizer)
                            })
                            continue
                        try:
                            line_id = int(str(entry.get('i')).strip())
                        except (TypeError, ValueError):
                            continue
                        if line_id not in line_texts:
                            continue
                        line, _mismatched = build_line(entry, line_id, line_texts[line_id], plan, romanizer)
                        yield _sse({'type': 'line', 'id': line_id, 'line': enrich_line(line, analyzer)})
                elif e_type == 'reset':
                    line_parser.reset()
                    head_text, meta_sent = "", False
                    yield _sse(event)
                elif e_type == 'status':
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
                if usage and usage.get('thinkingTokens') and usage['thinkingTokens'] >= 0.9 * (usage.get('completionTokens') or 0):
                    message = (f"The model spent its entire reply ({usage['thinkingTokens']} tokens) on hidden reasoning and "
                               "returned no answer. Pick a non-reasoning model or one whose reasoning can be turned down.")
                else:
                    message = 'The model returned an empty response. Please verify API keys or select another model.'
                yield _sse({'type': 'error', 'message': message})
                return

            try:
                parsed = repair_and_parse_json(full_text)
                parse_error = None
            except Exception as e:
                parsed, parse_error = None, e
            if not parsed:
                missing_now = unit_total
            elif stanza_mode:
                missing_now = count_missing_stanzas(parsed, plan)
            else:
                missing_now = count_missing_lines(parsed, plan)
            if attempt == 1 and missing_now > unit_total / 2:
                unit_name = 'stanzas' if stanza_mode else 'lines'
                yield _sse({'type': 'status', 'message': f'The reply covered only {unit_total - missing_now} of {unit_total} {unit_name}, asking again...'})
                continue
            break

        if parsed is None:
            yield _sse({'type': 'error', 'message': f'JSON parsing error: {parse_error}', 'raw': full_text[:400]})
            return

        try:
            # Lines whose gloss count does not match the word count get one small
            # follow-up request instead of being shown without glosses.
            bad_ids = [] if stanza_mode else find_gloss_mismatches(parsed, plan)
            if bad_ids:
                yield _sse({'type': 'status', 'message': f'Re-aligning word glosses for {len(bad_ids)} line(s)...'})
                repair_prompt = build_repair_prompt(
                    [(i, line_texts[i], [t['orig'] for t in plan.tokens[i]]) for i in bad_ids],
                    language,
                    profile.morph_local
                )
                repair_stream, _err = open_stream(repair_prompt)
                repair_text = ""
                for event in repair_stream or []:
                    if event.get('type') == 'done':
                        repair_text = event.get('full_text', '')
                    elif event.get('type') == 'usage':
                        usage = usage or {}
                        for key, value in event.items():
                            if key != 'type':
                                usage[key] = usage.get(key, 0) + value
                        yield _sse(dict(usage, type='usage'))
                if repair_text:
                    try:
                        apply_gloss_repair(parsed, plan, repair_and_parse_json(repair_text))
                    except Exception as repair_err:
                        print(f"! Gloss repair failed: {repair_err}")

            # A translation with words left in the original script ("Heaven叮嘱 me ...")
            # gets one small follow-up request to be rewritten fully in English.
            untranslated = find_untranslated(parsed, plan, stanza_mode)
            if untranslated:
                yield _sse({'type': 'status', 'message': f'Fixing {len(untranslated)} translation(s) that left words untranslated...'})
                fix_stream, _err = open_stream(build_translation_fix_prompt(untranslated, language))
                fix_text = ""
                for event in fix_stream or []:
                    if event.get('type') == 'done':
                        fix_text = event.get('full_text', '')
                    elif event.get('type') == 'usage':
                        usage = usage or {}
                        for key, value in event.items():
                            if key != 'type':
                                usage[key] = usage.get(key, 0) + value
                        yield _sse(dict(usage, type='usage'))
                if fix_text:
                    try:
                        fixes = repair_and_parse_json(fix_text).get('fixes')
                        fix_map = {str(f.get('k')): f.get('tr') for f in fixes if isinstance(f, dict)} if isinstance(fixes, list) else {}
                        apply_translation_fixes(parsed, fix_map, stanza_mode)
                    except Exception as fix_err:
                        print(f"! Translation fix failed: {fix_err}")

            if stanza_mode:
                parsed = rehydrate_stanzas(parsed, plan, romanizer=romanizer)
            else:
                parsed = rehydrate(parsed, plan, romanizer=romanizer)
            parsed['_linesSaved'] = lines_saved
            # For "Other", keep the language the model detected so voices and the dictionary can use it.
            detected = str(parsed.get('language') or '').strip()
            parsed['language'] = detected if (detect_language and detected) else language
            if usage:
                parsed['_usage'] = usage
            parsed['summary'] = clean_summary(parsed.get('summary'))
            parsed['themes'] = clean_themes(parsed.get('themes'))
            if not isinstance(parsed.get('songTitle'), dict):
                parsed['songTitle'] = {}
            if not isinstance(parsed.get('artist'), dict):
                parsed['artist'] = {}
            if song_title:
                parsed['songTitle']['orig'] = song_title
            if artist:
                parsed['artist']['orig'] = artist

            # Local Morphology & Grammar Enrichment
            if analyzer:
                yield _sse({'type': 'status', 'message': 'Annotating local morphology & case glossary with pymorphy3...'})
            if stanza_mode:
                enriched = finalize_stanza_result(parsed, language)
            else:
                enriched = enrich_with_local_morphology(parsed, language)

            # Incomplete results (e.g. truncated output) are shown but never cached.
            if not enriched.get('_missingLines') and not enriched.get('_glossMismatches'):
                cache_put(cache_key, enriched)

            yield _sse({'type': 'complete', 'data': enriched})
        except Exception as e:
            yield _sse({'type': 'error', 'message': f'JSON parsing error: {e}', 'raw': full_text[:400]})

    return Response(stream_with_context(generate_events()), mimetype='text/event-stream')
