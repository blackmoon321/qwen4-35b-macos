"""Accuracy and time of reasoning effort low / high / off on seven verifiable tasks.

usage: python3 bench/eval_effort.py <label> [--efforts low,high,off] [--reps 1,2] [--only CASE]
       -> results/effort-eval-<label>/results.json and summary.json

Four code-analysis tasks (answers computed by executing the code) and three tool workflows (run against
test-local fakes), temperature 0.2, seeds 813/814, at most 4096 output tokens per request.
Requests go straight to the Strata server, not through the ARTEX bridge, because the bridge caps the
effort; the bridge's tool-schema repair is applied here with the same function. Nothing is written to ARTEX.
"""
import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from common import MODEL, RESULTS, ROOT, URL

sys.path.insert(0, str(ROOT/'compat'))
import effort_cases as cases  # noqa: E402
from proxy import repair_payload  # noqa: E402


def query(messages, effort, seed, tools=None):
    data = {'model': MODEL, 'messages': messages, 'reasoning_effort': effort, 'temperature': 0.2,
            'seed': seed, 'max_tokens': 4096, 'stream': False}
    if tools:
        data.update(tools=tools, parallel_tool_calls=False)
    data, _ = repair_payload(data)
    request = urllib.request.Request(URL, data=json.dumps(data, ensure_ascii=False).encode(), headers={'Content-Type': 'application/json'})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=400) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f'HTTP {exc.code}: {exc.read().decode()[:1200]}')
    elapsed = time.monotonic()-started
    message = reply['choices'][0]['message']
    if message.get('content') is None:
        message['content'] = ''
    details = reply.get('usage', {}).get('completion_tokens_details') or {}
    return {'seconds': elapsed, 'idle_wait_seconds': 0.0, 'response': reply,
            'reasoning_chars': len(message.get('reasoning_content') or ''), 'reasoning_tokens': details.get('reasoning_tokens')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('label')
    parser.add_argument('--efforts', default='low,high,off')
    parser.add_argument('--reps', default='1,2')
    parser.add_argument('--only')
    args = parser.parse_args()
    efforts = args.efforts.split(',')
    out = RESULTS/f'effort-eval-{args.label}'
    if (out/'results.json').exists():
        raise SystemExit('results already exist for this label')
    out.mkdir(parents=True, exist_ok=True)
    cases.OUT, cases.query = out, query
    real = json.loads((ROOT/'bench/fixtures/real_source_case.json').read_text())
    todo = cases.analysis_cases() + [{k: real[k] for k in ('id', 'group', 'source', 'expected', 'prompt')}] \
        + [{'id': name, 'group': 'tool_workflow'} for name in ('tools_patch_tests', 'tools_fact_link', 'tools_conflict_recovery')]
    if args.only:
        todo = [case for case in todo if case['id'] == args.only]
    rows = []
    for rep in [int(x) for x in args.reps.split(',')]:
        for index, case in enumerate(todo):
            k = (index+rep) % len(efforts)     # rotate the order so no effort always runs first
            for effort in efforts[k:]+efforts[:k]:
                row = cases.run(case, effort, rep)
                row['reasoning_tokens'] = sum(q.get('reasoning_tokens') or 0 for q in row['requests'])
                rows.append(row)
                (out/'results.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    summary = []
    for group in ('code_analysis', 'tool_workflow'):
        for effort in efforts:
            rr = [r for r in rows if r['group'] == group and r['effort'] == effort]
            if not rr:
                continue
            item = {'group': group, 'effort': effort, 'full_correct': sum(r['grade']['passed'] for r in rr), 'runs': len(rr),
                    'checks_passed': sum(r['grade']['checks_passed'] for r in rr), 'checks_total': sum(r['grade']['checks_total'] for r in rr),
                    'mean_model_s': round(statistics.mean(r['model_seconds'] for r in rr), 2),
                    'mean_completion_tokens': round(statistics.mean(r['completion_tokens'] for r in rr), 1),
                    'mean_reasoning_tokens': round(statistics.mean(r['reasoning_tokens'] for r in rr), 1),
                    'errors': [f"{r['case']}-{r['repetition']}: {r['error']}" for r in rr if r.get('error')]}
            summary.append(item)
            print('SUMMARY', json.dumps(item, ensure_ascii=False), flush=True)
    (out/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1)+'\n')


if __name__ == '__main__':
    main()
