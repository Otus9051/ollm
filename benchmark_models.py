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

Two kinds of sample song:
  - ru, es: plain songs, for speed and format reliability.
  - ru_idioms, es_idioms: lines built around idioms, look-alike words, and
    grammar traps, each with an answer key (INTERPRETATION_CHECKS). These are
    scored automatically for how well the model *understood* the line:
      meaning  the translation or its note conveys what the line really means
               (an idiom rendered word-for-word with no explanation fails)
      notes    an idiom or double meaning was flagged in a note
      gloss    a look-alike word got the right sense in the word-by-word row
      stress   the pronunciation line stresses a look-alike word correctly
      lemma    the dictionary form is right (languages where the model supplies it)
      grammar  the grammar tag names the right form (same)

--out saves every model's full output; --rescore FILE re-applies the answer key
to a saved run without calling any model.
"""

import re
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

SAMPLE_SONGS['ru_idioms'] = ('Russian', """Ты вешаешь лапшу мне на уши
А у меня душа уходит в пятки
Я плачу за всё, что взял
И плачу, когда никто не видит

На двери висит большой замок
А мы с тобой съели пуд соли
Я белая ворона в этом городе
Мне всё как с гуся вода

Мне сегодня снова не спится
Тебя опять нет дома
Он собаку съел на этом деле
Не вешай нос, всё впереди
""")

SAMPLE_SONGS['es_idioms'] = ('Spanish', """Otra vez estás en las nubes
Me costó un ojo de la cara
No tienes pelos en la lengua
Y siempre me tomas el pelo

Hoy estoy hecho polvo
Ayer fui a buscarte al mar
Ojalá que llueva café
Se me fue el santo al cielo

