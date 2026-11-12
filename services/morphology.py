"""
Morphological analysis, grammar extraction, case glossary generation, and line compression.
"""

import re
from config import (
    POS_MAP, CASE_MAP, GENDER_MAP, NUMBER_MAP, ASPECT_MAP, TENSE_MAP,
    CASE_DESCRIPTIONS, LANG_CODE_MAP
)

# Initialize local pymorphy3 analyzer
try:
    import pymorphy3
    morph_analyzer = pymorphy3.MorphAnalyzer()
except Exception:
    morph_analyzer = None


# Leading / trailing non-word characters (punctuation, quotes) around a token
EDGE_PUNCT = re.compile(r'^[^\w]+|[^\w]+$')


def get_analyzer(language: str):
    """Returns the pymorphy3 analyzer when the language is Russian, otherwise None."""
    if (language or '').strip().lower() in ('russian', 'ru'):
        return morph_analyzer
    return None


def has_morphology_analyzer() -> bool:
    return bool(morph_analyzer)


def local_annotate_line(line_text: str, analyzer=None):
    """Parses a Russian line locally using pymorphy3."""
    analyzer = analyzer or morph_analyzer
    if not analyzer:
        words = line_text.split()
        return [{"orig": w, "lemma": w, "grammar": "word", "trans": w} for w in words]

    words = re.findall(r'[\w\-]+', line_text)
    tokens = []
    for w in words:
        p = analyzer.parse(w)[0]
        tag = p.tag
        parts = []
        if tag.POS in POS_MAP:
            parts.append(POS_MAP[tag.POS])
        if tag.aspect in ASPECT_MAP:
            parts.append(ASPECT_MAP[tag.aspect])
        if tag.tense in TENSE_MAP:
            parts.append(TENSE_MAP[tag.tense])
        if tag.gender in GENDER_MAP:
            parts.append(GENDER_MAP[tag.gender])
        if tag.number in NUMBER_MAP:
            parts.append(NUMBER_MAP[tag.number])
        if tag.case in CASE_MAP:
            parts.append(CASE_MAP[tag.case])

        tokens.append({
            'orig': w,
            'lemma': p.normal_form,
            'grammar': ' '.join(parts) if parts else str(tag),
            'trans': p.normal_form
        })
    return tokens


PERSON_MAP = {'1per': '1', '2per': '2', '3per': '3'}

# Cases each Russian preposition can govern, most likely first. Used to pick the
# right reading of an ambiguous form (e.g. "улице" after "по" is dative, not locative).
PREPOSITION_CASES = {
    'в': ('loct', 'loc2', 'accs'), 'во': ('loct', 'loc2', 'accs'),
    'на': ('loct', 'loc2', 'accs'),
    'с': ('ablt', 'gent', 'gen2'), 'со': ('ablt', 'gent', 'gen2'),
    'к': ('datv',), 'ко': ('datv',),
    'по': ('datv', 'accs', 'loct'),
    'о': ('loct', 'accs'), 'об': ('loct', 'accs'), 'обо': ('loct', 'accs'),
    'у': ('gent',), 'от': ('gent', 'gen2'), 'ото': ('gent',), 'до': ('gent', 'gen2'),
    'из': ('gent', 'gen2'), 'изо': ('gent',), 'без': ('gent', 'gen2'), 'для': ('gent',),
    'за': ('ablt', 'accs'), 'под': ('ablt', 'accs'), 'подо': ('ablt', 'accs'),
    'над': ('ablt',), 'надо': ('ablt',), 'перед': ('ablt',), 'передо': ('ablt',),
    'между': ('ablt', 'gent'), 'через': ('accs',), 'про': ('accs',), 'сквозь': ('accs',),
    'при': ('loct',), 'около': ('gent',), 'после': ('gent',), 'вместо': ('gent',),
    'кроме': ('gent',), 'среди': ('gent',), 'вокруг': ('gent',), 'возле': ('gent',),
    'мимо': ('gent',), 'против': ('gent',), 'ради': ('gent',), 'из-за': ('gent',), 'из-под': ('gent',)
}
NOMINAL_POS = ('NOUN', 'ADJF', 'PRTF', 'NPRO', 'NUMR')
CONTENT_POS = ('NOUN', 'VERB', 'INFN', 'ADJF', 'ADJS', 'ADVB', 'PRTF', 'GRND')


