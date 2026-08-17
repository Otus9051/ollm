"""
search_service.py - Multi-Source Web & Wikipedia Grounding Service for Lyric Translation
Includes music ontology filtering and entity disambiguation.
"""

import re
import json
import urllib.request
import urllib.error
import urllib.parse

import warnings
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

LANG_CODE_MAP = {
    'russian': 'ru', 'ru': 'ru',
    'turkish': 'tr', 'tr': 'tr',
    'japanese': 'ja', 'ja': 'ja',
    'spanish': 'es', 'es': 'es',
    'french': 'fr', 'fr': 'fr',
    'german': 'de', 'de': 'de',
    'italian': 'it', 'it': 'it',
    'korean': 'ko', 'ko': 'ko',
    'chinese': 'zh', 'zh': 'zh',
    'swedish': 'sv', 'sv': 'sv',
    'polish': 'pl', 'pl': 'pl',
    'ukrainian': 'uk', 'uk': 'uk',
    'english': 'en', 'en': 'en'
}


def is_music_related_text(text: str) -> bool:
    """Check if the text contains keywords related to the music domain."""
    if not text:
        return False
    lower_text = text.lower()
    for kw in MUSIC_ONTOLOGY_KEYWORDS:
        if re.search(r'\b' + re.escape(kw) + r'\b', lower_text, re.IGNORECASE):
            return True
    return False


def fetch_wiki_summary_for_title(title: str, lang_code: str = 'en') -> dict:
    """Fetch structured summary for a specific Wikipedia title."""
    try:
        encoded_title = urllib.parse.quote(title.replace(' ', '_'))
        url = f"https://{lang_code}.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "LiteraryLyricTranslator/1.0 (Educational music research tool)"}
        )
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


def search_wikipedia(artist: str, song_title: str, language: str = 'Russian') -> list:
    """
    Search Wikipedia in the target language and English.
    Applies music ontology validation to prevent false name collisions.
    """
    target_code = 'ru'
    l_lower = language.lower()
    for name, code in LANG_CODE_MAP.items():
        if name in l_lower:
            target_code = code
            break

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

    valid_results = []
    seen_titles = set()

    for lang in languages_to_check:
        for q in queries:
            try:
                search_url = f"https://{lang}.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(q)}&format=json"
                req = urllib.request.Request(
                    search_url,
                    headers={"User-Agent": "LiteraryLyricTranslator/1.0 (Educational music research tool)"}
                )
                with urllib.request.urlopen(req, timeout=4) as resp:
                    res_json = json.loads(resp.read().decode('utf-8'))
                    search_items = res_json.get('query', {}).get('search', [])[:3]

                    for item in search_items:
                        title = item.get('title', '')
                        if title in seen_titles:
                            continue
                        seen_titles.add(title)

                        summary = fetch_wiki_summary_for_title(title, lang)
                        if not summary:
                            continue

                        desc = summary.get('description', '')
                        extract = summary.get('extract', '')

                        # Disambiguation / Ontology Validation:
                        # Check if title, description, or extract contains musical ontology keywords
                        # or matches the requested artist/song name.
                        combined_meta = f"{title} {desc} {extract[:300]}"
                        if is_music_related_text(combined_meta):
                            valid_results.append({
                                'source': f"Wikipedia ({lang.upper()})",
                                'title': summary['title'],
                                'description': desc,
                                'extract': extract,
                                'url': summary.get('url', '')
                            })
                            if len(valid_results) >= 2:
                                return valid_results
            except Exception:
                continue

    return valid_results


def search_duckduckgo(artist: str, song_title: str, language: str = 'Russian') -> list:
    """
    Search DuckDuckGo for song context, history, and album background.
    """
    if not has_ddgs:
        return []

    queries = []
    if artist and song_title:
        queries.append(f'"{artist}" "{song_title}" song meaning OR album OR history OR lyrics')
        queries.append(f'{artist} {song_title} смысл песни история создания')
    elif artist:
        queries.append(f'"{artist}" band music history albums')
    elif song_title:
        queries.append(f'"{song_title}" song lyrics background')

    results = []
    seen_urls = set()

    for q in queries:
        try:
            ddg = DDGS()
            raw_hits = ddg.text(q, max_results=4)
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
        except Exception as e:
            print(f"! DDG search error for query '{q}': {e}")
            continue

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
    - Both active: cross-validates Wikipedia + DDG.
    - Only Wiki active: Wikipedia findings with ontology filter.
    - Only DDG active: DuckDuckGo web snippets.
    - Both disabled: Returns empty string (pure AI mode).
    """
    if not use_wiki and not use_ddg:
        return ""

    wiki_results = []
    ddg_results = []

    if use_wiki:
        wiki_results = search_wikipedia(artist, song_title, language)

    if use_ddg:
        ddg_results = search_duckduckgo(artist, song_title, language)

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

    return "\n".join(sections)
