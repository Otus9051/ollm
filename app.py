#!/usr/bin/env python3
"""
OLLM — Otus' Languages Learned from Music
Multi-Provider: Google Gemini, Groq, Ollama, LocalAI, and OpenRouter
pymorphy3 Local Morphology, Wiktionary, & Edge Neural TTS
"""

import os
import re
import io
import json
import asyncio
import urllib.request
import urllib.error
import urllib.parse
import time
from flask import Flask, render_template, request, jsonify, Response, stream_with_context
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder='static', template_folder='templates')

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY')

# Initialize local morphology analyzer
try:
    import pymorphy3
    morph_analyzer = pymorphy3.MorphAnalyzer()
    print("✓ Local pymorphy3 morphology analyzer initialized.")
except Exception as e:
    morph_analyzer = None
    print(f"! pymorphy3 not available ({e}).")

# Initialize Edge Neural TTS and gTTS
try:
    import edge_tts
    has_edge_tts = True
    print("✓ Edge Neural TTS engine ready.")
except Exception as e:
    has_edge_tts = False
    print(f"! edge_tts not available ({e}).")

try:
    from gtts import gTTS
    has_gtts = True
except Exception:
    has_gtts = False

try:
    import json_repair
    has_json_repair = True
    print("✓ json_repair auto-healing parser ready.")
except Exception:
    has_json_repair = False

POS_MAP = {
    'NOUN': 'noun', 'ADJF': 'adj.', 'ADJS': 'adj. (short)', 'COMP': 'comparative',
    'VERB': 'verb', 'INFN': 'infinitive', 'PRTF': 'participle', 'PRTS': 'participle (short)',
    'GRND': 'gerund', 'NUMR': 'numeral', 'ADVB': 'adv.', 'NPRO': 'pronoun',
    'PRED': 'predicative', 'PREP': 'prep.', 'CONJ': 'conj.', 'PRCL': 'particle',
    'INTJ': 'interj.'
}
CASE_MAP = {
    'nomn': 'nom.', 'gent': 'gen.', 'datv': 'dat.', 'accs': 'acc.',
    'ablt': 'instr.', 'loct': 'prep./loc.', 'voct': 'voc.', 'gen2': 'gen.2', 'loc2': 'loc.2'
}
GENDER_MAP = {'masc': 'masc.', 'femn': 'fem.', 'neut': 'neut.'}
NUMBER_MAP = {'sing': 'sg.', 'plur': 'pl.'}
ASPECT_MAP = {'perf': 'pf.', 'impf': 'impf.'}
TENSE_MAP = {'past': 'past', 'pres': 'pres.', 'futr': 'fut.'}

def local_annotate_line(line_text: str):
    """Parses a Russian line locally in <0.001s using pymorphy3."""
    if not morph_analyzer:
        words = line_text.split()
        return [{"orig": w, "lemma": w, "grammar": "word", "trans": w} for w in words]

    words = re.findall(r'[\w\-]+', line_text)
    tokens = []
    for w in words:
        p = morph_analyzer.parse(w)[0]
        tag = p.tag
        parts = []
        if tag.POS in POS_MAP: parts.append(POS_MAP[tag.POS])
        if tag.aspect in ASPECT_MAP: parts.append(ASPECT_MAP[tag.aspect])
        if tag.tense in TENSE_MAP: parts.append(TENSE_MAP[tag.tense])
        if tag.gender in GENDER_MAP: parts.append(GENDER_MAP[tag.gender])
        if tag.number in NUMBER_MAP: parts.append(NUMBER_MAP[tag.number])
        if tag.case in CASE_MAP: parts.append(CASE_MAP[tag.case])

        tokens.append({
            'orig': w,
            'lemma': p.normal_form,
            'grammar': ' '.join(parts) if parts else str(tag),
            'trans': p.normal_form
        })
    return tokens

def normalize_for_repeat(line: str) -> str:
    cleaned = line.strip()
    cleaned = re.sub(r'^[«\"\(]+|[»\"\)]+$', '', cleaned).strip().lower()
    return cleaned

def compress_repeated_lines_and_blocks(lyrics_text: str):
    lines = lyrics_text.splitlines()
    compressed = []
    i = 0
    total_saved = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        
        if not stripped or stripped.startswith('['):
            compressed.append(line)
            i += 1
            continue
        
        norm = normalize_for_repeat(stripped)
        count = 1
        j = i + 1
        while j < len(lines):
            next_line = lines[j].strip()
            if not next_line or next_line.startswith('['):
                break
            if normalize_for_repeat(next_line) == norm:
                count += 1
                j += 1
            else:
                break
        
        if count > 1:
            clean_repr = stripped
            if clean_repr.startswith('(') and clean_repr.endswith(')'):
                clean_repr = clean_repr[1:-1].strip()
            compressed.append(f"{clean_repr} (x{count})")
            total_saved += (count - 1)
            i = j
        else:
            compressed.append(line)
            i += 1
            
    return '\n'.join(compressed), total_saved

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

from search_service import assemble_research_dossier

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

CASE_DESCRIPTIONS = {
    'nomn': ('Nominative (Именительный)', 'Subject of sentence or standalone noun naming the entity'),
    'gent': ('Genitive (Родительный)', 'Indicates possession, quantity, absence (с/без/из/после), or relationship'),
    'datv': ('Dative (Дательный)', 'Recipient of action, indirect object, or necessity/age constructions'),
    'accs': ('Accusative (Винительный)', 'Direct object receiving the verb action without preposition or after в/на with motion'),
    'ablt': ('Instrumental (Творительный)', 'Means or instrument of action (by means of), with preposition с/под/за'),
    'loct': ('Prepositional / Locative (Предложный)', 'Location or subject of speech/thought (in, on, about: в, на, о)')
}

