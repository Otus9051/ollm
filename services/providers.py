"""
Multi-provider LLM clients, streaming SSE generators, and JSON auto-repair.
Supports Google Gemini, Groq, OpenRouter (Free), and Custom/Ollama/LocalAI endpoints.
"""

import json
import re
import urllib.request
import urllib.error
import urllib.parse
from config import GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, is_groq_model, is_openrouter_model

try:
    import json_repair
    has_json_repair = True
except Exception:
    has_json_repair = False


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

    c_payload = {
        "model": model_name or "llama3.2",
        "messages": [
            {
                "role": "system",
                "content": 'You are a pure JSON API backend for linguistics translation. Your response MUST begin immediately with the character "{" and contain only valid JSON. Do not output any conversational monologue, markdown backticks, or preamble.'
            },
            {"role": "user", "content": prompt}
        ],
        "stream": True,
        "temperature": 0.1
    }

    req = urllib.request.Request(
        target_url,
        data=json.dumps(c_payload).encode('utf-8'),
        headers=headers
    )
    full_text = ""
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            for line_bytes in resp:
                line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                if line_str.startswith('data:') and not line_str.endswith('[DONE]'):
                    chunk_data = json.loads(line_str[5:].strip())
                    delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                    content_piece = delta.get('content', '')
                    if content_piece:
                        full_text += content_piece
                        yield {"type": "chunk", "text": content_piece}
        yield {"type": "done", "full_text": full_text}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        yield {"type": "error", "message": f"Custom Provider HTTP {e.code}: {err_body}"}
    except Exception as e:
        yield {"type": "error", "message": f"Custom Provider connection error ({target_url}): {str(e)}"}


def stream_openrouter(model: str, api_key: str, prompt: str):
    """Streams SSE chunks from OpenRouter API."""
    or_url = 'https://openrouter.ai/api/v1/chat/completions'
    or_payload = {
        "model": model if is_openrouter_model(model) else "nvidia/nemotron-3-super-120b-a12b:free",
        "messages": [
            {
                "role": "system",
                "content": 'You are a pure JSON API backend for linguistics translation. Your response MUST begin immediately with the character "{" and contain only valid JSON. Do not output any conversational monologue, markdown backticks, or preamble.'
            },
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "max_tokens": 4000,
        "stream": True
    }
    req = urllib.request.Request(
        or_url,
        data=json.dumps(or_payload).encode('utf-8'),
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'HTTP-Referer': 'http://127.0.0.1:5000',
            'X-Title': "OLLM - Otus' Languages Learned from Music"
        }
    )
    full_text = ""
    try:
        with urllib.request.urlopen(req, timeout=75) as resp:
            for line_bytes in resp:
                line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                if line_str.startswith('data:') and not line_str.endswith('[DONE]'):
                    chunk_data = json.loads(line_str[5:].strip())
                    delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                    content_piece = delta.get('content', '')
                    if content_piece:
                        full_text += content_piece
                        yield {"type": "chunk", "text": content_piece}
        yield {"type": "done", "full_text": full_text}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        yield {"type": "error", "message": f"OpenRouter HTTP {e.code}: {err_body}"}
    except Exception as e:
        yield {"type": "error", "message": f"OpenRouter error: {str(e)}"}


def stream_groq(model: str, api_key: str, prompt: str):
    """Streams SSE chunks from Groq API."""
    groq_url = 'https://api.groq.com/openai/v1/chat/completions'
    groq_payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a master Russian literary translator. Output ONLY a valid JSON object matching the requested schema."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.2,
        "max_tokens": 2500,
        "stream": True
    }
    req = urllib.request.Request(
        groq_url,
        data=json.dumps(groq_payload).encode('utf-8'),
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
    )
    full_text = ""
    try:
        with urllib.request.urlopen(req, timeout=70) as resp:
            for line_bytes in resp:
                line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                if line_str.startswith('data:') and not line_str.endswith('[DONE]'):
                    chunk_data = json.loads(line_str[5:].strip())
                    delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                    content_piece = delta.get('content', '')
                    if content_piece:
                        full_text += content_piece
                        yield {"type": "chunk", "text": content_piece}
        yield {"type": "done", "full_text": full_text}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        yield {"type": "error", "message": f"Groq HTTP {e.code}: {err_body}"}
    except Exception as e:
        yield {"type": "error", "message": f"Groq error: {str(e)}"}


