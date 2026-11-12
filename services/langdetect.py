"""
Guesses which of the app's languages a lyric text is written in, from its script
and, for Latin and Cyrillic text, its most telling letters and common words.
"""

import re

_SCRIPTS = [
    ('Japanese', re.compile(r'[぀-ヿ]')),            # kana (checked before Han: Japanese mixes both)
    ('Korean', re.compile(r'[가-힯ᄀ-ᇿ]')),
    ('Chinese', re.compile(r'[一-鿿]')),
    ('Arabic', re.compile(r'[؀-ۿ]')),
]
_CYRILLIC = re.compile(r'[Ѐ-ӿ]')
_UKRAINIAN_ONLY = re.compile(r'[іїєґІЇЄҐ]')
_RUSSIAN_ONLY = re.compile(r'[ыэъёЫЭЪЁ]')

# Letters that barely occur outside one language, and a few of its most common words.
_LATIN = {
    'Spanish': ('ñ¿¡', 'que de la el en y no los se por un una es con mi te me lo las del como pero más yo tu'),
    'Portuguese': ('ãõ', 'que de não o a e do da em um uma para com os eu você meu se mas por na no mais'),
    'French': ('œêëîïûùç', 'je tu le la les de des et un une que qui ne pas est dans pour mon ce il elle nous sur'),
    'German': ('ß', 'ich du der die das und ist nicht ein eine zu mit auf für mir dich wir es sie den im so'),
    'Italian': ('ìò', 'che di non il la e un una per sono mi ti con ma io tu come più del della nel gli'),
    'Polish': ('ąęłńśźż', 'nie się w na z to że jak do jest ja ty mnie ale co tak już tylko jeszcze'),
    'Swedish': ('å', 'jag du och att det är en som på inte för med har vi den av min dig mig när'),
    'Turkish': ('ğışİ', 'bir ve bu ben sen için gibi ne de da ama çok daha her beni seni yok var mi'),
    'English': ('', 'the and you i to a of in it my me is that on for with all be your love not but so we'),
}
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def detect_language(text: str) -> str:
    """Returns one of the app's language names, or '' when the text gives no clear answer."""
    sample = (text or '')[:4000]
    if not sample.strip():
        return ''

    letters = sum(1 for ch in sample if ch.isalpha()) or 1
    for name, pattern in _SCRIPTS:
        if len(pattern.findall(sample)) / letters > 0.2:
            return name

    if len(_CYRILLIC.findall(sample)) / letters > 0.5:
        ukrainian = len(_UKRAINIAN_ONLY.findall(sample))
        russian = len(_RUSSIAN_ONLY.findall(sample))
        return 'Ukrainian' if ukrainian > russian else 'Russian'

    words = [w.lower() for w in _WORD.findall(sample)]
    if not words:
        return ''
    scores = {}
    for name, (special, common) in _LATIN.items():
        common_set = set(common.split())
        word_hits = sum(1 for w in words if w in common_set) / len(words)
        letter_hits = sum(sample.count(ch) for ch in special) / letters if special else 0
        scores[name] = word_hits + 8 * letter_hits
    best = max(scores, key=scores.get)
    ranked = sorted(scores.values(), reverse=True)
    # Needs real evidence and a clear lead over the runner-up.
    if scores[best] < 0.08 or (len(ranked) > 1 and ranked[0] < ranked[1] * 1.15):
        return ''
    return best
