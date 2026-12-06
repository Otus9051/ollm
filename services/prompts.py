"""
Prompt generation and locale formatting for OLLM.
"""


def get_locale_section_examples(language: str) -> str:
    lang = language.lower()
    if 'ukrai' in lang:
        return "[Інтро], [Куплет 1], [Приспів], [Куплет 2], [Бридж], [Аутро]"
    elif 'russ' in lang:
        return "[Интро], [Куплет 1], [Припев], [Куплет 2], [Бридж], [Аутро]"
    elif 'span' in lang:
        return "[Intro], [Verso 1], [Estribillo], [Verso 2], [Puente], [Outro]"
    elif 'fren' in lang:
        return "[Intro], [Couplet 1], [Refrain], [Couplet 2], [Pont], [Outro]"
    elif 'germ' in lang:
        return "[Intro], [Strophe 1], [Refrain], [Strophe 2], [Bridge], [Outro]"
    elif 'turk' in lang:
        return "[Giriş], [Kıta 1], [Nakarat], [Kıta 2], [Köprü], [Çıkış]"
    elif 'ital' in lang:
        return "[Intro], [Strofa 1], [Ritornello], [Strofa 2], [Ponte], [Outro]"
    elif 'swed' in lang:
        return "[Intro], [Vers 1], [Refräng], [Vers 2], [Brygga], [Outro]"
    elif 'port' in lang:
        return "[Intro], [Verso 1], [Refrão], [Verso 2], [Ponte], [Outro]"
    elif 'poli' in lang:
        return "[Intro], [Zwrotka 1], [Refren], [Zwrotka 2], [Bridge], [Outro]"
    else:
        return "[Intro], [Verse 1], [Chorus], [Verse 2], [Bridge], [Outro]"


# Bump when the prompt, output format, or local enrichment changes so cached results are invalidated.
PROMPT_VERSION = 10

SYSTEM_PROMPT = (
    'You are a pure JSON API backend for lyric translation and linguistics. '
    'Your response MUST begin immediately with the character "{" and contain only one valid JSON object. '
    'Do not output any conversational monologue, markdown backticks, or preamble.'
)


