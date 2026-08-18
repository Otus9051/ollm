"""
Dynamic model catalog route.
"""

from flask import Blueprint, jsonify
from services.providers import fetch_dynamic_models

models_bp = Blueprint('models', __name__)


@models_bp.route('/api/models')
def dynamic_models():
    """Dynamically queries active models from OpenRouter (Free), Groq, and Gemini."""
    models_list = fetch_dynamic_models()
    return jsonify({"models": models_list})
