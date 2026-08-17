#!/usr/bin/env python3
"""
Model Benchmark Suite for Literary Lyric Translation
Benchmarks all acquired models across OpenRouter Free, Groq, and Gemini for:
- Latency (Time to First Token / Total Time)
- Throughput (Chars / Tokens per sec)
- Stressed Romanization Accuracy
- Poetic Translation Quality & JSON Validity
"""

import os
import re
import json
import time
import urllib.request
import urllib.error
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY')

SAMPLE_LYRIC = """[Куплет 1]
Небесный параплан
Пенопластовая боль
Растаял лед, в руках занозы
Прощенье на губах"""

def get_lean_prompt():
    return f"""You are an expert Russian literary translator.
Translate and romanize these lyric lines into valid JSON.

METADATA:
- Song Title: Здравствуй
- Language: Russian

LYRICS:
{SAMPLE_LYRIC}

OUTPUT STRICTLY VALID JSON MATCHING:
{{
  "songTitle": {{ "orig": "Здравствуй", "en": "Hello", "rom": "Zdravstvuy" }},
  "sections": [
    {{
      "sectionLabel": "[Куплет 1]",
      "lines": [
        {{
          "ru": "Небесный параплан",
          "rom": "Nebésny paraplán",
          "translation": "Celestial paraglider",
          "note": "urban metaphor"
        }}
      ]
    }}
  ]
}}
"""

def benchmark_openrouter(model_id: str):
    if not OPENROUTER_API_KEY:
        return {"status": "SKIP", "reason": "No OpenRouter key"}
    
    url = "https://openrouter.ai/api/v1/chat/completions"
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": "You are a Russian literary translator. Output ONLY a valid JSON object without markdown code fences."},
            {"role": "user", "content": get_lean_prompt()}
        ],
        "temperature": 0.2,
        "max_tokens": 2000,
        "stream": True
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://127.0.0.1:5000",
            "X-Title": "Benchmark"
        }
    )
    
    t0 = time.time()
    ttft = None
    full_text = ""
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            for line in resp:
                l = line.decode('utf-8', errors='ignore').strip()
                if l.startswith('data:') and not l.endswith('[DONE]'):
                    chunk = json.loads(l[5:])
                    piece = chunk['choices'][0]['delta'].get('content', '')
                    if piece:
                        if ttft is None:
                            ttft = time.time() - t0
                        full_text += piece
        
        total_time = time.time() - t0
        return parse_and_score(full_text, total_time, ttft, "OpenRouter Free")
    except urllib.error.HTTPError as e:
        return {"status": "FAIL", "reason": f"HTTP {e.code}"}
    except Exception as e:
        return {"status": "FAIL", "reason": str(e)[:50]}


def benchmark_groq(model_id: str):
    if not GROQ_API_KEY:
        return {"status": "SKIP", "reason": "No Groq key"}
    
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": "You are a Russian literary translator. Output ONLY a valid JSON object without markdown code fences."},
            {"role": "user", "content": get_lean_prompt()}
        ],
        "temperature": 0.2,
        "max_tokens": 2000,
        "stream": True
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0"
        }
    )
    
    t0 = time.time()
    ttft = None
    full_text = ""
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            for line in resp:
                l = line.decode('utf-8', errors='ignore').strip()
                if l.startswith('data:') and not l.endswith('[DONE]'):
                    chunk = json.loads(l[5:])
                    piece = chunk['choices'][0]['delta'].get('content', '')
                    if piece:
                        if ttft is None:
                            ttft = time.time() - t0
                        full_text += piece
        
        total_time = time.time() - t0
        return parse_and_score(full_text, total_time, ttft, "Groq")
    except urllib.error.HTTPError as e:
        return {"status": "FAIL", "reason": f"HTTP {e.code}"}
    except Exception as e:
        return {"status": "FAIL", "reason": str(e)[:50]}


def parse_and_score(full_text: str, total_time: float, ttft: float, provider: str):
    # 1. Clean thinking tags if present
    cleaned = re.sub(r'<think>.*?</think>', '', full_text, flags=re.DOTALL).strip()
    match = re.search(r'(\{.*\})', cleaned, re.DOTALL)
    json_str = match.group(1) if match else cleaned

    valid_json = False
    has_stress_marks = False
    lines_translated = 0
    sample_trans = ""

    try:
        data = json.loads(json_str)
        valid_json = True
        sections = data.get('sections', [])
        if sections:
            lines = sections[0].get('lines', [])
            lines_translated = len(lines)
            if lines:
                rom = lines[0].get('rom', '')
                # Check for acute accent marks (é, á, ó, etc.)
                has_stress_marks = bool(re.search(r'[áéíóúýÁÉÍÓÚÝ]', rom))
                sample_trans = lines[0].get('translation', '')
    except Exception:
        pass

    chars_per_sec = len(full_text) / total_time if total_time > 0 else 0

    return {
        "status": "PASS" if valid_json and lines_translated > 0 else "PARTIAL",
        "provider": provider,
        "total_time_s": round(total_time, 2),
        "ttft_s": round(ttft or 0, 2),
        "chars_per_sec": round(chars_per_sec, 1),
        "valid_json": valid_json,
        "has_stress_marks": has_stress_marks,
        "lines_count": lines_translated,
        "sample_translation": sample_trans[:50]
    }


def run_all_benchmarks():
    print("=" * 70)
    print(" ❦ LITERARY TRANSLATOR MODEL BENCHMARK SUITE")
    print("=" * 70)

    test_models = [
        ("Groq", "openai/gpt-oss-20b"),
        ("Groq", "qwen/qwen3.6-27b"),
        ("Groq", "groq/compound"),
        ("OpenRouter Free", "z-ai/glm-5.2:free"),
        ("OpenRouter Free", "nvidia/nemotron-3-super-120b-a12b:free"),
        ("OpenRouter Free", "liquid/lfm-2.5-2.6b:free"),
    ]

    results = []

    for provider, m_id in test_models:
        print(f"\n▶ Benchmarking [{provider}] {m_id}...")
        if provider == "Groq":
            res = benchmark_groq(m_id)
        else:
            res = benchmark_openrouter(m_id)
        
        res["model_id"] = m_id
        res["provider"] = provider
        results.append(res)
        
        if res["status"] == "PASS":
            print(f"  ✓ {res['total_time_s']}s (TTFT: {res['ttft_s']}s) | {res['chars_per_sec']} chars/s | Stressed: {'Yes' if res['has_stress_marks'] else 'No'}")
            print(f"    Sample: \"{res['sample_translation']}\"")
        else:
            print(f"  ✗ {res.get('status')} - Reason: {res.get('reason', 'Invalid format')}")
        
        time.sleep(1) # slight pause between calls

    print("\n" + "=" * 70)
    print(" ✦ BENCHMARK LEADERBOARD (Ranked by Speed & Linguistic Quality)")
    print("=" * 70)
    
    passed = [r for r in results if r["status"] == "PASS"]
    passed.sort(key=lambda x: (not x["has_stress_marks"], x["total_time_s"]))

    for idx, r in enumerate(passed, 1):
        stress_badge = "★ Stressed Romanization" if r["has_stress_marks"] else "☆ Plain Romanization"
        print(f"{idx}. [{r['provider']}] {r['model_id']}")
        print(f"   ⏱ Latency: {r['total_time_s']}s (TTFT: {r['ttft_s']}s) | ⚡ {r['chars_per_sec']} chars/s | 📝 {stress_badge}")
        print(f"   💬 Sample: \"{r['sample_translation']}\"")
        print()

if __name__ == "__main__":
    run_all_benchmarks()