def build_lean_prompt(
    numbered_lyrics: str,
    song_title: str,
    artist: str,
    language: str,
    research_dossier: str = "",
    enable_cultural_context: bool = True,
    tokens_local: bool = False,
    morph_local: bool = False,
    rom_from_model: bool = True,
    grammar_notes: bool = True,
    stanza_count: int = 0
) -> str:
    """
    Builds the translation prompt.

    numbered_lyrics comes from services.lyrics.format_lyrics_for_prompt: the model
    answers per line ID and never echoes lyric text. The flags mirror
    services.linguistics.Profile and remove from the request whatever is
    produced locally: word splitting (tokens_local), grammar tags and lemmas
    (morph_local), romanization (rom_from_model), and the grammar glossary
    (grammar_notes).
    """
    section_examples = get_locale_section_examples(language)

    title_fields = '"en": "English title", "rom": "romanized title"'
    if not song_title:
        title_fields = '"orig": "title in the original language", ' + title_fields
    artist_fields = '"en": "artist name in Latin script"'
    if not artist:
        artist_fields = '"orig": "artist name, or empty string if unknown", ' + artist_fields

    # Word-for-word field: who splits words and who tags them depends on the language.
    if tokens_local and morph_local:
        words_field = '"g": ["English gloss"]'
        words_rule = ('"g": the English glosses for the line\'s words: exactly one string per word listed after "⇒", '
                      'in the same order. Never merge, split, skip, or reorder words; gloss a particle or function word by its role.')
    elif tokens_local:
        words_field = '"g": [["English gloss", "grammar", "lemma"]]'
        words_rule = ('"g": exactly one [English gloss, grammar, lemma] entry per word listed after "⇒", in the same order. '
                      'Never merge, split, skip, or reorder words. grammar is a short morphology / part-of-speech tag '
                      '(e.g. "verb past 1sg", "noun dat", "particle"); lemma is the dictionary base form in the original script.')
    else:
        words_field = '"wfw": [["word", "English gloss", "grammar", "lemma"]]'
        words_rule = ('"wfw": one [word, English gloss, grammar, lemma] entry per word of the line, in order. '
                      'word is copied exactly as written in the lyrics, in the original script (never romanized); grammar is a short morphology / part-of-speech tag (e.g. "verb past 1sg", "noun dat", "particle"); '
                      'lemma is the dictionary base form in the original script.')

    rom_field = '"rom": "string", ' if rom_from_model else ''

    detect_language = language.strip().lower() in ('other', '')
    language_name = 'the lyrics\' language' if detect_language else language

    schema_lines = []
    if detect_language:
        schema_lines.append('  "language": "English name of the language the lyrics are written in",')
    schema_lines += [
        f'  "songTitle": {{{title_fields}}},',
        f'  "artist": {{{artist_fields}}},',
        '  "sections": [{"label": "string", "type": "verse|chorus|prechorus|bridge|intro|outro"}],',
        f'  "lines": [{{"i": 1, {rom_field}{words_field}, "tr": "string", "note": "string"}}]',
    ]
    rules = []
    if enable_cultural_context:
        # Asked for before the lines so the overview can be shown while the lines stream in.
        schema_lines.insert(-2, '  "summary": "string",')
        schema_lines.insert(-2, '  "themes": ["string"],')
        rules += [
            '"summary": 2 to 3 plain sentences on what this song is about: who is speaking, what happens or is felt, and its central image or mood. Describe the song itself, not the artist or their career.',
            '"themes": 3 to 6 short lowercase theme tags of 1 to 3 words each (e.g. "longing", "winter", "leaving home").',
        ]
    rules += [
        '"lines": exactly one entry per line ID, in ascending ID order. Never repeat an ID, and do not add a field holding the full original line.',
    ]
    if rom_from_model:
        rules.append('"rom": Latin-script pronunciation guide for the whole line: Romaji for Japanese, Pinyin with tone marks for Chinese, Revised Romanization for Korean, and for other languages a transliteration with the stressed vowel of each word marked by an acute accent (e.g. "Nebésny paraplán").')
    rules += [
        words_rule,
        '"tr": natural, fluent, poetic English translation of the line, written entirely in English: never leave a word in the original script inside it.',
        '"note": include ONLY for a real idiom, double meaning, or metaphor worth explaining; otherwise omit the key.',
        f'"sections": exactly {stanza_count or "one"} entr{"y" if stanza_count == 1 else "ies"}, one per "## N" stanza in order, including stanzas that repeat earlier ones. Keep a given [label] verbatim; for a stanza without one, infer a label in {language_name}, in square brackets (e.g. {section_examples}).',
    ]

    if grammar_notes:
        schema_lines[-1] += ','
        schema_lines.append('  "grammarNotes": [{"feature": "string", "usage": "string", "example": "string"}]')
        rules.append('"grammarNotes": 2 to 5 key grammatical / morphological features seen in the lyrics (e.g. case endings, verb aspect, mood, particles, honorifics).')

    if enable_cultural_context:
        schema_lines[-1] += ','
        schema_lines.append('  "culturalContext": "string"')
        rules.append(
            '"culturalContext": a scholarly essay of 2 to 3 paragraphs covering (a) the historical and socio-political era or '
            'scene the song belongs to, (b) the artist\'s significance, reception, and generational impact, and (c) the core '
            'metaphors, recurring motifs, and emotional resonance of the lyrics.'
        )

    words_hint = ' After "⇒" the line is split into its words, separated by "·".' if tokens_local else ''
    schema_block = '\n'.join(schema_lines)
    rules_block = '\n'.join(f'{n}. {rule}' for n, rule in enumerate(rules, 1))
    dossier_block = f"\n{research_dossier}\n" if research_dossier else ""

    return f"""You are an expert literary translator and linguist specializing in {'world' if detect_language else language} song lyrics and their cultural history.
Translate and analyze the lyrics below. Output a single minified JSON object: no markdown, no commentary, no extra whitespace.

METADATA
- Song Title: {song_title if song_title else '(Infer from lyrics)'}
- Artist / Band: {artist if artist else '(Infer from lyrics)'}
- Language: {'(Detect from the lyrics)' if detect_language else language}

LYRICS
"## N" opens stanza N, followed by its [label] if one was given. Every line is prefixed "ID|". A bare "ID|" repeats the line already shown under that ID.{words_hint}
{numbered_lyrics}

OUTPUT FORMAT
{{
{schema_block}
}}

RULES
{rules_block}
{dossier_block}"""


