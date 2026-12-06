"""
The track the user is playing now, or played last, from their scrobbling service.

Three services are supported, each switched on by its setting in .env:
  - ListenBrainz  LISTENBRAINZ_USERNAME                 (free, no key needed)
  - Libre.fm      LIBREFM_USERNAME                      (free, no key needed)
  - Last.fm       LASTFM_API_KEY + LASTFM_USERNAME      (the API currently requires a Pro subscription)

Only public listening data is read; nothing is written to any account. With
more than one service configured, a track being played right now wins,
otherwise the most recently played one.
"""

import json
import urllib.request
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from config import LASTFM_API_KEY, LASTFM_USERNAME, LISTENBRAINZ_USERNAME, LISTENBRAINZ_TOKEN, LIBREFM_USERNAME

LASTFM_URL = 'https://ws.audioscrobbler.com/2.0/'
LIBREFM_URL = 'https://libre.fm/2.0/'
LISTENBRAINZ_URL = 'https://api.listenbrainz.org/1'
HEADERS = {'User-Agent': 'OLLM/1.0 (lyric study tool)'}


class SourceError(Exception):
    """A service answered, but with an error worth showing to the user."""


def _get_json(url: str, headers: dict = None):
    req = urllib.request.Request(url, headers=dict(HEADERS, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode('utf-8'))
            detail = body.get('message') or body.get('error') or ''
        except Exception:
            detail = ''
        raise SourceError(f'HTTP {e.code}: {detail or "request rejected"}')


# --------------------------------------------------------------------------
# Last.fm and Libre.fm share the Audioscrobbler 2.0 response format
# --------------------------------------------------------------------------
def parse_recent_track(payload: dict):
    """Picks the newest track out of a user.getRecentTracks response, or None if there is none."""
    tracks = (payload.get('recenttracks') or {}).get('track') or []
    if isinstance(tracks, dict):      # a bare object is returned when there is exactly one track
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


def _audioscrobbler_recent(base_url: str, user: str, api_key: str):
    query = urllib.parse.urlencode({
        'method': 'user.getrecenttracks', 'user': user, 'api_key': api_key, 'format': 'json', 'limit': 1
    })
    payload = _get_json(f'{base_url}?{query}')
    error = payload.get('error')
    if error:
        # Last.fm: {"error": 6, "message": "..."}; Libre.fm: {"error": {"#text": "...", "code": "7"}}
        message = error.get('#text') if isinstance(error, dict) else payload.get('message', error)
        raise SourceError(str(message))
    return parse_recent_track(payload)


def _lastfm_recent():
    return _audioscrobbler_recent(LASTFM_URL, LASTFM_USERNAME, LASTFM_API_KEY)


def _librefm_recent():
    # Libre.fm speaks the same API but does not check the key; it only has to be present.
    return _audioscrobbler_recent(LIBREFM_URL, LIBREFM_USERNAME, 'ollm')


# --------------------------------------------------------------------------
# ListenBrainz
# --------------------------------------------------------------------------
def parse_listenbrainz(payload: dict, now_playing: bool):
    """Picks the first listen out of a ListenBrainz playing-now or listens response."""
    listens = (payload.get('payload') or {}).get('listens') or []
    for listen in listens:
        meta = listen.get('track_metadata') or {}
        title = str(meta.get('track_name') or '').strip()
        if not title:
            continue
        return {
            'title': title,
            'artist': str(meta.get('artist_name') or '').strip(),
            'album': str(meta.get('release_name') or '').strip(),
            'nowPlaying': now_playing,
            'playedAt': None if now_playing else (int(listen.get('listened_at') or 0) or None)
        }
    return None


def _listenbrainz_recent():
    user = urllib.parse.quote(LISTENBRAINZ_USERNAME, safe='')
    headers = {'Authorization': f'Token {LISTENBRAINZ_TOKEN}'} if LISTENBRAINZ_TOKEN else None
    playing = parse_listenbrainz(_get_json(f'{LISTENBRAINZ_URL}/user/{user}/playing-now', headers), now_playing=True)
    if playing:
        return playing
    return parse_listenbrainz(_get_json(f'{LISTENBRAINZ_URL}/user/{user}/listens?count=1', headers), now_playing=False)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def configured_sources() -> list:
    """(name, fetch function) for every service that has its settings filled in."""
    sources = []
    if LISTENBRAINZ_USERNAME:
        sources.append(('ListenBrainz', _listenbrainz_recent))
    if LIBREFM_USERNAME:
        sources.append(('Libre.fm', _librefm_recent))
    if LASTFM_API_KEY and LASTFM_USERNAME:
        sources.append(('Last.fm', _lastfm_recent))
    return sources


def is_configured() -> bool:
    return bool(configured_sources())


def get_recent_track() -> dict:
    """
    Returns {"configured": bool, "found": bool, ...track fields, "source", "message"?}.
    All configured services are asked at once; one that fails does not hide the others.
    """
    sources = configured_sources()
    if not sources:
        return {'configured': False, 'found': False,
                'message': 'Set LISTENBRAINZ_USERNAME, LIBREFM_USERNAME, or LASTFM_API_KEY + LASTFM_USERNAME in .env.'}

    def ask(source):
        name, fetch = source
        try:
            return name, fetch(), None
        except SourceError as e:
            return name, None, f'{name}: {e}'
        except Exception as e:
            return name, None, f'{name}: lookup failed ({e})'

    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        answers = list(pool.map(ask, sources))

    tracks = [dict(track, source=name) for name, track, _error in answers if track]
    errors = [error for _name, _track, error in answers if error]
    if not tracks:
        message = '; '.join(errors) if errors else 'No recent tracks found on ' + ', '.join(name for name, _f in sources) + '.'
        return {'configured': True, 'found': False, 'message': message}

    # A track playing right now beats anything already finished; otherwise the latest play wins.
    best = max(tracks, key=lambda t: (t['nowPlaying'], t['playedAt'] or 0))
    result = dict(best, configured=True, found=True)
    if errors:
        result['warnings'] = errors
    return result
