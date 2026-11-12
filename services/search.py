"""
Multi-Source Web & Wikipedia Grounding Service for Lyric Translation.
Includes music ontology filtering and entity disambiguation.
"""

import re
import json
import urllib.request
import urllib.error
import urllib.parse
import warnings
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from config import LANG_CODE_MAP

warnings.filterwarnings('ignore', category=RuntimeWarning, module='duckduckgo_search')

try:
    from ddgs import DDGS
    has_ddgs = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        has_ddgs = True
    except ImportError:
        has_ddgs = False

# Music-related keywords for entity disambiguation across multiple languages
MUSIC_ONTOLOGY_KEYWORDS = {
    'music', 'song', 'track', 'album', 'single', 'ep', 'band', 'group', 'singer',
    'musician', 'artist', 'rock', 'pop', 'indie', 'punk', 'post-punk', 'metal',
    'chanson', 'ballad', 'vocalist', 'guitarist', 'composer', 'lyrics', 'discography',
    # Russian / Slavic
    'песня', 'песни', 'песню', 'песне', 'альбом', 'альбома', 'группа', 'группы',
    'рок-группа', 'музыкант', 'музыканты', 'музыка', 'вокалист', 'гитарист', 'сингл',
    'трек', 'советский рок', 'русский рок', 'исполнитель',
    # Turkish
    'müzik', 'şarkı', 'şarkısı', 'grup', 'grubu', 'müzik grubu', 'albüm', 'albümü',
    'sanatçı', 'şarkıcı', 'rock grubu', 'anadolu rock',
    # Japanese
    '音楽', '曲', '楽曲', 'アルバム', 'バンド', '歌手', 'ミュージシャン', 'シングル',
    # European (German, French, Spanish, Italian)
    'lied', 'chanson', 'canción', 'canzone', 'disco', 'groupe', 'banda', 'cantante'
}


# Keywords in scripts without spaces between words (Japanese, Chinese, Korean) can only
# be matched as substrings; everything else is matched on word boundaries.
_UNSPACED_KEYWORDS = tuple(kw for kw in MUSIC_ONTOLOGY_KEYWORDS if re.search(r'[぀-ヿ㐀-鿿가-힯]', kw))
_SPACED_KEYWORD_RE = re.compile(
    r'\b(?:' + '|'.join(re.escape(kw) for kw in sorted(MUSIC_ONTOLOGY_KEYWORDS - set(_UNSPACED_KEYWORDS), key=len, reverse=True)) + r')\b',
    re.IGNORECASE
)

# "song meaning / background" search phrase in the song's own language
LOCAL_MEANING_QUERY = {
    'ru': 'смысл песни история создания',
    'uk': 'значення пісні історія створення',
    'tr': 'şarkı anlamı hikayesi',
    'ja': '歌詞 意味 解説',
    'zh': '歌词 含义 创作背景',
    'ko': '가사 의미 해석',
    'es': 'significado de la canción historia',
    'fr': 'signification de la chanson histoire',
    'de': 'Songtext Bedeutung Hintergrund',
    'it': 'significato della canzone storia',
    'pt': 'significado da música história',
    'pl': 'znaczenie piosenki historia',
    'sv': 'låtens betydelse historia',
    'ar': 'معنى الأغنية قصة'
}

WIKI_HEADERS = {"User-Agent": "OLLM/1.0 (Otus' Languages Learned from Music research tool)"}

# Finished dossiers, keyed by (artist, title, language, sources). Re-translating a
# song (another model, Regenerate) reuses the research instead of repeating it.
_DOSSIER_CACHE = OrderedDict()
_DOSSIER_CACHE_MAX = 64
_DOSSIER_LOCK = threading.Lock()


def resolve_lang_code(language: str, default: str = 'en') -> str:
    l_lower = (language or '').lower()
    for name, code in LANG_CODE_MAP.items():
        if len(name) > 2 and name in l_lower:
            return code
    return LANG_CODE_MAP.get(l_lower, default)


