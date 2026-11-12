"""
Latin <-> Cyrillic conversion for lyrics lookup.

Lyrics databases index Russian and Ukrainian songs under their Cyrillic names,
so a search typed on a Latin keyboard ("Krutitsya Zemlya") finds nothing.
cyrillic_candidates() turns such a query into its likely Cyrillic spellings;
romanize() goes the other way so a result's artist can be compared with what
was typed.
"""

import re
import itertools
from difflib import SequenceMatcher

# Longest sequences first. Values are the most likely reading.
_RU_MULTI = [
    ('shch', 'щ'), ('sch', 'щ'), ('zh', 'ж'), ('kh', 'х'), ('ts', 'ц'), ('ch', 'ч'), ('sh', 'ш'),
    ('yo', 'ё'), ('jo', 'ё'), ('yu', 'ю'), ('ju', 'ю'), ('ya', 'я'), ('ja', 'я'), ('ye', 'е'), ('je', 'е'),
]
_RU_SINGLE = {
    'a': 'а', 'b': 'б', 'v': 'в', 'g': 'г', 'd': 'д', 'e': 'е', 'z': 'з', 'i': 'и', 'k': 'к', 'l': 'л',
    'm': 'м', 'n': 'н', 'o': 'о', 'p': 'п', 'r': 'р', 's': 'с', 't': 'т', 'u': 'у', 'f': 'ф', 'h': 'х',
    'c': 'к', 'j': 'й', 'w': 'в', 'x': 'кс', 'q': 'к', "'": 'ь', '’': 'ь', 'ʹ': 'ь',
}
_UK_OVERRIDES_MULTI = [('yi', 'ї'), ('ji', 'ї'), ('ye', 'є'), ('je', 'є')]
_UK_OVERRIDES_SINGLE = {'i': 'і', 'y': 'и', 'h': 'г', 'g': 'ґ'}

_VOWELS_LATIN = 'aeiouy'

_CYR_TO_LATIN = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'ґ': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo', 'є': 'ye', 'ж': 'zh',
    'з': 'z', 'и': 'i', 'і': 'i', 'ї': 'yi', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o',
    'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh',
    'щ': 'shch', 'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}


def is_latin_only(text: str) -> bool:
    """True when the text has letters and all of them are basic Latin."""
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and all(ch.isascii() for ch in letters)


def romanize(text: str) -> str:
    return ''.join(_CYR_TO_LATIN.get(ch, ch) for ch in text.lower())


def similar(a: str, b: str) -> float:
    """Loose 0..1 similarity of two names, ignoring case, spacing, and punctuation."""
    norm = lambda s: re.sub(r'[^a-z0-9]', '', romanize(s).replace('kh', 'h').replace('y', 'i'))
    left, right = norm(a), norm(b)
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def _word_variants(word: str, ukrainian: bool) -> list:
    """Likely Cyrillic spellings of one Latin-typed word, most likely first."""
    multi = (_UK_OVERRIDES_MULTI + _RU_MULTI) if ukrainian else _RU_MULTI
    single = dict(_RU_SINGLE, **_UK_OVERRIDES_SINGLE) if ukrainian else _RU_SINGLE
    lower = word.lower()

    out = []
    i = 0
    while i < len(lower):
        # Reflexive verb ending: "-tsya" is written тся (or ться), not ц + я.
        if lower.startswith('tsya', i) and i + 4 == len(lower) and i > 0:
            out.append('ться' if ukrainian else 'тся')
            i += 4
            continue
        # Adjective endings
        if not ukrainian and i + 2 == len(lower) and lower[i:] in ('yy', 'iy', 'yj', 'ij') and i > 0:
            out.append('ый' if lower[i] == 'y' else 'ий')
            i += 2
            continue
        for seq, cyr in multi:
            if lower.startswith(seq, i):
                out.append(cyr)
                i += len(seq)
                break
        else:
            ch = lower[i]
            if ch == 'y' and not ukrainian:
                # "y" after a vowel is й (moy -> мой); otherwise ы (ty -> ты)
                out.append('й' if i > 0 and lower[i - 1] in _VOWELS_LATIN else 'ы')
            else:
                out.append(single.get(ch, ch))
            i += 1
    primary = ''.join(out)

    variants = [primary]
    if primary.endswith('тся'):
        variants.append(primary[:-3] + 'ться')          # infinitive
    elif primary.endswith('ться'):
        variants.append(primary[:-4] + 'тся')
    if primary and primary[-1] in 'тлнрсздвмпбкшчжщ':
        variants.append(primary + 'ь')                   # soft sign is usually dropped when typing
    if 'е' in primary and not ukrainian:
        variants.append(primary.replace('е', 'э', 1) if primary.startswith('е') else primary)
    seen = []
    for v in variants:
        if v not in seen:
            seen.append(v)
    return seen


def cyrillic_candidates(text: str, language: str = 'Russian', limit: int = 8) -> list:
    """
    Likely Cyrillic spellings of a Latin-typed title or name, best guess first.
    Returns [] when the text is not Latin-only or the language is not written in Cyrillic.
    """
    lang = (language or '').strip().lower()
    if lang not in ('russian', 'ru', 'ukrainian', 'uk') or not is_latin_only(text):
        return []
    ukrainian = lang in ('ukrainian', 'uk')

    parts = re.findall(r"[A-Za-z'’ʹ]+|[^A-Za-z'’ʹ]+", text)
    options = [
        _word_variants(part, ukrainian) if re.match(r"[A-Za-z]", part) else [part]
        for part in parts
    ]

    candidates = []
    # Best guess first, then spellings that differ from it in exactly one word,
    # which keeps the number of lookups small.
    primary = [opts[0] for opts in options]
    candidates.append(''.join(primary))
    for idx, opts in enumerate(options):
        for alt in opts[1:]:
            candidates.append(''.join(primary[:idx] + [alt] + primary[idx + 1:]))
    for combo in itertools.islice(itertools.product(*options), 64):
        candidates.append(''.join(combo))

    unique = []
    for c in candidates:
        if c not in unique:
            unique.append(c)
    return unique[:limit]
