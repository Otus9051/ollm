"""
Anki deck export: one card per key vocabulary word, shown in its lyric line
with the word blanked out, with neural audio of the line on the answer side.
"""

import os
import re
import html
import hashlib
import tempfile

try:
    import genanki
    has_genanki = True
except Exception:
    has_genanki = False

CARD_CSS = """
.card { font-family: Georgia, serif; font-size: 22px; text-align: center; color: #2c2825; background: #fdfbf7; }
.line { font-size: 26px; margin-bottom: 14px; }
.blank { color: #945d25; font-weight: bold; }
.hint, .meta { font-size: 15px; color: #726b60; font-family: monospace; }
.answer { font-size: 28px; color: #945d25; margin: 10px 0 4px; }
.translation { font-style: italic; margin-top: 12px; }
"""


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ''))


def _stable_id(text: str) -> int:
    """Anki needs fixed numeric IDs so re-importing a song updates cards instead of duplicating them."""
    return int(hashlib.sha256(text.encode('utf-8')).hexdigest()[:10], 16)


def build_cards(data: dict) -> list:
    """
    Returns one card dict per key vocabulary word: the lyric line it first
    appears in (word blanked out), the full line, its translation, and the word's details.
    """
    lines = [
        line
        for section in data.get('sections', []) if isinstance(section, dict)
        for line in section.get('lines', []) if isinstance(line, dict)
    ]

    cards = []
    for vocab in data.get('keyVocabulary', []):
        if not isinstance(vocab, dict) or not vocab.get('word'):
            continue
        word = str(vocab['word'])
        pattern = re.compile(r'(?<!\w)' + re.escape(word) + r'(?!\w)', re.IGNORECASE)
        context = next((ln for ln in lines if pattern.search(str(ln.get('ru') or ''))), None)
        if context is None:
            context = next((ln for ln in lines if word.lower() in str(ln.get('ru') or '').lower()), None)

        line_text = str(context.get('ru') or '') if context else ''
        if line_text:
            blanked = pattern.sub('_____', line_text, count=1)
            if blanked == line_text:
                blanked = re.sub(re.escape(word), '_____', line_text, count=1, flags=re.IGNORECASE)
        else:
            blanked = '_____'

        cards.append({
            'word': word,
            'lemma': str(vocab.get('lemma') or ''),
            'gloss': str(vocab.get('trans') or ''),
            'grammar': str(vocab.get('pos') or ''),
            'line': line_text,
            'blanked': blanked,
            'translation': str(context.get('translation') or '') if context else ''
        })
    return cards


def build_tsv(data: dict) -> str:
    """Plain tab-separated export (no audio) for when genanki is not installed."""
    title = (data.get('songTitle') or {}).get('orig') or 'song'
    tags = f"{str(data.get('language') or 'lyrics').lower()} {re.sub(r'\\s+', '_', str(title))}"
    rows = ['Front\tBack\tTags']
    for card in build_cards(data):
        front = f"{_esc(card['blanked'])}<br><small>{_esc(card['gloss'])}</small>"
        back = (f"<b>{_esc(card['word'])}</b> [{_esc(card['lemma'])}] ({_esc(card['grammar'])})"
                f"<br>{_esc(card['line'])}<br><i>{_esc(card['translation'])}</i>")
        rows.append(f"{front}\t{back}\t{tags}")
    return '\n'.join(rows) + '\n'


def build_apkg(data: dict, audio_for_line=None) -> bytes:
    """
    Builds an .apkg deck. audio_for_line(text) -> mp3 bytes or None supplies the
    line audio; cards whose audio fails are still exported, just without sound.
    """
    if not has_genanki:
        raise RuntimeError('genanki is not installed')

    title = str((data.get('songTitle') or {}).get('orig') or 'Song')
    artist = str((data.get('artist') or {}).get('orig') or '')
    language = str(data.get('language') or 'Lyrics')
    deck_name = f"OLLM::{language}::{artist + ' - ' if artist else ''}{title}"

    model = genanki.Model(
        1794480001,
        'OLLM Lyric Word',
        fields=[{'name': n} for n in ('Blanked', 'Gloss', 'Word', 'Lemma', 'Grammar', 'Line', 'Translation', 'Audio')],
        templates=[{
            'name': 'Word in its line',
            'qfmt': '<div class="line">{{Blanked}}</div><div class="hint">{{Gloss}}</div>',
            'afmt': ('<div class="line">{{Line}}</div>{{Audio}}<hr id="answer">'
                     '<div class="answer">{{Word}}</div><div class="meta">{{Lemma}} · {{Grammar}}</div>'
                     '<div>{{Gloss}}</div><div class="translation">{{Translation}}</div>')
        }],
        css=CARD_CSS
    )
    deck = genanki.Deck(_stable_id(deck_name), deck_name)
    tags = [re.sub(r'\W+', '_', language.lower()), re.sub(r'\W+', '_', title)]

    with tempfile.TemporaryDirectory() as workdir:
        media = {}
        for card in build_cards(data):
            audio_field = ''
            line = card['line']
            if line and audio_for_line:
                if line not in media:
                    media[line] = None
                    try:
                        audio = audio_for_line(line)
                    except Exception:
                        audio = None
                    if audio:
                        name = f"ollm_{hashlib.sha256(line.encode('utf-8')).hexdigest()[:16]}.mp3"
                        with open(os.path.join(workdir, name), 'wb') as fh:
                            fh.write(audio)
                        media[line] = name
                if media[line]:
                    audio_field = f"[sound:{media[line]}]"

            deck.add_note(genanki.Note(
                model=model,
                fields=[
                    _esc(card['blanked']).replace('_____', '<span class="blank">_____</span>'),
                    _esc(card['gloss']), _esc(card['word']), _esc(card['lemma']), _esc(card['grammar']),
                    _esc(card['line']), _esc(card['translation']), audio_field
                ],
                guid=genanki.guid_for(deck_name, card['word'], card['line']),
                tags=tags
            ))

        package = genanki.Package(deck)
        package.media_files = [os.path.join(workdir, name) for name in media.values() if name]
        out_path = os.path.join(workdir, 'deck.apkg')
        package.write_to_file(out_path)
        with open(out_path, 'rb') as fh:
            return fh.read()
