"""
Lyrics lookup.

LRCLIB (https://lrclib.net), a free, keyless lyrics database, is asked first.
If it has nothing under the title as typed, YouTube Music's search is used to
resolve the query to the song's native title and artist: it matches across
scripts and spellings ("Rushana Krutitsya Zemlya" -> "Крутится земля" by
"Рушана"), which a lyrics database's exact-word search cannot. Without the
optional ytmusicapi package, Russian / Ukrainian titles typed in Latin letters
are converted to likely Cyrillic spellings instead.
Better Lyrics (the YouTube Music extension's service) is the fallback: it
answers with Apple-style TTML, which is flattened to plain lines here. Without
an API key Better Lyrics only serves songs it already has cached.
"""

import re
import json
import xml.etree.ElementTree as ET
import urllib.request
import urllib.error
import urllib.parse
from config import BETTERLYRICS_API_KEY
from services.translit import cyrillic_candidates, similar

try:
    from ytmusicapi import YTMusic
    has_ytmusic = True
except Exception:
    has_ytmusic = False

_ytmusic_client = None

LRCLIB_BASE = 'https://lrclib.net/api'
BETTER_LYRICS_URL = 'https://lyrics-api.boidu.dev/getLyrics'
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
        'lyrics': lyrics,
        'source': 'LRCLIB'
    }


