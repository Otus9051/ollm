"""
Lyric pre-processing and result rehydration.

The model never echoes lyric text back. Lyrics are split into stanzas, every
distinct line gets a numeric ID, and the model returns one analysis per ID.
Repeated lines (consecutive or a whole chorus sung again) are therefore
translated once, and the server rebuilds the full song from its own copy of
the text.
"""

import re
import json
from dataclasses import dataclass, field

CHORUS_KEYWORDS = re.compile(
    r'припев|приспів|chorus|refrain|nakarat|estribillo|ritornello|refren|refräng|refrão|サビ|후렴|副歌',
    re.IGNORECASE
)
SECTION_TYPES = ('verse', 'chorus', 'prechorus', 'bridge', 'intro', 'outro')


@dataclass
class Stanza:
    header: str = ''
    # Each item: (line_id, original_text, repeat_count)
    items: list = field(default_factory=list)


@dataclass
class LyricPlan:
    stanzas: list
    unique_count: int
    total_lines: int
    # line_id -> word tokens from services.linguistics.tokenize_line. Empty when
    # the model splits words itself (profile.tokens_local is False).
    tokens: dict = field(default_factory=dict)

    @property
    def lines_saved(self) -> int:
        return self.total_lines - self.unique_count


def normalize_for_repeat(line: str) -> str:
    cleaned = line.strip()
    cleaned = re.sub(r'^[«\"\(]+|[»\"\)]+$', '', cleaned).strip().lower()
    return cleaned


def is_section_header(stripped: str) -> bool:
    return stripped.startswith('[') and stripped.endswith(']')


def prepare_lyrics(lyrics_text: str, dedupe: bool = True, tokenizer=None) -> LyricPlan:
    """
    Splits lyrics into stanzas (separated by blank lines or [headers]) and
    assigns line IDs. With dedupe on, identical lines share one ID and
    consecutive identical lines collapse into a single item with a repeat count.
    tokenizer, if given, is called once per distinct line to split it into words.
    """
    tokens = {}
    stanzas = []
    current = None
    ids_by_norm = {}
    next_id = 1
    total_lines = 0

    for raw in lyrics_text.splitlines():
        stripped = raw.strip()

        if not stripped:
            current = None
            continue

        if is_section_header(stripped):
            current = Stanza(header=stripped)
            stanzas.append(current)
            continue

        if current is None:
            current = Stanza()
            stanzas.append(current)

        total_lines += 1
        norm = normalize_for_repeat(stripped) or stripped

        if dedupe:
            if current.items:
                last_id, last_text, last_repeat = current.items[-1]
                if ids_by_norm.get(norm) == last_id:
                    current.items[-1] = (last_id, last_text, last_repeat + 1)
                    continue
            line_id = ids_by_norm.get(norm)
            if line_id is None:
                line_id = next_id
                next_id += 1
                ids_by_norm[norm] = line_id
        else:
            line_id = next_id
            next_id += 1

        current.items.append((line_id, stripped, 1))
        if tokenizer and line_id not in tokens:
            tokens[line_id] = tokenizer(stripped)

    stanzas = [s for s in stanzas if s.items]
    return LyricPlan(stanzas=stanzas, unique_count=next_id - 1, total_lines=total_lines, tokens=tokens)


def format_lyrics_for_prompt(plan: LyricPlan) -> str:
    """Renders the numbered lyric block sent to the model. Each ID's text appears once."""
    out = []
    shown = set()
    for idx, stanza in enumerate(plan.stanzas, 1):
        out.append(f"## {idx} {stanza.header}".rstrip())
        for line_id, text, _repeat in stanza.items:
            if line_id in shown:
                out.append(f"{line_id}|")
            else:
                shown.add(line_id)
                words = plan.tokens.get(line_id)
                if words:
                    out.append(f"{line_id}| {text} ⇒ {' · '.join(t['orig'] for t in words)}")
                else:
                    out.append(f"{line_id}| {text}")
    return '\n'.join(out)


def _build_wfw(entry: dict, words: list):
    """
    Pairs the model's ordered glosses ("g") with the server's own word tokens.
    Returns (wfw, mismatched): wfw rows are [word, gloss, grammar, lemma].
    A gloss list of the wrong length cannot be aligned safely, so its glosses
    are dropped rather than attached to the wrong words.
    """
    glosses = entry.get('g')
    if not isinstance(glosses, list):
        glosses = []
    mismatched = bool(entry) and len(glosses) != len(words)

    wfw = []
    for idx, word in enumerate(words):
        gloss, grammar, lemma = '', word.get('grammar', ''), word.get('lemma', '')
        item = glosses[idx] if (not mismatched and idx < len(glosses)) else None
        if isinstance(item, (list, tuple)):
            parts = [str(p or '').strip() for p in item]
            gloss = parts[0] if parts else ''
            grammar = grammar or (parts[1] if len(parts) > 1 else '')
            lemma = lemma or (parts[2] if len(parts) > 2 else '')
        elif item is not None:
            gloss = str(item).strip()
        wfw.append([word['orig'], gloss, grammar, lemma or word['orig']])
    return wfw, mismatched