def readable_grammar(tag) -> str:
    """Full readable tag, e.g. "verb impf. pres. 1sg." or "noun fem. sg. dat."."""
    parts = []
    if tag.POS in POS_MAP:
        parts.append(POS_MAP[tag.POS])
    if tag.aspect in ASPECT_MAP:
        parts.append(ASPECT_MAP[tag.aspect])
    if tag.mood == 'impr':
        parts.append('imper.')
    if tag.tense in TENSE_MAP:
        parts.append(TENSE_MAP[tag.tense])
    if tag.person in PERSON_MAP and tag.number in NUMBER_MAP:
        parts.append(PERSON_MAP[tag.person] + NUMBER_MAP[tag.number])
    else:
        if tag.gender in GENDER_MAP:
            parts.append(GENDER_MAP[tag.gender])
        if tag.number in NUMBER_MAP:
            parts.append(NUMBER_MAP[tag.number])
    if tag.case in CASE_MAP:
        parts.append(CASE_MAP[tag.case])
    return ' '.join(parts)


def choose_parse(analyzer, word: str, governed_cases: tuple = ()):
    """
    Picks pymorphy3's best reading of a word. After a preposition, the first
    nominal reading in a case that preposition governs wins over the default.
    """
    parses = analyzer.parse(word)
    if governed_cases:
        for wanted in governed_cases:
            for p in parses:
                if p.tag.POS in NOMINAL_POS and p.tag.case == wanted:
                    return p
    return parses[0]


def enrich_line(line: dict, analyzer=None, word_gloss_map: dict = None) -> dict:
    """
    Normalizes one line's word-for-word tokens into dicts (orig, gloss, grammar,
    lemma, trans), applying pymorphy3 when an analyzer is given. Collects
    word -> gloss pairs into word_gloss_map for the vocabulary list.
    """
    if word_gloss_map is None:
        word_gloss_map = {}
    orig_text = line.get('ru') or line.get('orig') or ''
    if not line.get('translation'):
        line['translation'] = line.get('en') or line.get('natural') or line.get('trans') or ''

    existing_wfw = line.get('wfw', [])
    enriched_wfw = []
    governed_cases = ()   # cases expected by the preposition we are currently inside
    if existing_wfw and isinstance(existing_wfw, list):
        for item in existing_wfw:
            w_orig = ''
            w_en = ''
            w_gram = ''
            w_lemma = ''

            if isinstance(item, list):
                w_orig = str(item[0]).strip() if len(item) > 0 else ''
                w_en = str(item[1]).strip() if len(item) > 1 else ''
                w_gram = str(item[2]).strip() if len(item) > 2 else ''
                w_lemma = str(item[3]).strip() if len(item) > 3 else w_orig
            elif isinstance(item, dict):
                w_orig = str(item.get('orig', '')).strip()
                w_en = str(item.get('gloss', '') or item.get('trans', '')).strip()
                w_gram = str(item.get('grammar', '') or item.get('pos', '')).strip()
                w_lemma = str(item.get('lemma', '')).strip() or w_orig
            else:
                continue

            # Models often leave punctuation attached ("меня,"); it breaks
            # morphological parsing, dictionary lookup, and vocabulary matching.
            w_orig = EDGE_PUNCT.sub('', w_orig)
            w_lemma = EDGE_PUNCT.sub('', w_lemma)
            w_en = w_en.strip(' ,.;:!?…')

            if not w_orig:
                continue

            if analyzer:
                p = choose_parse(analyzer, w_orig, governed_cases)
                if p.tag.POS == 'PREP':
                    governed_cases = PREPOSITION_CASES.get(w_orig.lower(), ())
                elif p.tag.POS not in ('ADJF', 'PRTF', 'NUMR', 'ADVB', 'PRCL'):
                    governed_cases = ()   # the phrase's head (or something else) ends the preposition's reach
                gtag = readable_grammar(p.tag)
                gram_final = gtag or w_gram
                enriched_wfw.append({
                    'orig': w_orig,
                    'trans': f"{w_en} [{gram_final}]" if gram_final else w_en,
                    'gloss': w_en,
                    'lemma': p.normal_form or w_lemma,
                    'grammar': gram_final,
                    'pos': p.tag.POS or '',
                    'case': p.tag.case or ''
                })
                word_gloss_map[w_orig.lower()] = w_en
                word_gloss_map[p.normal_form.lower()] = w_en
            else:
                enriched_wfw.append({
                    'orig': w_orig,
                    'trans': f"{w_en} [{w_gram}]" if w_gram else w_en,
                    'gloss': w_en,
                    'lemma': w_lemma or w_orig,
                    'grammar': w_gram
                })
                word_gloss_map[w_orig.lower()] = w_en
                if w_lemma:
                    word_gloss_map[w_lemma.lower()] = w_en

        line['wfw'] = enriched_wfw
    elif analyzer:
        line['wfw'] = local_annotate_line(orig_text, analyzer)
    return line


