"""Does a conversation's prompt get reused when two conversations alternate?

usage: python3 bench/bench_cache.py <label>    -> results/cache-bench-<label>.json
Two conversations that each start with a different long document are sent as A1, B1, A2, B2, A3.
A2/B2/A3 extend an earlier turn, so with a working conversation cache the engine log shows
"prompt N tokens = R reused + ..." with R close to N. With the default cache floor on a machine that has
little free RAM every turn logged "skip parking" and R stayed 0 (see docs/strata.md).
"""
import re
import sys
import time
from common import LAYOUT, chat, log_offset, log_since, save

DOCS = LAYOUT.terminal/'docs'
PATTERN = re.compile(r'prompt (\d+) tokens = (\d+) reused \+ (\d+)(?: of \d+)? read in (\d+) ms')


def ask(messages):
    offset = log_offset()
    data, wall = chat({'messages': messages, 'temperature': 0, 'max_tokens': 80})
    time.sleep(2.5)   # the parking line is written after the reply
    lines = log_since(offset)
    match = next((m for m in map(PATTERN.search, lines) if m), None)
    row = {'wall_s': round(wall, 2), 'cache': [l for l in lines if 'conversation cache' in l]}
    for i, key in enumerate(('prompt', 'reused', 'read', 'read_ms'), 1):
        row[key] = int(match.group(i)) if match else None
    return data['choices'][0]['message'].get('content') or '', row


def main():
    label = sys.argv[1]
    doc_a = (DOCS/'TERMINAL_LAUNCH.md').read_text(encoding='utf-8')
    doc_b = (DOCS/'MANAGEMENT_PROTOCOL.md').read_text(encoding='utf-8')
    a = [{'role': 'user', 'content': '다음 문서를 읽고 질문에 답하세요.\n\n' + doc_a + '\n\n질문: 이 문서의 주제를 한 문장으로 말해 주세요.'}]
    b = [{'role': 'user', 'content': 'Read this reference and answer.\n\n' + doc_b + '\n\nQuestion: in one sentence, what does this text describe?'}]
    follow_a = ['설치에 관한 내용을 한 문장으로 요약해 주세요.', '설정 변경에 관한 내용을 한 문장으로 요약해 주세요.']
    follow_b = ['In one sentence, what is the protocol used for?']
    out = []
    for step in ('A1', 'B1', 'A2', 'B2', 'A3'):
        conversation, follow = (a, follow_a) if step[0] == 'A' else (b, follow_b)
        if step[1] != '1':
            conversation.append({'role': 'user', 'content': follow.pop(0)})
        answer, row = ask(conversation)
        conversation.append({'role': 'assistant', 'content': answer})
        row['step'] = step
        out.append(row)
        print(f"{step}: prompt {row['prompt']} = {row['reused']} reused + {row['read']} read ({row['read_ms']} ms), wall {row['wall_s']}s")
        for line in row['cache']:
            print('    ', line[:200])
    save(f'cache-bench-{label}.json', out)


if __name__ == '__main__':
    main()