def build_stanza_prompt(
    numbered_stanzas: str,
    song_title: str,
    artist: str,
    language: str,
    research_dossier: str = "",
    enable_cultural_context: bool = True,
    grammar_notes: bool = True,
    rom_from_model: bool = True,
    stanza_count: int = 0
) -> str:
    """
    Stanza-mode prompt: each stanza is translated as one passage and explained
    (meaning, imagery, idioms, references) instead of being glossed word by word.
    numbered_stanzas comes from services.lyrics.format_stanzas_for_prompt.
    """
    section_examples = get_locale_section_examples(language)
    detect_language = language.strip().lower() in ('other', '')
    language_name = "the lyrics' language" if detect_language else language

    title_fields = '"en": "English title", "rom": "romanized title"'
    if not song_title:
        title_fields = '"orig": "title in the original language", ' + title_fields
    artist_fields = '"en": "artist name in Latin script"'
    if not artist:
        artist_fields = '"orig": "artist name, or empty string if unknown", ' + artist_fields

    schema_lines = []
    if detect_language:
        schema_lines.append('  "language": "English name of the language the lyrics are written in",')
    schema_lines += [
        f'  "songTitle": {{{title_fields}}},',
        f'  "artist": {{{artist_fields}}},',
    ]
    rules = []
    if enable_cultural_context:
        schema_lines += ['  "summary": "string",', '  "themes": ["string"],']
        rules += [
            '"summary": 2 to 3 plain sentences on what this song is about: who is speaking, what happens or is felt, and its central image or mood. Describe the song itself, not the artist or their career.',
            '"themes": 3 to 6 short lowercase theme tags of 1 to 3 words each (e.g. "longing", "winter", "leaving home").',
        ]
    schema_lines += [
        '  "sections": [{"label": "string", "type": "verse|chorus|prechorus|bridge|intro|outro"}],',
        '  "stanzas": [{"s": 1, ' + ('"rom": ["string"], ' if rom_from_model else '') + '"tr": ["string"], "meaning": "string", "notes": [{"phrase": "string", "explanation": "string"}]}],',
        '  "vocabulary": [["word", "lemma", "English meaning"]]',
    ]
    rules += [
        f'"sections": exactly {stanza_count or "one"} entr{"y" if stanza_count == 1 else "ies"}, one per "## N" stanza in order, including repeats. Keep a given [label] verbatim; for a stanza without one, infer a label in {language_name}, in square brackets (e.g. {section_examples}).',
        '"stanzas": one entry per stanza whose lines are shown, with "s" set to its number. Skip stanzas marked "(repeats stanza N)".',
    ]
    if rom_from_model:
        rules.append('"rom": a Latin-script pronunciation guide, as an array with exactly one string per line of the stanza, in order: Romaji for Japanese, Pinyin with tone marks for Chinese, Revised Romanization for Korean, and for other languages a transliteration with the stressed vowel of each word marked by an acute accent (e.g. "Nebésny paraplán").')
    rules += [
        '"tr": the stanza translated as one coherent passage of natural, poetic English, not line by line in isolation: carry sentences, pronouns, and images across line breaks as a translator of poetry would. Return it as an array with exactly one string per line of the stanza, in order. Write it entirely in English: never leave a word in the original script inside it.',
        '"meaning": 2 to 4 sentences explaining the stanza: what is being said beneath the surface, how its imagery and tone work, and what it adds to the song. Unpack idioms, wordplay, and cultural or historical references a learner would miss.',
        '"notes": 0 to 3 entries for specific phrases that carry an idiom, double meaning, allusion, or untranslatable nuance: the phrase in the original language and a one-sentence explanation. Use an empty array when there are none.',
        '"vocabulary": 8 to 12 of the less common, most useful content words in the lyrics: the word exactly as written in the song, its dictionary form, and its English meaning in this context.',
    ]
    if grammar_notes:
        schema_lines[-1] += ','
        schema_lines.append('  "grammarNotes": [{"feature": "string", "usage": "string", "example": "string"}]')
        rules.append('"grammarNotes": 2 to 5 key grammatical / morphological features seen in the lyrics (e.g. case endings, verb aspect, mood, particles, honorifics).')
    if enable_cultural_context:
        schema_lines[-1] += ','
        schema_lines.append('  "culturalContext": "string"')
        rules.append(
            '"culturalContext": a scholarly essay of 2 to 3 paragraphs covering (a) the historical and socio-political era or '
            'scene the song belongs to, (b) the artist\'s significance, reception, and generational impact, and (c) the core '
            'metaphors, recurring motifs, and emotional resonance of the lyrics.'
        )

    schema_block = '\n'.join(schema_lines)
    rules_block = '\n'.join(f'{n}. {rule}' for n, rule in enumerate(rules, 1))
    dossier_block = f"\n{research_dossier}\n" if research_dossier else ""

    return f"""You are an expert literary translator and critic specializing in {'world' if detect_language else language} song lyrics and their cultural history.
Translate and interpret the lyrics below stanza by stanza. Output a single minified JSON object: no markdown, no commentary, no extra whitespace.

METADATA
- Song Title: {song_title if song_title else '(Infer from lyrics)'}
- Artist / Band: {artist if artist else '(Infer from lyrics)'}
- Language: {'(Detect from the lyrics)' if detect_language else language}

LYRICS
"## N" opens stanza N, followed by its [label] if one was given, then its lines. A stanza marked "(repeats stanza N)" has the same lines as stanza N.
{numbered_stanzas}

OUTPUT FORMAT
{{
{schema_block}
}}

RULES
{rules_block}
{dossier_block}"""


