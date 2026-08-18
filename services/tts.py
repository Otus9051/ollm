"""
Neural and standard TTS audio generation with in-memory caching.
Supports Edge Neural TTS with fallback to gTTS.
"""

import io
import asyncio
from config import LANG_DEFAULT_VOICE, VALID_VOICES

# Initialize Edge Neural TTS and gTTS
try:
    import edge_tts
    has_edge_tts = True
except Exception:
    has_edge_tts = False

try:
    from gtts import gTTS
    has_gtts = True
except Exception:
    has_gtts = False

TTS_CACHE = {}


def has_edge_tts_available() -> bool:
    return has_edge_tts


def generate_audio(text: str, lang: str = 'Russian', voice_req: str = '') -> tuple[bytes | None, str | None]:
    """
    Generates MP3 audio for the given text.
    Returns (audio_bytes, error_message).
    """
    if not text:
        return None, "No text provided"

    lang_lower = lang.strip().lower()

    # 1. Resolve language default voice
    default_v = LANG_DEFAULT_VOICE.get(lang_lower, 'ru-RU-SvetlanaNeural')
    for l_key, v_val in LANG_DEFAULT_VOICE.items():
        if l_key in lang_lower:
            default_v = v_val
            break

    # 2. Select requested voice if valid, else default
    voice = VALID_VOICES.get(voice_req, default_v)

    cache_key = f"{voice}_{text}"
    if cache_key in TTS_CACHE:
        return TTS_CACHE[cache_key], None

    if has_edge_tts:
        try:
            async def generate_edge():
                communicate = edge_tts.Communicate(text, voice)
                buffer = io.BytesIO()
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        buffer.write(chunk["data"])
                return buffer.getvalue()

            audio_bytes = asyncio.run(generate_edge())
            if audio_bytes and len(audio_bytes) > 200:
                TTS_CACHE[cache_key] = audio_bytes
                return audio_bytes, None
        except Exception as e:
            print(f"! edge-tts fallback ({voice}): {e}")

    if has_gtts:
        try:
            gtts_lang = 'ru'
            if 'turk' in lang_lower: gtts_lang = 'tr'
            elif 'japan' in lang_lower: gtts_lang = 'ja'
            elif 'span' in lang_lower: gtts_lang = 'es'
            elif 'fren' in lang_lower: gtts_lang = 'fr'
            elif 'germ' in lang_lower: gtts_lang = 'de'
            elif 'ital' in lang_lower: gtts_lang = 'it'
            elif 'kore' in lang_lower: gtts_lang = 'ko'
            elif 'chin' in lang_lower: gtts_lang = 'zh-CN'
            elif 'ukra' in lang_lower: gtts_lang = 'uk'
            elif 'swed' in lang_lower: gtts_lang = 'sv'
            elif 'poli' in lang_lower: gtts_lang = 'pl'
            elif 'port' in lang_lower: gtts_lang = 'pt'
            elif 'arab' in lang_lower: gtts_lang = 'ar'
            elif 'engl' in lang_lower: gtts_lang = 'en'

            tts_obj = gTTS(text=text, lang=gtts_lang)
            fp = io.BytesIO()
            tts_obj.write_to_fp(fp)
            audio_bytes = fp.getvalue()
            TTS_CACHE[cache_key] = audio_bytes
            return audio_bytes, None
        except Exception as e:
            print(f"! gTTS error: {e}")

    return None, "TTS synthesis failed"
