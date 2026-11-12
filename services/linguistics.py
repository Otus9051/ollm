"""
Per-language split of work between local tools and the model.

For every language a Profile says who does what:
  - tokens_local: the server splits lines into words, so the model returns an
    ordered list of glosses instead of echoing each word.
  - morph_local:  grammar tags and lemmas come from a local analyzer
    (pymorphy3 for Russian, SudachiPy for Japanese).
  - romanization: 'model', 'local' (rule-based, no tokens spent), or 'none'
    (Latin-script languages whose lyric line is already readable).

Translation, glosses, and notes always stay with the model. Every local tool
is optional: if its package is missing the profile falls back to the model.
"""

import re
from dataclasses import dataclass, asdict

# A word: letters / digits, optionally joined by apostrophes or hyphens (п'ять, l'amour, кто-то).
WORD_RE = re.compile(r"\w+(?:['’ʼ\-]\w+)*")

LATIN_NO_ROMANIZATION = ('spanish', 'french', 'german', 'italian', 'portuguese', 'polish', 'swedish', 'turkish')


@dataclass(frozen=True)
class Profile:
    tokens_local: bool = False
    morph_local: bool = False
    romanization: str = 'model'      # 'model' | 'local' | 'none'
    grammar_notes: bool = True       # ask the model for grammarNotes

    def as_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------
# Optional local tools (lazy, so a missing package only disables one language)
# --------------------------------------------------------------------------
_sudachi = None
_kakasi = None


def _get_sudachi():
    global _sudachi
    if _sudachi is None:
        try:
            from sudachipy import dictionary, tokenizer
            _sudachi = (dictionary.Dictionary().create(), tokenizer.Tokenizer.SplitMode.C)
        except Exception:
            _sudachi = False
    return _sudachi


def _get_kakasi():
    global _kakasi
    if _kakasi is None:
        try:
            import pykakasi
            _kakasi = pykakasi.kakasi()
        except Exception:
            _kakasi = False
    return _kakasi


def _has_pypinyin() -> bool:
    try:
        import pypinyin  # noqa: F401
        return True
    except Exception:
        return False


def get_profile(language: str) -> Profile:
    from services.morphology import get_analyzer

    lang = (language or '').strip().lower()

    if lang in ('russian', 'ru'):
        if get_analyzer(lang):
            # Stress-marked romanization needs context; it stays with the model.
            return Profile(tokens_local=True, morph_local=True, romanization='model', grammar_notes=False)
        return Profile(tokens_local=True)

    if lang in LATIN_NO_ROMANIZATION:
        return Profile(tokens_local=True, romanization='none')

    if lang == 'japanese':
        if _get_sudachi() and _get_kakasi():
            return Profile(tokens_local=True, morph_local=True, romanization='local')
        return Profile()

    if lang == 'chinese':
        # Word segmentation stays with the model (local segmenters mis-split lyrics);
        # pinyin is deterministic enough to do locally.
        return Profile(romanization='local' if _has_pypinyin() else 'model')

    # Space-delimited scripts where the model still supplies grammar, lemmas, and
    # the pronunciation line. (Tested and rejected as local replacements: pymorphy3's
    # Ukrainian dictionary and spaCy's Romance models mis-tag lyric lines, and
    # rule-based Korean romanization gets sound changes wrong.)
    if lang in ('ukrainian', 'uk', 'arabic', 'korean'):
        return Profile(tokens_local=True)

    # 'Other' / unknown: the script may not be space-delimited, so the model does everything.
    return Profile()


# --------------------------------------------------------------------------
# Japanese (SudachiPy + pykakasi)
# --------------------------------------------------------------------------
JA_POS = {
    '名詞': 'noun', '代名詞': 'pronoun', '動詞': 'verb', '形容詞': 'i-adj', '形状詞': 'na-adj',
    '助詞': 'particle', '助動詞': 'aux', '副詞': 'adv', '連体詞': 'adnominal', '接続詞': 'conj',
    '感動詞': 'interj', '接頭辞': 'prefix', '接尾辞': 'suffix'
}
JA_FORMS = {
    '連用形': 'continuative', '終止形': 'plain', '未然形': 'irrealis', '仮定形': 'conditional',
    '命令形': 'imperative', '連体形': 'attributive', '意志推量形': 'volitional'
}
JA_SKIP_POS = ('補助記号', '空白', '記号')
JA_PARTICLE_READINGS = {'は': 'wa', 'へ': 'e', 'を': 'o'}


def _kana_to_romaji(kana: str) -> str:
    return ''.join(part['hepburn'] for part in _get_kakasi().convert(kana))


def _tokenize_japanese(line: str) -> list:
    tokenizer, mode = _get_sudachi()
    tokens = []
    for m in tokenizer.tokenize(line, mode):
        pos = m.part_of_speech()
        surface = m.surface().strip()
        if not surface or pos[0] in JA_SKIP_POS:
            continue
        parts = [JA_POS.get(pos[0], pos[0])]
        form = (pos[5] or '').split('-')[0]
        if form in JA_FORMS and pos[0] in ('動詞', '形容詞', '助動詞'):
            parts.append(JA_FORMS[form])

        kana = m.reading_form() or surface
        # A trailing small tsu doubles the next token's first consonant (降っ + て = futte).
        geminate = kana.endswith('ッ') and len(kana) > 1
        if pos[0] == '助詞' and surface in JA_PARTICLE_READINGS:
            reading = JA_PARTICLE_READINGS[surface]
        else:
            reading = _kana_to_romaji(kana[:-1] if geminate else kana)

        tokens.append({
            'orig': surface,
            'lemma': m.dictionary_form() or surface,
            'grammar': ' '.join(parts),
            'reading': reading,
            'geminate': geminate,
            # Auxiliaries, suffixes, and conjunctive particles are written joined to the word before them.
            'attach': pos[0] in ('助動詞', '接尾辞') or (pos[0] == '助詞' and pos[1] == '接続助詞')
        })
    return tokens


def _romanize_japanese(tokens: list) -> str:
    words = []
    double_next = False
    for tok in tokens:
        reading = tok.get('reading') or ''
        if not reading:
            continue
        if double_next and reading[0].isalpha() and reading[0] not in 'aeioun':
            reading = reading[0] + reading
        double_next = bool(tok.get('geminate'))
        if words and (tok.get('attach') or words[-1][1]):
            words[-1] = (words[-1][0] + reading, double_next)
        else:
            words.append((reading, double_next))
    return ' '.join(w for w, _pending in words)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def tokenize_line(line: str, language: str) -> list:
    """
    Splits a lyric line into word tokens: dicts with 'orig', and for languages
    with a local analyzer also 'lemma', 'grammar', and 'reading'.
    """
    lang = (language or '').strip().lower()
    if lang == 'japanese' and _get_sudachi() and _get_kakasi():
        return _tokenize_japanese(line)
    return [{'orig': w} for w in WORD_RE.findall(line)]


def romanize_line(line: str, tokens: list, language: str) -> str:
    """Rule-based romanization for languages whose profile says romanization == 'local'."""
    lang = (language or '').strip().lower()
    if lang == 'japanese':
        return _romanize_japanese(tokens)
    if lang == 'chinese':
        try:
            import pypinyin
            parts = pypinyin.lazy_pinyin(line, style=pypinyin.Style.TONE, errors=lambda chars: [c for c in chars.split() if WORD_RE.search(c)])
            return ' '.join(p for p in parts if p.strip())
        except Exception:
            return ''
    return ''