def build_stanza_schema(
    enable_cultural_context: bool = True,
    grammar_notes: bool = True,
    detect_language: bool = False,
    rom_from_model: bool = True
) -> dict:
    """Gemini responseSchema matching build_stanza_prompt's output format."""
    string = {"type": "STRING"}
    string_list = {"type": "ARRAY", "items": string}
    properties = {
        "songTitle": {"type": "OBJECT", "properties": {"orig": string, "en": string, "rom": string}, "required": ["en", "rom"]},
        "artist": {"type": "OBJECT", "properties": {"orig": string, "en": string}, "required": ["en"]},
        "sections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "label": string,
                    "type": {"type": "STRING", "enum": ["verse", "chorus", "prechorus", "bridge", "intro", "outro"]}
                },
                "required": ["label", "type"],
                "propertyOrdering": ["label", "type"]
            }
        },
        "stanzas": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "s": {"type": "INTEGER"},
                    "tr": string_list,
                    "meaning": string,
                    "notes": {
                        "type": "ARRAY",
                        "items": {"type": "OBJECT", "properties": {"phrase": string, "explanation": string},
                                  "required": ["phrase", "explanation"], "propertyOrdering": ["phrase", "explanation"]}
                    }
                },
                "required": ["s", "tr", "meaning", "notes"],
                "propertyOrdering": ["s", "tr", "meaning", "notes"]
            }
        },
        "vocabulary": {"type": "ARRAY", "items": string_list}
    }
    if rom_from_model:
        stanza_item = properties["stanzas"]["items"]
        stanza_item["properties"]["rom"] = string_list
        stanza_item["required"] = ["s", "rom", "tr", "meaning", "notes"]
        stanza_item["propertyOrdering"] = ["s", "rom", "tr", "meaning", "notes"]
    ordering = ["songTitle", "artist", "sections", "stanzas", "vocabulary"]
    if enable_cultural_context:
        properties["summary"] = string
        properties["themes"] = string_list
        ordering[2:2] = ["summary", "themes"]
    if detect_language:
        properties["language"] = string
        ordering.insert(0, "language")
    if grammar_notes:
        properties["grammarNotes"] = {
            "type": "ARRAY",
            "items": {"type": "OBJECT", "properties": {"feature": string, "usage": string, "example": string},
                      "required": ["feature", "usage"], "propertyOrdering": ["feature", "usage", "example"]}
        }
        ordering.append("grammarNotes")
    if enable_cultural_context:
        properties["culturalContext"] = string
        ordering.append("culturalContext")
    return {"type": "OBJECT", "properties": properties, "required": ordering, "propertyOrdering": ordering}


