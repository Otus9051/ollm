# 🪶 OLLM — Otus' Languages Learned from Music
### *Literary Lyric Translation, Universal Linguistic Morphology, Scholarly Cultural Grounding, and Neural Audio Studio*

A full-stack, multi-provider web application and language learning studio designed for deep, scholarly deconstruction of world song lyrics. Translates lyrics line-by-line into natural, poetic English alongside word-for-word morphology, romanized phonetics, grammatical case glossaries, interactive flashcards, Wiktionary lookup, and multi-source cultural research grounding.
---
This is mainly an app that I made to help myself learn languages from the songs I love, most of the functionality is tailored towards Russian, however, all other languages provided have been tested and they work atleast for the core translation functionality.

Poems from different languages also work great.

Note: This app has been purely vibecoded and comes with no guarantee of functionality, or non-functionality. PRs are welcome, however.
---

## 🌟 Key Features

### 1. 🪶 Real-Time Streaming & Live Manuscript Terminal
- **Instant Token Streaming**: Streams line-by-line JSON translations via Server-Sent Events (SSE) in real time.
- **Visual Reasoning Detector**: Automatically identifies when reasoning models are in the `<think>` analysis phase vs. drafting final JSON tokens.
- **Cancelable SSE Stream**: Abort ongoing translation requests instantly with a single click.

### 2. 🏛️ Multi-Source Cultural & Historical Grounding
- **3-Toggle Strategy**:
  - **`🏛️ Cultural Context` (Master)**: Enables or completely bypasses cultural and historical context generation.
  - **`📖 Wikipedia Grounding`**: Queries multilingual Wikipedia REST APIs (`ru`, `tr`, `ja`, `es`, `fr`, `de`, `uk`, `en`) with zero API keys and sub-50ms latency.
  - **`🦆 DuckDuckGo Search`**: Scours the open web via `ddgs` for indie band histories, album reviews, and song discussions.
- **Music Domain Ontology & Entity Disambiguation**:
  - Automatically filters out name collisions (e.g. distinguishing the band *Перемотка* from cassette mechanisms, or *Кино* from cinema).
  - Supplies candidate research dossiers to the AI with semantic cross-referencing against the pasted lyrics.

### 3. 🔍 Universal 4-Tuple Morphology & Grammar Engine
- **4-Tuple Structure**: Every word is annotated with `[Original Word, English Gloss, Grammar/POS, Base Lemma]`.
- **Hybrid Local + LLM Linguistics**:
  - **Russian**: Uses `pymorphy3` for local morphological parsing, case tag decomposition, and base lemma normalization.
  - **World Languages** (*Turkish, Japanese, Spanish, French, German, Ukrainian, etc.*): Extracts universal POS tags, case markers, verbal aspect, and base dictionary forms. [Note: Japanese word detection is a bit broken, this is possibly due to the way japanese tokens are handled within the AI]
- **Dynamic Case & Grammar Glossary**: Automatically groups and explains case suffixes, verb moods, and syntactic particles.

### 4. 📖 Offline & Non-AI Wiktionary Word Inspector
- Click any word token in the breakdown to open the **Word Inspector Modal**.
- Displays native morphological breakdown and live dictionary definitions from Wiktionary's REST API.
- Fully non-AI, zero-hallucination dictionary lookup.

### 5. 🎙️ Multi-Language Neural Audio Studio
- **Edge Neural TTS Engine**: High-fidelity, human-like neural pronunciation for Russian (`ru-RU-SvetlanaNeural`, `ru-RU-DmitryNeural`), Turkish (`tr-TR-EmelNeural`, `tr-TR-AhmetNeural`), Japanese, Spanish, French, German, Italian, Korean, Chinese, Swedish, Polish, Arabic, and Ukrainian.
- **Line & Word-Level Pronunciation**: Listen to full lines with stress accents or individual words inside the Word Inspector.
- **gTTS Fallback**: Automatic fail-safe audio generation if Edge TTS is unavailable.

### 6. ⚡ Repeat Compression & Token Optimization
- **Intelligent Deduplication**: Automatically detects consecutive repeating lines (e.g. 4 identical chorus lines) and compresses them into `(x4)`.
- Reconstructs repeated lines during rendering, reducing API token usage and streaming latency by up to **40%**.
- Includes a live **Total Token Counter** and deduplication badge in the top header.

