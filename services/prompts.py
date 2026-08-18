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


def build_lean_prompt(
    lyrics: str,
    song_title: str,
    artist: str,
    language: str,
    research_dossier: str = "",
    enable_cultural_context: bool = True
) -> str:
    section_examples = get_locale_section_examples(language)

    cultural_rule = ""
    cultural_schema_field = '"culturalContext": "",'
    if enable_cultural_context:
        cultural_rule = """5. "culturalContext": Provide an in-depth, multi-paragraph scholarly essay (at least 2 to 3 detailed paragraphs) analyzing:
   - Historical & Socio-Political Context: The specific historical era, political climate, societal transitions, or cultural movements associated with the song and its time (e.g. Late USSR / Perestroika, Post-Punk, Doomer Wave, Underground Rock scenes, City Pop, Turkish Anatolian rock, Post-Soviet transition, etc.).
   - Artist Significance & Scene: The artist/band's role in their culture, reception, iconic background or circumstances (e.g. album release, historical milestones), and generational impact.
   - Poetic Themes & Symbolic Motifs: Deconstruction of the core metaphors, recurring tropes (seasonal changes, urban decay, existential dread, longing, fatalism), and emotional resonance."""
        cultural_schema_field = '"culturalContext": "string (comprehensive, multi-paragraph historical, musical, and literary analysis)",'

    dossier_block = ""
    if research_dossier:
        dossier_block = f"\n\n{research_dossier}\n"

    return f"""You are an expert literary scholar, musicologist, and translator specializing in {language} lyrics and cultural history.
Translate and analyze the lyrics line by line into valid JSON. Do not output conversational preamble or thought.

METADATA:
- Song Title: {song_title if song_title else '(Infer from lyrics)'}
- Artist / Band: {artist if artist else '(Infer from lyrics)'}
- Language: {language}

RULES & LINGUISTIC SPECIFICATIONS:
1. If section headers are present in the lyrics, preserve them accurately. If not present, infer clean standard section headers matching {language} (e.g. {section_examples}). DO NOT use Russian labels (like [Куплет] or [Припев]) unless the song is in Russian or Ukrainian.
2. If a line ends with (xN), set "repeatCount": N.
3. For each line, return:
   - "ru": Original lyric line in {language}.
   - "rom": Romanized transliteration / pronunciation guide (Romaji for Japanese, Pinyin for Chinese, Hangul romanization for Korean, or stressed accents for European languages).
   - "wfw": Word-by-word list of [original word, English gloss, morphology / part of speech (e.g. "verb past 1sg", "noun dat", "adj", "particle"), lemma (dictionary base form)] e.g. [["word", "gloss", "grammar/pos", "lemma"]].
   - "translation": Natural, fluent poetic English translation.
   - "note": Idiom, poetic nuances, double meanings, metaphors, or empty string.
   - "isChorus": boolean.
   - "repeatCount": integer (1 by default).
4. "grammarNotes": Provide 2 to 5 key grammatical/morphological features observed in the lyrics (e.g. case endings, verb aspect, mood, particles, honorifics).
{cultural_rule}{dossier_block}
LYRICS:
{lyrics}

OUTPUT STRICTLY VALID JSON:
{{
  "songTitle": {{ "orig": "{song_title}", "en": "string", "rom": "string" }},
  "artist": {{ "orig": "{artist}", "en": "string" }},
  "language": "{language}",
  {cultural_schema_field}
  "grammarNotes": [
    {{ "feature": "string (e.g. Dative suffix / Subjunctive mood / Topic particle)", "usage": "string", "example": "string" }}
  ],
  "sections": [
    {{
      "sectionType": "verse | chorus | bridge | intro | outro | prechorus",
      "sectionLabel": "string",
      "isChorus": false,
      "lines": [
        {{
          "ru": "string",
          "rom": "string",
          "wfw": [["string", "string", "string", "string"]],
          "translation": "string",
          "note": "string",
          "isChorus": false,
          "repeatCount": 1
        }}
      ]
    }}
  ]
}}
"""
