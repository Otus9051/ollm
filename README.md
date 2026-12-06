# 🪶 OLLM — Otus' Languages Learned from Music
### *Literary Lyric Translation, Universal Linguistic Morphology, Scholarly Cultural Grounding, and Neural Audio Studio*

### A full-stack, multi-provider web application and language learning studio designed for deep, scholarly deconstruction of world song lyrics. Translates lyrics line-by-line into natural, poetic English alongside word-for-word morphology, romanized phonetics, grammatical case glossaries, interactive flashcards, Wiktionary lookup, and multi-source cultural research grounding.
---
This is mainly an app that I made to help myself learn languages from the songs I love, most of the functionality is tailored towards Russian, however, all other languages provided have been tested and they work atleast for the core translation functionality.

Poems from different languages also work great.

### Note: This app has been purely vibecoded and comes with no guarantee of functionality, or non-functionality. PRs are welcome, however.
---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+
- Virtual environment (recommended)

### 2. Installation
```bash
git clone <repo-url>
cd ollm
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```
Several dependencies are optional and the app falls back gracefully without them: `SudachiPy` / `pykakasi` (Japanese), `pypinyin` (Chinese), `wordfreq` (vocabulary ranking), `ytmusicapi` (finding songs typed in romanized spelling), and `genanki` (Anki decks with audio).

### 3. Configure API Keys
Create a `.env` file in the root directory:
```env
GEMINI_API_KEY=your_gemini_api_key_here
GROQ_API_KEY=your_groq_api_key_here
OPENROUTER_API_KEY=your_openrouter_api_key_here
NVBUILD_API_KEY=your_nvidia_build_api_key_here
# Optional: now-playing source (any one of these)
LISTENBRAINZ_USERNAME=your_listenbrainz_username
LIBREFM_USERNAME=your_librefm_username
LASTFM_API_KEY=your_lastfm_api_key_here
LASTFM_USERNAME=your_lastfm_username
```
*(At least one API key is required. `GEMINI_API_KEY` is used by default for Gemini 3.5 Flash Lite).*

### 4. Run Application

#### Development Mode (Flask Dev Server)
```bash
python3 app.py           # add --debug for live reload
```

The server binds to `127.0.0.1` by default. To reach it from other devices set `OLLM_HOST=0.0.0.0` (or `--host 0.0.0.0`) — anyone who can reach the port can spend your API keys, so only do this on a network you trust. `--debug` is refused on non-loopback hosts.

