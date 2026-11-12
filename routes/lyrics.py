"""
Lyrics lookup route (LRCLIB).
"""

from flask import Blueprint, request, jsonify
from services.lyrics_lookup import find_lyrics

lyrics_bp = Blueprint('lyrics', __name__)


@lyrics_bp.route('/api/find-lyrics')
def find_lyrics_endpoint():
    artist = request.args.get('artist', '')
    title = request.args.get('title', '')
    language = request.args.get('lang', '')
    return jsonify(find_lyrics(artist, title, language))