POS_READABLE = {'NOUN': 'noun', 'ADJF': 'adj.', 'VERB': 'verb', 'INFN': 'inf.', 'ADVB': 'adv.', 'PREP': 'prep.'}
CASE_READABLE = {'nomn': 'nom.', 'gent': 'gen.', 'datv': 'dat.', 'accs': 'acc.', 'ablt': 'instr.', 'loct': 'prep./loc.'}

def readable_grammar(tag):
    parts = []
    if tag.POS in POS_READABLE: parts.append(POS_READABLE[tag.POS])
    if tag.case in CASE_READABLE: parts.append(CASE_READABLE[tag.case])
    return ' '.join(parts)

def generate_local_linguistics(result_data: dict, language: str = "Russian"):
    """Generates Case/Grammar Glossary, Key Vocabulary (with English translation), and Flashcards for any language."""
    from collections import Counter, defaultdict
    
    is_russian = language.lower() in ["russian", "ru"]
    
    # 1. Harvest English word glosses & morphology from all WFW tokens
    word_gloss_map = {}
    for section in result_data.get('sections', []):
        for line in section.get('lines', []):
            orig_text = line.get('ru') or line.get('orig') or ''
            if not line.get('translation'):
                line['translation'] = line.get('en') or line.get('natural') or line.get('trans') or ''
            
            existing_wfw = line.get('wfw', [])
            enriched_wfw = []
            if existing_wfw and isinstance(existing_wfw, list):
                for item in existing_wfw:
                    w_orig = ''
                    w_en = ''
                    w_gram = ''
                    w_lemma = ''
                    
                    if isinstance(item, list):
                        w_orig = str(item[0]).strip() if len(item) > 0 else ''
                        w_en = str(item[1]).strip() if len(item) > 1 else ''
                        w_gram = str(item[2]).strip() if len(item) > 2 else ''
                        w_lemma = str(item[3]).strip() if len(item) > 3 else w_orig
                    elif isinstance(item, dict):
                        w_orig = str(item.get('orig', '')).strip()
                        w_en = str(item.get('gloss', '') or item.get('trans', '')).strip()
                        w_gram = str(item.get('grammar', '') or item.get('pos', '')).strip()
                        w_lemma = str(item.get('lemma', '')).strip() or w_orig
                    else:
                        continue
                    
                    if not w_orig:
                        continue
                    
                    if is_russian and morph_analyzer:
                        p = morph_analyzer.parse(w_orig)[0]
                        gtag = readable_grammar(p.tag)
                        gram_final = gtag or w_gram
                        enriched_wfw.append({
                            'orig': w_orig,
                            'trans': f"{w_en} [{gram_final}]" if gram_final else w_en,
                            'gloss': w_en,
                            'lemma': p.normal_form or w_lemma,
                            'grammar': gram_final
                        })
                        word_gloss_map[w_orig.lower()] = w_en
                        word_gloss_map[p.normal_form.lower()] = w_en
                    else:
                        enriched_wfw.append({
                            'orig': w_orig,
                            'trans': f"{w_en} [{w_gram}]" if w_gram else w_en,
                            'gloss': w_en,
                            'lemma': w_lemma or w_orig,
                            'grammar': w_gram
                        })
                        word_gloss_map[w_orig.lower()] = w_en
                        if w_lemma:
                            word_gloss_map[w_lemma.lower()] = w_en
                
                line['wfw'] = enriched_wfw
            elif is_russian and morph_analyzer:
                line['wfw'] = local_annotate_line(orig_text)

    # 2. Extract Key Vocabulary & Flashcards
    if is_russian and morph_analyzer:
        case_examples = defaultdict(list)
        vocab_counts = Counter()
        lemma_info = {}

        for section in result_data.get('sections', []):
            for line in section.get('lines', []):
                orig_text = line.get('ru') or line.get('orig') or ''
                words = re.findall(r'[\w\-]+', orig_text)
                for w in words:
                    if len(w) < 2: continue
                    p = morph_analyzer.parse(w)[0]
                    case = p.tag.case
                    if case in CASE_DESCRIPTIONS:
                        case_examples[case].append(f'{w} (in "{orig_text}")')

                    pos = p.tag.POS
                    if pos in ['NOUN', 'VERB', 'INFN', 'ADJF', 'ADVB']:
                        lemma = p.normal_form
                        vocab_counts[lemma] += 1
                        if lemma not in lemma_info:
                            pos_str = pos.lower() if pos else 'noun'
                            level = 'A2' if len(lemma) < 5 else ('B1' if len(lemma) < 8 else 'B2')
                            if pos in ['ADJF', 'ADVB'] and len(lemma) > 8:
                                level = 'C1'

                            # Get real English gloss from map
                            eng_trans = word_gloss_map.get(lemma.lower()) or word_gloss_map.get(w.lower()) or lemma

                            lemma_info[lemma] = {
                                'word': w,
                                'lemma': lemma,
                                'pos': pos_str,
                                'trans': eng_trans,
                                'level': level,
                                'note': f'{p.tag.gender or ""} {p.tag.aspect or ""}'.strip()
                            }

        # Case Glossary
        local_cases = []
        for case, (case_title, case_desc) in CASE_DESCRIPTIONS.items():
            if case in case_examples:
                local_cases.append({
                    'case': case_title,
                    'usage': case_desc,
                    'example': case_examples[case][0]
                })
        result_data['caseGlossary'] = local_cases

        local_vocab = []
        for lemma, count in vocab_counts.most_common(12):
            if lemma in lemma_info:
                local_vocab.append(lemma_info[lemma])
        result_data['keyVocabulary'] = local_vocab

    else:
        # Universal morphology & vocabulary extraction for any world language
        vocab_items = []
        seen_words = set()
        for section in result_data.get('sections', []):
            for line in section.get('lines', []):
                for item in line.get('wfw', []):
                    if isinstance(item, dict):
                        orig_w = item.get('orig', '').strip()
                        trans_w = item.get('gloss', '').strip() or item.get('trans', '').strip()
                        gram_w = item.get('grammar', '').strip()
                        lemma_w = item.get('lemma', '').strip() or orig_w
                        
                        if orig_w and trans_w and orig_w.lower() not in seen_words and len(orig_w) > 1:
                            seen_words.add(orig_w.lower())
                            vocab_items.append({
                                'word': orig_w,
                                'lemma': lemma_w,
                                'pos': gram_w or f'{language} lyric word',
                                'trans': trans_w,
                                'level': 'A2' if len(orig_w) < 5 else ('B1' if len(orig_w) < 8 else 'B2'),
                                'note': f'{language} ({gram_w})' if gram_w else f'{language} vocabulary'
                            })
        result_data['keyVocabulary'] = vocab_items[:12]

        # Populate Case/Grammar Glossary from grammarNotes
        local_cases = []
        for note in result_data.get('grammarNotes', []):
            if isinstance(note, dict) and (note.get('feature') or note.get('case')):
                local_cases.append({
                    'case': note.get('feature') or note.get('case'),
                    'usage': note.get('usage', ''),
                    'example': note.get('example', '')
                })
        if local_cases:
            result_data['caseGlossary'] = local_cases
        elif not result_data.get('caseGlossary'):
            result_data['caseGlossary'] = []

    # Cultural context fallback
    if not result_data.get('culturalContext'):
        title = result_data.get('songTitle', {}).get('orig', 'Song')
        result_data['culturalContext'] = f"Poetic lyrical composition in {language} exploring thematic expression, imagery, and emotional depth in «{title}»."

    return result_data

