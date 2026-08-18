"""
Wiktionary Academic Word Inspector Service.
Queries English Wiktionary REST definition API and formats part-of-speech & definitions.
"""

import re
import json
import urllib.request
import urllib.error
import urllib.parse
from config import LANG_CODE_MAP


def lookup_word(word: str, lang_param: str = 'ru') -> dict:
    """Looks up a word on Wiktionary and returns formatted definition entries."""
    if not word:
        return {"entries": []}

    lang_lower = lang_param.strip().lower()

    # Resolve language code (e.g. 'turkish' -> 'tr')
    target_code = LANG_CODE_MAP.get(lang_lower, 'ru')
    for l_name, l_code in LANG_CODE_MAP.items():
        if l_name in lang_lower:
            target_code = l_code
            break

    clean_word = re.sub(r'[^\w\-]', '', word)
    if not clean_word:
        return {"entries": []}

    def fetch_wiktionary_json(query_str):
        encoded = urllib.parse.quote(query_str)
        url = f"https://en.wiktionary.org/api/rest_v1/page/definition/{encoded}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "OLLM/1.0 (Otus Languages Learned from Music language study tool)"}
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return json.loads(resp.read().decode('utf-8'))

    data = None
    # 1. Try exact word, then lowercased word
    for candidate in [clean_word, clean_word.lower()]:
        if not candidate:
            continue
        try:
            data = fetch_wiktionary_json(candidate)
            if data:
                break
        except urllib.error.HTTPError:
            continue
        except Exception as e:
            print(f"! Wiktionary error for {candidate}: {e}")
            continue

    if not data:
        return {"word": clean_word, "entries": [], "info": f"No Wiktionary entry found for «{clean_word}»."}

    results = []
    # Priority: target language first, then other languages in response
    keys_to_check = []
    if target_code in data:
        keys_to_check.append(target_code)
    for k in data.keys():
        if k not in keys_to_check:
            keys_to_check.append(k)

    for k in keys_to_check:
        for section in data.get(k, []):
            pos = section.get('partOfSpeech', 'Definition')
            for def_item in section.get('definitions', []):
                raw_def = def_item.get('definition', '')
                clean_def = re.sub(r'<[^>]+>', '', raw_def).strip()
                clean_def = re.sub(r'\s+', ' ', clean_def)
                if clean_def:
                    results.append({
                        "pos": f"{pos} ({k.upper()})" if k != target_code else pos,
                        "definition": clean_def
                    })

    return {"word": clean_word, "entries": results[:8], "source": "Wiktionary Academic"}
