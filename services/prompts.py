"""
Prompt generation and locale formatting for OLLM.
"""


def get_locale_section_examples(language: str) -> str:
    lang = language.lower()
    if 'russ' in lang or 'ukrai' in lang:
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


# Bump when the prompt or output format changes so cached results are invalidated.
PROMPT_VERSION = 2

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
    local_morphology: bool = False,
    stanza_count: int = 0
) -> str:
    """
    Builds the translation prompt.

    numbered_lyrics comes from services.lyrics.format_lyrics_for_prompt: the model
    answers per line ID and never echoes lyric text. With local_morphology on
    (Russian + pymorphy3), grammar tags, lemmas, and the grammar glossary are
    produced locally, so the model is not asked for them.
    """
    section_examples = get_locale_section_examples(language)

    title_fields = '"en": "English title", "rom": "romanized title"'
    if not song_title:
        title_fields = '"orig": "title in the original language", ' + title_fields
    artist_fields = '"en": "artist name in Latin script"'
    if not artist:
        artist_fields = '"orig": "artist name, or empty string if unknown", ' + artist_fields

    if local_morphology:
        wfw_shape = '["word", "English gloss"]'
        wfw_rule = ('"wfw": one [word, English gloss] pair per word of the line, in order. '
                    'word is copied exactly as written in the lyrics, in the original script (never romanized).')
    else:
        wfw_shape = '["word", "English gloss", "grammar", "lemma"]'
        wfw_rule = ('"wfw": one [word, English gloss, grammar, lemma] entry per word of the line, in order. '
                    'word is copied exactly as written in the lyrics, in the original script (never romanized); grammar is a short morphology / part-of-speech tag (e.g. "verb past 1sg", "noun dat", "particle"); '
                    'lemma is the dictionary base form in the original script.')

    schema_lines = [
        f'  "songTitle": {{{title_fields}}},',
        f'  "artist": {{{artist_fields}}},',
        '  "sections": [{"label": "string", "type": "verse|chorus|prechorus|bridge|intro|outro"}],',
        f'  "lines": [{{"i": 1, "rom": "string", "wfw": [{wfw_shape}], "tr": "string", "note": "string"}}]',
    ]
    rules = [
        '"lines": exactly one entry per line ID, in ascending ID order. Never repeat an ID, and do not add a field holding the full original line.',
        '"rom": Latin-script pronunciation guide for the whole line: Romaji for Japanese, Pinyin with tone marks for Chinese, Revised Romanization for Korean, and for other languages a transliteration with the stressed vowel of each word marked by an acute accent (e.g. "Nebésny paraplán").',
        wfw_rule,
        '"tr": natural, fluent, poetic English translation of the line.',
        '"note": include ONLY for a real idiom, double meaning, or metaphor worth explaining; otherwise omit the key.',
        f'"sections": exactly {stanza_count or "one"} entr{"y" if stanza_count == 1 else "ies"}, one per "## N" stanza in order, including stanzas that repeat earlier ones. Keep a given [label] verbatim; for a stanza without one, infer a label in {language}, in square brackets (e.g. {section_examples}).',
    ]

    if not local_morphology:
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

    return f"""You are an expert literary translator and linguist specializing in {language} song lyrics and their cultural history.
Translate and analyze the lyrics below. Output a single minified JSON object: no markdown, no commentary, no extra whitespace.

METADATA
- Song Title: {song_title if song_title else '(Infer from lyrics)'}
- Artist / Band: {artist if artist else '(Infer from lyrics)'}
- Language: {language}

LYRICS
"## N" opens stanza N, followed by its [label] if one was given. Every line is prefixed "ID|". A bare "ID|" repeats the line already shown under that ID.
{numbered_lyrics}

OUTPUT FORMAT
{{
{schema_block}
}}

RULES
{rules_block}
{dossier_block}"""


def build_response_schema(
    enable_cultural_context: bool = True,
    local_morphology: bool = False
) -> dict:
    """Gemini responseSchema matching build_lean_prompt's output format."""
    string = {"type": "STRING"}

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
        "lines": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "i": {"type": "INTEGER"},
                    "rom": string,
                    "wfw": {"type": "ARRAY", "items": {"type": "ARRAY", "items": string}},
                    "tr": string,
                    "note": string
                },
                "required": ["i", "rom", "wfw", "tr"],
                "propertyOrdering": ["i", "rom", "wfw", "tr", "note"]
            }
        }
    }
    ordering = ["songTitle", "artist", "sections", "lines"]

    if not local_morphology:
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
