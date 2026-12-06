"""
Configuration and constants for OLLM (Otus' Languages Learned from Music).
"""

import os
from dotenv import load_dotenv

load_dotenv()

# API Keys
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY')
NVBUILD_API_KEY = os.getenv('NVBUILD_API_KEY')
# Optional scrobbler integration: fills in the track you are playing (public listening data only).
LASTFM_API_KEY = os.getenv('LASTFM_API_KEY')
LASTFM_USERNAME = os.getenv('LASTFM_USERNAME')
# ListenBrainz and Libre.fm need only the username (the token is for private ListenBrainz profiles).
LISTENBRAINZ_USERNAME = os.getenv('LISTENBRAINZ_USERNAME')
LISTENBRAINZ_TOKEN = os.getenv('LISTENBRAINZ_TOKEN')
LIBREFM_USERNAME = os.getenv('LIBREFM_USERNAME')
# Optional: without it the Better Lyrics fallback only finds songs that service has cached.
BETTERLYRICS_API_KEY = os.getenv('BETTERLYRICS_API_KEY')

# Reasoning on NVIDIA-hosted models is off by default: it is slow and can consume the
# whole reply. Set NVBUILD_THINKING=1 to leave each model's default in place.
NVBUILD_THINKING = os.getenv('NVBUILD_THINKING', '0').strip().lower() in ('1', 'true', 'yes', 'on')

# NVIDIA Build model IDs look like OpenRouter's ("vendor/model"), so the catalog
# and the frontend carry them with this prefix to keep the providers apart.
NVBUILD_PREFIX = 'nvbuild:'

# Gemini thinking effort ('minimal', 'low', 'medium', 'high'). Thinking is billed as
# output tokens; set to an empty string to leave the model's default untouched.
GEMINI_THINKING_LEVEL = os.getenv('GEMINI_THINKING_LEVEL', 'low').strip().lower()

# Server-side translation cache (set TRANSLATION_CACHE=0 to disable)
CACHE_ENABLED = os.getenv('TRANSLATION_CACHE', '1').strip().lower() not in ('0', 'false', 'no', 'off')
CACHE_DIR = os.getenv('TRANSLATION_CACHE_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache', 'translations'))
CACHE_MAX_ENTRIES = int(os.getenv('TRANSLATION_CACHE_MAX', 200))

# Server defaults
DEFAULT_PORT = int(os.getenv('PORT', 5000))
# Loopback by default: the app holds API keys and can call arbitrary provider URLs,
# so exposing it to the network must be an explicit choice (HOST=0.0.0.0 or --host).
# Read from OLLM_HOST rather than HOST: shells such as zsh export HOST as the machine's hostname.
DEFAULT_HOST = os.getenv('OLLM_HOST', '127.0.0.1')
DEFAULT_THREADS = int(os.getenv('THREADS', 8))
DEFAULT_WORKERS = int(os.getenv('WORKERS', 4))
SERVER_MODE = os.getenv('SERVER_MODE', os.getenv('ENV', 'development'))
WSGI_SERVER = os.getenv('WSGI_SERVER', None)

# Morphology & Grammar Maps
POS_MAP = {
    'NOUN': 'noun', 'ADJF': 'adj.', 'ADJS': 'adj. (short)', 'COMP': 'comparative',
    'VERB': 'verb', 'INFN': 'infinitive', 'PRTF': 'participle', 'PRTS': 'participle (short)',
    'GRND': 'gerund', 'NUMR': 'numeral', 'ADVB': 'adv.', 'NPRO': 'pronoun',
    'PRED': 'predicative', 'PREP': 'prep.', 'CONJ': 'conj.', 'PRCL': 'particle',
    'INTJ': 'interj.'
}

CASE_MAP = {
    'nomn': 'nom.', 'gent': 'gen.', 'datv': 'dat.', 'accs': 'acc.',
    'ablt': 'instr.', 'loct': 'prep./loc.', 'voct': 'voc.', 'gen2': 'gen.2', 'loc2': 'loc.2'
}

GENDER_MAP = {'masc': 'masc.', 'femn': 'fem.', 'neut': 'neut.'}
NUMBER_MAP = {'sing': 'sg.', 'plur': 'pl.'}
ASPECT_MAP = {'perf': 'pf.', 'impf': 'impf.'}
TENSE_MAP = {'past': 'past', 'pres': 'pres.', 'futr': 'fut.'}

CASE_DESCRIPTIONS = {
    'nomn': ('Nominative (Именительный)', 'Subject of sentence or standalone noun naming the entity'),
    'gent': ('Genitive (Родительный)', 'Indicates possession, quantity, absence (с/без/из/после), or relationship'),
    'datv': ('Dative (Дательный)', 'Recipient of action, indirect object, or necessity/age constructions'),
    'accs': ('Accusative (Винительный)', 'Direct object receiving the verb action without preposition or after в/на with motion'),
    'ablt': ('Instrumental (Творительный)', 'Means or instrument of action (by means of), with preposition с/под/за'),
    'loct': ('Prepositional / Locative (Предложный)', 'Location or subject of speech/thought (in, on, about: в, на, о)')
}