def enrich_with_local_morphology(result_data: dict, language: str = "Russian"):
    return generate_local_linguistics(result_data, language)


def is_openrouter_model(model_id: str) -> bool:
    return ':free' in model_id or '/' in model_id and not is_groq_model(model_id)

def is_groq_model(model_id: str) -> bool:
    groq_models = ['qwen/qwen3.6-27b', 'openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'groq/compound', 'groq/compound-mini', 'allam-2-7b']
    return model_id in groq_models or model_id.startswith('groq/')


# =========================================================================
# TTS & CACHING (Multi-Language Studio Voices)
# =========================================================================
TTS_CACHE = {}

LANG_DEFAULT_VOICE = {
    'russian': 'ru-RU-SvetlanaNeural',
    'turkish': 'tr-TR-EmelNeural',
    'ukrainian': 'uk-UA-PolinaNeural',
    'japanese': 'ja-JP-NanamiNeural',
    'spanish': 'es-ES-ElviraNeural',
    'french': 'fr-FR-DeniseNeural',
    'german': 'de-DE-KatjaNeural',
    'italian': 'it-IT-ElsaNeural',
    'korean': 'ko-KR-SunHiNeural',
    'chinese': 'zh-CN-XiaoxiaoNeural',
    'polish': 'pl-PL-ZofiaNeural',
    'portuguese': 'pt-BR-FranciscaNeural',
    'swedish': 'sv-SE-SofieNeural',
    'arabic': 'ar-SA-ZariyahNeural',
    'english': 'en-US-JennyNeural'
}

VALID_VOICES = {
    # Russian
    'ru-RU-SvetlanaNeural': 'ru-RU-SvetlanaNeural',
    'ru-RU-DmitryNeural': 'ru-RU-DmitryNeural',
    'ru-RU-DariyaNeural': 'ru-RU-SvetlanaNeural',
    # Turkish
    'tr-TR-EmelNeural': 'tr-TR-EmelNeural',
    'tr-TR-AhmetNeural': 'tr-TR-AhmetNeural',
    # Japanese
    'ja-JP-NanamiNeural': 'ja-JP-NanamiNeural',
    'ja-JP-KeitaNeural': 'ja-JP-KeitaNeural',
    # Spanish
    'es-ES-ElviraNeural': 'es-ES-ElviraNeural',
    'es-ES-AlvaroNeural': 'es-ES-AlvaroNeural',
    # French
    'fr-FR-DeniseNeural': 'fr-FR-DeniseNeural',
    'fr-FR-HenriNeural': 'fr-FR-HenriNeural',
    # German
    'de-DE-KatjaNeural': 'de-DE-KatjaNeural',
    'de-DE-ConradNeural': 'de-DE-ConradNeural',
    # Italian
    'it-IT-ElsaNeural': 'it-IT-ElsaNeural',
    'it-IT-DiegoNeural': 'it-IT-DiegoNeural',
    # Korean
    'ko-KR-SunHiNeural': 'ko-KR-SunHiNeural',
    'ko-KR-InJoonNeural': 'ko-KR-InJoonNeural',
    # Chinese
    'zh-CN-XiaoxiaoNeural': 'zh-CN-XiaoxiaoNeural',
    'zh-CN-YunjianNeural': 'zh-CN-YunjianNeural',
    # Ukrainian
    'uk-UA-PolinaNeural': 'uk-UA-PolinaNeural',
    'uk-UA-OstapNeural': 'uk-UA-OstapNeural',
    # Polish
    'pl-PL-ZofiaNeural': 'pl-PL-ZofiaNeural',
    'pl-PL-MarekNeural': 'pl-PL-MarekNeural',
    # Swedish
    'sv-SE-SofieNeural': 'sv-SE-SofieNeural',
    'sv-SE-MattiasNeural': 'sv-SE-MattiasNeural',
    # Arabic
    'ar-SA-ZariyahNeural': 'ar-SA-ZariyahNeural',
    'ar-SA-HamedNeural': 'ar-SA-HamedNeural',
    # Portuguese
    'pt-BR-FranciscaNeural': 'pt-BR-FranciscaNeural',
    'pt-PT-RaquelNeural': 'pt-PT-RaquelNeural',
    # English
    'en-US-JennyNeural': 'en-US-JennyNeural',
    'en-US-GuyNeural': 'en-US-GuyNeural'
}

@app.route('/api/tts')
def tts_stream():
    text = request.args.get('text', '').strip()
    lang = request.args.get('lang', 'Russian').strip().lower()
    voice_req = request.args.get('voice', '').strip()
    
    # 1. Resolve language default voice
    default_v = LANG_DEFAULT_VOICE.get(lang, 'ru-RU-SvetlanaNeural')
    for l_key, v_val in LANG_DEFAULT_VOICE.items():
        if l_key in lang:
            default_v = v_val
            break

    # 2. Select requested voice if valid, else default
    voice = VALID_VOICES.get(voice_req, default_v)
    
    if not text:
        return jsonify({"error": "No text provided"}), 400

    cache_key = f"{voice}_{text}"
    if cache_key in TTS_CACHE:
        return Response(TTS_CACHE[cache_key], mimetype="audio/mpeg")

    if has_edge_tts:
        try:
            async def generate_edge():
                communicate = edge_tts.Communicate(text, voice)
                buffer = io.BytesIO()
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        buffer.write(chunk["data"])
                return buffer.getvalue()

            audio_bytes = asyncio.run(generate_edge())
            if audio_bytes and len(audio_bytes) > 200:
                TTS_CACHE[cache_key] = audio_bytes
                return Response(audio_bytes, mimetype="audio/mpeg")
        except Exception as e:
            print(f"! edge-tts fallback ({voice}): {e}")

    if has_gtts:
        try:
            gtts_lang = 'ru'
            if 'turk' in lang: gtts_lang = 'tr'
            elif 'japan' in lang: gtts_lang = 'ja'
            elif 'span' in lang: gtts_lang = 'es'
            elif 'fren' in lang: gtts_lang = 'fr'
            elif 'germ' in lang: gtts_lang = 'de'
            elif 'ital' in lang: gtts_lang = 'it'
            elif 'kore' in lang: gtts_lang = 'ko'
            elif 'chin' in lang: gtts_lang = 'zh-CN'
            elif 'ukra' in lang: gtts_lang = 'uk'
            elif 'swed' in lang: gtts_lang = 'sv'
            elif 'poli' in lang: gtts_lang = 'pl'
            elif 'port' in lang: gtts_lang = 'pt'
            elif 'arab' in lang: gtts_lang = 'ar'
            elif 'engl' in lang: gtts_lang = 'en'
            
            tts_obj = gTTS(text=text, lang=gtts_lang)
            fp = io.BytesIO()
            tts_obj.write_to_fp(fp)
            audio_bytes = fp.getvalue()
            TTS_CACHE[cache_key] = audio_bytes
            return Response(audio_bytes, mimetype="audio/mpeg")
        except Exception as e:
            print(f"! gTTS error: {e}")

    return jsonify({"error": "TTS synthesis failed"}), 500


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/health')
def health():
    return jsonify({
        "status": "ok",
        "hasOpenRouterKey": bool(OPENROUTER_API_KEY),
        "hasGroqKey": bool(GROQ_API_KEY),
        "hasGeminiKey": bool(GEMINI_API_KEY),
        "hasEdgeTTS": has_edge_tts,
        "hasPymorphy": bool(morph_analyzer)
    })


@app.route('/api/models')
def dynamic_models():
    """Dynamically queries active models from OpenRouter (Free), Groq, and Gemini."""
    models_list = []

    # 1. OpenRouter Free Models
    if OPENROUTER_API_KEY:
        try:
            url = 'https://openrouter.ai/api/v1/models'
            req = urllib.request.Request(
                url,
                headers={
                    'Authorization': f'Bearer {OPENROUTER_API_KEY}',
                    'HTTP-Referer': 'http://127.0.0.1:5000',
                    'X-Title': "OLLM — Otus' Languages Learned from Music"
                }
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                for m in data.get('data', []):
                    m_id = m.get('id', '')
                    m_name = m.get('name', m_id)
                    if ':free' in m_id:
                        models_list.append({
                            "id": m_id,
                            "name": f"Free: {m_name}",
                            "provider": "OpenRouter Free",
                            "desc": "100% Free / Zero Token Billing"
                        })
        except Exception as e:
            print(f"! OpenRouter models error: {e}")
            # Reliable defaults
            models_list.extend([
                {"id": "google/gemma-4-31b-it:free", "name": "Free: Google Gemma 4 31B", "provider": "OpenRouter Free", "desc": "Free High Quality"},
                {"id": "nvidia/nemotron-3-super-120b-a12b:free", "name": "Free: NVIDIA Nemotron Super 120B", "provider": "OpenRouter Free", "desc": "Free 120B Model"},
                {"id": "nvidia/nemotron-3.5-lightning:free", "name": "Free: NVIDIA Nemotron 3.5 Lightning", "provider": "OpenRouter Free", "desc": "Free Fast Inference"}
            ])

    # 2. Groq Models
    if GROQ_API_KEY:
        models_list.extend([
            {"id": "qwen/qwen3.6-27b", "name": "Groq: Qwen 3.6 27B", "provider": "Groq", "desc": "Fast Multilingual Inference"},
            {"id": "openai/gpt-oss-120b", "name": "Groq: GPT-OSS 120B", "provider": "Groq", "desc": "Deep Reasoning (Watch TPM)"},
            {"id": "openai/gpt-oss-20b", "name": "Groq: GPT-OSS 20B", "provider": "Groq", "desc": "Fast & Lightweight"},
            {"id": "groq/compound", "name": "Groq: Compound", "provider": "Groq", "desc": "Groq Router Model"}
        ])

    # 3. Gemini Models
    if GEMINI_API_KEY:
        models_list.extend([
            {"id": "gemini-3.5-flash-lite", "name": "Gemini 3.5 Flash Lite (Fast & Efficient)", "provider": "Google Gemini", "desc": "Ultra-fast ~2s latency with high rate limits"},
            {"id": "gemini-3.1-flash-lite", "name": "Gemini 3.1 Flash Lite", "provider": "Google Gemini", "desc": "High efficiency literary analysis"},
            {"id": "gemini-3.7-flash", "name": "Gemini 3.7 Flash", "provider": "Google Gemini", "desc": "Deepest Linguistics (Thinking model)"},
            {"id": "gemini-3-flash-preview", "name": "Gemini 3 Flash Preview", "provider": "Google Gemini", "desc": "Fast Preview"},
            {"id": "gemini-3.5-flash", "name": "Gemini 3.5 Flash", "provider": "Google Gemini", "desc": "Standard Flash"}
        ])

    return jsonify({"models": models_list})


LANG_CODE_MAP = {
    'russian': 'ru', 'ru': 'ru',
    'turkish': 'tr', 'tr': 'tr',
    'japanese': 'ja', 'ja': 'ja',
    'spanish': 'es', 'es': 'es',
    'french': 'fr', 'fr': 'fr',
    'german': 'de', 'de': 'de',
    'italian': 'it', 'it': 'it',
    'korean': 'ko', 'ko': 'ko',
    'chinese': 'zh', 'zh': 'zh',
    'ukrainian': 'uk', 'uk': 'uk',
    'polish': 'pl', 'pl': 'pl',
    'swedish': 'sv', 'sv': 'sv',
    'arabic': 'ar', 'ar': 'ar',
    'portuguese': 'pt', 'pt': 'pt',
    'english': 'en', 'en': 'en'
}

@app.route('/api/dictionary')
def dictionary_lookup():
    word = request.args.get('word', '').strip()
    lang_param = request.args.get('lang', 'ru').strip().lower()
    
    if not word:
        return jsonify({"entries": []})

    # Resolve language code (e.g. 'turkish' -> 'tr')
    target_code = LANG_CODE_MAP.get(lang_param, 'ru')
    for l_name, l_code in LANG_CODE_MAP.items():
        if l_name in lang_param:
            target_code = l_code
            break

    clean_word = re.sub(r'[^\w\-]', '', word)
    
    def fetch_wiktionary_json(query_str):
        encoded = urllib.parse.quote(query_str)
        url = f"https://en.wiktionary.org/api/rest_v1/page/definition/{encoded}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "OLLM/1.0 (Otus' Languages Learned from Music language study tool)"}
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return json.loads(resp.read().decode('utf-8'))

    data = None
    # 1. Try exact word, then lowercased word
    for candidate in [clean_word, clean_word.lower()]:
        if not candidate: continue
        try:
            data = fetch_wiktionary_json(candidate)
            if data:
                break
        except urllib.error.HTTPError:
            continue
        except Exception as e:
            print(f"! Wiktionary error for {candidate}: {e}")
            continue

    if not data:
        return jsonify({"word": clean_word, "entries": [], "info": f"No Wiktionary entry found for «{clean_word}»."})

    results = []
    # Priority: target language first, then other languages in response
    keys_to_check = []
    if target_code in data:
        keys_to_check.append(target_code)
    for k in data.keys():
        if k not in keys_to_check:
            keys_to_check.append(k)

    for k in keys_to_check:
        for section in data.get(k, []):
            pos = section.get('partOfSpeech', 'Definition')
            for def_item in section.get('definitions', []):
                raw_def = def_item.get('definition', '')
                clean_def = re.sub(r'<[^>]+>', '', raw_def).strip()
                clean_def = re.sub(r'\s+', ' ', clean_def)
                if clean_def:
                    results.append({
                        "pos": f"{pos} ({k.upper()})" if k != target_code else pos,
                        "definition": clean_def
                    })

    return jsonify({"word": clean_word, "entries": results[:8], "source": "Wiktionary Academic"})


@app.route('/api/test-provider', methods=['POST'])
def test_provider():
    """Test connection to a custom OpenAI-compatible or Ollama provider."""
    req_data = request.get_json() or {}
    endpoint = req_data.get('endpoint', '').strip()
    api_key = req_data.get('apiKey', '').strip()
    model_name = req_data.get('model', 'llama3').strip()

    if not endpoint:
        return jsonify({"success": False, "message": "Please specify a Base URL or endpoint."}), 400

    target_url = endpoint
    if not target_url.endswith('/chat/completions') and not target_url.endswith('/models'):
        base = target_url.rstrip('/')
        if not base.endswith('/v1'):
            base += '/v1'
        target_url = f"{base}/chat/completions"

    headers = {'Content-Type': 'application/json', 'User-Agent': 'OLLM/1.0 (Otus Languages Learned from Music)'}
    if api_key:
        headers['Authorization'] = f"Bearer {api_key}"

    test_payload = {
        "model": model_name or "llama3",
        "messages": [{"role": "user", "content": "Ping test: Reply with 'OK'"}],
        "max_tokens": 5
    }
    try:
        req = urllib.request.Request(
            target_url,
            data=json.dumps(test_payload).encode('utf-8'),
            headers=headers
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return jsonify({
                "success": True,
                "message": f"Successfully connected to {target_url}!",
                "response": data
            })
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        return jsonify({"success": False, "message": f"HTTP Error {e.code}: {err_body}"}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Connection failed: {str(e)}"}), 500


@app.route('/api/translate-stream', methods=['POST'])
def translate_stream():
    """Unified SSE streaming translation endpoint for Custom Providers, Ollama, OpenRouter, Groq, and Gemini."""
    req_data = request.get_json() or {}
    lyrics = req_data.get('lyrics', '').strip()
    song_title = req_data.get('songTitle', '').strip()
    artist = req_data.get('artist', '').strip()
    language = req_data.get('language', 'Russian').strip()
    model = req_data.get('model', 'gemini-3.5-flash-lite').strip()

    if not lyrics:
        return jsonify({"error": "Please provide lyrics."}), 400

    # 1. Local Pre-Processing: Compression
    disable_compression = req_data.get('disableCompression', False)
    if disable_compression:
        compressed_lyrics, lines_saved = lyrics, 0
    else:
        compressed_lyrics, lines_saved = compress_repeated_lines_and_blocks(lyrics)

    enable_context = req_data.get('enableCulturalContext', True)
    use_wiki = req_data.get('useWikipedia', True)
    use_ddg = req_data.get('useDdg', True)

    custom_endpoint = req_data.get('customEndpoint', '').strip()
    custom_api_key = req_data.get('customApiKey', '').strip()
    custom_model = req_data.get('customModel', '').strip()

    is_custom_provider = bool(custom_endpoint) or model in ['ollama_local', 'lmstudio_local', 'custom_endpoint']

    def generate_events():
        # Research Grounding Phase
        research_dossier = ""
        if enable_context:
            if use_wiki or use_ddg:
                sources_str = "Wikipedia & DuckDuckGo" if (use_wiki and use_ddg) else ("Wikipedia" if use_wiki else "DuckDuckGo")
                yield f"data: {json.dumps({'type': 'status', 'message': f'Researching historical & cultural background on {sources_str}...' })}\n\n"
                try:
                    research_dossier = assemble_research_dossier(artist, song_title, lyrics, language, use_wiki=use_wiki, use_ddg=use_ddg)
                except Exception as r_err:
                    print(f"! Research dossier error: {r_err}")
            else:
                yield f"data: {json.dumps({'type': 'status', 'message': 'Synthesizing cultural context with deep parametric AI knowledge...' })}\n\n"
        else:
            yield f"data: {json.dumps({'type': 'status', 'message': 'Cultural context generation disabled by user.' })}\n\n"

        prompt = build_lean_prompt(
            compressed_lyrics,
            song_title,
            artist,
            language,
            research_dossier=research_dossier,
            enable_cultural_context=enable_context
        )

        model_display = custom_model if (is_custom_provider and custom_model) else model
        msg = f'Calling {model_display}...' if disable_compression else f'Deduplication: saved {lines_saved} duplicate lines. Calling {model_display}...'
        yield f"data: {json.dumps({'type': 'status', 'message': msg})}\n\n"

        full_text = ""
        success = False

        # 0. CUSTOM / OLLAMA / LOCALAI / LM STUDIO PROVIDER
        if is_custom_provider:
            endpoint = custom_endpoint
            c_model = custom_model
            if model == 'ollama_local':
                endpoint = endpoint or 'http://localhost:11434/v1'
                c_model = c_model or 'llama3.2'
            elif model == 'lmstudio_local':
                endpoint = endpoint or 'http://localhost:1234/v1'
                c_model = c_model or 'local-model'

            target_url = endpoint
            if not target_url.endswith('/chat/completions'):
                base = target_url.rstrip('/')
                if not base.endswith('/v1'):
                    base += '/v1'
                target_url = f"{base}/chat/completions"

            headers = {
                'Content-Type': 'application/json',
                'User-Agent': "OLLM/1.0 (Otus' Languages Learned from Music)"
            }
            if custom_api_key:
                headers['Authorization'] = f"Bearer {custom_api_key}"

            c_payload = {
                "model": c_model or "llama3.2",
                "messages": [
                    {"role": "system", "content": "You are a pure JSON API backend for linguistics translation. Your response MUST begin immediately with the character \"{\" and contain only valid JSON. Do not output any conversational monologue, markdown backticks, or preamble."},
                    {"role": "user", "content": prompt}
                ],
                "stream": True,
                "temperature": 0.1
            }

            req = urllib.request.Request(
                target_url,
                data=json.dumps(c_payload).encode('utf-8'),
                headers=headers
            )
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    for line_bytes in resp:
                        line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                        if line_str.startswith('data:') and not line_str.endswith('[DONE]'):
                            chunk_data = json.loads(line_str[5:].strip())
                            delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                            content_piece = delta.get('content', '')
                            if content_piece:
                                full_text += content_piece
                                yield f"data: {json.dumps({'type': 'chunk', 'text': content_piece})}\n\n"
                    success = True
            except urllib.error.HTTPError as e:
                err_body = e.read().decode('utf-8', errors='ignore')
                yield f"data: {json.dumps({'type': 'error', 'message': f'Custom Provider HTTP {e.code}: {err_body}'})}\n\n"
                return
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': f'Custom Provider connection error ({target_url}): {str(e)}'})}\n\n"
                return

        # 1. OPENROUTER PROVIDER (Free Models)
        elif (is_openrouter_model(model) or (not GEMINI_API_KEY and not GROQ_API_KEY and OPENROUTER_API_KEY)) and OPENROUTER_API_KEY:
            or_url = 'https://openrouter.ai/api/v1/chat/completions'
            or_payload = {
                "model": model if is_openrouter_model(model) else "nvidia/nemotron-3-super-120b-a12b:free",
                "messages": [
                    {"role": "system", "content": "You are a pure JSON API backend for linguistics translation. Your response MUST begin immediately with the character \"{\" and contain only valid JSON. Do not output any conversational monologue, markdown backticks, or preamble."},
                    {"role": "user", "content": prompt}
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
                "max_tokens": 4000,
                "stream": True
            }
            req = urllib.request.Request(
                or_url,
                data=json.dumps(or_payload).encode('utf-8'),
                headers={
                    'Authorization': f'Bearer {OPENROUTER_API_KEY}',
                    'Content-Type': 'application/json',
                    'HTTP-Referer': 'http://127.0.0.1:5000',
                    'X-Title': "OLLM — Otus' Languages Learned from Music"
                }
            )
            try:
                with urllib.request.urlopen(req, timeout=75) as resp:
                    for line_bytes in resp:
                        line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                        if line_str.startswith('data:') and not line_str.endswith('[DONE]'):
                            chunk_data = json.loads(line_str[5:].strip())
                            delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                            content_piece = delta.get('content', '')
                            if content_piece:
                                full_text += content_piece
                                yield f"data: {json.dumps({'type': 'chunk', 'text': content_piece})}\n\n"
                    success = True
            except urllib.error.HTTPError as e:
                err_body = e.read().decode('utf-8', errors='ignore')
                yield f"data: {json.dumps({'type': 'error', 'message': f'OpenRouter HTTP {e.code}: {err_body}'})}\n\n"
                return
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': f'OpenRouter error: {str(e)}'})}\n\n"
                return

        # 2. GROQ PROVIDER
        elif is_groq_model(model) and GROQ_API_KEY:
            groq_url = 'https://api.groq.com/openai/v1/chat/completions'
            # Safe max_tokens to prevent 413 TPM rate limit
            groq_payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are a master Russian literary translator. Output ONLY a valid JSON object matching the requested schema."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.2,
                "max_tokens": 2500,
                "stream": True
            }
            req = urllib.request.Request(
                groq_url,
                data=json.dumps(groq_payload).encode('utf-8'),
                headers={
                    'Authorization': f'Bearer {GROQ_API_KEY}',
                    'Content-Type': 'application/json',
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                }
            )
            try:
                with urllib.request.urlopen(req, timeout=70) as resp:
                    for line_bytes in resp:
                        line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                        if line_str.startswith('data:') and not line_str.endswith('[DONE]'):
                            chunk_data = json.loads(line_str[5:].strip())
                            delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                            content_piece = delta.get('content', '')
                            if content_piece:
                                full_text += content_piece
                                yield f"data: {json.dumps({'type': 'chunk', 'text': content_piece})}\n\n"
                    success = True
            except urllib.error.HTTPError as e:
                err_body = e.read().decode('utf-8', errors='ignore')
                yield f"data: {json.dumps({'type': 'error', 'message': f'Groq HTTP {e.code}: {err_body}'})}\n\n"
                return
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': f'Groq error: {str(e)}'})}\n\n"
                return

        # 3. GEMINI PROVIDER
        else:
            if not GEMINI_API_KEY:
                yield f"data: {json.dumps({'type': 'error', 'message': 'GEMINI_API_KEY is not set in environment or .env file.'})}\n\n"
                return

            gemini_models = [model, 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3-flash-preview', 'gemini-3.7-flash']
            seen = set()
            chosen_gemini = [m for m in gemini_models if not (m in seen or seen.add(m))]
            last_gemini_error = ""

            for current_model in chosen_gemini:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{current_model}:streamGenerateContent?alt=sse&key={GEMINI_API_KEY}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}
                }

                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode('utf-8'),
                    headers={"Content-Type": "application/json"}
                )
                try:
                    with urllib.request.urlopen(req, timeout=80) as resp:
                        for line_bytes in resp:
                            line_str = line_bytes.decode('utf-8', errors='ignore').strip()
                            if line_str.startswith('data:'):
                                data_chunk = json.loads(line_str[5:].strip())
                                candidates = data_chunk.get('candidates', [])
                                if candidates:
                                    text_part = candidates[0].get('content', {}).get('parts', [{}])[0].get('text', '')
                                    if text_part:
                                        full_text += text_part
                                        yield f"data: {json.dumps({'type': 'chunk', 'text': text_part})}\n\n"
                        success = True
                        break
                except urllib.error.HTTPError as he:
                    err_body = he.read().decode('utf-8', errors='ignore')
                    last_gemini_error = f"{current_model} (HTTP {he.code}): {err_body}"
                    yield f"data: {json.dumps({'type': 'status', 'message': f'Fallback from {current_model} (HTTP {he.code})...'})}\n\n"
                    continue
                except Exception as loop_e:
                    last_gemini_error = f"{current_model} error: {loop_e}"
                    yield f"data: {json.dumps({'type': 'status', 'message': f'Fallback to next model ({loop_e})...'})}\n\n"
                    continue

        if success and full_text:
            try:
                # 1. Clean think tags
                cleaned = re.sub(r'<think>.*?</think>', '', full_text, flags=re.DOTALL).strip()
                
                # 2. Extract JSON bounds
                first_brace = cleaned.find('{')
                last_brace = cleaned.rfind('}')
                if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
                    json_str = cleaned[first_brace:last_brace+1]
                else:
                    json_str = cleaned
                
                # 3. Parse JSON with multi-layered auto-healing repair
                parsed = None
                try:
                    parsed = json.loads(json_str)
                except Exception:
                    if has_json_repair:
                        try:
                            parsed = json_repair.loads(json_str)
                        except Exception as jr_err:
                            print(f"! json_repair failed: {jr_err}")
                    
                    if not parsed and first_brace != -1:
                        repaired = cleaned[first_brace:]
                        # Quote raw unquoted words in arrays e.g. ["a", "b", c] -> ["a", "b", "c"]
                        repaired = re.sub(r'([,\[]\s*)([a-zA-Zа-яА-ЯёЁ\u00C0-\u024F\u0400-\u04FF\u3040-\u30FF\u4E00-\u9FFF\w\-]+)(\s*[,\]])', r'\1"\2"\3', repaired)
                        open_curly = repaired.count('{') - repaired.count('}')
                        open_sq = repaired.count('[') - repaired.count(']')
                        repaired += (']' * max(0, open_sq)) + ('}' * max(0, open_curly))
                        parsed = json.loads(repaired)

                if not parsed or not isinstance(parsed, dict):
                    raise ValueError("Failed to parse valid JSON dictionary from model output.")

                parsed['_linesSaved'] = lines_saved
                if song_title: parsed.setdefault('songTitle', {})['orig'] = song_title
                if artist: parsed.setdefault('artist', {})['orig'] = artist
                
                # Local Morphology & Grammar Enrichment
                yield f"data: {json.dumps({'type': 'status', 'message': 'Annotating local morphology & case glossary with pymorphy3...'})}\n\n"
                enriched = enrich_with_local_morphology(parsed, language)
                
                yield f"data: {json.dumps({'type': 'complete', 'data': enriched})}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': f'JSON parsing error: {e}', 'raw': full_text[:400]})}\n\n"
        else:
            err_msg = last_gemini_error if last_gemini_error else "Failed to stream response from model. Please verify API keys or select another model."
            yield f"data: {json.dumps({'type': 'error', 'message': err_msg})}\n\n"

    return Response(stream_with_context(generate_events()), mimetype='text/event-stream')


@app.route('/api/export-html', methods=['POST'])
def export_html():
    req_data = request.get_json() or {}
    title_orig = req_data.get('songTitle', {}).get('orig', 'Lyric Breakdown')
    title_en = req_data.get('songTitle', {}).get('en', '')
    artist_orig = req_data.get('artist', {}).get('orig', '')
    sections = req_data.get('sections', [])
    case_glossary = req_data.get('caseGlossary', [])
    cultural_context = req_data.get('culturalContext', '')
    theme = req_data.get('theme', 'dark')

    full_title = f"{title_orig}" + (f" — «{title_en}»" if title_en else "")
    sub_title = f"{artist_orig} // line-by-line translation breakdown // original → romanized → word-for-word → natural" if artist_orig else "line-by-line translation breakdown // original → romanized → word-for-word → natural"

    sections_html = []
    for sec in sections:
        sec_label = sec.get('sectionLabel', 'Section')
        is_chorus_sec = sec.get('sectionType') == 'chorus' or sec.get('isChorus', False) or re.search(r'припев|chorus', sec_label, re.I)
        sec_class = "section-label chorus" if is_chorus_sec else "section-label"
        
        lines_html = []
        for line in sec.get('lines', []):
            orig_text = line.get('ru', '') or line.get('orig', '')
            rom_text = line.get('rom', '')
            trans_text = line.get('translation', '')
            note_text = line.get('note', '')
            rep_count = line.get('repeatCount', 1)
            is_chorus_line = line.get('isChorus', False) or is_chorus_sec
            line_class = "line-block chorus-line" if is_chorus_line else "line-block"

            rep_badge = f'<span style="background:rgba(201,169,110,0.18); color:#c9a96e; font-family:monospace; font-size:0.75rem; padding:1px 5px; border-radius:3px; margin-left:6px;">×{rep_count}</span>' if rep_count and rep_count > 1 else ''

            wfw_pairs = []
            for token in line.get('wfw', []):
                tok_orig = token.get('orig', '')
                tok_trans = token.get('grammar', '') or token.get('trans', '')
                wfw_pairs.append(f'<span class="word-pair"><span class="orig">{tok_orig}</span> {tok_trans}</span>')

            wfw_html = "\n    ".join(wfw_pairs)
            note_html = f'\n  <div class="note">// {note_text}</div>' if note_text else ''

            lines_html.append(f"""<div class="{line_class}">
  <div class="ru">{orig_text}{rep_badge}</div>
  <div class="rom">{rom_text}</div>
  <div class="wfw">
    {wfw_html}
  </div>
  <div class="translation">{trans_text}</div>{note_html}
</div>""")

        sections_html.append(f"""<div class="{sec_class}">{sec_label}</div>\n""" + "\n\n".join(lines_html))

    all_sections = "\n\n".join(sections_html)

    glossary_lines = []
    for item in case_glossary:
        c_name = item.get('case', '')
        c_usage = item.get('usage', '')
        c_ex = item.get('example', '')
        glossary_lines.append(f"<p>// <strong>{c_name}</strong> = {c_usage}" + (f" (e.g. {c_ex})" if c_ex else "") + "</p>")

    if cultural_context:
        glossary_lines.insert(0, f"<p class='context-p'><strong>// Cultural & Poetic Context:</strong> {cultural_context}</p>")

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

    standalone_html = f"""<!DOCTYPE html>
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

{all_sections}

<footer>
  {glossary_html}
</footer>

</body>
</html>
"""
    safe_title = urllib.parse.quote(title_orig.replace(' ', '_'))
    return Response(
        standalone_html,
        mimetype="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=\"breakdown.html\"; filename*=UTF-8''{safe_title}_breakdown.html"
        }
    )


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"Starting OLLM (Otus' Languages Learned from Music) on http://127.0.0.1:{port}")
    app.run(host='0.0.0.0', port=port, debug=True)