def build_repair_prompt(lines: list, language: str, morph_local: bool) -> str:
    """
    Follow-up prompt for lines whose gloss list did not match the word count.
    lines is a list of (line_id, original_text, [words]). Here the model echoes
    each word so the answer can be matched to the right word.
    """
    shape = '["word", "English gloss"]' if morph_local else '["word", "English gloss", "grammar", "lemma"]'
    extra = '' if morph_local else (' grammar is a short morphology / part-of-speech tag; '
                                    'lemma is the dictionary base form in the original script.')
    listing = '\n'.join(f"{line_id}| {text} ⇒ {' · '.join(words)}" for line_id, text, words in lines)
    return f"""Gloss these {language} lyric lines word by word. Output a single minified JSON object, nothing else.

Each line is "ID| line ⇒ words separated by ·".
{listing}

OUTPUT FORMAT
{{"lines": [{{"i": 1, "g": [{shape}]}}]}}

RULES
1. One entry per line ID.
2. "g": one entry for every word listed after "⇒", in the same order, with the word copied exactly. Never merge or skip words; gloss a particle or function word by its role.{extra}
"""


def build_translation_fix_prompt(items: list, language: str) -> str:
    """
    Follow-up prompt for translations that came back with words left in the
    original script. items is a list of (key, original_line, faulty_translation).
    """
    listing = '\n'.join(f'{key}| {original} => {faulty}' for key, original, faulty in items)
    return f"""These English translations of {language} lyric lines still contain words left untranslated in the original script. Rewrite each one so it is entirely in English, keeping the rest of its wording and tone. Output a single minified JSON object, nothing else.

Each row is "KEY| original line => faulty translation".
{listing}

OUTPUT FORMAT
{{"fixes": [{{"k": "KEY", "tr": "string"}}]}}

RULES
1. One entry per KEY, with the key copied exactly.
2. "tr" must contain no {language} script at all. Translate the leftover word; romanize it only if it is a proper name.
"""


def build_response_schema(
    enable_cultural_context: bool = True,
    tokens_local: bool = False,
    morph_local: bool = False,
    rom_from_model: bool = True,
    grammar_notes: bool = True,
    detect_language: bool = False
) -> dict:
    """Gemini responseSchema matching build_lean_prompt's output format."""
    string = {"type": "STRING"}
    string_list = {"type": "ARRAY", "items": string}

    line_properties = {"i": {"type": "INTEGER"}}
    line_order = ["i"]
    if rom_from_model:
        line_properties["rom"] = string
        line_order.append("rom")
    if tokens_local:
        line_properties["g"] = {"type": "ARRAY", "items": string if morph_local else string_list}
        line_order.append("g")
    else:
        line_properties["wfw"] = {"type": "ARRAY", "items": string_list}
        line_order.append("wfw")
    line_properties["tr"] = string
    line_properties["note"] = string
    line_schema = {
        "type": "OBJECT",
        "properties": line_properties,
        "required": line_order + ["tr"],
        "propertyOrdering": line_order + ["tr", "note"]
    }

    properties = {
        "songTitle": {"type": "OBJECT", "properties": {"orig": string, "en": string, "rom": string}, "required": ["en", "rom"]},
        "artist": {"type": "OBJECT", "properties": {"orig": string, "en": string}, "required": ["en"]},
        "sections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "label": string,
                    "type": {"type": "STRING", "enum": ["verse", "chorus", "prechorus", "bridge", "intro", "outro"]}
                },
                "required": ["label", "type"],
                "propertyOrdering": ["label", "type"]
            }
        },
        "lines": {"type": "ARRAY", "items": line_schema}
    }
    ordering = ["songTitle", "artist", "sections", "lines"]
    if enable_cultural_context:
        properties["summary"] = string
        properties["themes"] = string_list
        ordering[2:2] = ["summary", "themes"]
    if detect_language:
        properties["language"] = string
        ordering.insert(0, "language")

    if grammar_notes:
        properties["grammarNotes"] = {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"feature": string, "usage": string, "example": string},
                "required": ["feature", "usage"],
                "propertyOrdering": ["feature", "usage", "example"]
            }
        }
        ordering.append("grammarNotes")

    if enable_cultural_context:
        properties["culturalContext"] = string
        ordering.append("culturalContext")

    return {
        "type": "OBJECT",
        "properties": properties,
        "required": ordering,
        "propertyOrdering": ordering
    }
