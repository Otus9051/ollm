"""
Main views and health check routes.
"""

from flask import Blueprint, render_template, jsonify
from config import GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, NVBUILD_API_KEY
from services.morphology import has_morphology_analyzer
from services.tts import has_edge_tts_available
from services.nowplaying import configured_sources

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    return render_template('index.html')


@main_bp.route('/api/health')
def health():
    return jsonify({
        "status": "ok",
        "hasOpenRouterKey": bool(OPENROUTER_API_KEY),
        "hasGroqKey": bool(GROQ_API_KEY),
        "hasGeminiKey": bool(GEMINI_API_KEY),
        "hasNvidiaKey": bool(NVBUILD_API_KEY),
        "nowPlayingSources": [name for name, _fetch in configured_sources()],
        "hasEdgeTTS": has_edge_tts_available(),
        "hasPymorphy": has_morphology_analyzer()
    })