def _coerce_id(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _section_meta(model_sections, idx: int, stanza: Stanza):
    label = stanza.header
    sec_type = ''
    if idx < len(model_sections) and isinstance(model_sections[idx], dict):
        entry = model_sections[idx]
        if not label:
            label = str(entry.get('label') or entry.get('sectionLabel') or '').strip()
        sec_type = str(entry.get('type') or entry.get('sectionType') or '').strip().lower()

    if not label:
        label = f"[Section {idx + 1}]"
    if CHORUS_KEYWORDS.search(label):
        sec_type = 'chorus'
    elif sec_type not in SECTION_TYPES:
        sec_type = 'verse'
    return label, sec_type


def normalize_lines(parsed: dict) -> None:
    """
    A model that ignored the compact format and nested the lines inside its
    sections gets them flattened back into one top-level list (matched by "i",
    else by position).
    """
    raw_lines = parsed.get('lines')
    if isinstance(raw_lines, list) and raw_lines:
        return
    sections = parsed.get('sections') if isinstance(parsed.get('sections'), list) else []
    parsed['lines'] = [
        line
        for section in sections if isinstance(section, dict)
        for line in (section.get('lines') if isinstance(section.get('lines'), list) else [])
        if isinstance(line, dict)
    ]


def count_missing_lines(parsed: dict, plan: LyricPlan) -> int:
    """How many of the song's distinct lines the model's reply has no entry for."""
    normalize_lines(parsed)
    returned = set(_line_entries(parsed))
    return sum(1 for line_id in range(1, plan.unique_count + 1) if line_id not in returned)


def _line_entries(parsed: dict) -> dict:
    """Maps line ID -> the model's entry for it (first occurrence wins)."""
    by_id = {}
    raw_lines = parsed.get('lines')
    for position, entry in enumerate(raw_lines if isinstance(raw_lines, list) else [], 1):
        if not isinstance(entry, dict):
            continue
        line_id = _coerce_id(entry.get('i'))
        if line_id is None:
            line_id = position
        by_id.setdefault(line_id, entry)
    return by_id


def find_gloss_mismatches(parsed: dict, plan: LyricPlan) -> list:
    """IDs of lines whose gloss list length differs from the server's word count."""
    by_id = _line_entries(parsed)
    bad = []
    for line_id, words in plan.tokens.items():
        entry = by_id.get(line_id)
        if entry is None or not words:
            continue
        glosses = entry.get('g')
        if not isinstance(glosses, list) or len(glosses) != len(words):
            bad.append(line_id)
    return sorted(bad)


def apply_gloss_repair(parsed: dict, plan: LyricPlan, repair: dict) -> None:
    """
    Merges a repair response (lines with "g": [[word, gloss, ...]]) into parsed.
    Because the repair echoes each word, entries are matched to the server's
    tokens by the word itself, so a merged or skipped word cannot shift the rest.
    """
    by_id = _line_entries(parsed)
    for line_id, fixed in _line_entries(repair).items():
        words = plan.tokens.get(line_id)
        entry = by_id.get(line_id)
        rows = fixed.get('g')
        if not words or entry is None or not isinstance(rows, list):
            continue
        rows = [[str(p or '').strip() for p in r] for r in rows if isinstance(r, (list, tuple)) and r]

        aligned = []
        pointer = 0
        positional = len(rows) == len(words)
        for idx, word in enumerate(words):
            match = None
            if positional:
                match = rows[idx]
            else:
                target = word['orig'].casefold()
                for probe in range(pointer, len(rows)):
                    if rows[probe][0].casefold() == target:
                        match, pointer = rows[probe], probe + 1
                        break
            aligned.append(match[1:] if match and len(match) > 1 else [''])
        entry['g'] = aligned


def build_line(entry: dict, line_id: int, text: str, plan: LyricPlan, romanizer=None):
    """Builds one display line from the model's entry for it. Returns (line, gloss_mismatched)."""
    words = plan.tokens.get(line_id)
    mismatched = False
    if words:
        wfw, mismatched = _build_wfw(entry, words)
    else:
        wfw = entry.get('wfw')
        wfw = [list(t) if isinstance(t, (list, tuple)) else t for t in wfw] if isinstance(wfw, list) else []

    if romanizer:
        rom = romanizer(text, words or [])
    else:
        rom = str(entry.get('rom') or '')

    return {
        'ru': text,
        'rom': rom,
        'wfw': wfw,
        'translation': str(entry.get('tr') or entry.get('translation') or ''),
        'note': str(entry.get('note') or '')
    }, mismatched


def build_skeleton(plan: LyricPlan) -> list:
    """The song's structure with original text only, sent to the browser before the model answers."""
    return [
        {
            'sectionLabel': stanza.header,
            'isChorus': bool(stanza.header and CHORUS_KEYWORDS.search(stanza.header)),
            'lines': [{'id': line_id, 'ru': text, 'repeatCount': repeat} for line_id, text, repeat in stanza.items]
        }
        for stanza in plan.stanzas
    ]


def clean_summary(value) -> str:
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def clean_themes(value) -> list:
    """Up to six short, distinct theme tags."""
    if not isinstance(value, list):
        return []
    tags = []
    for item in value:
        tag = re.sub(r'\s+', ' ', str(item or '')).strip(' #.,;').lower()
        if tag and len(tag) <= 40 and tag not in tags:
            tags.append(tag)
    return tags[:6]


_SUMMARY_RE = re.compile(r'"summary"\s*:\s*("(?:[^"\\]|\\.)*")')
_THEMES_RE = re.compile(r'"themes"\s*:\s*(\[[^\]]*\])')


def extract_stream_meta(text: str) -> dict:
    """Reads the summary and theme tags out of a reply that is still streaming, once each is complete."""
    meta = {}
    match = _SUMMARY_RE.search(text)
    if match:
        try:
            meta['summary'] = clean_summary(json.loads(match.group(1)))
        except ValueError:
            pass
    match = _THEMES_RE.search(text)
    if match:
        try:
            meta['themes'] = clean_themes(json.loads(match.group(1)))
        except ValueError:
            pass
    return meta


class LineStreamParser:
    """
    Pulls finished objects out of one array of the model's JSON ("lines", or
    "stanzas" in stanza mode) while it is still streaming, so each can be shown
    as soon as it is complete.
    """
    def __init__(self, key: str = 'lines'):
        self._array_key = re.compile(r'"' + re.escape(key) + r'"\s*:\s*\[')
        self.reset()

    def reset(self) -> None:
        self.buffer = ''
        self.pos = None        # scan position inside the lines array; None until it starts
        self.depth = 0
        self.in_string = False
        self.escaped = False
        self.obj_start = None
        self.finished = False

    def feed(self, text: str) -> list:
        """Adds streamed text and returns the line objects completed by it."""
        if self.finished:
            return []
        self.buffer += text
        if self.pos is None:
            match = self._array_key.search(self.buffer)
            if not match:
                return []
            self.pos = match.end()

        completed = []
        buf = self.buffer
        i = self.pos
        while i < len(buf):
            ch = buf[i]
            if self.in_string:
                if self.escaped:
                    self.escaped = False
                elif ch == '\\':
                    self.escaped = True
                elif ch == '"':
                    self.in_string = False
            elif ch == '"':
                self.in_string = True
            elif ch in '{[':
                if ch == '{' and self.depth == 0:
                    self.obj_start = i
                self.depth += 1
            elif ch in '}]':
                if self.depth == 0:
                    self.finished = True   # the closing bracket of the lines array
                    break
                self.depth -= 1
                if self.depth == 0 and self.obj_start is not None:
                    try:
                        obj = json.loads(buf[self.obj_start:i + 1])
                        if isinstance(obj, dict):
                            completed.append(obj)
                    except ValueError:
                        pass
                    self.obj_start = None
            i += 1
        self.pos = i
        return completed


def rehydrate(parsed: dict, plan: LyricPlan, romanizer=None) -> dict:
    """
    Rebuilds the full sections -> lines structure the rest of the app expects
    from the model's compact per-ID output. Sets parsed['_missingLines'] to the
    number of line IDs the model failed to return (e.g. truncated output) and
    parsed['_glossMismatches'] to the number of lines whose gloss list did not
    match the word count. romanizer(text, tokens), if given, supplies the
    romanization locally instead of the model.
    """
    normalize_lines(parsed)
    model_sections = parsed.get('sections') if isinstance(parsed.get('sections'), list) else []

    by_id = _line_entries(parsed)

    missing = set()
    mismatched_ids = set()
    sections = []
    meta_by_ids = {}
    for idx, stanza in enumerate(plan.stanzas):
        # A repeated stanza (same line IDs) reuses the label of its first
        # occurrence unless the lyrics gave it a header of its own.
        ids_key = tuple(line_id for line_id, _text, _repeat in stanza.items)
        if not stanza.header and ids_key in meta_by_ids:
            label, sec_type = meta_by_ids[ids_key]
        else:
            label, sec_type = _section_meta(model_sections, idx, stanza)
            meta_by_ids.setdefault(ids_key, (label, sec_type))
        is_chorus = sec_type == 'chorus'
        lines = []
        for line_id, text, repeat in stanza.items:
            entry = by_id.get(line_id)
            if entry is None:
                missing.add(line_id)
                entry = {}
            line, mismatched = build_line(entry, line_id, text, plan, romanizer)
            if mismatched:
                mismatched_ids.add(line_id)
            line['isChorus'] = is_chorus
            line['repeatCount'] = repeat
            lines.append(line)
        sections.append({
            'sectionType': sec_type,
            'sectionLabel': label,
            'isChorus': is_chorus,
            'lines': lines
        })

    parsed.pop('lines', None)
    parsed['sections'] = sections
    parsed['_missingLines'] = len(missing)
    parsed['_glossMismatches'] = len(mismatched_ids - missing)
    return parsed


# --------------------------------------------------------------------------
# Stanza mode: the stanza, not the line, is the unit the model answers for
# --------------------------------------------------------------------------
def stanza_numbers(plan: LyricPlan) -> list:
    """
    For each stanza (1-based position), the number of the first stanza with the
    same lines. A stanza that repeats an earlier one maps to that earlier number.
    """
    first_seen = {}
    numbers = []
    for idx, stanza in enumerate(plan.stanzas, 1):
        key = tuple((line_id, repeat) for line_id, _text, repeat in stanza.items)
        numbers.append(first_seen.setdefault(key, idx))
    return numbers


def format_stanzas_for_prompt(plan: LyricPlan) -> str:
    """Numbered stanzas for the stanza-mode prompt. A repeated stanza is only referenced, not shown again."""
    out = []
    for idx, (stanza, first) in enumerate(zip(plan.stanzas, stanza_numbers(plan)), 1):
        header = f"## {idx} {stanza.header}".rstrip()
        if first != idx:
            out.append(f"{header} (repeats stanza {first})")
            continue
        out.append(header)
        out += [text for _line_id, text, _repeat in stanza.items]
    return '\n'.join(out)


def _stanza_entries(parsed: dict) -> dict:
    entries = {}
    raw = parsed.get('stanzas')
    for position, entry in enumerate(raw if isinstance(raw, list) else [], 1):
        if not isinstance(entry, dict):
            continue
        number = _coerce_id(entry.get('s'))
        entries.setdefault(number if number is not None else position, entry)
    return entries


def count_missing_stanzas(parsed: dict, plan: LyricPlan) -> int:
    returned = set(_stanza_entries(parsed))
    return sum(1 for number in set(stanza_numbers(plan)) if number not in returned)


def build_stanza(entry: dict, stanza: Stanza, plan: LyricPlan = None, romanizer=None) -> dict:
    """
    One stanza's display data from the model's entry: its lines with the
    translation split across them, the explanation of the stanza, and phrase notes.
    Each line's romanization comes from romanizer(text, tokens) when one is given,
    otherwise from the model's "rom" list.
    """
    model_rom = entry.get('rom')
    if not isinstance(model_rom, list) or len(model_rom) != len(stanza.items):
        model_rom = None
    translation = entry.get('tr')
    if isinstance(translation, str):
        translation = [part.strip() for part in translation.split('\n') if part.strip()]
    if not isinstance(translation, list):
        translation = []
    translation = [str(t or '').strip() for t in translation]

    aligned = len(translation) == len(stanza.items)
    lines = []
    for idx, (line_id, text, repeat) in enumerate(stanza.items):
        if romanizer:
            rom = romanizer(text, (plan.tokens.get(line_id) if plan else None) or [])
        else:
            rom = str(model_rom[idx] or '').strip() if model_rom else ''
        lines.append({
            'ru': text, 'rom': rom, 'wfw': [], 'note': '',
            'translation': translation[idx] if aligned else '',
            'repeatCount': repeat
        })

    notes = []
    for note in entry.get('notes') if isinstance(entry.get('notes'), list) else []:
        if isinstance(note, dict) and (note.get('phrase') or note.get('explanation')):
            notes.append({'phrase': str(note.get('phrase') or '').strip(),
                          'explanation': str(note.get('explanation') or '').strip()})

    return {
        'lines': lines,
        # A translation that does not split into the stanza's lines is still shown, as one passage.
        'stanzaTranslation': '' if aligned else '\n'.join(t for t in translation if t),
        'stanzaMeaning': clean_summary(entry.get('meaning')),
        'stanzaNotes': notes[:4]
    }


def rehydrate_stanzas(parsed: dict, plan: LyricPlan, romanizer=None) -> dict:
    """Stanza-mode counterpart of rehydrate(): rebuilds every section from the per-stanza entries."""
    entries = _stanza_entries(parsed)
    model_sections = parsed.get('sections') if isinstance(parsed.get('sections'), list) else []
    numbers = stanza_numbers(plan)

    sections = []
    meta_by_number = {}
    missing = set()
    for idx, (stanza, number) in enumerate(zip(plan.stanzas, numbers)):
        if not stanza.header and number in meta_by_number:
            label, sec_type = meta_by_number[number]
        else:
            label, sec_type = _section_meta(model_sections, idx, stanza)
            meta_by_number.setdefault(number, (label, sec_type))

        entry = entries.get(number)
        if entry is None:
            missing.add(number)
            entry = {}
        section = build_stanza(entry, stanza, plan, romanizer)
        is_chorus = sec_type == 'chorus'
        for line in section['lines']:
            line['isChorus'] = is_chorus
        section.update({'sectionType': sec_type, 'sectionLabel': label, 'isChorus': is_chorus})
        sections.append(section)

    parsed.pop('stanzas', None)
    parsed['sections'] = sections
    parsed['mode'] = 'stanza'
    parsed['_missingLines'] = sum(len(plan.stanzas[i].items) for i, n in enumerate(numbers) if n in missing)
    parsed['_glossMismatches'] = 0
    return parsed


# --------------------------------------------------------------------------
# Translations with words left in the original script ("Heaven叮嘱 me ...")
# --------------------------------------------------------------------------
# Scripts no English translation should contain: CJK, kana, Hangul, Cyrillic, Arabic, Hebrew, Greek, Thai, Devanagari.
_SOURCE_SCRIPT = re.compile(
    '[\u0370-\u03ff\u0400-\u052f\u0590-\u06ff\u0900-\u097f\u0e00-\u0e7f'
    '\u1100-\u11ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]'
)


def has_source_script(text) -> bool:
    return bool(_SOURCE_SCRIPT.search(str(text or '')))


def find_untranslated(parsed: dict, plan: LyricPlan, stanza_mode: bool = False) -> list:
    """
    Translations that still contain non-Latin script, as (key, original_line, faulty_translation).
    Keys are "L<line id>" in line mode and "S<stanza>.<line index>" in stanza mode.
    """
    found = []
    if stanza_mode:
        for number, entry in _stanza_entries(parsed).items():
            translation = entry.get('tr')
            if not isinstance(translation, list) or not 1 <= number <= len(plan.stanzas):
                continue
            items = plan.stanzas[number - 1].items
            if len(translation) != len(items):
                continue
            for idx, text in enumerate(translation):
                if has_source_script(text):
                    found.append((f'S{number}.{idx}', items[idx][1], str(text)))
        return found

    texts = {line_id: text for stanza in plan.stanzas for line_id, text, _r in stanza.items}
    for line_id, entry in _line_entries(parsed).items():
        translation = entry.get('tr') or entry.get('translation')
        if line_id in texts and has_source_script(translation):
            found.append((f'L{line_id}', texts[line_id], str(translation)))
    return found


def apply_translation_fixes(parsed: dict, fixes: dict, stanza_mode: bool = False) -> int:
    """
    Replaces faulty translations with their rewritten versions (fixes maps key -> text).
    A rewrite that still contains original script is ignored. Returns how many were applied.
    """
    applied = 0
    stanzas = _stanza_entries(parsed) if stanza_mode else {}
    lines = {} if stanza_mode else _line_entries(parsed)
    for key, text in fixes.items():
        text = str(text or '').strip()
        if not text or has_source_script(text):
            continue
        match = re.fullmatch(r'S(\d+)\.(\d+)', str(key)) if stanza_mode else re.fullmatch(r'L(\d+)', str(key))
        if not match:
            continue
        if stanza_mode:
            entry = stanzas.get(int(match.group(1)))
            idx = int(match.group(2))
            if entry and isinstance(entry.get('tr'), list) and idx < len(entry['tr']):
                entry['tr'][idx] = text
                applied += 1
        else:
            entry = lines.get(int(match.group(1)))
            if entry is not None:
                entry['tr'] = text
                entry.pop('translation', None)
                applied += 1
    return applied
