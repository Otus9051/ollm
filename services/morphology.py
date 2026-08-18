"""
Morphological analysis, grammar extraction, case glossary generation, and line compression.
"""

import re
from collections import Counter, defaultdict
from config import (
    POS_MAP, CASE_MAP, GENDER_MAP, NUMBER_MAP, ASPECT_MAP, TENSE_MAP,
    POS_READABLE, CASE_READABLE, CASE_DESCRIPTIONS
)

# Initialize local pymorphy3 analyzer
try:
    import pymorphy3
    morph_analyzer = pymorphy3.MorphAnalyzer()
except Exception:
    morph_analyzer = None


def has_morphology_analyzer() -> bool:
    return bool(morph_analyzer)


def local_annotate_line(line_text: str):
    """Parses a Russian line locally in <0.001s using pymorphy3."""
    if not morph_analyzer:
        words = line_text.split()
        return [{"orig": w, "lemma": w, "grammar": "word", "trans": w} for w in words]

    words = re.findall(r'[\w\-]+', line_text)
    tokens = []
    for w in words:
        p = morph_analyzer.parse(w)[0]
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


def normalize_for_repeat(line: str) -> str:
    cleaned = line.strip()
    cleaned = re.sub(r'^[«\"\(]+|[»\"\)]+$', '', cleaned).strip().lower()
    return cleaned


def compress_repeated_lines_and_blocks(lyrics_text: str):
    """Compresses consecutive identical lines into (xN) format."""
    lines = lyrics_text.splitlines()
    compressed = []
    i = 0
    total_saved = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped or stripped.startswith('['):
            compressed.append(line)
            i += 1
            continue

        norm = normalize_for_repeat(stripped)
        count = 1
        j = i + 1
        while j < len(lines):
            next_line = lines[j].strip()
            if not next_line or next_line.startswith('['):
                break
            if normalize_for_repeat(next_line) == norm:
                count += 1
                j += 1
            else:
                break

        if count > 1:
            clean_repr = stripped
            if clean_repr.startswith('(') and clean_repr.endswith(')'):
                clean_repr = clean_repr[1:-1].strip()
            compressed.append(f"{clean_repr} (x{count})")
            total_saved += (count - 1)
            i = j
        else:
            compressed.append(line)
            i += 1

    return '\n'.join(compressed), total_saved


def readable_grammar(tag):
    parts = []
    if tag.POS in POS_READABLE:
        parts.append(POS_READABLE[tag.POS])
    if tag.case in CASE_READABLE:
        parts.append(CASE_READABLE[tag.case])
    return ' '.join(parts)


def generate_local_linguistics(result_data: dict, language: str = "Russian"):
    """Generates Case/Grammar Glossary, Key Vocabulary (with English translation), and Flashcards for any language."""
    is_russian = language.lower() in ["russian", "ru"]

    # 1. Harvest English word glosses & morphology from all WFW tokens
    word_gloss_map = {}
    for section in result_data.get('sections', []):
        for line in section.get('lines', []):
            orig_text = line.get('ru') or line.get('orig') or ''
            if not line.get('translation'):
                line['translation'] = line.get('en') or line.get('natural') or line.get('trans') or ''

            existing_wfw = line.get('wfw', [])
            enriched_wfw = []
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

                    if not w_orig:
                        continue

                    if is_russian and morph_analyzer:
                        p = morph_analyzer.parse(w_orig)[0]
                        gtag = readable_grammar(p.tag)
                        gram_final = gtag or w_gram
                        enriched_wfw.append({
                            'orig': w_orig,
                            'trans': f"{w_en} [{gram_final}]" if gram_final else w_en,
                            'gloss': w_en,
                            'lemma': p.normal_form or w_lemma,
                            'grammar': gram_final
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
            elif is_russian and morph_analyzer:
                line['wfw'] = local_annotate_line(orig_text)

    # 2. Extract Key Vocabulary & Flashcards
    if is_russian and morph_analyzer:
        case_examples = defaultdict(list)
        vocab_counts = Counter()
        lemma_info = {}

        for section in result_data.get('sections', []):
            for line in section.get('lines', []):
                orig_text = line.get('ru') or line.get('orig') or ''
                words = re.findall(r'[\w\-]+', orig_text)
                for w in words:
                    if len(w) < 2:
                        continue
                    p = morph_analyzer.parse(w)[0]
                    case = p.tag.case
                    if case in CASE_DESCRIPTIONS:
                        case_examples[case].append(f'{w} (in "{orig_text}")')

                    pos = p.tag.POS
                    if pos in ['NOUN', 'VERB', 'INFN', 'ADJF', 'ADVB']:
                        lemma = p.normal_form
                        vocab_counts[lemma] += 1
                        if lemma not in lemma_info:
                            pos_str = pos.lower() if pos else 'noun'
                            level = 'A2' if len(lemma) < 5 else ('B1' if len(lemma) < 8 else 'B2')
                            if pos in ['ADJF', 'ADVB'] and len(lemma) > 8:
                                level = 'C1'

                            # Get real English gloss from map
                            eng_trans = word_gloss_map.get(lemma.lower()) or word_gloss_map.get(w.lower()) or lemma

                            lemma_info[lemma] = {
                                'word': w,
                                'lemma': lemma,
                                'pos': pos_str,
                                'trans': eng_trans,
                                'level': level,
                                'note': f'{p.tag.gender or ""} {p.tag.aspect or ""}'.strip()
                            }

        # Case Glossary
        local_cases = []
        for case, (case_title, case_desc) in CASE_DESCRIPTIONS.items():
            if case in case_examples:
                local_cases.append({
                    'case': case_title,
                    'usage': case_desc,
                    'example': case_examples[case][0]
                })
        result_data['caseGlossary'] = local_cases

        local_vocab = []
        for lemma, count in vocab_counts.most_common(12):
            if lemma in lemma_info:
                local_vocab.append(lemma_info[lemma])
        result_data['keyVocabulary'] = local_vocab

    else:
        # Universal morphology & vocabulary extraction for any world language
        vocab_items = []
        seen_words = set()
        for section in result_data.get('sections', []):
            for line in section.get('lines', []):
                for item in line.get('wfw', []):
                    if isinstance(item, dict):
                        orig_w = item.get('orig', '').strip()
                        trans_w = item.get('gloss', '').strip() or item.get('trans', '').strip()
                        gram_w = item.get('grammar', '').strip()
                        lemma_w = item.get('lemma', '').strip() or orig_w

                        if orig_w and trans_w and orig_w.lower() not in seen_words and len(orig_w) > 1:
                            seen_words.add(orig_w.lower())
                            vocab_items.append({
                                'word': orig_w,
                                'lemma': lemma_w,
                                'pos': gram_w or f'{language} lyric word',
                                'trans': trans_w,
                                'level': 'A2' if len(orig_w) < 5 else ('B1' if len(orig_w) < 8 else 'B2'),
                                'note': f'{language} ({gram_w})' if gram_w else f'{language} vocabulary'
                            })
        result_data['keyVocabulary'] = vocab_items[:12]

        # Populate Case/Grammar Glossary from grammarNotes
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


def enrich_with_local_morphology(result_data: dict, language: str = "Russian"):
    return generate_local_linguistics(result_data, language)