### 7. 🤖 Multi-Provider & Custom Model Support
- **Google Gemini**: Gemini 3.5 Flash Lite (*Default, lightning-fast, recommended*), Gemini 3.1 Flash Lite, Gemini 3.7 Flash, Gemini 3 Flash Preview.
- **Groq**: Llama 3.3 70B Versatile, Llama 3.1 8B Instant.
- **🦙 Ollama & LocalAI Support**: Direct plug-and-play with local Ollama (`http://localhost:11434/v1`, e.g. `llama3.2`, `qwen2.5:14b`, `deepseek-r1:8b`) or LM Studio (`http://localhost:1234/v1`).
- **⚙️ Custom OpenAI-Compatible Endpoints**: Connect to any custom Base URL (e.g. DeepSeek API, Together AI, vLLM, or proprietary enterprise endpoints) with optional API key authentication and live connection testing.
- **🌐 OpenRouter Model Identifiers**: Enter any model string (e.g. `anthropic/claude-3.5-sonnet`, `mistralai/mistral-large-2407`, `openai/gpt-4o-mini`).

Note: Gemini 3.5 Flash Lite seemed to be one of the only models that have worked perfectly. Nemotron with OpenRouter Free hits token limits while thinking, Groq always hits token limits on free (8000 tokens simply is not enough for longer songs). Ollama/Local AI/custom OpenAI-compatible endpoints have not been tested so don't rely on them. I would personally recommend Gemini 3.5 Flash Lite.

### 8. 💾 Scholarly Export Suite
- **Standalone Interactive HTML**: Export self-contained, publication-ready HTML files styled after scholarly lyric editions.
- **Copy Markdown**: One-click copy formatted Markdown with complete tables, lemmas, and cultural notes.
- **Anki CSV Export**: Export vocabulary and key terms directly into flashcard decks with lemmas, definitions, and POS tags.

---

## 🏗️ Architecture & Project Structure

```
translate/
├── app.py                  # Lightweight application factory & entrypoint
├── config.py               # Centralized configuration, environment variables, & constants
├── server.py               # Production WSGI runners (Waitress & Gunicorn) & CLI argument dispatcher
├── services/
│   ├── search.py           # Multi-source grounding engine (Wikipedia + DuckDuckGo)
│   ├── morphology.py       # pymorphy3 morphology, repeat compression, & case glossaries
│   ├── prompts.py          # Multilingual system prompt templates & section builders
│   ├── providers.py        # LLM streaming clients (Gemini, Groq, OpenRouter, Custom/Ollama)
│   ├── tts.py              # Neural audio studio (Edge TTS & gTTS) with caching
│   ├── dictionary.py       # Wiktionary academic word inspector service
│   └── exporter.py         # Standalone publication-ready HTML export generator
├── routes/
│   ├── main.py             # Index and health check endpoints
│   ├── models.py           # Dynamic model catalog endpoint
│   ├── translate.py        # SSE streaming translation & provider testing endpoints
│   ├── tts.py              # Neural audio streaming endpoint
│   ├── dictionary.py       # Word inspector dictionary endpoint
│   └── export.py           # HTML export endpoint
├── templates/
│   └── index.html          # Web interface, workbench, tabs, and modals
├── static/
│   ├── css/
│   │   └── style.css       # Academic typography, theme variables, and responsive layout
│   └── js/
│       └── app.js          # SSE client, Word Inspector, audio player, and state management
├── requirements.txt        # Python dependencies
└── .env                    # API keys configuration (GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY)
```

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+
- Virtual environment (recommended)

### 2. Installation
```bash
git clone <repo-url>
cd translate
pip install -r requirements.txt
```

### 3. Configure API Keys
Create a `.env` file in the root directory:
```env
GEMINI_API_KEY=your_gemini_api_key_here
GROQ_API_KEY=your_groq_api_key_here
OPENROUTER_API_KEY=your_openrouter_api_key_here
```
*(At least one API key is required. `GEMINI_API_KEY` is used by default for Gemini 3.5 Flash Lite).*

### 4. Run Application

#### Development Mode (Flask Dev Server with Live Reload)
```bash
python3 app.py
```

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
gunicorn -w 4 --threads 4 -b 0.0.0.0:5000 app:app
```

#### View All CLI Options
```bash
python3 app.py --help
```

Open **[http://127.0.0.1:5000](http://127.0.0.1:5000)** in your browser.

---

## 📖 Research Grounding Matrix

| Master Toggle | Wikipedia Toggle | DuckDuckGo Toggle | Active Mode | Description |
| :---: | :---: | :---: | :--- | :--- |
| **ON** | **ON** | **ON** | `⚡ Multi-Source Cross-Validation` | Queries both sources with music ontology checks & semantic cross-referencing. |
| **ON** | **ON** | **OFF** | `📖 Wikipedia Grounding` | Encyclopedic research in target language + English. |
| **ON** | **OFF** | **ON** | `🦆 DuckDuckGo Search` | Web search for reviews, forums, and indie releases. |
| **ON** | **OFF** | **OFF** | `🧠 Pure Parametric AI` | Uses LLM's internal knowledge without external HTTP calls. |
| **OFF** | *Disabled* | *Disabled* | `❌ Context Disabled` | Bypasses research and omits cultural context generation. |