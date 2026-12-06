"""
Lyrics lookup route (LRCLIB).
"""

from flask import Blueprint, request, jsonify
from services.lyrics_lookup import find_lyrics
from services.nowplaying import get_recent_track
from services.langdetect import detect_language

lyrics_bp = Blueprint('lyrics', __name__)


@lyrics_bp.route('/api/find-lyrics')
def find_lyrics_endpoint():
    artist = request.args.get('artist', '')
    title = request.args.get('title', '')
    language = request.args.get('lang', '')
    result = find_lyrics(artist, title, language)
    if result.get('found'):
        # Lets the form switch to the language the lyrics are actually in.
        result['language'] = detect_language(result.get('lyrics', ''))
    return jsonify(result)


@lyrics_bp.route('/api/now-playing')
def now_playing_endpoint():
    """The track being played now, or played last, on ListenBrainz, Libre.fm, or Last.fm."""
    return jsonify(get_recent_track())