def is_music_related_text(text: str) -> bool:
    """Check if the text contains keywords related to the music domain."""
    if not text:
        return False
    if _SPACED_KEYWORD_RE.search(text):
        return True
    return any(kw in text for kw in _UNSPACED_KEYWORDS)


def fetch_wiki_summary_for_title(title: str, lang_code: str = 'en') -> dict:
    """Fetch structured summary for a specific Wikipedia title."""
    try:
        encoded_title = urllib.parse.quote(title.replace(' ', '_'), safe='')
        url = f"https://{lang_code}.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"
        req = urllib.request.Request(url, headers=WIKI_HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            extract = data.get('extract', '')
            desc = data.get('description', '')
            page_type = data.get('type', '')

            # Reject disambiguation pages without content
            if page_type == 'disambiguation' and not extract:
                return None

            return {
                'title': data.get('title', title),
                'description': desc,
                'extract': extract,
                'url': data.get('content_urls', {}).get('desktop', {}).get('page', '')
            }
    except Exception:
        return None


def _wiki_search_titles(lang: str, query: str) -> list:
    """Top 3 page titles for one query on one Wikipedia edition."""
    try:
        search_url = f"https://{lang}.wikipedia.org/w/api.php?action=query&list=search&srlimit=3&srsearch={urllib.parse.quote(query)}&format=json"
        req = urllib.request.Request(search_url, headers=WIKI_HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            res_json = json.loads(resp.read().decode('utf-8'))
        return [item.get('title', '') for item in res_json.get('query', {}).get('search', [])[:3] if item.get('title')]
    except Exception:
        return []


def search_wikipedia(artist: str, song_title: str, language: str = 'Russian') -> list:
    """
    Search Wikipedia in the target language and English.
    Applies music ontology validation to prevent false name collisions.
    Requests within one language edition run concurrently.
    """
    target_code = resolve_lang_code(language)

    languages_to_check = [target_code]
    if target_code != 'en':
        languages_to_check.append('en')

    queries = []
    if artist and song_title:
        queries.append(f"{artist} {song_title}")
    if artist:
        queries.append(f"{artist} (группа)" if target_code == 'ru' else f"{artist} (band)")
        queries.append(artist)
    if song_title:
        queries.append(f"{song_title} (песня)" if target_code == 'ru' else f"{song_title} (song)")
        queries.append(song_title)
    if not queries:
        return []

    # One Wikipedia edition at a time (target language first), with at most three
    # requests in flight: enough to be quick without tripping Wikipedia's rate limit.
    # English is only consulted when the target edition did not yield two results.
    valid_results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for lang in languages_to_check:
            title_lists = list(pool.map(lambda q: _wiki_search_titles(lang, q), queries))

            candidates = []
            for titles in title_lists:
                for title in titles:
                    if title not in candidates:
                        candidates.append(title)
            candidates = candidates[:6]

            summaries = list(pool.map(lambda t: fetch_wiki_summary_for_title(t, lang), candidates))

            for title, summary in zip(candidates, summaries):
                if not summary:
                    continue
                desc = summary.get('description', '')
                extract = summary.get('extract', '')

                # Disambiguation / Ontology Validation:
                if is_music_related_text(f"{title} {desc} {extract[:300]}"):
                    valid_results.append({
                        'source': f"Wikipedia ({lang.upper()})",
                        'title': summary['title'],
                        'description': desc,
                        'extract': extract,
                        'url': summary.get('url', '')
                    })
                    if len(valid_results) >= 2:
                        return valid_results

    return valid_results


def _ddg_text(query: str) -> list:
    try:
        return list(DDGS().text(query, max_results=4) or [])
    except Exception as e:
        print(f"! DDG search error for query '{query}': {e}")
        return []


def search_duckduckgo(artist: str, song_title: str, language: str = 'Russian') -> list:
    """
    Search DuckDuckGo for song context, history, and album background.
    """
    if not has_ddgs:
        return []

    queries = []
    if artist and song_title:
        queries.append(f'"{artist}" "{song_title}" song meaning OR album OR history OR lyrics')
        local_phrase = LOCAL_MEANING_QUERY.get(resolve_lang_code(language))
        if local_phrase:
            queries.append(f'{artist} {song_title} {local_phrase}')
    elif artist:
        queries.append(f'"{artist}" band music history albums')
    elif song_title:
        queries.append(f'"{song_title}" song lyrics background')
    if not queries:
        return []

    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        hit_lists = list(pool.map(_ddg_text, queries))

    results = []
    seen_urls = set()
    for raw_hits in hit_lists:
        for hit in raw_hits:
            url = hit.get('href') or hit.get('url', '')
            if url in seen_urls:
                continue
            seen_urls.add(url)

            title = hit.get('title', '')
            snippet = hit.get('body', '')

            # Filter out obvious shopping, rental, or spam results
            if is_music_related_text(f"{title} {snippet}"):
                results.append({
                    'source': 'DuckDuckGo Web',
                    'title': title,
                    'snippet': snippet,
                    'url': url
                })
                if len(results) >= 3:
                    return results

    return results


def assemble_research_dossier(
    artist: str,
    song_title: str,
    lyrics: str,
    language: str = 'Russian',
    use_wiki: bool = True,
    use_ddg: bool = True
) -> str:
    """
    Assembles a verified research dossier based on the active toggles:
    - Both active: cross-validates Wikipedia + DDG (fetched concurrently).
    - Only Wiki active: Wikipedia findings with ontology filter.
    - Only DDG active: DuckDuckGo web snippets.
    - Both disabled: Returns empty string (pure AI mode).
    """
    if not use_wiki and not use_ddg:
        return ""
    if not artist and not song_title:
        return ""

    cache_key = (artist.strip().lower(), song_title.strip().lower(), language.strip().lower(), use_wiki, use_ddg)
    with _DOSSIER_LOCK:
        if cache_key in _DOSSIER_CACHE:
            _DOSSIER_CACHE.move_to_end(cache_key)
            return _DOSSIER_CACHE[cache_key]

    with ThreadPoolExecutor(max_workers=2) as pool:
        wiki_future = pool.submit(search_wikipedia, artist, song_title, language) if use_wiki else None
        ddg_future = pool.submit(search_duckduckgo, artist, song_title, language) if use_ddg else None
        wiki_results = wiki_future.result() if wiki_future else []
        ddg_results = ddg_future.result() if ddg_future else []

    if not wiki_results and not ddg_results:
        return ""

    sections = []
    sections.append("=== VERIFIED WEB RESEARCH & HISTORICAL DOSSIER ===")
    sections.append("The following background information was retrieved via real-time search. Cross-reference with the provided lyrics and synthesize into the cultural context:")

    if wiki_results:
        sections.append("\n[WIKIPEDIA ENCYCLOPEDIC FINDINGS]:")
        for idx, item in enumerate(wiki_results, 1):
            desc_str = f" ({item['description']})" if item.get('description') else ""
            sections.append(f"{idx}. {item['title']}{desc_str}:")
            sections.append(f"   {item['extract']}")

    if ddg_results:
        sections.append("\n[WEB SEARCH & CRITICAL REVIEWS]:")
        for idx, item in enumerate(ddg_results, 1):
            sections.append(f"{idx}. {item['title']}:")
            sections.append(f"   \"{item['snippet']}\"")

    sections.append("\nDISAMBIGUATION INSTRUCTION: Discard any search snippets that belong to unrelated namesakes, movies, or tape mechanisms. Integrate all verified music facts (album title, release year, band members, historical era) into the culturalContext essay.")
    sections.append("==================================================")

    dossier = "\n".join(sections)
    with _DOSSIER_LOCK:
        _DOSSIER_CACHE[cache_key] = dossier
        while len(_DOSSIER_CACHE) > _DOSSIER_CACHE_MAX:
            _DOSSIER_CACHE.popitem(last=False)
    return dossier
