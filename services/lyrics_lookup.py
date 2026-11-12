"""
Lyrics lookup through LRCLIB (https://lrclib.net), a free, keyless lyrics database.
"""

import json
import urllib.request
import urllib.error
import urllib.parse

LRCLIB_BASE = 'https://lrclib.net/api'
HEADERS = {'User-Agent': 'OLLM/1.0 (lyric study tool)'}


def _get_json(url: str):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _as_result(record: dict):
    lyrics = (record.get('plainLyrics') or '').strip()
    if not lyrics:
        return None
    return {
        'title': record.get('trackName') or '',
        'artist': record.get('artistName') or '',
        'album': record.get('albumName') or '',
        'lyrics': lyrics
    }


def find_lyrics(artist: str, title: str) -> dict:
    """
    Looks a song up by title (and artist, if given). Returns
    {"found": True, "title", "artist", "album", "lyrics"} or {"found": False, "message"}.
    """
    title = (title or '').strip()
    artist = (artist or '').strip()
    if not title:
        return {'found': False, 'message': 'Enter a song title to search for lyrics.'}

    try:
        # Exact match first: it is the only lookup that cannot return a different song.
        if artist:
            query = urllib.parse.urlencode({'artist_name': artist, 'track_name': title})
            try:
                result = _as_result(_get_json(f'{LRCLIB_BASE}/get?{query}'))
                if result:
                    return dict(result, found=True)
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise

        params = {'track_name': title}
        if artist:
            params['artist_name'] = artist
        records = _get_json(f'{LRCLIB_BASE}/search?{urllib.parse.urlencode(params)}')
        for record in records if isinstance(records, list) else []:
            if record.get('instrumental'):
                continue
            result = _as_result(record)
            if result:
                return dict(result, found=True)
    except Exception as e:
        return {'found': False, 'message': f'Lyrics lookup failed: {e}'}

    return {'found': False, 'message': 'No lyrics found for that title and artist on LRCLIB.'}