FUNCTION_WORD_HINTS = ('pron', 'aux', 'particle', 'article', 'det', 'prep', 'conj', 'adposition', 'postposition', 'copula', 'interj', 'numeral', 'classifier')
CONTENT_WORD_HINTS = ('noun', 'verb', 'adj', 'adv', 'participle', 'gerund')

_zipf_unavailable = set()


def word_zipf(word: str, lang_code: str) -> float:
    """Zipf frequency (about 1 = very rare, 7 = extremely common), or 0 when unknown or unsupported."""
    if not lang_code or lang_code in _zipf_unavailable:
        return 0.0
    try:
        from wordfreq import zipf_frequency
        return zipf_frequency(word, lang_code)
    except Exception:
        # wordfreq missing, or this language needs an extra tokenizer that is not installed
        _zipf_unavailable.add(lang_code)
        return 0.0


def frequency_band(zipf: float) -> str:
    if zipf <= 0:
        return ''
    if zipf >= 5.5:
        return 'very common'
    if zipf >= 4.5:
        return 'common'
    if zipf >= 3.5:
        return 'less common'
    return 'rare'


def _is_content_word(token: dict, has_pos: bool) -> bool:
    if has_pos:
        return token.get('pos') in CONTENT_POS
    grammar = (token.get('grammar') or '').lower()
    if not grammar:
        return True
    if any(hint in grammar for hint in FUNCTION_WORD_HINTS):
        return False
    return any(hint in grammar for hint in CONTENT_WORD_HINTS)


def generate_local_linguistics(result_data: dict, language: str = "Russian"):
    """Generates Case/Grammar Glossary, Key Vocabulary (with English translation), and Flashcards for any language."""
    analyzer = get_analyzer(language)

    # 1. Harvest English word glosses & morphology from all WFW tokens
    word_gloss_map = {}
    for section in result_data.get('sections', []):
        for line in section.get('lines', []):
            enrich_line(line, analyzer, word_gloss_map)

    # 2. Key Vocabulary (rarest content words first) & Flashcards
    lang_code = LANG_CODE_MAP.get(language.strip().lower(), '')
    candidates = {}
    case_examples = {}
    for section in result_data.get('sections', []):
        for line in section.get('lines', []):
            orig_text = line.get('ru') or line.get('orig') or ''
            for token in line.get('wfw', []):
                if not isinstance(token, dict):
                    continue
                word = token.get('orig', '')
                if token.get('case') in CASE_DESCRIPTIONS and len(word) > 1:
                    case_examples.setdefault(token['case'], f'{word} (in "{orig_text}")')

                lemma = token.get('lemma') or word
                gloss = token.get('gloss', '')
                if len(word) < 2 or not gloss or lemma.lower() in candidates:
                    continue
                if not _is_content_word(token, bool(analyzer)):
                    continue
                zipf = word_zipf(lemma, lang_code)
                candidates[lemma.lower()] = {
                    'word': word,
                    'lemma': lemma,
                    'pos': token.get('grammar', ''),
                    'trans': gloss,
                    'level': frequency_band(zipf),
                    'note': '',
                    '_zipf': zipf
                }

    vocab = list(candidates.values())
    if any(v['_zipf'] for v in vocab):
        # Rarest first; words missing from the frequency list (names, slang, typos) go last.
        vocab.sort(key=lambda v: (v['_zipf'] == 0, v['_zipf']))
    for v in vocab:
        del v['_zipf']
    result_data['keyVocabulary'] = vocab[:12]

    # 3. Case / Grammar Glossary
    if analyzer:
        result_data['caseGlossary'] = [
            {'case': case_title, 'usage': case_desc, 'example': case_examples[case]}
            for case, (case_title, case_desc) in CASE_DESCRIPTIONS.items()
            if case in case_examples
        ]
    else:
        local_cases = []
        for note in result_data.get('grammarNotes', []):
            if isinstance(note, dict) and (note.get('feature') or note.get('case')):
                local_cases.append({
                    'case': note.get('feature') or note.get('case'),
                    'usage': note.get('usage', ''),
                    'example': note.get('example', '')
                })
        if local_cases:
            result_data['caseGlossary'] = local_cases
        elif not result_data.get('caseGlossary'):
            result_data['caseGlossary'] = []

    # Cultural context fallback
    if not result_data.get('culturalContext'):
        title = result_data.get('songTitle', {}).get('orig', 'Song')
        result_data['culturalContext'] = f"Poetic lyrical composition in {language} exploring thematic expression, imagery, and emotional depth in «{title}»."

    return result_data


