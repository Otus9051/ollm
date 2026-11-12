"""
On-disk cache of finished translations, keyed by everything that affects the output.
Re-running the same song with the same settings costs no tokens.
"""

import os
import json
import hashlib
from config import CACHE_ENABLED, CACHE_DIR, CACHE_MAX_ENTRIES


def make_cache_key(**fields) -> str:
    canonical = json.dumps(fields, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _path_for(key: str) -> str:
    return os.path.join(CACHE_DIR, f"{key}.json")


def cache_get(key: str):
    if not CACHE_ENABLED:
        return None
    path = _path_for(key)
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        os.utime(path, None)  # Mark as recently used for pruning
        return data
    except (OSError, ValueError):
        return None


def cache_put(key: str, data: dict) -> None:
    if not CACHE_ENABLED:
        return
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        path = _path_for(key)
        tmp_path = f"{path}.{os.getpid()}.part"
        with open(tmp_path, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp_path, path)
        _prune()
    except OSError as e:
        print(f"! Translation cache write failed: {e}")


def _prune() -> None:
    entries = [
        os.path.join(CACHE_DIR, name)
        for name in os.listdir(CACHE_DIR)
        if name.endswith('.json')
    ]
    if len(entries) <= CACHE_MAX_ENTRIES:
        return
    entries.sort(key=os.path.getmtime)
    for stale in entries[:len(entries) - CACHE_MAX_ENTRIES]:
        try:
            os.remove(stale)
        except OSError:
            pass
