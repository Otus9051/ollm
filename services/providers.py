"""
Multi-provider LLM clients, streaming SSE generators, and JSON auto-repair.
Supports Google Gemini, Groq, OpenRouter (Free), and Custom/Ollama/LocalAI endpoints.
"""

import json
import re
import urllib.request
import urllib.error
import urllib.parse
from config import (
    GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, NVBUILD_API_KEY, NVBUILD_PREFIX, NVBUILD_THINKING,
    GEMINI_THINKING_LEVEL, GROQ_KNOWN_MODELS, is_groq_model, is_openrouter_model
)
from services.prompts import SYSTEM_PROMPT

try:
    import json_repair
    has_json_repair = True
except Exception:
    has_json_repair = False


NVBUILD_BASE_URL = 'https://integrate.api.nvidia.com/v1'

# The NVIDIA catalog mixes chat models with embedding, safety, vision, code, and
# other special-purpose models that cannot do this task; these ID fragments hide them.
NVBUILD_EXCLUDED_FRAGMENTS = (
    'embed', 'guard', 'safety', 'clip', 'parse', 'reward', 'detector', 'deplot', 'kosmos',
    'vila', 'neva', 'fuyu', 'cosmos', 'calibration', 'topic-control', 'code', 'coder',
    'vision', '-vl', 'riva', 'chatqa', 'retriever', 'ising'
)


# Speech, transcription, and moderation models in Groq's catalog
GROQ_EXCLUDED_FRAGMENTS = ('whisper', 'guard', 'orpheus', 'tts', 'safeguard')


def has_json_repair_available() -> bool:
    return has_json_repair


def repair_and_parse_json(raw_text: str) -> dict:
    """Cleans thought tags, extracts JSON braces, and applies multi-layered repair."""
    # 1. Clean think tags
    cleaned = re.sub(r'<think>.*?</think>', '', raw_text, flags=re.DOTALL).strip()

    # 2. Extract JSON bounds
    first_brace = cleaned.find('{')
    last_brace = cleaned.rfind('}')
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        json_str = cleaned[first_brace:last_brace + 1]
    else:
        json_str = cleaned

    # 3. Parse JSON with multi-layered auto-healing repair
    parsed = None
    try:
        parsed = json.loads(json_str)
    except Exception:
        if has_json_repair:
            try:
                parsed = json_repair.loads(json_str)
            except Exception as jr_err:
                print(f"! json_repair failed: {jr_err}")

        if not parsed and first_brace != -1:
            repaired = cleaned[first_brace:]
            # Quote raw unquoted words in arrays e.g. ["a", "b", c] -> ["a", "b", "c"]
            repaired = re.sub(
                r'([,\[]\s*)([a-zA-Zа-яА-ЯёЁ\u00C0-\u024F\u0400-\u04FF\u3040-\u30FF\u4E00-\u9FFF\w\-]+)(\s*[,\]])',
                r'\1"\2"\3',
                repaired
            )
            open_curly = repaired.count('{') - repaired.count('}')
            open_sq = repaired.count('[') - repaired.count(']')
            repaired += (']' * max(0, open_sq)) + ('}' * max(0, open_curly))
            parsed = json.loads(repaired)

    if not parsed or not isinstance(parsed, dict):
        raise ValueError("Failed to parse valid JSON dictionary from model output.")

    return parsed


# Request fields that not every OpenAI-compatible server accepts. If a request
# is rejected with HTTP 400 they are dropped and the request is retried once.
OPTIONAL_PAYLOAD_KEYS = ('response_format', 'stream_options', 'reasoning', 'reasoning_effort', 'max_tokens', 'chat_template_kwargs')


def _chat_messages(prompt: str) -> list:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt}
    ]


def _iter_sse_json(resp):
    """Yields each decoded JSON object from an SSE response body."""
    for line_bytes in resp:
        line_str = line_bytes.decode('utf-8', errors='ignore').strip()
        if not line_str.startswith('data:'):
            continue
        body = line_str[5:].strip()
        if not body or body == '[DONE]':
            continue
        try:
            yield json.loads(body)
        except ValueError:
            continue