def finalize_stanza_result(result_data: dict, language: str = "Russian"):
    """
    Stanza-mode counterpart of generate_local_linguistics(): builds the key
    vocabulary from the model's "vocabulary" list and the grammar glossary from
    pymorphy3 (Russian) or the model's grammarNotes.
    """
    analyzer = get_analyzer(language)
    lang_code = LANG_CODE_MAP.get(language.strip().lower(), '')

    vocab = []
    seen = set()
    raw_vocab = result_data.pop('vocabulary', None)
    for item in raw_vocab if isinstance(raw_vocab, list) else []:
        if isinstance(item, dict):
            item = [item.get('word'), item.get('lemma'), item.get('meaning') or item.get('gloss')]
        if not isinstance(item, (list, tuple)) or not item:
            continue
        parts = [str(p or '').strip() for p in item] + ['', '']
        word = EDGE_PUNCT.sub('', parts[0])
        lemma, gloss = (parts[1], parts[2]) if parts[2] else (word, parts[1])
        if not word or not gloss or word.lower() in seen:
            continue
        seen.add(word.lower())
        grammar = ''
        if analyzer:
            parsed_word = choose_parse(analyzer, word)
            lemma = parsed_word.normal_form or lemma
            grammar = readable_grammar(parsed_word.tag)
        zipf = word_zipf(lemma or word, lang_code)
        vocab.append({'word': word, 'lemma': lemma or word, 'pos': grammar, 'trans': gloss,
                      'level': frequency_band(zipf), 'note': '', '_zipf': zipf})
    if any(v['_zipf'] for v in vocab):
        vocab.sort(key=lambda v: (v['_zipf'] == 0, v['_zipf']))
    for v in vocab:
        del v['_zipf']
    result_data['keyVocabulary'] = vocab[:12]

    if analyzer:
        case_examples = {}
        for section in result_data.get('sections', []):
            for line in section.get('lines', []):
                text = line.get('ru') or ''
                probe = {'ru': text, 'wfw': [[w, '', '', ''] for w in re.findall(r"[\w\-]+", text)]}
                for token in enrich_line(probe, analyzer)['wfw']:
                    if token.get('case') in CASE_DESCRIPTIONS and len(token['orig']) > 1:
                        case_examples.setdefault(token['case'], f"{token['orig']} (in \"{text}\")")
        result_data['caseGlossary'] = [
            {'case': title, 'usage': desc, 'example': case_examples[case]}
            for case, (title, desc) in CASE_DESCRIPTIONS.items() if case in case_examples
        ]
    else:
        result_data['caseGlossary'] = [
            {'case': note.get('feature') or note.get('case'), 'usage': note.get('usage', ''), 'example': note.get('example', '')}
            for note in result_data.get('grammarNotes', [])
            if isinstance(note, dict) and (note.get('feature') or note.get('case'))
        ]

    if not result_data.get('culturalContext'):
        result_data['culturalContext'] = ''
    return result_data


def enrich_with_local_morphology(result_data: dict, language: str = "Russian"):
    return generate_local_linguistics(result_data, language)