Open **[http://127.0.0.1:5000](http://127.0.0.1:5000)** in your browser.
---

## 🌟 Key Features

### 1. 🏛️ Multi-Source Cultural & Historical Grounding
- **3-Toggle Strategy**:
  - **`🏛️ Cultural Context` (Master)**: Enables or completely bypasses cultural and historical context generation.
  - **`📖 Wikipedia Grounding`**: Queries multilingual Wikipedia REST APIs (`ru`, `tr`, `ja`, `es`, `fr`, `de`, `uk`, `en`) with zero API keys and sub-50ms latency.
  - **`🦆 DuckDuckGo Search`**: Scours the open web via `ddgs` for indie band histories, album reviews, and song discussions.
- **Music Domain Ontology & Entity Disambiguation**:
  - Automatically filters out name collisions (e.g. distinguishing the band *Перемотка* from cassette mechanisms, or *Кино* from cinema).
  - Supplies candidate research dossiers to the AI with semantic cross-referencing against the pasted lyrics.

### 2. 🔍 Universal 4-Tuple Morphology & Grammar Engine & Audio Feedback
- **4-Tuple Structure**: Every word is annotated with `[Original Word, English Gloss, Grammar/POS, Base Lemma]`.
- **Hybrid Local + LLM Linguistics**:
  - **Russian**: Uses `pymorphy3` for local morphological parsing, case tag decomposition, and base lemma normalization.
  - **World Languages** (*Turkish, Japanese, Spanish, French, German, Ukrainian, etc.*): Extracts universal POS tags, case markers, verbal aspect, and base dictionary forms. [Note: Japanese word detection is a bit broken, this is possibly due to the way japanese tokens are handled within the AI]
- **Dynamic Case & Grammar Glossary**: Automatically groups and explains case suffixes, verb moods, and syntactic particles.
- Click any word token in the breakdown to open the **Word Inspector Modal** to get a morphological breakdown and dictionary definition from Wikitionary
- **Edge Neural TTS Engine**: High-fidelity, human-like neural pronunciation for Russian (`ru-RU-SvetlanaNeural`, `ru-RU-DmitryNeural`), Turkish (`tr-TR-EmelNeural`, `tr-TR-AhmetNeural`), Japanese, Spanish, French, German, Italian, Korean, Chinese, Swedish, Polish, Arabic, and Ukrainian.
- **Line & Word-Level Pronunciation**: Listen to full lines with stress accents or individual words inside the Word Inspector.
- **gTTS Fallback**: Automatic fail-safe audio generation if Edge TTS is unavailable.

### 3. ⚡ Repeat Compression & Token Optimization
- **Line IDs instead of echoes**: Lyrics are numbered server-side and the model answers per line ID, so it never spends output tokens retyping the lyrics.
- **Whole-song deduplication**: Every distinct line is translated once. Consecutive repeats collapse into `×N`, and a chorus sung three times is sent and translated a single time, then rebuilt locally.
- **No paying for discarded work**: For Russian, grammar tags, lemmas, and the case glossary come from `pymorphy3`, so the model is only asked for glosses.
- **Local word splitting**: The server splits each line into words and the model returns an ordered list of glosses instead of echoing every word. A line whose gloss count does not match gets one small automatic repair request.
- **Local romanization where it is reliable**: Japanese romaji (SudachiPy + pykakasi) and Chinese pinyin (pypinyin) are generated locally; Latin-script languages (Spanish, French, German, Italian, Portuguese, Polish, Swedish, Turkish) skip the pronunciation line entirely.
- **Schema-constrained output**: Gemini requests use a `responseSchema` and a capped thinking level (`GEMINI_THINKING_LEVEL`, default `low`).
- **Real token counts**: The header counter shows the provider's reported prompt / output / thinking tokens once a run finishes.
- **Local result cache**: Finished translations are stored in `.cache/translations`; re-running the same song with the same settings costs nothing. Use **Regenerate** to force a fresh run, or set `TRANSLATION_CACHE=0` to disable.

### 4. 🤖 Multi-Provider & Custom Model Support
- **Google Gemini**: Gemini 3.5 Flash Lite (*Default, lightning-fast, recommended*), Gemini 3.1 Flash Lite, Gemini 3.7 Flash, Gemini 3 Flash Preview.
- **Groq, OpenRouter, NVIDIA Build, Local/OpenAI-compatible**: Use basically any model provider you want.

Note: Gemini 3.5 Flash Lite seemed to be one of the only models that have worked perfectly. Nemotron with OpenRouter Free hits token limits while thinking, Groq always hits token limits on free (8000 tokens simply is not enough for longer songs). Ollama/Local AI/custom OpenAI-compatible endpoints have not been tested so don't rely on them. I would personally recommend Gemini 3.5 Flash Lite.

### 5. 💾 Easy Exports
- **Standalone Interactive HTML**: Export self-contained, publication-ready HTML files styled after scholarly lyric editions.
- **Copy Markdown**: One-click copy formatted Markdown with complete tables, lemmas, and cultural notes.
- **Anki Deck Export**: One card per key word, shown in its lyric line with the word blanked out and neural audio of the line on the answer side (`.apkg`; falls back to a tab-separated file without `genanki`).

### 6. 🧭 Workflow Helpers
- **Now playing**: With a scrobbling service configured, the track you are playing (or played last) is filled in on page load and its lyrics are looked up; a **Now playing** button refreshes it. ListenBrainz (`LISTENBRAINZ_USERNAME`) and Libre.fm (`LIBREFM_USERNAME`) are free and need only a username; Last.fm (`LASTFM_API_KEY` + `LASTFM_USERNAME`) currently requires a Pro subscription for API access. Only public listening data is read.
- **Find lyrics**: Looks up the lyrics for the entered title and artist on [LRCLIB](https://lrclib.net) (free, no key), falling back to Better Lyrics (cached songs only unless `BETTERLYRICS_API_KEY` is set).
- **Live rendering**: The lyrics are drawn as soon as the request starts and each line fills in as the model finishes it.
- **Stanza mode**: A toggle that translates each stanza as one passage and explains it (meaning, imagery, idioms, references, phrase notes) instead of glossing word by word. Repeated stanzas are translated once.
- **Language auto-set**: Fetched lyrics switch the language selector to the language they are written in.
- **Song overview**: A short summary of what the song is about and a row of theme tags sit above the lyrics.
- **Search in any spelling**: A title typed in Latin letters (`Krutitsya Zemlya`, `Tada kimi ni hare`) is resolved to its native title and artist through YouTube Music's search (`ytmusicapi`), then looked up; without that package, Russian and Ukrainian titles fall back to a Latin-to-Cyrillic conversion.
- **Saved translations**: Finished translations are kept in the browser and can be reopened or deleted from the History panel.
- **Auto-detect**: With *Other / Auto-detect* selected, the model reports the language and the voice and dictionary follow it.
- **Rarer words first**: Key vocabulary is ranked by real word frequency (`wordfreq`), rarest first.

---

## Screenshots
<img width="940" height="951" alt="image" src="https://github.com/user-attachments/assets/c6bae25c-8c2f-4da1-97fe-91b0fc2602bf" />
<img width="940" height="951" alt="image" src="https://github.com/user-attachments/assets/fef19362-3e10-47f8-b5a3-f270e8adafc6" />
<img width="594" height="410" alt="image" src="https://github.com/user-attachments/assets/c01206b7-6d78-45d5-b5e2-458df3d54fcf" />
<img width="905" height="676" alt="image" src="https://github.com/user-attachments/assets/f9a13d40-06fa-4a0c-8087-a2c6ddfab03b" />
<img width="905" height="804" alt="image" src="https://github.com/user-attachments/assets/1d5f569f-a2e2-4df2-8928-a37598f42bad" />
<img width="905" height="804" alt="image" src="https://github.com/user-attachments/assets/2948582d-f2b6-415d-a12c-4986ca1865c1" />
<img width="905" height="943" alt="image" src="https://github.com/user-attachments/assets/d47987a4-2a73-4609-a070-75be2fece324" />

---

## Advanced Startup

#### Production Mode (Production WSGI Server)
Run using the built-in `--prod` flag (uses **Waitress** by default, multi-threaded & cross-platform):
```bash
python3 app.py --prod
```

Or specify the backend explicitly:
```bash
# Run with Waitress (multi-threaded, recommended for all platforms)
python3 app.py --server waitress --port 5000 --threads 8

# Run with Gunicorn (UNIX/Linux)
python3 app.py --server gunicorn --port 5000 --workers 4 --threads 4

# Or run directly with gunicorn command
gunicorn -w 4 --threads 4 -b 127.0.0.1:5000 app:app
```

#### Tests and Benchmark
```bash
pip install pytest && python3 -m pytest tests
python3 benchmark_models.py --out results.json    # speed, format reliability, and interpretation accuracy per model
python3 benchmark_models.py --rescore results.json --misses   # re-apply the answer key to a saved run, listing failed checks
```

#### View All CLI Options
```bash
python3 app.py --help
```

---

## 🧩 What Runs Locally vs. on the Model

Translation, word glosses, and notes always come from the model. The rest depends on the language:

| Language | Word splitting | Grammar & lemmas | Pronunciation line |
| :--- | :--- | :--- | :--- |
| Russian | Local | Local (`pymorphy3`) | Model (stress marks) |
| Japanese | Local (`SudachiPy`) | Local (`SudachiPy`) | Local (romaji) |
| Chinese | Model | Model | Local (pinyin) |
| Spanish, French, German, Italian, Portuguese, Polish, Swedish, Turkish | Local | Model | None |
| Ukrainian, Korean, Arabic | Local | Model | Model |
| Other | Model | Model | Model |

The local tools are optional: if `SudachiPy`, `pykakasi`, or `pypinyin` is not installed, that language falls back to the model.

---

## 📖 Research Grounding Matrix

| Master Toggle | Wikipedia Toggle | DuckDuckGo Toggle | Active Mode | Description |
| :---: | :---: | :---: | :--- | :--- |
| **ON** | **ON** | **ON** | `⚡ Multi-Source Cross-Validation` | Queries both sources with music ontology checks & semantic cross-referencing. |
| **ON** | **ON** | **OFF** | `📖 Wikipedia Grounding` | Encyclopedic research in target language + English. |
| **ON** | **OFF** | **ON** | `🦆 DuckDuckGo Search` | Web search for reviews, forums, and indie releases. |
| **ON** | **OFF** | **OFF** | `🧠 Pure Parametric AI` | Uses LLM's internal knowledge without external HTTP calls. |
| **OFF** | *Disabled* | *Disabled* | `❌ Context Disabled` | Bypasses research and omits cultural context generation. |

---


## 🏗️ Architecture & Project Structure

```
ollm/
├── app.py                  # Lightweight application factory & entrypoint
├── config.py               # Centralized configuration, environment variables, & constants
├── server.py               # Production WSGI runners (Waitress & Gunicorn) & CLI argument dispatcher
├── services/
│   ├── search.py           # Multi-source grounding engine (Wikipedia + DuckDuckGo)
│   ├── lyrics.py           # Stanza splitting, line IDs, repeat deduplication, & result rehydration
│   ├── cache.py            # On-disk cache of finished translations
│   ├── morphology.py       # pymorphy3 morphology, vocabulary, & case glossaries
│   ├── prompts.py          # Prompt template, Gemini response schema, & section label examples
│   ├── providers.py        # LLM streaming clients (Gemini, Groq, OpenRouter, Custom/Ollama)
│   ├── tts.py              # Neural audio studio (Edge TTS & gTTS) with caching
│   ├── dictionary.py       # Wiktionary academic word inspector service
│   ├── exporter.py         # Standalone publication-ready HTML export generator
│   ├── linguistics.py      # Per-language split of work between local tools and the model
│   ├── lyrics_lookup.py    # Lyrics lookup (LRCLIB, Better Lyrics) with YouTube Music title resolution
│   ├── translit.py         # Latin <-> Cyrillic conversion for lyrics search
│   ├── nowplaying.py       # Now-playing / last-played track from ListenBrainz, Libre.fm, or Last.fm
│   └── anki.py             # Anki deck (.apkg / TSV) export
├── routes/
│   ├── main.py             # Index and health check endpoints
│   ├── models.py           # Dynamic model catalog endpoint
│   ├── translate.py        # SSE streaming translation & provider testing endpoints
│   ├── tts.py              # Neural audio streaming endpoint
│   ├── dictionary.py       # Word inspector dictionary endpoint
│   ├── lyrics.py           # Lyrics lookup and now-playing endpoints
│   └── export.py           # HTML and Anki export endpoints
├── templates/
│   └── index.html          # Web interface, workbench, tabs, and modals
├── static/
│   ├── css/
│   │   └── style.css       # Academic typography, theme variables, and responsive layout
│   └── js/
│       └── app.js          # SSE client, Word Inspector, audio player, and state management
├── tests/                  # pytest suite
├── benchmark_models.py     # Cross-provider benchmark on the real pipeline
├── requirements.txt        # Python dependencies
└── .env                    # API keys configuration (GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, NVBUILD_API_KEY)
```
