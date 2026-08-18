"""
Services package for OLLM.
"""

from .search import assemble_research_dossier, search_wikipedia, search_duckduckgo
from .morphology import (
    local_annotate_line,
    compress_repeated_lines_and_blocks,
    generate_local_linguistics,
    enrich_with_local_morphology
)
from .prompts import build_lean_prompt, get_locale_section_examples
from .providers import (
    stream_custom_provider,
    stream_openrouter,
    stream_groq,
    stream_gemini,
    test_custom_provider,
    fetch_dynamic_models,
    repair_and_parse_json
)
from .tts import generate_audio
from .dictionary import lookup_word
from .exporter import build_standalone_html

__all__ = [
    'assemble_research_dossier',
    'search_wikipedia',
    'search_duckduckgo',
    'local_annotate_line',
    'compress_repeated_lines_and_blocks',
    'generate_local_linguistics',
    'enrich_with_local_morphology',
    'build_lean_prompt',
    'get_locale_section_examples',
    'stream_custom_provider',
    'stream_openrouter',
    'stream_groq',
    'stream_gemini',
    'test_custom_provider',
    'fetch_dynamic_models',
    'repair_and_parse_json',
    'generate_audio',
    'lookup_word',
    'build_standalone_html'
]
