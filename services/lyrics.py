"""
Lyric pre-processing and result rehydration.

The model never echoes lyric text back. Lyrics are split into stanzas, every
distinct line gets a numeric ID, and the model returns one analysis per ID.
Repeated lines (consecutive or a whole chorus sung again) are therefore
translated once, and the server rebuilds the full song from its own copy of
the text.
"""

import re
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

    @property
    def lines_saved(self) -> int:
        return self.total_lines - self.unique_count


def normalize_for_repeat(line: str) -> str:
    cleaned = line.strip()
    cleaned = re.sub(r'^[«\"\(]+|[»\"\)]+$', '', cleaned).strip().lower()
    return cleaned


def is_section_header(stripped: str) -> bool:
    return stripped.startswith('[') and stripped.endswith(']')


def prepare_lyrics(lyrics_text: str, dedupe: bool = True) -> LyricPlan:
    """
    Splits lyrics into stanzas (separated by blank lines or [headers]) and
    assigns line IDs. With dedupe on, identical lines share one ID and
    consecutive identical lines collapse into a single item with a repeat count.
    """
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

    stanzas = [s for s in stanzas if s.items]
    return LyricPlan(stanzas=stanzas, unique_count=next_id - 1, total_lines=total_lines)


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
                out.append(f"{line_id}| {text}")
    return '\n'.join(out)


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


def rehydrate(parsed: dict, plan: LyricPlan) -> dict:
    """
    Rebuilds the full sections -> lines structure the rest of the app expects
    from the model's compact per-ID output. Sets parsed['_missingLines'] to the
    number of line IDs the model failed to return (e.g. truncated output).
    """
    raw_lines = parsed.get('lines')
    model_sections = parsed.get('sections') if isinstance(parsed.get('sections'), list) else []

    # A model that ignored the compact format and returned full nested sections
    # is passed through untouched.
    if not isinstance(raw_lines, list):
        if any(isinstance(s, dict) and isinstance(s.get('lines'), list) and s['lines']
               and isinstance(s['lines'][0], dict) for s in model_sections):
            parsed['_missingLines'] = 0
            return parsed
        raw_lines = []

    by_id = {}
    for position, entry in enumerate(raw_lines, 1):
        if not isinstance(entry, dict):
            continue
        line_id = _coerce_id(entry.get('i'))
        if line_id is None:
            line_id = position
        by_id.setdefault(line_id, entry)

    missing = set()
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
            wfw = entry.get('wfw')
            lines.append({
                'ru': text,
                'rom': str(entry.get('rom') or ''),
                'wfw': [list(t) if isinstance(t, (list, tuple)) else t for t in wfw] if isinstance(wfw, list) else [],
                'translation': str(entry.get('tr') or entry.get('translation') or ''),
                'note': str(entry.get('note') or ''),
                'isChorus': is_chorus,
                'repeatCount': repeat
            })
        sections.append({
            'sectionType': sec_type,
            'sectionLabel': label,
            'isChorus': is_chorus,
            'lines': lines
        })

    parsed.pop('lines', None)
    parsed['sections'] = sections
    parsed['_missingLines'] = len(missing)
    return parsed