def _local_name(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def ttml_to_text(ttml: str) -> str:
    """
    Flattens a TTML lyrics document to plain text: one sung line per row, a blank
    line between sections, and a [Verse] / [Chorus] header where the document
    names the section. Returns '' for anything that is not readable TTML.
    """
    if not ttml or '<!DOCTYPE' in ttml or '<!ENTITY' in ttml:
        return ''
    try:
        root = ET.fromstring(ttml)
    except ET.ParseError:
        return ''

    body = next((el for el in root.iter() if _local_name(el.tag) == 'body'), None)
    if body is None:
        return ''

    def line_text(p) -> str:
        parts = []

        def walk(el):
            if _local_name(el.tag) == 'br':
                parts.append(' ')
            if el.text:
                parts.append(el.text)
            for child in el:
                walk(child)
                if child.tail:
                    parts.append(child.tail)

        walk(p)
        return re.sub(r'\s+', ' ', ''.join(parts)).strip()

    stanzas = []
    divs = [el for el in body.iter() if _local_name(el.tag) == 'div'] or [body]
    for div in divs:
        lines = [line_text(p) for p in div.iter() if _local_name(p.tag) == 'p']
        lines = [ln for ln in lines if ln]
        if not lines:
            continue
        part = next((v for k, v in div.attrib.items() if _local_name(k) == 'songPart'), '')
        header = [f'[{part}]'] if part else []
        stanzas.append('\n'.join(header + lines))
    return '\n\n'.join(stanzas)


def _find_on_better_lyrics(artist: str, title: str):
    params = {'s': title}
    if artist:
        params['a'] = artist
    headers = dict(HEADERS, Accept='application/json')
    if BETTERLYRICS_API_KEY:
        headers['X-API-Key'] = BETTERLYRICS_API_KEY
    req = urllib.request.Request(f'{BETTER_LYRICS_URL}?{urllib.parse.urlencode(params)}', headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError:
        return None   # 404 = no match; 401 = not cached and no API key configured
    lyrics = ttml_to_text(data.get('ttml') or '')
    if not lyrics:
        return None
    return {'title': title, 'artist': artist, 'album': '', 'lyrics': lyrics, 'source': 'Better Lyrics'}


def _title_variants(title: str) -> list:
    """A catalog title, then the same without bracketed extras, then the bracketed part on its own."""
    variants = [title.strip()]
    stripped = re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', title).strip()
    if stripped:
        variants.append(stripped)
    variants += [inner.strip() for inner in re.findall(r'[\(\[]([^\)\]]+)[\)\]]', title)]
    unique = []
    for v in variants:
        if v and v not in unique:
            unique.append(v)
    return unique


def _same_script(a: str, b: str) -> bool:
    """Whether two names can be compared letter by letter (after romanizing Cyrillic)."""
    ascii_like = lambda s: all(ch.isascii() or 'Ѐ' <= ch <= 'ӿ' for ch in s if ch.isalpha())
    return ascii_like(a) and ascii_like(b)


def resolve_song(artist: str, title: str) -> list:
    """
    Asks YouTube Music's search what song the typed title / artist refers to.
    Returns up to three {"title", "artist", "duration"} candidates in native
    spelling, best first, or [] when the resolver is unavailable.
    """
    global _ytmusic_client
    if not has_ytmusic:
        return []
    try:
        if _ytmusic_client is None:
            _ytmusic_client = YTMusic()
        hits = _ytmusic_client.search(f'{artist} {title}'.strip(), filter='songs', limit=5)
    except Exception as e:
        print(f"! YouTube Music search error: {e}")
        return []

    candidates = []
    for position, hit in enumerate(hits[:5]):
        hit_title = (hit.get('title') or '').strip()
        hit_artist = ', '.join(a.get('name', '') for a in hit.get('artists') or []).strip()
        if not hit_title:
            continue
        # The search also returns the artist's other songs. Where the titles share an
        # alphabet (after romanizing Cyrillic) they must actually match; across scripts
        # only the top hit is trusted.
        if _same_script(title, hit_title):
            if max(similar(title, variant) for variant in _title_variants(hit_title)) < 0.6:
                continue
        elif position > 0:
            continue
        # Where the names share an alphabet they can be checked; a clear mismatch is
        # another artist's song. Across scripts (Yorushika / ヨルシカ) the search's own ranking is trusted.
        if artist and hit_artist and _same_script(artist, hit_artist):
            if max(similar(artist, part) for part in hit_artist.split(', ')) < 0.6:
                continue
        candidates.append({'title': hit_title, 'artist': hit_artist, 'duration': hit.get('duration_seconds') or 0})
    return candidates[:3]


def _find_resolved(artist: str, title: str):
    """Resolves the query to native names, then looks those up on LRCLIB."""
    for song in resolve_song(artist, title):
        primary_artist = song['artist'].split(', ')[0]
        for variant in _title_variants(song['title']):
            params = {'track_name': variant}
            if primary_artist:
                params['artist_name'] = primary_artist
            records = _get_json(f'{LRCLIB_BASE}/search?{urllib.parse.urlencode(params)}')
            usable = [r for r in (records if isinstance(records, list) else [])
                      if not r.get('instrumental') and (r.get('plainLyrics') or '').strip()]
            if not usable:
                continue
            # Several releases share a title; the one closest in length is the same recording.
            if song['duration']:
                usable.sort(key=lambda r: abs((r.get('duration') or 0) - song['duration']))
            return dict(_as_result(usable[0]), title=variant, artist=song['artist'], transliterated=True)
    return None


def _find_by_cyrillic_spelling(artist: str, title: str, language: str):
    """
    For a title typed in Latin letters, searches LRCLIB under its likely Cyrillic
    spellings. The typed artist is not converted: each hit's artist is romanized
    and compared with it instead, so a wrong guess cannot return another band's song.
    """
    for candidate in cyrillic_candidates(title, language):
        records = _get_json(f"{LRCLIB_BASE}/search?{urllib.parse.urlencode({'track_name': candidate})}")
        best, best_score = None, 0.0
        for record in records if isinstance(records, list) else []:
            if record.get('instrumental') or not (record.get('plainLyrics') or '').strip():
                continue
            title_score = similar(record.get('trackName') or '', candidate)
            if title_score < 0.8:
                continue
            artist_score = similar(record.get('artistName') or '', artist) if artist else 1.0
            if artist and artist_score < 0.7:
                continue
            score = title_score + artist_score
            if score > best_score:
                best, best_score = record, score
        if best:
            return dict(_as_result(best), transliterated=True)
    return None


def find_lyrics(artist: str, title: str, language: str = '') -> dict:
    """
    Looks a song up by title (and artist, if given). Returns
    {"found": True, "title", "artist", "album", "lyrics", "source"} or {"found": False, "message"}.
    language lets a Russian / Ukrainian title typed in Latin letters be found
    under its Cyrillic spelling.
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

        result = _find_resolved(artist, title) or _find_by_cyrillic_spelling(artist, title, language)
        if result:
            return dict(result, found=True)
    except Exception as e:
        lrclib_error = e
    else:
        lrclib_error = None

    try:
        result = _find_on_better_lyrics(artist, title)
        if result:
            return dict(result, found=True)
    except Exception as e:
        print(f"! Better Lyrics lookup error: {e}")

    if lrclib_error:
        return {'found': False, 'message': f'Lyrics lookup failed: {lrclib_error}'}
    return {'found': False, 'message': 'No lyrics found for that title and artist (LRCLIB, Better Lyrics).'}
