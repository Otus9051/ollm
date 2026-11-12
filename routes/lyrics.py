"""
Lyrics lookup route (LRCLIB).
"""

from flask import Blueprint, request, jsonify
from services.lyrics_lookup import find_lyrics
from services.lastfm import get_recent_track

lyrics_bp = Blueprint('lyrics', __name__)


@lyrics_bp.route('/api/find-lyrics')
def find_lyrics_endpoint():
    artist = request.args.get('artist', '')
    title = request.args.get('title', '')
    language = request.args.get('lang', '')
    return jsonify(find_lyrics(artist, title, language))


@lyrics_bp.route('/api/now-playing')
def now_playing_endpoint():
    """The track the configured Last.fm user is playing now, or played last."""
    return jsonify(get_recent_track())
