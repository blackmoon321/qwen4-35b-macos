"""Two requests sent at the same moment: total time and per-request finish time.

usage: python3 bench/bench_concurrent.py <label>   -> results/concurrent-bench-<label>.json
Compare "slots": 1 and 2. With two slots both finish sooner in total, but the first answer arrives
later and a request sent alone is slower (see docs/strata.md).
"""
import sys
import threading
import time
from common import chat, log_offset, log_since, save

PROMPTS = [
    ('code', 'Write a complete Python implementation of an LRU cache class with get/put in O(1), using a doubly linked list and a dict. Include type hints, docstrings and a short usage example.'),
    ('english', 'Explain in detail how TCP congestion control works, covering slow start, congestion avoidance, fast retransmit and fast recovery.'),
]


def ask(name, prompt, out, started):
    data, _ = chat({'messages': [{'role': 'user', 'content': prompt}], 'temperature': 0, 'max_tokens': 500})
    out[name] = {'done_at_s': round(time.time()-started, 2), 'completion_tokens': data.get('usage', {}).get('completion_tokens')}


def main():
    label = sys.argv[1]
    offset = log_offset()
    out, started = {}, time.time()
    threads = [threading.Thread(target=ask, args=(name, prompt, out, started)) for name, prompt in PROMPTS]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    total = round(time.time()-started, 2)
    time.sleep(1.5)
    lines = [l for l in log_since(offset) if l.startswith(('strata serve: prompt ', 'strata batch'))]
    tokens = sum(v['completion_tokens'] or 0 for v in out.values())
    print(f'both done in {total}s, {tokens} tokens -> {tokens/total:.1f} tok/s aggregate')
    for name, row in out.items():
        print(f"  {name}: done at {row['done_at_s']}s, {row['completion_tokens']} tokens")
    for line in lines:
        print('   ', line[:230])
    save(f'concurrent-bench-{label}.json', {'total_s': total, 'requests': out, 'engine': lines})


if __name__ == '__main__':
    main()
