import pytest

from services.providers import repair_and_parse_json
from services.exporter import build_standalone_html
from services.search import is_music_related_text, resolve_lang_code
from services.anki import build_cards, build_tsv
from services.lyrics_lookup import ttml_to_text
from services.prompts import build_lean_prompt, build_response_schema
from services import morphology


def test_json_repair_handles_fences_thinking_and_truncation():
    assert repair_and_parse_json('<think>hmm</think>```json\n{"a": 1}\n```') == {'a': 1}
    truncated = repair_and_parse_json('{"lines": [{"i": 1, "tr": "ok"}, {"i": 2, "tr": "cut')
    assert truncated['lines'][0] == {'i': 1, 'tr': 'ok'}
    with pytest.raises(Exception):
        repair_and_parse_json('no json here')


def test_export_escapes_model_text_and_shows_glosses():
    html = build_standalone_html(
        title_orig='<img src=x onerror=alert(1)>',
        sections=[{'sectionLabel': '[V]', 'lines': [{
            'ru': 'строка', 'translation': 'line', 'note': '<script>alert(1)</script>',
            'wfw': [{'orig': 'строка', 'gloss': 'line', 'grammar': 'noun', 'trans': 'line [noun]'}]
        }]}],
        cultural_context='a & b'
    )
    assert '<script>alert(1)</script>' not in html and '<img src=x' not in html
    assert '&lt;script&gt;' in html and 'a &amp; b' in html
    assert '<span class="orig">строка</span> line [noun]' in html


def test_music_filter_matches_unspaced_scripts_and_rejects_namesakes():
    assert is_music_related_text('日本のロックバンドである')
    assert is_music_related_text('Советская рок-группа')
    assert not is_music_related_text('a cassette rewind mechanism')
    assert resolve_lang_code('Turkish') == 'tr'
    assert resolve_lang_code('Other') == 'en'


def test_anki_cards_blank_the_word_in_its_line():
    data = {
        'songTitle': {'orig': 'Зима'}, 'language': 'Russian',
        'sections': [{'lines': [{'ru': 'Не забывай меня, зима', 'translation': 'Do not forget me, winter'}]}],
        'keyVocabulary': [{'word': 'зима', 'lemma': 'зима', 'trans': 'winter', 'pos': 'noun'}]
    }
    card = build_cards(data)[0]
    assert card['blanked'] == 'Не забывай меня, _____'
    assert card['line'] == 'Не забывай меня, зима'
    assert 'Do not forget me, winter' in build_tsv(data)


def test_prompt_only_asks_for_what_is_not_done_locally():
    local = build_lean_prompt('1| a', 'T', 'A', 'Russian', tokens_local=True, morph_local=True,
                              rom_from_model=True, grammar_notes=False, enable_cultural_context=False)
    assert '"g": ["English gloss"]' in local
    assert 'grammarNotes' not in local and 'culturalContext' not in local and '"wfw"' not in local

    latin = build_lean_prompt('1| a', 'T', 'A', 'Spanish', tokens_local=True, rom_from_model=False)
    assert '"rom": "string"' not in latin and '"g": [["English gloss", "grammar", "lemma"]]' in latin

    schema = build_response_schema(tokens_local=True, morph_local=True, rom_from_model=False, grammar_notes=False)
    line_props = schema['properties']['lines']['items']['properties']
    assert 'g' in line_props and 'rom' not in line_props and 'wfw' not in line_props

    other = build_lean_prompt('1| a', '', '', 'Other')
    assert '(Detect from the lyrics)' in other and '"language"' in other


@pytest.mark.skipif(not morphology.morph_analyzer, reason='pymorphy3 not installed')
def test_russian_case_follows_the_preposition():
    analyzer = morphology.get_analyzer('Russian')
    line = {'ru': 'Я иду по тихой улице', 'wfw': [[w, g, '', ''] for w, g in
            zip('Я иду по тихой улице'.split(), ['I', 'walk', 'along', 'quiet', 'street'])]}
    morphology.enrich_line(line, analyzer)
    by_word = {t['orig']: t for t in line['wfw']}
    assert by_word['улице']['case'] == 'datv' and 'dat.' in by_word['улице']['grammar']
    assert by_word['тихой']['case'] == 'datv'
    assert by_word['иду']['lemma'] == 'идти' and '1sg.' in by_word['иду']['grammar']
    assert by_word['улице']['trans'].startswith('street [')


def test_punctuation_is_stripped_from_tokens():
    line = {'ru': 'me, you', 'wfw': [['me,', 'I,', 'pron', 'me,'], ['you', 'you', 'pron', 'you']]}
    morphology.enrich_line(line, None)
    assert line['wfw'][0]['orig'] == 'me' and line['wfw'][0]['gloss'] == 'I' and line['wfw'][0]['lemma'] == 'me'


def test_ttml_is_flattened_to_sectioned_plain_lines():
    ttml = (
        '<tt xmlns="http://www.w3.org/ns/ttml" xmlns:itunes="http://music.apple.com/lyric-ttml-internal">'
        '<head><metadata><songwriter>Somebody</songwriter></metadata></head><body>'
        '<div itunes:songPart="Verse"><p begin="1.0"><span begin="1.0">Hel</span><span begin="1.2">lo</span> '
        '<span begin="1.5">there</span></p><p begin="2.0">second<br/>half</p></div>'
        '<div itunes:songPart="Chorus"><p begin="3.0"><span>la</span> <span>la</span></p></div>'
        '</body></tt>'
    )
    assert ttml_to_text(ttml) == '[Verse]\nHello there\nsecond half\n\n[Chorus]\nla la'
    assert ttml_to_text('not xml') == ''
    assert ttml_to_text('<!DOCTYPE x [<!ENTITY a "b">]><tt/>') == ''


def test_latin_typed_russian_titles_get_cyrillic_spellings():
    from services.translit import cyrillic_candidates, similar
    assert cyrillic_candidates('Krutitsya Zemlya')[0] == 'крутится земля'
    assert 'любовь' in cyrillic_candidates('Lyubov')
    assert cyrillic_candidates('Belyy sneg')[0] == 'белый снег'
    assert cyrillic_candidates('Привет') == []            # already Cyrillic
    assert cyrillic_candidates('Hola', 'Spanish') == []   # not a Cyrillic-script language
    assert similar('Рушана', 'Rushana') > 0.9 and similar('Сова', 'Rushana') < 0.7


def test_lastfm_recent_track_is_parsed():
    from services.lastfm import parse_recent_track
    playing = {'recenttracks': {'track': [
        {'name': 'Крутится земля', 'artist': {'#text': 'Рушана'}, 'album': {'#text': 'Альбом'}, '@attr': {'nowplaying': 'true'}},
        {'name': 'Older', 'artist': {'#text': 'Someone'}, 'date': {'uts': '1700000000'}},
    ]}}
    assert parse_recent_track(playing) == {
        'title': 'Крутится земля', 'artist': 'Рушана', 'album': 'Альбом', 'nowPlaying': True, 'playedAt': None}
    single = {'recenttracks': {'track': {'name': 'Solo', 'artist': {'#text': 'A'}, 'date': {'uts': '1700000000'}}}}
    assert parse_recent_track(single)['nowPlaying'] is False and parse_recent_track(single)['playedAt'] == 1700000000
    assert parse_recent_track({'recenttracks': {'track': []}}) is None
