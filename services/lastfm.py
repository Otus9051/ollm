"""
Last.fm: the track a user is playing now, or played last.

Needs LASTFM_API_KEY (https://www.last.fm/api/account/create) and
LASTFM_USERNAME in .env. Only public scrobble data is read; nothing is written
to the account and no login is involved.
"""

import json
import urllib.request
import urllib.error
import urllib.parse
from config import LASTFM_API_KEY, LASTFM_USERNAME

API_URL = 'https://ws.audioscrobbler.com/2.0/'


def is_configured() -> bool:
    return bool(LASTFM_API_KEY and LASTFM_USERNAME)


def parse_recent_track(payload: dict):
    """Picks the newest track out of a user.getRecentTracks response, or None if there is none."""
    tracks = (payload.get('recenttracks') or {}).get('track') or []
    if isinstance(tracks, dict):      # Last.fm returns a bare object when there is exactly one track
        tracks = [tracks]
    for track in tracks:
        title = str(track.get('name') or '').strip()
        artist = track.get('artist') or {}
        artist_name = str((artist.get('#text') or artist.get('name') or '') if isinstance(artist, dict) else artist).strip()
        if not title:
            continue
        album = track.get('album') or {}
        return {
            'title': title,
            'artist': artist_name,
            'album': str((album.get('#text') or '') if isinstance(album, dict) else album).strip(),
            'nowPlaying': str((track.get('@attr') or {}).get('nowplaying', '')).lower() == 'true',
            'playedAt': int((track.get('date') or {}).get('uts') or 0) or None
        }
    return None


def get_recent_track() -> dict:
    """
    Returns {"configured": bool, "found": bool, ...track fields, "message"?}.
    """
    if not is_configured():
        return {'configured': False, 'found': False,
                'message': 'Set LASTFM_API_KEY and LASTFM_USERNAME in .env to use Last.fm.'}

    query = urllib.parse.urlencode({
        'method': 'user.getrecenttracks', 'user': LASTFM_USERNAME,
        'api_key': LASTFM_API_KEY, 'format': 'json', 'limit': 1
    })
    try:
        req = urllib.request.Request(f'{API_URL}?{query}', headers={'User-Agent': 'OLLM/1.0 (lyric study tool)'})
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode('utf-8')).get('message', '')
        except Exception:
            detail = ''
        return {'configured': True, 'found': False, 'message': f'Last.fm error (HTTP {e.code}): {detail or "request rejected"}'}
    except Exception as e:
        return {'configured': True, 'found': False, 'message': f'Last.fm lookup failed: {e}'}

    if payload.get('error'):
        return {'configured': True, 'found': False, 'message': f"Last.fm error: {payload.get('message', payload['error'])}"}

    track = parse_recent_track(payload)
    if not track:
        return {'configured': True, 'found': False, 'message': 'No recent tracks on this Last.fm account.'}
    return dict(track, configured=True, found=True)
