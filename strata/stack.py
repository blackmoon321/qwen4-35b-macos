"""Run the Strata server, the ARTEX compatibility bridge and the Codex tool bridge; own only these child processes.

  strata/launch.sh     start both and stay in the foreground (Ctrl+C stops them)
  strata/stop.sh       ask a running stack to stop

  ARTEX -> 127.0.0.1:<bridge_port> (compat/proxy.py) -> Strata 127.0.0.1:<port> -> Metal GPU
  Codex -> 127.0.0.1:<codex_port> (codex/tool_proxy.py) -> Strata      (used by: codex -p strata)
"""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE/'codex')]
from layout import ROOT, Layout, settings  # noqa: E402
from tool_proxy import MARKER as CODEX_MARKER  # noqa: E402

LLAMA_PORTS = (18082, 18084)   # the llama.cpp stack of this repository: both models do not fit in memory together
LOAD_TIMEOUT = 600


def get(port, path):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=2) as response:
        return json.load(response)


def occupied(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(('127.0.0.1', port)) == 0


def main():
    layout, s = Layout(), settings()
    port, bridge = s['port'], s['bridge_port']
    if not layout.config.is_file():
        raise SystemExit('Strata is not installed yet. Run strata/install.sh first.')
    cfg = json.loads(layout.config.read_text())
    if cfg.get('port') != port:
        raise SystemExit('strata/settings.json changed since the config was written. Run strata/install.sh --step config.')
    for other in LLAMA_PORTS:
        if occupied(other):
            raise SystemExit(f'Port {other} is in use: stop the llama.cpp stack first (./stop.sh). Nothing was stopped.')
    if occupied(port):
        try:
            if get(port, '/health').get('service') == 'strata':
                print(f'이미 실행 중입니다: http://127.0.0.1:{port}', flush=True)
                return
        except Exception:
            pass
        raise SystemExit(f'Port {port} is already occupied; no process was stopped.')
    if occupied(bridge):
        raise SystemExit(f'Port {bridge} is already occupied; no process was stopped.')
    layout.logs.mkdir(parents=True, exist_ok=True)
    children, files = [], []
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        (layout.logs/'strata-stack.pid').write_text(str(os.getpid())+'\n')
        web_log = open(layout.logs/'strata-web.log', 'a')
        files.append(web_log)
        server = subprocess.Popen([str(layout.python), str(layout.terminal/'serve/server.py'), '--engine', 'strata',
                                   '--config', str(layout.config), '--port', str(port)], cwd=layout.terminal, env=layout.env(),
                                  stdin=subprocess.DEVNULL, stdout=web_log, stderr=subprocess.STDOUT, start_new_session=True)
        children.append(('strata-server', server))
        (layout.logs/'strata-server.pid').write_text(str(server.pid)+'\n')
        print('모델을 불러오는 중입니다 (약 1분)...', flush=True)
        deadline = time.monotonic()+LOAD_TIMEOUT
        while not stopping:
            if server.poll() is not None:
                raise RuntimeError('Strata exited; see logs/strata-web.log and logs/strata-engine.log in the Strata home')
            try:
                if get(port, '/health').get('loaded'):
                    break
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError('Strata startup timed out')
            time.sleep(1)
        if stopping:
            return
        bridge_log = open(layout.logs/'strata-bridge.log', 'a')
        files.append(bridge_log)
        proxy = subprocess.Popen([sys.executable, str(ROOT/'compat/proxy.py'), '--host', '127.0.0.1', '--port', str(bridge),
                                  '--backend-port', str(port), '--reasoning-effort-cap', s['reasoning_effort_cap']],
                                 stdin=subprocess.DEVNULL, stdout=bridge_log, stderr=subprocess.STDOUT, start_new_session=True)
        children.append(('strata-bridge', proxy))
        (layout.logs/'strata-bridge.pid').write_text(str(proxy.pid)+'\n')
        codex = s['codex_port']
        codex_note = f'http://127.0.0.1:{codex}/v1'
        if not occupied(codex):
            codex_log = open(layout.logs/'codex-tool-proxy.log', 'a')
            files.append(codex_log)
            tools = subprocess.Popen([sys.executable, str(HERE/'codex/tool_proxy.py'), '--port', str(codex), '--upstream-port', str(port)],
                                     stdin=subprocess.DEVNULL, stdout=codex_log, stderr=subprocess.STDOUT, start_new_session=True)
            children.append(('codex-tool-proxy', tools))
            (layout.logs/'codex-tool-proxy.pid').write_text(str(tools.pid)+'\n')
        else:      # never a reason to stop the model: Codex is optional
            try:
                running = get(codex, '/_local_tool_proxy_health').get('service') == CODEX_MARKER
            except Exception:
                running = False
            codex_note += '  (이미 실행 중인 것을 사용)' if running else '  (포트가 사용 중이라 켜지 않았습니다)'
        print(f'Strata 웹/API: http://127.0.0.1:{port}  (모델 {cfg["model_name"]})\n'
              f'ARTEX용 API:  http://127.0.0.1:{bridge}/v1  (추론 강도 상한 {s["reasoning_effort_cap"]})\n'
              f'Codex용 API:  {codex_note}\n종료: Ctrl+C', flush=True)
        while not stopping:
            for name, child in children:
                if child.poll() is not None:
                    raise RuntimeError(f'{name} exited with status {child.returncode}')
            time.sleep(0.5)
    finally:
        for _, child in reversed(children):
            if child.poll() is None:
                child.terminate()
        for name, child in reversed(children):
            try:
                child.wait(timeout=60)    # the server stops its engine child before it exits
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            pidfile = layout.logs/f'{name}.pid'
            if pidfile.exists() and pidfile.read_text().strip() == str(child.pid):
                pidfile.unlink()
        pidfile = layout.logs/'strata-stack.pid'
        if pidfile.exists() and pidfile.read_text().strip() == str(os.getpid()):
            pidfile.unlink()
        for stream in files:
            stream.close()


def stop_running():
    pidfile = Layout().logs/'strata-stack.pid'
    if not pidfile.exists():
        raise SystemExit('실행 중인 Strata 스택 PID 파일이 없습니다.')
    pid = int(pidfile.read_text().strip())
    result = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
    if result.returncode or str(Path(__file__).resolve()) not in result.stdout:
        raise SystemExit('PID가 현재 Strata 스택과 일치하지 않아 종료하지 않았습니다.')
    os.kill(pid, signal.SIGTERM)
    print('Strata 서버와 브리지에 종료를 요청했습니다. ARTEX는 유지됩니다.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--stop']:
        stop_running()
    elif sys.argv[1:]:
        raise SystemExit('Usage: stack.py [--stop]')
    else:
        main()