def _stream_openai_compatible(url: str, headers: dict, payload: dict, label: str, timeout: int = 90):
    """
    Streams chat-completion chunks from any OpenAI-compatible endpoint.
    Yields chunk / usage / status / reset / done / error events.
    """
    can_simplify = any(k in payload for k in OPTIONAL_PAYLOAD_KEYS)
    body = payload
    retried_cut_off = False

    while True:
        req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), headers=headers)
        full_text = ""
        usage = None
        finished = False
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                for chunk_data in _iter_sse_json(resp):
                    if isinstance(chunk_data.get('usage'), dict):
                        usage = chunk_data['usage']
                    choices = chunk_data.get('choices') or [{}]
                    if choices[0].get('finish_reason'):
                        finished = True
                    content_piece = (choices[0].get('delta') or {}).get('content') or ''
                    if content_piece:
                        full_text += content_piece
                        yield {"type": "chunk", "text": content_piece}

            # A stream that stops without a finish_reason was cut off mid-reply.
            # Ask once more rather than hand a truncated answer on as if it were whole.
            if not finished and not retried_cut_off:
                retried_cut_off = True
                yield {"type": "status", "message": f"{label} stream was cut off, retrying..."}
                if full_text:
                    yield {"type": "reset"}
                continue

            if usage:
                details = usage.get('completion_tokens_details') or {}
                yield {
                    "type": "usage",
                    "promptTokens": usage.get('prompt_tokens') or 0,
                    "completionTokens": usage.get('completion_tokens') or 0,
                    "thinkingTokens": details.get('reasoning_tokens') or 0,
                    "totalTokens": usage.get('total_tokens') or 0
                }
            yield {"type": "done", "full_text": full_text}
            return
        except urllib.error.HTTPError as e:
            err_body = e.read().decode('utf-8', errors='ignore')
            if e.code == 400 and can_simplify and not full_text:
                can_simplify = False
                body = {k: v for k, v in payload.items() if k not in OPTIONAL_PAYLOAD_KEYS}
                yield {"type": "status", "message": f"{label} rejected optional request settings, retrying with a basic request..."}
                continue
            yield {"type": "error", "message": f"{label} HTTP {e.code}: {err_body}"}
            return
        except Exception as e:
            yield {"type": "error", "message": f"{label} error ({url}): {str(e)}"}
            return


def stream_custom_provider(endpoint: str, model_name: str, api_key: str, prompt: str):
    """Streams SSE chunks from custom OpenAI-compatible or local Ollama/LM Studio endpoints."""
    target_url = endpoint
    if not target_url.endswith('/chat/completions'):
        base = target_url.rstrip('/')
        if not base.endswith('/v1'):
            base += '/v1'
        target_url = f"{base}/chat/completions"

    headers = {
        'Content-Type': 'application/json',
        'User-Agent': "OLLM/1.0 (Otus' Languages Learned from Music)"
    }
    if api_key:
        headers['Authorization'] = f"Bearer {api_key}"

    payload = {
        "model": model_name or "llama3.2",
        "messages": _chat_messages(prompt),
        "stream": True,
        "temperature": 0.1,
        "stream_options": {"include_usage": True}
    }
    yield from _stream_openai_compatible(target_url, headers, payload, "Custom Provider")


def stream_openrouter(model: str, api_key: str, prompt: str):
    """Streams SSE chunks from OpenRouter API."""
    payload = {
        "model": model if is_openrouter_model(model) else "nvidia/nemotron-3-super-120b-a12b:free",
        "messages": _chat_messages(prompt),
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "stream": True,
        "stream_options": {"include_usage": True},
        # Keep reasoning models from spending the output budget on thinking.
        "reasoning": {"effort": "low"}
    }
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
        'HTTP-Referer': 'http://127.0.0.1:5000',
        'X-Title': "OLLM - Otus' Languages Learned from Music"
    }
    yield from _stream_openai_compatible(
        'https://openrouter.ai/api/v1/chat/completions', headers, payload, "OpenRouter"
    )