# Language Code Mapping
LANG_CODE_MAP = {
    'russian': 'ru', 'ru': 'ru',
    'turkish': 'tr', 'tr': 'tr',
    'japanese': 'ja', 'ja': 'ja',
    'spanish': 'es', 'es': 'es',
    'french': 'fr', 'fr': 'fr',
    'german': 'de', 'de': 'de',
    'italian': 'it', 'it': 'it',
    'korean': 'ko', 'ko': 'ko',
    'chinese': 'zh', 'zh': 'zh',
    'ukrainian': 'uk', 'uk': 'uk',
    'polish': 'pl', 'pl': 'pl',
    'swedish': 'sv', 'sv': 'sv',
    'arabic': 'ar', 'ar': 'ar',
    'portuguese': 'pt', 'pt': 'pt',
    'english': 'en', 'en': 'en'
}

# Neural TTS Voice Mappings
LANG_DEFAULT_VOICE = {
    'russian': 'ru-RU-SvetlanaNeural',
    'turkish': 'tr-TR-EmelNeural',
    'ukrainian': 'uk-UA-PolinaNeural',
    'japanese': 'ja-JP-NanamiNeural',
    'spanish': 'es-ES-ElviraNeural',
    'french': 'fr-FR-DeniseNeural',
    'german': 'de-DE-KatjaNeural',
    'italian': 'it-IT-ElsaNeural',
    'korean': 'ko-KR-SunHiNeural',
    'chinese': 'zh-CN-XiaoxiaoNeural',
    'polish': 'pl-PL-ZofiaNeural',
    'portuguese': 'pt-BR-FranciscaNeural',
    'swedish': 'sv-SE-SofieNeural',
    'arabic': 'ar-SA-ZariyahNeural',
    'english': 'en-US-JennyNeural'
}

VALID_VOICES = {
    # Russian
    'ru-RU-SvetlanaNeural': 'ru-RU-SvetlanaNeural',
    'ru-RU-DmitryNeural': 'ru-RU-DmitryNeural',
    'ru-RU-DariyaNeural': 'ru-RU-SvetlanaNeural',
    # Turkish
    'tr-TR-EmelNeural': 'tr-TR-EmelNeural',
    'tr-TR-AhmetNeural': 'tr-TR-AhmetNeural',
    # Japanese
    'ja-JP-NanamiNeural': 'ja-JP-NanamiNeural',
    'ja-JP-KeitaNeural': 'ja-JP-KeitaNeural',
    # Spanish
    'es-ES-ElviraNeural': 'es-ES-ElviraNeural',
    'es-ES-AlvaroNeural': 'es-ES-AlvaroNeural',
    # French
    'fr-FR-DeniseNeural': 'fr-FR-DeniseNeural',
    'fr-FR-HenriNeural': 'fr-FR-HenriNeural',
    # German
    'de-DE-KatjaNeural': 'de-DE-KatjaNeural',
    'de-DE-ConradNeural': 'de-DE-ConradNeural',
    # Italian
    'it-IT-ElsaNeural': 'it-IT-ElsaNeural',
    'it-IT-DiegoNeural': 'it-IT-DiegoNeural',
    # Korean
    'ko-KR-SunHiNeural': 'ko-KR-SunHiNeural',
    'ko-KR-InJoonNeural': 'ko-KR-InJoonNeural',
    # Chinese
    'zh-CN-XiaoxiaoNeural': 'zh-CN-XiaoxiaoNeural',
    'zh-CN-YunjianNeural': 'zh-CN-YunjianNeural',
    # Ukrainian
    'uk-UA-PolinaNeural': 'uk-UA-PolinaNeural',
    'uk-UA-OstapNeural': 'uk-UA-OstapNeural',
    # Polish
    'pl-PL-ZofiaNeural': 'pl-PL-ZofiaNeural',
    'pl-PL-MarekNeural': 'pl-PL-MarekNeural',
    # Swedish
    'sv-SE-SofieNeural': 'sv-SE-SofieNeural',
    'sv-SE-MattiasNeural': 'sv-SE-MattiasNeural',
    # Arabic
    'ar-SA-ZariyahNeural': 'ar-SA-ZariyahNeural',
    'ar-SA-HamedNeural': 'ar-SA-HamedNeural',
    # Portuguese
    'pt-BR-FranciscaNeural': 'pt-BR-FranciscaNeural',
    'pt-PT-RaquelNeural': 'pt-PT-RaquelNeural',
    # English
    'en-US-JennyNeural': 'en-US-JennyNeural',
    'en-US-GuyNeural': 'en-US-GuyNeural'
}

# Seed list; fetch_dynamic_models() adds whatever Groq actually lists for the configured key.
GROQ_KNOWN_MODELS = {
    'openai/gpt-oss-120b', 'openai/gpt-oss-20b',
    'groq/compound', 'groq/compound-mini', 'allam-2-7b'
}


def is_groq_model(model_id: str) -> bool:
    return model_id in GROQ_KNOWN_MODELS or model_id.startswith('groq/')


def is_nvbuild_model(model_id: str) -> bool:
    return model_id.startswith(NVBUILD_PREFIX)


def is_openrouter_model(model_id: str) -> bool:
    if is_nvbuild_model(model_id):
        return False
    return ':free' in model_id or ('/' in model_id and not is_groq_model(model_id))
