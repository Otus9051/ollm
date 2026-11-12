#!/usr/bin/env python3
"""
Model benchmark for OLLM.

Runs sample songs through the real /api/translate-stream pipeline (same prompt,
schema, word alignment, and repair step as the app) for a set of models, and
reports speed, token usage, and how reliably each model follows the format.

Usage:
    python3 benchmark_models.py                      # default model set, all sample songs
    python3 benchmark_models.py --models gemini-3.5-flash-lite openai/gpt-oss-120b
    python3 benchmark_models.py --songs ru --timeout 120 --out results.json

Translation quality is not scored automatically: --out saves every model's
full output so the translations can be compared side by side.
"""

import json
import time
import argparse
import threading

from app import app
from config import GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, NVBUILD_API_KEY

SAMPLE_SONGS = {
    'ru': ('Russian', """[Куплет 1]
Я иду по тихой улице домой
Фонари горят над белою рекой
Ветер шепчет мне знакомые слова
И кружится от мороза голова

[Припев]
Не забывай меня, зима
Не забывай меня, зима
Я вернусь, когда растает лёд
«Сердце помнит всё и ждёт»

[Куплет 2]
В окнах гаснет свет, и город спит
Только снег под сапогами скрипит
Я письмо тебе не отправлял
Потому что слов не подобрал

[Припев]
Не забывай меня, зима
Не забывай меня, зима
Я вернусь, когда растает лёд
«Сердце помнит всё и ждёт»
"""),
    'es': ('Spanish', """Camino solo por la ciudad dormida
Tu voz todavía me acompaña

No me olvides, corazón
No me olvides, corazón

Aunque llueva no quiero paraguas
Porque la lluvia esconde mis lágrimas

No me olvides, corazón
No me olvides, corazón
"""),
}

# (model id as the app uses it, required key)
DEFAULT_MODELS = [
    ('gemini-3.5-flash-lite', GEMINI_API_KEY),
    ('gemini-3.1-flash-lite', GEMINI_API_KEY),
    ('gemini-3.7-flash', GEMINI_API_KEY),
    ('openai/gpt-oss-120b', GROQ_API_KEY),
    ('openai/gpt-oss-20b', GROQ_API_KEY),
    ('qwen/qwen3.8-27b', GROQ_API_KEY),
    ('google/gemma-4-31b-it:free', OPENROUTER_API_KEY),
    ('nvidia/nemotron-3-ultra-550b-a55b:free', OPENROUTER_API_KEY),
    ('nvbuild:mistralai/mistral-large-4-1t-a52b', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-3-super-120b-a12b', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-3-ultra-550b-a55b', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-3-nano-omni-30b-a3b-reasoning', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-nano-3-30b-a3b', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-3.5-bolt-e4b', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-3.5-lightning-30b-a3b', NVBUILD_API_KEY),
    ('nvbuild:nvidia/nemotron-4-340b-instruct', NVBUILD_API_KEY),
    ('nvbuild:openai/gpt-oss-20b', NVBUILD_API_KEY),
    ('nvbuild:moonshotai/kimi-k2.6', NVBUILD_API_KEY),
]


