import json

from services.lyrics import (
    prepare_lyrics, format_lyrics_for_prompt, rehydrate, build_skeleton,
    find_gloss_mismatches, apply_gloss_repair, LineStreamParser
)
from services.linguistics import tokenize_line

SONG = """[Verse 1]
one two
three four

[Chorus]
la la
la la
«hold on»

five six

[Chorus]
la la
la la
«hold on»
"""


def split_words(text):
    return tokenize_line(text, 'Turkish')   # plain word splitting


def test_each_distinct_line_gets_one_id():
    plan = prepare_lyrics(SONG)
    assert plan.total_lines == 9
    assert plan.unique_count == 5
    assert plan.lines_saved == 4
    assert [s.header for s in plan.stanzas] == ['[Verse 1]', '[Chorus]', '', '[Chorus]']
    # consecutive repeats collapse into one item with a repeat count
    assert plan.stanzas[1].items == [(3, 'la la', 2), (4, '«hold on»', 1)]
    assert plan.stanzas[3].items == plan.stanzas[1].items


def test_dedupe_can_be_disabled():
    plan = prepare_lyrics(SONG, dedupe=False)
    assert plan.unique_count == plan.total_lines == 9
    assert plan.lines_saved == 0


def test_prompt_shows_each_line_once_and_lists_words():
    plan = prepare_lyrics(SONG, tokenizer=split_words)
    text = format_lyrics_for_prompt(plan)
    assert text.count('la la') == 1
    assert '1| one two ⇒ one · two' in text
    assert '## 4 [Chorus]\n3|\n4|' in text


def test_rehydrate_rebuilds_the_full_song():
    plan = prepare_lyrics(SONG, tokenizer=split_words)
    parsed = {
        'sections': [{'label': 'ignored', 'type': 'verse'}, {'label': 'x', 'type': 'chorus'},
                     {'label': '[Bridge]', 'type': 'bridge'}, {'label': 'x', 'type': 'chorus'}],
        'lines': [
            {'i': 1, 'g': ['ONE', 'TWO'], 'tr': 'T1'},
            {'i': '2', 'g': ['THREE', 'FOUR'], 'tr': 'T2'},
            {'i': 3, 'g': ['LA', 'LA'], 'tr': 'T3', 'note': 'n'},
            {'i': 4, 'g': ['HOLD', 'ON'], 'tr': 'T4'},
            {'i': 5, 'g': ['FIVE', 'SIX'], 'tr': 'T5'},
        ]
    }
    out = rehydrate(parsed, plan)
    assert out['_missingLines'] == 0 and out['_glossMismatches'] == 0
    labels = [s['sectionLabel'] for s in out['sections']]
    assert labels == ['[Verse 1]', '[Chorus]', '[Bridge]', '[Chorus]']   # given headers win over the model's
    chorus = out['sections'][3]
    assert chorus['isChorus'] and chorus['sectionType'] == 'chorus'
    first = chorus['lines'][0]
    assert first['ru'] == 'la la' and first['repeatCount'] == 2 and first['translation'] == 'T3'
    assert first['wfw'] == [['la', 'LA', '', 'la'], ['la', 'LA', '', 'la']]
    assert out['sections'][1]['lines'][1]['ru'] == '«hold on»'


def test_missing_and_misaligned_lines_are_reported_not_guessed():
    plan = prepare_lyrics("a b c\nd e", tokenizer=split_words)
    parsed = {'lines': [{'i': 1, 'g': ['only', 'two'], 'tr': 'T'}]}
    assert find_gloss_mismatches(parsed, plan) == [1]
    out = rehydrate(parsed, plan)
    assert out['_missingLines'] == 1
    assert out['_glossMismatches'] == 1
    assert [row[1] for row in out['sections'][0]['lines'][0]['wfw']] == ['', '', '']   # no wrong pairing


def test_repair_matches_glosses_by_word():
    plan = prepare_lyrics("a b c", tokenizer=split_words)
    parsed = {'lines': [{'i': 1, 'g': ['x'], 'tr': 'T'}]}
    apply_gloss_repair(parsed, plan, {'lines': [{'i': 1, 'g': [['a', 'A'], ['c', 'C']]}]})
    out = rehydrate(parsed, plan)
    assert [row[1] for row in out['sections'][0]['lines'][0]['wfw']] == ['A', '', 'C']
    assert out['_glossMismatches'] == 0


def test_repeated_unlabelled_stanza_reuses_its_first_label():
    plan = prepare_lyrics("x y\n\nq r\n\nx y")
    out = rehydrate({'sections': [{'label': '[Nakarat]', 'type': 'chorus'}, {'label': '[Kıta]', 'type': 'verse'}],
                     'lines': []}, plan)
    assert [s['sectionLabel'] for s in out['sections']] == ['[Nakarat]', '[Kıta]', '[Nakarat]']


def test_skeleton_lists_original_text():
    skeleton = build_skeleton(prepare_lyrics(SONG))
    assert skeleton[1]['isChorus'] is True
    assert skeleton[1]['lines'][0] == {'id': 3, 'ru': 'la la', 'repeatCount': 2}


