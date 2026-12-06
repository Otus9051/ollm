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
    from services.nowplaying import parse_recent_track
    playing = {'recenttracks': {'track': [
        {'name': 'Крутится земля', 'artist': {'#text': 'Рушана'}, 'album': {'#text': 'Альбом'}, '@attr': {'nowplaying': 'true'}},
        {'name': 'Older', 'artist': {'#text': 'Someone'}, 'date': {'uts': '1700000000'}},
    ]}}
    assert parse_recent_track(playing) == {
        'title': 'Крутится земля', 'artist': 'Рушана', 'album': 'Альбом', 'nowPlaying': True, 'playedAt': None}
    single = {'recenttracks': {'track': {'name': 'Solo', 'artist': {'#text': 'A'}, 'date': {'uts': '1700000000'}}}}
    assert parse_recent_track(single)['nowPlaying'] is False and parse_recent_track(single)['playedAt'] == 1700000000
    assert parse_recent_track({'recenttracks': {'track': []}}) is None


def test_language_is_guessed_from_lyrics():
    from services.langdetect import detect_language
    assert detect_language('Я иду по тихой улице домой\nФонари горят над белою рекой') == 'Russian'
    assert detect_language('Я йду по тихій вулиці додому\nЛіхтарі горять над білою рікою') == 'Ukrainian'
    assert detect_language('No me olvides, corazón\nAunque llueva no quiero paraguas') == 'Spanish'
    assert detect_language('Sokaklar bomboş, yağmur yağıyor\nKalbim seni hâlâ arıyor') == 'Turkish'
    assert detect_language('夜の街を一人で歩く\n君の声がまだ聞こえる') == 'Japanese'
    assert detect_language('la la la\noh oh') == ''


def test_stanza_prompt_and_vocabulary():
    from services.prompts import build_stanza_prompt, build_stanza_schema
    prompt = build_stanza_prompt('## 1\nline', 'T', 'A', 'Russian', grammar_notes=False, stanza_count=1)
    assert '"stanzas"' in prompt and '"meaning"' in prompt and '"vocabulary"' in prompt and '"wfw"' not in prompt
    assert 'summary' not in build_stanza_schema(enable_cultural_context=False)['properties']

    data = {'sections': [{'lines': [{'ru': 'Я иду по улице'}]}],
            'vocabulary': [['улице', 'улица', 'street'], ['иду', 'to go'], {'word': 'я', 'lemma': 'я', 'meaning': 'I'}]}
    out = morphology.finalize_stanza_result(data, 'Turkish')
    assert {v['word']: v['trans'] for v in out['keyVocabulary']} == {'улице': 'street', 'иду': 'to go', 'я': 'I'}
    assert 'vocabulary' not in out


def test_resolver_rejects_the_artists_other_songs(monkeypatch):
    from services import lyrics_lookup

    class FakeYTMusic:
        def search(self, query, filter=None, limit=None):
            return [
                {'title': 'Снег идет', 'artists': [{'name': 'Рушана'}], 'duration_seconds': 200},
                {'title': 'Крутится земля', 'artists': [{'name': 'Рушана'}], 'duration_seconds': 288},
                {'title': 'Крутится Земля', 'artists': [{'name': 'Сова'}], 'duration_seconds': 180},
            ]

    monkeypatch.setattr(lyrics_lookup, 'has_ytmusic', True)
    monkeypatch.setattr(lyrics_lookup, '_ytmusic_client', FakeYTMusic())
    found = lyrics_lookup.resolve_song('Rushana', 'Krutitsya Zemlya')
    assert [(c['title'], c['artist']) for c in found] == [('Крутится земля', 'Рушана')]


def test_listenbrainz_and_librefm_tracks_are_parsed():
    from services.nowplaying import parse_listenbrainz, parse_recent_track
    playing = {'payload': {'count': 1, 'playing_now': True, 'listens': [
        {'track_metadata': {'track_name': 'Крутится земля', 'artist_name': 'Рушана', 'release_name': 'Альбом'}}]}}
    assert parse_listenbrainz(playing, now_playing=True) == {
        'title': 'Крутится земля', 'artist': 'Рушана', 'album': 'Альбом', 'nowPlaying': True, 'playedAt': None}
    last = {'payload': {'listens': [{'listened_at': 1700000000, 'track_metadata': {'track_name': 'Old', 'artist_name': 'A'}}]}}
    assert parse_listenbrainz(last, now_playing=False)['playedAt'] == 1700000000
    assert parse_listenbrainz({'payload': {'listens': []}}, now_playing=True) is None
    # Libre.fm answers in the Last.fm format, with a bare object for a single track
    libre = {'recenttracks': {'track': {'name': 'Song', 'artist': {'#text': 'Band', 'mbid': ''},
                                        'album': {'#text': 'LP'}, 'date': {'uts': '1700000500'}}}}
    assert parse_recent_track(libre) == {'title': 'Song', 'artist': 'Band', 'album': 'LP', 'nowPlaying': False, 'playedAt': 1700000500}


def test_now_playing_prefers_live_track_and_survives_a_failing_service(monkeypatch):
    from services import nowplaying

    def broken():
        raise nowplaying.SourceError('HTTP 403: Pro Required')

    older = {'title': 'Earlier', 'artist': 'A', 'album': '', 'nowPlaying': False, 'playedAt': 100}
    newer = {'title': 'Later', 'artist': 'B', 'album': '', 'nowPlaying': False, 'playedAt': 200}
    live = {'title': 'Live', 'artist': 'C', 'album': '', 'nowPlaying': True, 'playedAt': None}

    monkeypatch.setattr(nowplaying, 'configured_sources', lambda: [('Last.fm', broken), ('ListenBrainz', lambda: older), ('Libre.fm', lambda: newer)])
    result = nowplaying.get_recent_track()
    assert result['found'] and result['title'] == 'Later' and result['source'] == 'Libre.fm'
    assert result['warnings'] == ['Last.fm: HTTP 403: Pro Required']

    monkeypatch.setattr(nowplaying, 'configured_sources', lambda: [('ListenBrainz', lambda: newer), ('Libre.fm', lambda: live)])
    assert nowplaying.get_recent_track()['title'] == 'Live'

    monkeypatch.setattr(nowplaying, 'configured_sources', lambda: [('Last.fm', broken)])
    failed = nowplaying.get_recent_track()
    assert not failed['found'] and 'Pro Required' in failed['message']

    monkeypatch.setattr(nowplaying, 'configured_sources', lambda: [])
    assert nowplaying.get_recent_track()['configured'] is False
