"""
Word Inspector and dictionary lookup route.
"""

from flask import Blueprint, request, jsonify
from services.dictionary import lookup_word

dictionary_bp = Blueprint('dictionary', __name__)


@dictionary_bp.route('/api/dictionary')
def dictionary_endpoint():
    word = request.args.get('word', '').strip()
    lang_param = request.args.get('lang', 'ru').strip()

    result = lookup_word(word=word, lang_param=lang_param)
    return jsonify(result)