def test_line_stream_parser_emits_lines_as_they_complete():
    doc = json.dumps({
        'songTitle': {'en': 'a [tricky] {title'},
        'lines': [{'i': 1, 'g': ['a', 'b ] } " q'], 'tr': 'x'}, {'i': 2, 'g': [['a', 'b']], 'tr': 'y {'}],
        'culturalContext': 'later'
    })
    parser = LineStreamParser()
    seen = []
    for start in range(0, len(doc), 5):
        seen += parser.feed(doc[start:start + 5])
    assert [entry['i'] for entry in seen] == [1, 2]
    assert seen[0]['g'][1] == 'b ] } " q'
    assert parser.finished


def test_summary_and_themes_are_read_from_a_partial_stream():
    from services.lyrics import extract_stream_meta, clean_themes
    partial = '{"songTitle":{"en":"X"},"summary":"A man walks home and says \\"wait\\" to winter.","themes":["Winter"," longing ","winter"],"sections":[{"la'
    meta = extract_stream_meta(partial)
    assert meta['summary'] == 'A man walks home and says "wait" to winter.'
    assert meta['themes'] == ['winter', 'longing']
    assert extract_stream_meta('{"summary":"still being wri') == {}
    assert clean_themes('not a list') == []


def test_stanza_mode_translates_each_distinct_stanza_once():
    from services.lyrics import stanza_numbers, format_stanzas_for_prompt, rehydrate_stanzas, count_missing_stanzas
    plan = prepare_lyrics(SONG)
    assert stanza_numbers(plan) == [1, 2, 3, 2]
    prompt_text = format_stanzas_for_prompt(plan)
    assert '## 4 [Chorus] (repeats stanza 2)' in prompt_text and prompt_text.count('la la') == 1

    parsed = {'stanzas': [
        {'s': 1, 'tr': ['T1', 'T2'], 'meaning': 'opening', 'notes': [{'phrase': 'one two', 'explanation': 'counting'}]},
        {'s': 2, 'tr': 'A chorus that was not split into lines', 'meaning': 'refrain', 'notes': []},
    ]}
    assert count_missing_stanzas(parsed, plan) == 1
    out = rehydrate_stanzas(parsed, plan)
    assert out['mode'] == 'stanza'
    verse, chorus, bridge, chorus_again = out['sections']
    assert [l['translation'] for l in verse['lines']] == ['T1', 'T2']
    assert verse['stanzaMeaning'] == 'opening' and verse['stanzaNotes'][0]['phrase'] == 'one two'
    # not line-aligned: kept as a passage rather than attached to the wrong lines
    assert chorus['stanzaTranslation'].startswith('A chorus') and all(not l['translation'] for l in chorus['lines'])
    assert chorus_again['stanzaMeaning'] == 'refrain' and chorus_again['lines'][0]['repeatCount'] == 2
    assert out['_missingLines'] == 1 and bridge['stanzaMeaning'] == ''


def test_stanza_lines_carry_romanization_from_model_or_local_tool():
    from services.lyrics import build_stanza
    plan = prepare_lyrics("a b\nc d")
    stanza = plan.stanzas[0]
    from_model = build_stanza({'s': 1, 'rom': ['A B', 'C D'], 'tr': ['x', 'y'], 'meaning': 'm'}, stanza, plan)
    assert [l['rom'] for l in from_model['lines']] == ['A B', 'C D']
    # a romanization list of the wrong length is dropped rather than misaligned
    assert [l['rom'] for l in build_stanza({'rom': ['only one'], 'tr': ['x', 'y']}, stanza, plan)['lines']] == ['', '']
    local = build_stanza({'rom': ['ignored', 'ignored'], 'tr': ['x', 'y']}, stanza, plan, romanizer=lambda text, tokens: text.upper())
    assert [l['rom'] for l in local['lines']] == ['A B', 'C D']


def test_translations_with_leftover_original_script_are_found_and_fixed():
    from services.lyrics import find_untranslated, apply_translation_fixes, has_source_script
    assert has_source_script('Heaven叮嘱 me') and has_source_script('my душа') and not has_source_script("Señor, it's naïve — déjà vu")

    plan = prepare_lyrics("老天叮嘱这辈子我善不丢\n第二行")
    parsed = {'lines': [{'i': 1, 'tr': 'Heaven叮嘱 me never to lose my goodness'}, {'i': 2, 'tr': 'The second line'}]}
    assert find_untranslated(parsed, plan) == [('L1', '老天叮嘱这辈子我善不丢', 'Heaven叮嘱 me never to lose my goodness')]
    assert apply_translation_fixes(parsed, {'L1': 'Heaven urged me never to lose my goodness', 'L2': 'still 中文'}) == 1
    assert parsed['lines'][0]['tr'].startswith('Heaven urged') and parsed['lines'][1]['tr'] == 'The second line'

    stanza = {'stanzas': [{'s': 1, 'tr': ['Heaven叮嘱 me', 'fine'], 'meaning': 'm'}]}
    assert find_untranslated(stanza, plan, stanza_mode=True) == [('S1.0', '老天叮嘱这辈子我善不丢', 'Heaven叮嘱 me')]
    assert apply_translation_fixes(stanza, {'S1.0': 'Heaven urged me'}, stanza_mode=True) == 1
    assert stanza['stanzas'][0]['tr'] == ['Heaven urged me', 'fine']