def stream_groq(model: str, api_key: str, prompt: str):
    """Streams SSE chunks from Groq API."""
    payload = {
        "model": model,
        "messages": _chat_messages(prompt),
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        "stream": True,
        "stream_options": {"include_usage": True}
    }
    if model.startswith('openai/gpt-oss'):
        payload["reasoning_effort"] = "low"
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    yield from _stream_openai_compatible(
        'https://api.groq.com/openai/v1/chat/completions', headers, payload, "Groq"
    )


def stream_nvidia(model: str, api_key: str, prompt: str):
    """Streams SSE chunks from NVIDIA Build (build.nvidia.com), an OpenAI-compatible API."""
    payload = {
        "model": model[len(NVBUILD_PREFIX):] if model.startswith(NVBUILD_PREFIX) else model,
        "messages": _chat_messages(prompt),
        "temperature": 0.2,
        "stream": True,
        # Many NVIDIA-hosted models default to a ~1k-token reply, which truncates a song.
        "max_tokens": 8192,
        "stream_options": {"include_usage": True}
    }
    if not NVBUILD_THINKING:
        # Nemotron-style reasoning models otherwise spend the whole output budget on
        # hidden reasoning and return an empty answer. This is the switch they honor
        # (reasoning_effort and "/no_think" system prompts were tested and ignored).
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
        'Accept': 'text/event-stream'
    }
    yield from _stream_openai_compatible(
        f'{NVBUILD_BASE_URL}/chat/completions', headers, payload, "NVIDIA Build", timeout=120
    )


def _gemini_generation_configs(response_schema: dict | None) -> list:
    """
    Generation configs from most to least featureful. A model that rejects one
    with HTTP 400 (older models without schema or thinking controls) is retried
    with the next.
    """
    base = {"responseMimeType": "application/json", "temperature": 0.2}
    configs = []
    with_schema = dict(base, responseSchema=response_schema) if response_schema else None
    thinking = {"thinkingConfig": {"thinkingLevel": GEMINI_THINKING_LEVEL}} if GEMINI_THINKING_LEVEL else None

    if with_schema and thinking:
        configs.append(dict(with_schema, **thinking))
    if with_schema:
        configs.append(with_schema)
    if thinking:
        configs.append(dict(base, **thinking))
    configs.append(base)
    return configs


def stream_gemini(model: str, api_key: str, prompt: str, response_schema: dict | None = None,
                  allow_fallback: bool = True):
    """
    Streams SSE chunks from Google Gemini API. If the requested model fails,
    other Gemini models are tried in turn unless allow_fallback is False.
    """
    if not api_key:
        yield {"type": "error", "message": "GEMINI_API_KEY is not set in environment or .env file."}
        return

    gemini_models = [model, 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3-flash-preview', 'gemini-3.7-flash']
    seen = set()
    chosen_gemini = [m for m in gemini_models if not (m in seen or seen.add(m))]
    if not allow_fallback:
        chosen_gemini = [model]
    configs = _gemini_generation_configs(response_schema)
    config_idx = 0
    last_gemini_error = ""

    for current_model in chosen_gemini:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{current_model}:streamGenerateContent?alt=sse"
        retried_cut_off = False
        if current_model != model:
            yield {"type": "status", "message": f"Answering with {current_model} instead of {model}."}

        while True:
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": configs[config_idx]
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode('utf-8'),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key}
            )
            # Reset per attempt so a failed partial stream never leaks into the next one.
            full_text = ""
            usage = None
            finish_reason = None
            try:
                with urllib.request.urlopen(req, timeout=80) as resp:
                    for data_chunk in _iter_sse_json(resp):
                        if isinstance(data_chunk.get('usageMetadata'), dict):
                            usage = data_chunk['usageMetadata']
                        candidates = data_chunk.get('candidates') or []
                        if not candidates:
                            continue
                        finish_reason = candidates[0].get('finishReason') or finish_reason
                        for part in (candidates[0].get('content') or {}).get('parts') or []:
                            text_part = part.get('text') or ''
                            if text_part and not part.get('thought'):
                                full_text += text_part
                                yield {"type": "chunk", "text": text_part}

                # No finishReason means the stream was cut off mid-reply: retry this
                # model once, then move on, instead of accepting a truncated answer.
                if not finish_reason:
                    last_gemini_error = f"{current_model}: the response stream was cut off before the model finished."
                    if full_text:
                        yield {"type": "reset"}
                    if not retried_cut_off:
                        retried_cut_off = True
                        yield {"type": "status", "message": f"{current_model} stream was cut off, retrying..."}
                        continue
                    yield {"type": "status", "message": f"{current_model} stream was cut off again."}
                    break

                if usage:
                    yield {
                        "type": "usage",
                        "promptTokens": usage.get('promptTokenCount') or 0,
                        "completionTokens": usage.get('candidatesTokenCount') or 0,
                        "thinkingTokens": usage.get('thoughtsTokenCount') or 0,
                        "totalTokens": usage.get('totalTokenCount') or 0
                    }
                yield {"type": "done", "full_text": full_text}
                return
            except urllib.error.HTTPError as he:
                err_body = he.read().decode('utf-8', errors='ignore')
                last_gemini_error = f"{current_model} (HTTP {he.code}): {err_body}"
                if he.code in (401, 403) or 'API_KEY_INVALID' in err_body or 'API key not valid' in err_body:
                    yield {"type": "error", "message": f"Gemini rejected the API key. {last_gemini_error}"}
                    return
                if he.code == 400 and config_idx < len(configs) - 1:
                    config_idx += 1
                    yield {"type": "status", "message": f"{current_model} rejected optional settings, retrying with a simpler request..."}
                    continue
                yield {"type": "status", "message": f"Fallback from {current_model} (HTTP {he.code})..."}
            except Exception as loop_e:
                last_gemini_error = f"{current_model} error: {loop_e}"
                yield {"type": "status", "message": f"Fallback to next model ({loop_e})..."}

            if full_text:
                # Tell the client to throw away what this failed attempt already streamed.
                yield {"type": "reset"}
            break

    yield {"type": "error", "message": last_gemini_error or "Failed to stream response from Gemini models."}


