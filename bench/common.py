"""Shared pieces of the Strata benchmarks: where the server is, where its engine log is, where results go."""
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'strata'))
from layout import Layout, manifest, settings  # noqa: E402

LAYOUT = Layout()
PORT = settings()['port']
URL = f'http://127.0.0.1:{PORT}/v1/chat/completions'
MODEL = manifest()['serve']['model_name']
LOG = LAYOUT.engine_log
RESULTS = ROOT/'results'


def chat(payload, timeout=600):
    """One non-streaming request; returns (response JSON, wall seconds)."""
    body = json.dumps({'model': MODEL, 'stream': False, **payload}, ensure_ascii=False).encode()
    request = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json'})
    started = time.time()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response), time.time()-started


def log_offset():
    return LOG.stat().st_size if LOG.exists() else 0


def log_since(offset):
    """Engine log lines written after `offset` (the engine reports its own tok/s and cache reuse there)."""
    if not LOG.exists():
        return []
    with LOG.open('rb') as stream:
        stream.seek(offset)
        return stream.read().decode('utf-8', 'replace').splitlines()


def save(name, value):
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS/name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1)+'\n')
    return path
