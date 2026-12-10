"""Own only the local model and compatibility proxy child processes."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / 'logs'

def get(port, path):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=2) as response:
        return json.load(response)

def occupied(port):
    with socket.socket() as sock:
        return sock.connect_ex(('127.0.0.1', port)) == 0

def main():
    public = int(os.environ.get('QWEN4_PORT', '18082'))
    listen_host = os.environ.get('QWEN4_HOST', '0.0.0.0')
    backend = int(os.environ.get('QWEN4_BACKEND_PORT', '18084'))
    effort = os.environ.get('QWEN4_REASONING_EFFORT', 'low')
    effort_cap = os.environ.get('QWEN4_REASONING_EFFORT_CAP', 'auto')
    if effort_cap == 'auto':
        effort_cap = 'low' if effort == 'low' else 'none'
    if effort_cap not in ('low', 'none', 'off'):
        raise SystemExit('QWEN4_REASONING_EFFORT_CAP must be auto, low, none or off.')
    if public == backend:
        raise SystemExit('Public and backend ports must differ.')
    # The Strata configuration of this repository serves the same model; both do not fit in memory together.
    strata_port = json.loads((ROOT/'strata/settings.json').read_text())['port']
    if occupied(strata_port):
        try:
            running_strata = get(strata_port, '/health').get('service') == 'strata'
        except Exception:
            running_strata = False
        if running_strata:
            raise SystemExit(f'Strata is running on port {strata_port}: stop it first (strata/stop.sh). Nothing was stopped.')
    if occupied(public):
        try:
            info = get(public, '/__compat/info')
            if info.get('adapter') == 'local-llm-artex-compat':
                get(public, '/health')
                print(f'이미 실행 중입니다: http://127.0.0.1:{public}', flush=True)
                return
        except Exception:
            pass
        raise SystemExit(f'Port {public} is already occupied; no process was stopped.')
    if occupied(backend):
        raise SystemExit(f'Port {backend} is already occupied; no process was stopped.')
    LOGS.mkdir(exist_ok=True)
    children = []
    files = []
    stopping = False
    def stop(signum, frame):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        (LOGS/'stack.pid').write_text(str(os.getpid())+'\n')
        env = dict(os.environ, QWEN4_BACKEND_PORT=str(backend))
        if listen_host not in ('127.0.0.1', 'localhost') and 'QWEN4_CORS_ORIGINS' not in env:
            addresses = {'127.0.0.1', 'localhost'}
            addresses.update(row[4][0] for row in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
            if listen_host != '0.0.0.0':
                addresses.add(listen_host)
            origins = {f'http://{address}:{public}' for address in addresses}
            origins.update({f'http://127.0.0.1:{backend}', f'http://localhost:{backend}'})
            env['QWEN4_CORS_ORIGINS'] = ','.join(sorted(origins))
        model_log = open(LOGS/'model.log', 'a')
        files.append(model_log)
        model = subprocess.Popen([str(ROOT/'launch-model.sh')], env=env,
                                 stdout=model_log, stderr=subprocess.STDOUT, start_new_session=True)
        children.append(('server', model))
        (LOGS/'server.pid').write_text(str(model.pid)+'\n')
        print('모델을 불러오는 중입니다...', flush=True)
        deadline = time.monotonic()+300
        while not stopping:
            if model.poll() is not None:
                raise RuntimeError('Model exited; see logs/model.log')
            try:
                get(backend, '/health')
                break
            except Exception:
                if time.monotonic() > deadline:
                    raise RuntimeError('Model startup timed out')
                time.sleep(1)
        if stopping:
            return
        proxy_log = open(LOGS/'compat-proxy.log', 'a')
        files.append(proxy_log)
        proxy = subprocess.Popen([sys.executable, str(ROOT/'compat/proxy.py'), '--host', listen_host, '--port', str(public),
                                  '--backend-port', str(backend), '--reasoning-effort-cap', effort_cap], stdout=proxy_log,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        children.append(('proxy', proxy))
        (LOGS/'proxy.pid').write_text(str(proxy.pid)+'\n')
        print(f'LocalLLM listen: {listen_host}:{public}; local URL: http://127.0.0.1:{public} → llama.cpp :{backend}\n종료: Ctrl+C', flush=True)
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
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            pidfile = LOGS/f'{name}.pid'
            if pidfile.exists() and pidfile.read_text().strip() == str(child.pid):
                pidfile.unlink()
        pidfile = LOGS/'stack.pid'
        if pidfile.exists() and pidfile.read_text().strip() == str(os.getpid()):
            pidfile.unlink()
        for stream in files:
            stream.close()

if __name__ == '__main__':
    if sys.argv[1:] == ['--stop']:
        pidfile = LOGS/'stack.pid'
        if not pidfile.exists():
            raise SystemExit('실행 중인 LocalLLM 스택 PID 파일이 없습니다.')
        pid = int(pidfile.read_text().strip())
        result = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
        if result.returncode or str(Path(__file__).resolve()) not in result.stdout:
            raise SystemExit('PID가 현재 LocalLLM 스택과 일치하지 않아 종료하지 않았습니다.')
        os.kill(pid, signal.SIGTERM)
        print('LocalLLM 모델·호환 프록시에 종료를 요청했습니다. ARTEX는 유지됩니다.')
    elif sys.argv[1:]:
        raise SystemExit('Usage: run_stack.py [--stop]')
    else:
        main()