def run_once(model: str, language: str, lyrics: str, result: dict) -> None:
    """Streams one translation and records timings, usage, and format reliability into result."""
    payload = {
        'lyrics': lyrics, 'songTitle': '', 'artist': '', 'language': language, 'model': model,
        'enableCulturalContext': False, 'useWikipedia': False, 'useDdg': False, 'forceRefresh': True
    }
    started = time.time()
    response = app.test_client().post('/api/translate-stream', json=payload, buffered=False)
    buffer = ''
    for chunk in response.response:
        buffer += chunk.decode('utf-8') if isinstance(chunk, bytes) else chunk
        while '\n\n' in buffer:
            block, buffer = buffer.split('\n\n', 1)
            if not block.startswith('data:'):
                continue
            event = json.loads(block[5:])
            kind = event.get('type')
            elapsed = round(time.time() - started, 1)
            if kind == 'line' and 'first_line_s' not in result:
                result['first_line_s'] = elapsed
            elif kind == 'usage':
                result['usage'] = {k: v for k, v in event.items() if k != 'type'}
            elif kind == 'status' and 'Re-aligning' in event.get('message', ''):
                result['repair_lines'] = int(event['message'].split('for ')[1].split(' ')[0])
            elif kind == 'status' and ('Fallback' in event.get('message', '') or 'rejected' in event.get('message', '')):
                result.setdefault('notes', []).append(event['message'][:80])
            elif kind == 'error':
                result['error'] = event.get('message', '')[:200]
            elif kind == 'complete':
                data = event['data']
                result['total_s'] = elapsed
                result['missing_lines'] = data.get('_missingLines', 0)
                result['unaligned_lines'] = data.get('_glossMismatches', 0)
                result['output'] = data
    result['finished'] = True


def benchmark(models: list, songs: list, timeout: int) -> list:
    rows = []
    for model in models:
        for song_key in songs:
            language, lyrics = SAMPLE_SONGS[song_key]
            result = {'model': model, 'song': song_key}
            print(f"-> {model} [{song_key}] ...", flush=True)
            worker = threading.Thread(target=run_once, args=(model, language, lyrics, result), daemon=True)
            worker.start()
            worker.join(timeout)
            if not result.get('finished'):
                result['error'] = f'timed out after {timeout}s'
            rows.append(result)
            print(f"   {summarize(result)}", flush=True)
    return rows


def summarize(r: dict) -> str:
    if r.get('error') and 'total_s' not in r:
        return f"FAILED: {r['error']}"
    usage = r.get('usage') or {}
    return (f"first line {r.get('first_line_s', '-')}s, total {r.get('total_s', '-')}s, "
            f"output {usage.get('completionTokens', '-')} tok (thinking {usage.get('thinkingTokens', '-')}), "
            f"repaired {r.get('repair_lines', 0)}, unaligned {r.get('unaligned_lines', 0)}, missing {r.get('missing_lines', 0)}")


def print_table(rows: list) -> None:
    header = f"{'model':<46}{'song':<5}{'1st line':>9}{'total':>8}{'out tok':>9}{'think':>7}{'repair':>7}{'unalign':>8}{'missing':>8}  status"
    print('\n' + header)
    print('-' * len(header))
    for r in rows:
        usage = r.get('usage') or {}
        failed = r.get('error') and 'total_s' not in r
        cells = [
            f"{r['model'][:45]:<46}", f"{r['song']:<5}",
            f"{r.get('first_line_s', '-'):>9}", f"{r.get('total_s', '-'):>8}",
            f"{usage.get('completionTokens', '-'):>9}", f"{usage.get('thinkingTokens', '-'):>7}",
            f"{r.get('repair_lines', 0):>7}", f"{r.get('unaligned_lines', '-'):>8}", f"{r.get('missing_lines', '-'):>8}",
            f"  {'FAILED: ' + r['error'][:70] if failed else 'ok'}"
        ]
        print(''.join(cells))


def main():
    parser = argparse.ArgumentParser(description='Benchmark models on the real OLLM translation pipeline.')
    parser.add_argument('--models', nargs='+', help='Model IDs as the app uses them (default: a cross-provider set for the keys you have)')
    parser.add_argument('--songs', nargs='+', choices=sorted(SAMPLE_SONGS), default=sorted(SAMPLE_SONGS))
    parser.add_argument('--timeout', type=int, default=150, help='Seconds to wait for one translation')
    parser.add_argument('--out', help='Write full results, including every translation, to this JSON file')
    args = parser.parse_args()

    models = args.models or [model for model, key in DEFAULT_MODELS if key]
    if not models:
        print('No API keys configured. Add at least one key to .env.')
        return

    rows = benchmark(models, args.songs, args.timeout)
    print_table(rows)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        print(f"\nFull outputs written to {args.out}")


if __name__ == '__main__':
    main()
