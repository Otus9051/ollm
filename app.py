#!/usr/bin/env python3
"""
OLLM — Otus' Languages Learned from Music
Multi-Provider: Google Gemini, Groq, Ollama, LocalAI, and OpenRouter
pymorphy3 Local Morphology, Wiktionary, & Edge Neural TTS
"""

from flask import Flask
from routes import (
    main_bp,
    models_bp,
    translate_bp,
    tts_bp,
    dictionary_bp,
    export_bp,
    lyrics_bp
)


def create_app() -> Flask:
    """Application factory for OLLM."""
    app = Flask(__name__, static_folder='static', template_folder='templates')

    # Register Blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(models_bp)
    app.register_blueprint(translate_bp)
    app.register_blueprint(tts_bp)
    app.register_blueprint(dictionary_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(lyrics_bp)

    return app


app = create_app()

if __name__ == '__main__':
    from server import main
    main(app)