def stream_gemini(model: str, api_key: str, prompt: str):
    """Streams SSE chunks from Google Gemini API with fallback cascade."""
    if not api_key:
        yield {"type": "error", "message": "GEMINI_API_KEY is not set in environment or .env file."}
        return

    gemini_models = [model, 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3-flash-preview', 'gemini-3.7-flash']
    seen = set()
    chosen_gemini = [m for m in gemini_models if not (m in seen or seen.add(m))]
    last_gemini_error = ""
    full_text = ""
    success = False

    for current_model in chosen_gemini:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{current_model}:streamGenerateContent?alt=sse&key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode('utf-8'),
            headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=80) as resp:
                for line_bytes in resp:
                    line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                    if line_str.startswith('data:'):
                        data_chunk = json.loads(line_str[5:].strip())
                        candidates = data_chunk.get('candidates', [])
                        if candidates:
                            text_part = candidates[0].get('content', {}).get('parts', [{}])[0].get('text', '')
                            if text_part:
                                full_text += text_part
                                yield {"type": "chunk", "text": text_part}
                success = True
                break
        except urllib.error.HTTPError as he:
            err_body = he.read().decode('utf-8', errors='ignore')
            last_gemini_error = f"{current_model} (HTTP {he.code}): {err_body}"
            yield {"type": "status", "message": f"Fallback from {current_model} (HTTP {he.code})..."}
            continue
        except Exception as loop_e:
            last_gemini_error = f"{current_model} error: {loop_e}"
            yield {"type": "status", "message": f"Fallback to next model ({loop_e})..."}
            continue

    if success:
        yield {"type": "done", "full_text": full_text}
    else:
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

    # 2. Groq Models
    if GROQ_API_KEY:
        models_list.extend([
            {"id": "qwen/qwen3.6-27b", "name": "Groq: Qwen 3.6 27B", "provider": "Groq", "desc": "Fast Multilingual Inference"},
            {"id": "openai/gpt-oss-120b", "name": "Groq: GPT-OSS 120B", "provider": "Groq", "desc": "Deep Reasoning (Watch TPM)"},
            {"id": "openai/gpt-oss-20b", "name": "Groq: GPT-OSS 20B", "provider": "Groq", "desc": "Fast & Lightweight"},
            {"id": "groq/compound", "name": "Groq: Compound", "provider": "Groq", "desc": "Groq Router Model"}
        ])

    # 3. Gemini Models
    if GEMINI_API_KEY:
        models_list.extend([
            {"id": "gemini-3.5-flash-lite", "name": "Gemini 3.5 Flash Lite (Fast & Efficient)", "provider": "Google Gemini", "desc": "Ultra-fast ~2s latency with high rate limits"},
            {"id": "gemini-3.1-flash-lite", "name": "Gemini 3.1 Flash Lite", "provider": "Google Gemini", "desc": "High efficiency literary analysis"},
            {"id": "gemini-3.7-flash", "name": "Gemini 3.7 Flash", "provider": "Google Gemini", "desc": "Deepest Linguistics (Thinking model)"},
            {"id": "gemini-3-flash-preview", "name": "Gemini 3 Flash Preview", "provider": "Google Gemini", "desc": "Fast Preview"},
            {"id": "gemini-3.5-flash", "name": "Gemini 3.5 Flash", "provider": "Google Gemini", "desc": "Standard Flash"}
        ])

    return models_list
