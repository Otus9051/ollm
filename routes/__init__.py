"""
Routes package for OLLM Flask application.
"""

from .main import main_bp
from .models import models_bp
from .translate import translate_bp
from .tts import tts_bp
from .dictionary import dictionary_bp
from .export import export_bp
from .lyrics import lyrics_bp

__all__ = [
    'main_bp',
    'models_bp',
    'translate_bp',
    'tts_bp',
    'dictionary_bp',
    'export_bp',
    'lyrics_bp'
]