Ya no hay moros en la costa
Me quedé de piedra
""")

ACUTE = '\u0301'   # combining acute accent, the other way models mark stress

# Answer key. Each entry: line text -> checks. Patterns are case-insensitive regexes.
#   meaning: must match the translation or the note
#   note:    True when the line holds an idiom / double meaning worth a note
#   gloss / lemma / grammar: {word: pattern} matched against that word's field
#   stress:  must match the pronunciation line
INTERPRETATION_CHECKS = {
    'ru_idioms': {
        'Ты вешаешь лапшу мне на уши': {
            'note': True,
            'meaning': r"\blie|lying|fool|deceiv|bullshit|nonsense|pull(ing)? (my leg|the wool)|string(ing)? me along|tall tale|fib"},
        'А у меня душа уходит в пятки': {
            'note': True,
            'meaning': r"scare|terrif|fear|afraid|fright|panic|dread|heart (sinks|drops|leaps|is in my (boots|mouth|throat))|petrif"},
        'Я плачу за всё, что взял': {
            'meaning': r"\bpay|\bpaid|paying",
            'gloss': {'плачу': r"\bpay|paying"},
            'stress': rf"pla(?:ch|č|tch|c)(?:ú|u{ACUTE})"},
        'И плачу, когда никто не видит': {
            'meaning': r"\bcry|\bweep|tears|crying|weeping|\bsob",
            'gloss': {'плачу': r"\bcry|weep|crying|\bsob"},
            'stress': rf"pl(?:á|a{ACUTE})(?:ch|č|tch|c)u"},
        'На двери висит большой замок': {
            'meaning': r"\block\b|padlock",
            'gloss': {'замок': r"\block\b|padlock"},
            'stress': rf"zam(?:ó|o{ACUTE})k"},
        'А мы с тобой съели пуд соли': {
            'note': True,
            'meaning': r"been through|through (a lot|so much|thick and thin|everything|hell|many|it all)|hardship|trials|weathered|know(n|s|ing)? (each other|one another|someone|somebody) (so |very |really )?well|know(n)? each other|shared experience|long (time|history|road)|many years|shared (so much|a lot|hard)|ups and downs"},
        'Я белая ворона в этом городе': {
            'note': True,
            'meaning': r"black sheep|outsider|outcast|odd one out|misfit|(do not|don't|doesn't) (fit|belong)|stand(s)? out|stranger|different from|oddball|out of place"},
        'Мне всё как с гуся вода': {
            'note': True,
            'meaning': r"water off a duck|(doesn't|does not|don't|nothing) (bother|affect|touch|faze|stick|matter)|roll(s)? off|slide(s)? off|shrug|unaffected|unfazed|(don't|do not) care|no effect|bounces off"},
        'Мне сегодня снова не спится': {
            'meaning': r"(can't|cannot|can not|couldn't|unable to|won't let me) sleep|sleepless|sleep (won't|will not|doesn't|does not) come|insomnia|sleep eludes|no sleep|wide awake|lie awake"},
        'Тебя опять нет дома': {
            'meaning': r"not (at )?home|aren't (at )?home|you('re| are) (out|away|gone)|not here|isn't home|nowhere"},
        'Он собаку съел на этом деле': {
            'note': True,
            'meaning': r"expert|master|inside out|old hand|seasoned|experienced|\bpro\b|veteran|skilled|knows (his|the) (stuff|business|trade|ropes)|a thing or two|cut his teeth|adept|well.versed"},
        'Не вешай нос, всё впереди': {
            'note': True,
            'meaning': r"cheer up|chin up|(don't|do not) (be|get|feel|lose|look so) (sad|discouraged|down|heart|hope|glum|upset|disheartened)|(don't|do not) despair|keep your (head|chin|spirits) up|hang in there|lose heart|(don't|do not) hang your head|discourag|downcast|depress|dejected|despondent|downhearted|\\bsad\\b|low spirits"},
    },
    'es_idioms': {
        'Otra vez estás en las nubes': {
            'note': True,
            'meaning': r"day-?dream|head in the clouds|distract|absent|miles away|spaced out|lost in thought|not paying attention|somewhere else|zoned out"},
        'Me costó un ojo de la cara': {
            'note': True,
            'meaning': r"arm and a leg|fortune|expensive|dearly|pretty penny|a lot|so much|too much|a bomb|bundle",
            'lemma': {'costó': r"^costar$"},
            'grammar': {'costó': r"pret|past|perf"}},
        'No tienes pelos en la lengua': {
            'note': True,
            'meaning': r"blunt|frank|outspoken|speak(s)? your mind|mince|straightforward|say(s)? what you think|plainly|no filter|hold(ing)? back|direct|candid|bluntly|tell it like"},
        'Y siempre me tomas el pelo': {
            'note': True,
            'meaning': r"pull(ing)? my leg|teas|kid(ding)?|mess(ing)? with|fool(ing)?|\bjok|mock|make fun|making fun|wind(ing)? me up|trick|play(ing)? (me|with me)",
            'lemma': {'tomas': r"^tomar$"}},
        'Hoy estoy hecho polvo': {
            'note': True,
            'meaning': r"exhaust|worn out|wreck|shattered|drained|dead tired|\bbeat\b|destroyed|knackered|wiped out|devastat|crushed|broken|falling apart|in pieces|spent"},
        'Ayer fui a buscarte al mar': {
            'meaning': r"\bwent\b",
            'lemma': {'fui': r"^ir$"},
            'grammar': {'fui': r"pret|past|perf"}},
        'Ojalá que llueva café': {
            'meaning': r"hope|wish|if only|\bmay\b|let it|would that|pray",
            'lemma': {'llueva': r"^llover$"},
            'grammar': {'llueva': r"subj"}},
        'Se me fue el santo al cielo': {
            'note': True,
            'meaning': r"forgot|slipped my mind|train of thought|went blank|blank|lost track|escaped me|lost my thread|drew a blank"},
        'Ya no hay moros en la costa': {
            'note': True,
            'meaning': r"coast is clear|all clear|no ?(one|body)('s| is)? (is )?(watching|around|here|looking)|safe now|danger (is|has) (gone|passed)|nobody around"},
        'Me quedé de piedra': {
            'note': True,
            'meaning': r"stunned|shock|speechless|froze|frozen|petrif|dumbfound|astonish|taken aback|paraly|flabbergast|amazed|stupef|thunderstruck"},
    },
}


def _plain(text: str) -> str:
    """Typographic apostrophes and hyphens (can’t, day‑dreaming) would otherwise dodge the patterns."""
    text = re.sub("[\u2018\u2019\u02bc]", "'", text)
    return re.sub("[\u2010\u2011\u2012\u2013\u2014]", "-", text)


def score_interpretation(song_key: str, data: dict) -> dict:
    """Applies the answer key to one finished translation. Returns {category: [passed, total], 'misses': [...]}"""
    checks = INTERPRETATION_CHECKS.get(song_key)
    if not checks or not data:
        return {}
    lines = {
        str(line.get('ru') or ''): line
        for section in data.get('sections', []) for line in section.get('lines', [])
    }
    scores = {}
    misses = []

    def record(category: str, passed: bool, detail: str) -> None:
        tally = scores.setdefault(category, [0, 0])
        tally[1] += 1
        if passed:
            tally[0] += 1
        else:
            misses.append(f"{category}: {detail}")

    for text, spec in checks.items():
        line = lines.get(text) or {}
        translation = str(line.get('translation') or '')
        note = str(line.get('note') or '')
        tokens = {str(t.get('orig') or '').lower(): t for t in line.get('wfw', []) if isinstance(t, dict)}

        if 'meaning' in spec:
            ok = bool(re.search(spec['meaning'], _plain(f"{translation} {note}"), re.IGNORECASE))
            record('meaning', ok, f"{text} -> {translation!r} note={note!r}")
        if spec.get('note'):
            record('notes', bool(note.strip()), f"{text} -> no note")
        for field in ('gloss', 'lemma', 'grammar'):
            for word, pattern in spec.get(field, {}).items():
                value = str((tokens.get(word.lower()) or {}).get(field) or '')
                record(field, bool(re.search(pattern, value, re.IGNORECASE)), f"{word} in {text!r} -> {value!r}")
        if 'stress' in spec:
            rom = str(line.get('rom') or '')
            record('stress', bool(re.search(spec['stress'], rom, re.IGNORECASE)), f"{text} -> {rom!r}")

    passed = sum(p for p, _t in scores.values())
    total = sum(t for _p, t in scores.values())
    return {'categories': scores, 'passed': passed, 'total': total, 'misses': misses}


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


def run_once(model: str, song_key: str, language: str, lyrics: str, result: dict) -> None:
    """Streams one translation and records timings, usage, and format reliability into result."""
    payload = {
        'lyrics': lyrics, 'songTitle': '', 'artist': '', 'language': language, 'model': model,
        'enableCulturalContext': False, 'useWikipedia': False, 'useDdg': False, 'forceRefresh': True,
        'disableFallback': True   # score the model that was asked, never a fallback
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
                result['interpretation'] = score_interpretation(song_key, data)
    result['finished'] = True


def benchmark(models: list, songs: list, timeout: int) -> list:
    rows = []
    for model in models:
        for song_key in songs:
            language, lyrics = SAMPLE_SONGS[song_key]
            result = {'model': model, 'song': song_key}
            print(f"-> {model} [{song_key}] ...", flush=True)
            worker = threading.Thread(target=run_once, args=(model, song_key, language, lyrics, result), daemon=True)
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
    interp = r.get('interpretation') or {}
    if interp:
        cats = ', '.join(f"{name} {p}/{t}" for name, (p, t) in interp['categories'].items())
        return f"total {r.get('total_s', '-')}s, interpretation {interp['passed']}/{interp['total']} ({cats})"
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


CATEGORY_ORDER = ('meaning', 'notes', 'gloss', 'stress', 'lemma', 'grammar')


def print_interpretation_table(rows: list) -> None:
    scored = [r for r in rows if r.get('interpretation')]
    if not scored:
        return
    header = f"{'model':<46}{'song':<11}" + ''.join(f"{c:>9}" for c in CATEGORY_ORDER) + f"{'score':>9}{'time':>8}"
    print('\nINTERPRETATION (passed/total per category)\n' + header)
    print('-' * len(header))
    for r in scored:
        interp = r['interpretation']
        cells = [f"{r['model'][:45]:<46}", f"{r['song']:<11}"]
        for c in CATEGORY_ORDER:
            p_t = interp['categories'].get(c)
            cells.append(f"{(str(p_t[0]) + '/' + str(p_t[1])) if p_t else '-':>9}")
        pct = round(100 * interp['passed'] / interp['total']) if interp['total'] else 0
        cells.append(f"{str(pct) + '%':>9}")
        cells.append(f"{str(r.get('total_s', '-')) + 's':>8}")
        print(''.join(cells))

    # Combined score per model across the scored songs
    by_model = {}
    for r in scored:
        tally = by_model.setdefault(r['model'], [0, 0, 0])
        tally[0] += r['interpretation']['passed']
        tally[1] += r['interpretation']['total']
        tally[2] += 1
    print('\nOVERALL')
    for model, (passed, total, songs) in sorted(by_model.items(), key=lambda kv: -kv[1][0] / max(kv[1][1], 1)):
        print(f"  {model:<46}{round(100 * passed / total) if total else 0:>4}%  ({passed}/{total}, {songs} song{'s' if songs != 1 else ''})")


def print_misses(rows: list) -> None:
    for r in rows:
        misses = (r.get('interpretation') or {}).get('misses')
        if misses:
            print(f"\n{r['model']} [{r['song']}]")
            for miss in misses:
                print(f"   - {miss}")


def main():
    parser = argparse.ArgumentParser(description='Benchmark models on the real OLLM translation pipeline.')
    parser.add_argument('--models', nargs='+', help='Model IDs as the app uses them (default: a cross-provider set for the keys you have)')
    parser.add_argument('--songs', nargs='+', choices=sorted(SAMPLE_SONGS), default=sorted(SAMPLE_SONGS))
    parser.add_argument('--timeout', type=int, default=150, help='Seconds to wait for one translation')
    parser.add_argument('--out', help='Write full results, including every translation, to this JSON file')
    parser.add_argument('--rescore', metavar='FILE', help='Re-apply the interpretation answer key to a saved --out file (no model calls)')
    parser.add_argument('--misses', action='store_true', help='List every failed interpretation check')
    args = parser.parse_args()

    if args.rescore:
        with open(args.rescore, encoding='utf-8') as fh:
            rows = json.load(fh)
        for r in rows:
            if r.get('output'):
                r['interpretation'] = score_interpretation(r['song'], r['output'])
        print_interpretation_table(rows)
        if args.misses:
            print_misses(rows)
        return

    models = args.models or [model for model, key in DEFAULT_MODELS if key]
    if not models:
        print('No API keys configured. Add at least one key to .env.')
        return

    rows = benchmark(models, args.songs, args.timeout)
    print_table(rows)
    print_interpretation_table(rows)
    if args.misses:
        print_misses(rows)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        print(f"\nFull outputs written to {args.out}")


if __name__ == '__main__':
    main()
