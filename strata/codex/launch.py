"""Codex CLI on the local Strata model, with tool discovery kept working.

  strata/codex.sh [codex arguments]     start Codex with the settings passed for this run only
  strata/codex.sh --install-profile     write the same settings as a Codex profile, then use: codex -p strata

Codex -> 127.0.0.1:<codex_port> (tool_proxy.py) -> Strata. The bridge only adds the tools Codex already
discovered with tool_search to the request's tool list; it loads no model and changes no permissions.
~/.codex/config.toml is never modified: the profile is its own file, <CODEX_HOME>/strata.config.toml.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from layout import Layout, manifest, settings  # noqa: E402
from tool_proxy import MARKER  # noqa: E402

PROFILE = 'strata'
HEADER = '# Codex profile for the local Strata model. Written by qwen4-35b-macos: strata/codex.sh --install-profile\n'


def codex_settings(s, model):
    """Every Codex setting the local model needs; the launcher and the profile are both made from this."""
    return {
        'model': model,
        'model_provider': 'strata',
        'model_catalog_json': str(HERE/'models.json'),    # turns tool search on for this model name
        'model_context_window': s['context'],
        'model_auto_compact_token_limit': s['context']*3//4,
        'model_reasoning_effort': s['reasoning_effort'],
        'web_search': 'disabled',
        # Apps are the account connectors (Notion, Google Drive, ...). They are off because the local model was seen
        # calling unrelated tools with dummy arguments, and such a call would reach the connected account.
        # MCP servers and plugin skills stay available.
        'features': {'apps': False, 'plugins': True},
        'model_providers': {'strata': {
            'name': 'Local Strata Qwen4', 'base_url': f'http://127.0.0.1:{s["codex_port"]}/v1', 'wire_api': 'responses',
            'requires_openai_auth': False, 'supports_websockets': False}},
    }


def toml_value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value) if isinstance(value, int) else json.dumps(value, ensure_ascii=False)


def flat(values, prefix=''):
    for key, value in values.items():
        if isinstance(value, dict):
            yield from flat(value, f'{prefix}{key}.')
        else:
            yield f'{prefix}{key}', value


def profile_text(values):
    lines = [HEADER.rstrip('\n'), '# Use: codex -p strata   (start the model first: strata/launch.sh)', '']
    lines += [f'{key} = {toml_value(value)}' for key, value in values.items() if not isinstance(value, dict)]
    tables = {}
    for key, value in flat({k: v for k, v in values.items() if isinstance(v, dict)}):
        table, _, name = key.rpartition('.')
        tables.setdefault(table, []).append(f'{name} = {toml_value(value)}')
    for table, rows in tables.items():
        lines += ['', f'[{table}]', *rows]
    return '\n'.join(lines)+'\n'


def ready(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/_local_tool_proxy_health', timeout=1) as r:
            return json.load(r).get('service') == MARKER
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False


def ensure_bridge(layout, s):
    """Start the tool bridge when the Strata stack has not already started it."""
    port = s['codex_port']
    if ready(port):
        return
    layout.logs.mkdir(parents=True, exist_ok=True)
    with (layout.logs/'codex-tool-proxy.log').open('ab') as log:
        child = subprocess.Popen([sys.executable, str(HERE/'tool_proxy.py'), '--port', str(port), '--upstream-port', str(s['port'])],
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    for _ in range(30):
        if ready(port):
            (layout.logs/'codex-tool-proxy.pid').write_text(str(child.pid)+'\n')
            return
        if child.poll() is not None:
            raise SystemExit('Cannot start the local tool bridge; see logs/codex-tool-proxy.log in the Strata home')
        time.sleep(0.1)
    raise SystemExit('The local tool bridge did not become ready')


def install_profile(values, home=None):
    target = Path(home or os.environ.get('CODEX_HOME') or Path.home()/'.codex')/f'{PROFILE}.config.toml'
    if target.exists() and not target.read_text().startswith(HEADER):
        raise SystemExit(f'{target} exists and was not written by this repository; it was left unchanged.')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(profile_text(values))
    return target


def main():
    layout, s = Layout(), settings()
    values = codex_settings(s, manifest()['serve']['model_name'])
    if sys.argv[1:] == ['--install-profile']:
        target = install_profile(values)
        ensure_bridge(layout, s)
        print(f'Codex profile: {target}\n사용: codex -p {PROFILE}   (모델 서버가 켜져 있어야 합니다: strata/launch.sh)')
        return
    ensure_bridge(layout, s)
    cmd = ['codex']
    for key, value in flat(values):
        cmd.extend(['-c', f'{key}={toml_value(value)}'])
    os.execvp('codex', cmd + sys.argv[1:])


if __name__ == '__main__':
    main()
