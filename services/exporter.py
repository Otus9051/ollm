"""
Scholarly Standalone HTML Exporter for lyric translations.
Generates self-contained, publication-styled interactive HTML editions.
"""

import re
import html


def _esc(value) -> str:
    """Escapes model- or user-supplied text before it is placed in the exported page."""
    return html.escape(str(value if value is not None else ''))


def build_standalone_html(
    title_orig: str = 'Lyric Breakdown',
    title_en: str = '',
    artist_orig: str = '',
    sections: list = None,
    case_glossary: list = None,
    cultural_context: str = '',
    theme: str = 'dark',
    summary: str = '',
    themes: list = None
) -> str:
    sections = sections if isinstance(sections, list) else []
    case_glossary = case_glossary if isinstance(case_glossary, list) else []

    # Raw values are kept only for logic; everything interpolated below is escaped.
    title_orig = _esc(title_orig)
    title_en = _esc(title_en)
    artist_orig = _esc(artist_orig)

    full_title = f"{title_orig}" + (f" — «{title_en}»" if title_en else "")
    sub_title = f"{artist_orig} // line-by-line translation breakdown // original → romanized → word-for-word → natural" if artist_orig else "line-by-line translation breakdown // original → romanized → word-for-word → natural"

    sections_html = []
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        sec_label = _esc(sec.get('sectionLabel') or 'Section')
        is_chorus_sec = sec.get('sectionType') == 'chorus' or sec.get('isChorus', False) or re.search(r'припев|chorus', sec_label, re.I)
        sec_class = "section-label chorus" if is_chorus_sec else "section-label"

        lines_html = []
        for line in sec.get('lines', []):
            if not isinstance(line, dict):
                continue
            orig_text = _esc(line.get('ru') or line.get('orig'))
            rom_text = _esc(line.get('rom'))
            trans_text = _esc(line.get('translation'))
            note_text = _esc(line.get('note'))
            try:
                rep_count = int(line.get('repeatCount') or 1)
            except (TypeError, ValueError):
                rep_count = 1
            is_chorus_line = line.get('isChorus', False) or is_chorus_sec
            line_class = "line-block chorus-line" if is_chorus_line else "line-block"

            rep_badge = f'<span style="background:rgba(201,169,110,0.18); color:#c9a96e; font-family:monospace; font-size:0.75rem; padding:1px 5px; border-radius:3px; margin-left:6px;">×{rep_count}</span>' if rep_count > 1 else ''

            wfw_pairs = []
            for token in line.get('wfw') or []:
                if not isinstance(token, dict):
                    continue
                tok_orig = _esc(token.get('orig'))
                # 'trans' is "gloss [grammar]"; fall back to the bare gloss, then the grammar tag.
                tok_trans = _esc(token.get('trans') or token.get('gloss') or token.get('grammar'))
                wfw_pairs.append(f'<span class="word-pair"><span class="orig">{tok_orig}</span> {tok_trans}</span>')

            wfw_html = "\n    ".join(wfw_pairs)
            note_html = f'\n  <div class="note">// {note_text}</div>' if note_text else ''

            rom_html = f'\n  <div class="rom">{rom_text}</div>' if rom_text else ''
            wfw_block = f'\n  <div class="wfw">\n    {wfw_html}\n  </div>' if wfw_pairs else ''
            trans_html = f'\n  <div class="translation">{trans_text}</div>' if trans_text else ''
            lines_html.append(f"""<div class="{line_class}">
  <div class="ru">{orig_text}{rep_badge}</div>{rom_html}{wfw_block}{trans_html}{note_html}
</div>""")

        stanza_extra = ''
        if sec.get('stanzaTranslation'):
            stanza_extra += f'\n<div class="stanza-passage">{_esc(sec.get("stanzaTranslation")).replace(chr(10), "<br>")}</div>'
        if sec.get('stanzaMeaning'):
            stanza_extra += f'\n<p class="stanza-meaning">{_esc(sec.get("stanzaMeaning"))}</p>'
        stanza_notes = [n for n in (sec.get('stanzaNotes') or []) if isinstance(n, dict)]
        if stanza_notes:
            stanza_extra += '\n<ul class="stanza-notes">' + ''.join(
                f'<li><strong>{_esc(n.get("phrase"))}</strong> — {_esc(n.get("explanation"))}</li>' for n in stanza_notes
            ) + '</ul>'

        sections_html.append(f"""<div class="{sec_class}">{sec_label}</div>\n""" + "\n\n".join(lines_html) + stanza_extra)

    all_sections = "\n\n".join(sections_html)

    overview_parts = []
    if summary:
        overview_parts.append(f'<p class="summary">{_esc(summary)}</p>')
    theme_tags = [t for t in (themes if isinstance(themes, list) else []) if str(t or '').strip()]
    if theme_tags:
        overview_parts.append('<div class="themes">' + ''.join(f'<span class="theme-tag">{_esc(t)}</span>' for t in theme_tags) + '</div>')
    overview_html = f'<section class="overview">{"".join(overview_parts)}</section>' if overview_parts else ''

    glossary_lines = []
    for item in case_glossary:
        if not isinstance(item, dict):
            continue
        c_name = _esc(item.get('case'))
        c_usage = _esc(item.get('usage'))
        c_ex = _esc(item.get('example'))
        glossary_lines.append(f"<p>// <strong>{c_name}</strong> = {c_usage}" + (f" (e.g. {c_ex})" if c_ex else "") + "</p>")

    if cultural_context:
        context_html = _esc(cultural_context).replace('\n', '<br>')
        glossary_lines.insert(0, f"<p class='context-p'><strong>// Cultural &amp; Poetic Context:</strong> {context_html}</p>")

    glossary_html = "\n  ".join(glossary_lines)

    is_light = (theme == 'light')
    bg_color = "#f8f5ee" if is_light else "#0e0e11"
    surface_color = "#fdfbf7" if is_light else "#16161a"
    border_color = "#dfd8c5" if is_light else "#2a2a32"
    text_color = "#2c2825" if is_light else "#dcd8d0"
    muted_color = "#726b60" if is_light else "#8a8690"
    warm_accent = "#945d25" if is_light else "#c9a96e"
    cool_accent = "#36658f" if is_light else "#7a9fbf"
    chorus_accent = "#833969" if is_light else "#b07ea8"
    chorus_bg = "#fbf1f6" if is_light else "#141018"
    wfw_color = "#2c6e3b" if is_light else "#6a9e7a"
    wfw_orig = "#1b4d27" if is_light else "#4f7a5f"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title_orig} — Translation Breakdown</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,500;0,600;1,400&family=JetBrains+Mono:wght@400;500&display=swap');

  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

  :root {{
    --bg: {bg_color};
    --surface: {surface_color};
    --border: {border_color};
    --text: {text_color};
    --muted: {muted_color};
    --accent-warm: {warm_accent};
    --accent-cool: {cool_accent};
    --accent-chorus: {chorus_accent};
    --chorus-bg: {chorus_bg};
    --wfw: {wfw_color};
    --wfw-orig: {wfw_orig};
  }}

  body {{
    background: var(--bg);
    color: var(--text);
    font-family: 'EB Garamond', Georgia, serif;
    font-size: 17px;
    line-height: 1.7;
    padding: 2.5rem 1.5rem;
    max-width: 780px;
    margin: 0 auto;
  }}

  header {{
    margin-bottom: 3rem;
    border-bottom: 1px solid var(--border);
    padding-bottom: 1.5rem;
  }}

  header h1 {{
    font-size: 2.4rem;
    font-weight: 500;
    letter-spacing: 0.02em;
    color: var(--accent-warm);
  }}

  header .sub {{
    font-size: 0.9rem;
    font-family: 'JetBrains Mono', monospace;
    color: var(--muted);
    margin-top: 0.4rem;
  }}

  .legend {{
    display: flex;
    gap: 1.5rem;
    flex-wrap: wrap;
    margin-bottom: 2.5rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
  }}

  .legend-item {{ display: flex; align-items: center; gap: 0.4rem; }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; }}
  .dot-ru {{ background: var(--accent-warm); }}
  .dot-rom {{ background: var(--accent-cool); }}
  .dot-wfw {{ background: var(--wfw); }}
  .dot-tr {{ background: var(--text); }}

  .section-label {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--muted);
    margin: 2.5rem 0 1rem;
    display: flex;
    align-items: center;
    gap: 0.8rem;
  }}

  .section-label::after {{
    content: '';
    flex: 1;
    height: 1px;
    background: var(--border);
  }}

  .section-label.chorus {{ color: var(--accent-chorus); }}
  .section-label.chorus::after {{ background: var(--accent-chorus); opacity: 0.3; }}

  .line-block {{
    margin-bottom: 1.6rem;
    padding: 1.1rem 1.3rem;
    background: var(--surface);
    border-left: 3px solid var(--border);
    border-radius: 0 6px 6px 0;
  }}

  .line-block.chorus-line {{
    border-left-color: var(--accent-chorus);
    background: var(--chorus-bg);
  }}

  .ru {{
    font-size: 1.15rem;
    color: var(--accent-warm);
    font-weight: 500;
    margin-bottom: 0.25rem;
  }}

  .rom {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.82rem;
    color: var(--accent-cool);
    margin-bottom: 0.3rem;
    letter-spacing: 0.01em;
  }}

  .wfw {{
    font-size: 0.88rem;
    color: var(--wfw);
    font-style: italic;
    margin-bottom: 0.3rem;
    line-height: 1.8;
  }}

  .wfw .word-pair {{
    display: inline-block;
    margin-right: 0.5rem;
    white-space: nowrap;
    padding: 1px 4px;
    border-radius: 3px;
    background: rgba(0,0,0,0.06);
  }}

  .wfw .orig {{
    color: var(--wfw-orig);
    font-size: 0.8rem;
    font-style: normal;
    font-family: 'JetBrains Mono', monospace;
    font-weight: 500;
  }}

  .translation {{
    font-size: 1rem;
    color: var(--text);
    padding-top: 0.3rem;
    border-top: 1px solid var(--border);
    margin-top: 0.4rem;
  }}

  .note {{
    font-size: 0.82rem;
    color: var(--muted);
    font-family: 'JetBrains Mono', monospace;
    margin-top: 0.4rem;
    font-style: italic;
    line-height: 1.5;
  }}

  footer {{
    margin-top: 3.5rem;
    padding-top: 1.5rem;
    border-top: 1px solid var(--border);
    font-size: 0.82rem;
    color: var(--muted);
    font-family: 'JetBrains Mono', monospace;
    line-height: 1.8;
  }}

  footer p {{ margin-bottom: 0.5rem; }}
  .overview {{ margin: 0 0 2rem; padding: 1rem 1.2rem; background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--accent-warm); border-radius: 4px; }}
  .overview .summary {{ font-size: 1.08rem; line-height: 1.6; }}
  .overview .themes {{ display: flex; flex-wrap: wrap; gap: 0.45rem; margin-top: 0.8rem; }}
  .overview .theme-tag {{ font-family: monospace; font-size: 0.74rem; padding: 0.2rem 0.6rem; border-radius: 999px; color: var(--accent-warm); border: 1px solid var(--accent-warm); }}
  .stanza-meaning {{ margin: 0.4rem 0 0.6rem; line-height: 1.65; }}
  .stanza-passage {{ margin: 0.4rem 0; line-height: 1.7; }}
  .stanza-notes {{ list-style: none; margin: 0 0 1.6rem; padding: 0; font-size: 0.95rem; color: var(--muted); }}
  .stanza-notes li {{ margin-bottom: 0.3rem; }}
  .stanza-notes strong {{ color: var(--accent-warm); font-weight: 500; }}
  footer .context-p {{ margin-bottom: 1rem; font-style: italic; }}
</style>
</head>
<body>

<header>
  <h1>{full_title}</h1>
  <div class="sub">{sub_title}</div>
</header>

<div class="legend">
  <div class="legend-item"><div class="dot dot-ru"></div><span>Original Text</span></div>
  <div class="legend-item"><div class="dot dot-rom"></div><span>Romanized & Stressed</span></div>
  <div class="legend-item"><div class="dot dot-wfw"></div><span>Word-for-word Morphology (Click words)</span></div>
  <div class="legend-item"><div class="dot dot-tr"></div><span>Natural Translation</span></div>
</div>

{overview_html}

{all_sections}

<footer>
  {glossary_html}
</footer>

</body>
</html>
"""