def test_custom_provider(endpoint: str, api_key: str, model_name: str) -> dict:
    """Tests connection to a custom OpenAI-compatible or Ollama provider."""
    if not endpoint:
        return {"success": False, "message": "Please specify a Base URL or endpoint.", "status_code": 400}

    target_url = endpoint
    if not target_url.endswith('/chat/completions') and not target_url.endswith('/models'):
        base = target_url.rstrip('/')
        if not base.endswith('/v1'):
            base += '/v1'
        target_url = f"{base}/chat/completions"

    headers = {'Content-Type': 'application/json', 'User-Agent': 'OLLM/1.0 (Otus Languages Learned from Music)'}
    if api_key:
        headers['Authorization'] = f"Bearer {api_key}"

    test_payload = {
        "model": model_name or "llama3",
        "messages": [{"role": "user", "content": "Ping test: Reply with 'OK'"}],
        "max_tokens": 5
    }
    try:
        req = urllib.request.Request(
            target_url,
            data=json.dumps(test_payload).encode('utf-8'),
            headers=headers
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return {
                "success": True,
                "message": f"Successfully connected to {target_url}!",
                "response": data,
                "status_code": 200
            }
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        return {"success": False, "message": f"HTTP Error {e.code}: {err_body}", "status_code": 400}
    except Exception as e:
        return {"success": False, "message": f"Connection failed: {str(e)}", "status_code": 500}


_groq_ids_cache = None


def load_groq_model_ids(force: bool = False) -> list:
    """
    Chat models Groq lists for the configured key, also registered in
    GROQ_KNOWN_MODELS so requests for them are routed to Groq. Cached per
    process; the translate route calls this so routing works even in a worker
    that never served the model catalog.
    """
    global _groq_ids_cache
    if not GROQ_API_KEY:
        return []
    if _groq_ids_cache is not None and not force:
        return _groq_ids_cache
    try:
        req = urllib.request.Request(
            'https://api.groq.com/openai/v1/models',
            headers={'Authorization': f'Bearer {GROQ_API_KEY}', 'User-Agent': 'Mozilla/5.0'}
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        groq_ids = sorted(
            m.get('id', '') for m in data.get('data', [])
            if m.get('id') and m.get('active', True)
            and not any(frag in m['id'].lower() for frag in GROQ_EXCLUDED_FRAGMENTS)
        )
    except Exception as e:
        print(f"! Groq models error: {e}")
        groq_ids = _groq_ids_cache or ['openai/gpt-oss-120b', 'openai/gpt-oss-20b']
    GROQ_KNOWN_MODELS.update(groq_ids)
    _groq_ids_cache = groq_ids
    return groq_ids


def fetch_dynamic_models() -> list:
    """Dynamically queries active models from OpenRouter (Free), Groq, and Gemini."""
    models_list = []

    # 1. OpenRouter Free Models
    if OPENROUTER_API_KEY:
        try:
            url = 'https://openrouter.ai/api/v1/models'
            req = urllib.request.Request(
                url,
                headers={
                    'Authorization': f'Bearer {OPENROUTER_API_KEY}',
                    'HTTP-Referer': 'http://127.0.0.1:5000',
                    'X-Title': "OLLM - Otus' Languages Learned from Music"
                }
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                for m in data.get('data', []):
                    m_id = m.get('id', '')
                    m_name = m.get('name', m_id)
                    if ':free' in m_id:
                        models_list.append({
                            "id": m_id,
                            "name": f"Free: {m_name}",
                            "provider": "OpenRouter Free",
                            "desc": "100% Free / Zero Token Billing"
                        })
        except Exception as e:
            print(f"! OpenRouter models error: {e}")
            # Reliable defaults
            models_list.extend([
                {"id": "google/gemma-4-31b-it:free", "name": "Free: Google Gemma 4 31B", "provider": "OpenRouter Free", "desc": "Free High Quality"},
                {"id": "nvidia/nemotron-3-super-120b-a12b:free", "name": "Free: NVIDIA Nemotron Super 120B", "provider": "OpenRouter Free", "desc": "Free 120B Model"},
                {"id": "nvidia/nemotron-3.5-lightning:free", "name": "Free: NVIDIA Nemotron 3.5 Lightning", "provider": "OpenRouter Free", "desc": "Free Fast Inference"}
            ])

    # 2. NVIDIA Build Models
    if NVBUILD_API_KEY:
        try:
            req = urllib.request.Request(
                f'{NVBUILD_BASE_URL}/models',
                headers={'Authorization': f'Bearer {NVBUILD_API_KEY}'}
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            for m_id in sorted(m.get('id', '') for m in data.get('data', [])):
                if not m_id or any(frag in m_id.lower() for frag in NVBUILD_EXCLUDED_FRAGMENTS):
                    continue
                models_list.append({
                    "id": f"{NVBUILD_PREFIX}{m_id}",
                    "name": f"NVIDIA: {m_id}",
                    "provider": "NVIDIA Build",
                    "desc": "NVIDIA-hosted model"
                })
        except Exception as e:
            print(f"! NVIDIA Build models error: {e}")

    # 3. Groq Models (live catalog, so retired models never linger in the dropdown)
    for m_id in load_groq_model_ids(force=True):
        models_list.append({"id": m_id, "name": f"Groq: {m_id}", "provider": "Groq", "desc": "Fast inference"})

    # 4. Gemini Models
    if GEMINI_API_KEY:
        models_list.extend([
            {"id": "gemini-3.5-flash-lite", "name": "Gemini 3.5 Flash Lite (Fast & Efficient)", "provider": "Google Gemini", "desc": "Ultra-fast ~2s latency with high rate limits"},
            {"id": "gemini-3.1-flash-lite", "name": "Gemini 3.1 Flash Lite", "provider": "Google Gemini", "desc": "High efficiency literary analysis"},
            {"id": "gemini-3.7-flash", "name": "Gemini 3.7 Flash", "provider": "Google Gemini", "desc": "Deepest Linguistics (Thinking model)"},
            {"id": "gemini-3-flash-preview", "name": "Gemini 3 Flash Preview", "provider": "Google Gemini", "desc": "Fast Preview"},
            {"id": "gemini-3.5-flash", "name": "Gemini 3.5 Flash", "provider": "Google Gemini", "desc": "Standard Flash"}
        ])

    return models_list
