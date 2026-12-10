"""Generation speed on three fixed prompts (500 tokens each, temperature 0).

usage: python3 bench/bench_mtp.py <label>      -> results/mtp-bench-<label>.json
Run it once per configuration (for example with "mtp": false and true in config/strata.local.json)
and compare the engine's own "generated in ... (tok/s)" and "drafts accepted" figures.
"""
import sys
import time
from common import chat, log_offset, log_since, save

PROMPTS = [
    ('korean', '운영체제의 가상 메모리가 어떻게 동작하는지 페이지 테이블, TLB, 페이지 폴트를 포함해 한국어로 자세히 설명해 주세요.'),
    ('code', 'Write a complete Python implementation of an LRU cache class with get/put in O(1), using a doubly linked list and a dict. Include type hints, docstrings and a short usage example.'),
    ('english', 'Explain in detail how TCP congestion control works, covering slow start, congestion avoidance, fast retransmit and fast recovery.'),
]


def main():
    label = sys.argv[1]
    out = []
    for name, prompt in PROMPTS:
        offset = log_offset()
        data, wall = chat({'messages': [{'role': 'user', 'content': prompt}], 'temperature': 0, 'max_tokens': 500}, timeout=300)
        time.sleep(1.0)
        lines = [l for l in log_since(offset) if l.startswith('strata serve: prompt ') or l.startswith('strata serve: suffix')]
        usage = data.get('usage', {})
        out.append({'name': name, 'wall_s': round(wall, 2), 'usage': usage, 'finish': data['choices'][0].get('finish_reason'), 'engine': lines})
        print(name, f'wall={wall:.2f}s', usage.get('completion_tokens'), 'tokens')
        for line in lines:
            print('   ', line[:230])
    save(f'mtp-bench-{label}.json', out)


if __name__ == '__main__':
    main()
