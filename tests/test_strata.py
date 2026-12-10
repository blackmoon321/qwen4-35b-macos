import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
for folder in ('strata', 'strata/codex', 'bench', 'scripts'):
    sys.path.insert(0, str(ROOT/folder))
import layout  # noqa: E402
from layout import Layout  # noqa: E402
from render_config import render  # noqa: E402

SETTINGS = json.loads((ROOT/'strata/settings.json').read_text())


def base_config(l):
    """The shape of what Strata's setup writes for the plain model (MTP off, one slot)."""
    old_pack = str(l.data/'packs/qwen4-35b-a3b-custom-tyne-q4-k-m')
    args = ['--pack', old_pack, '--native', str(l.trunk), '--native-dense-gguf', str(l.trunk), '--ple-gguf', str(l.shard2),
            '--expert-profile', str(l.expert_profile), '--expert-cache', 'auto', '--prefill', '4096',
            '--vram-reserve-mib', '512', '--spec', '2', '--max-context', '65536']
    return {'exe': 'component:strata-q4-lite', 'args': list(args), 'tokenizer': old_pack+'/tokenizer',
            'model_name': 'qwen4-35b-a3b-custom-tyne-q4-k-m', 'log': 'old.log', 'port': 18086, 'drafting': 'off', 'effort': 'low',
            'thinking': 'on', 'own_gguf_dir': str(l.models), 'own_gguf_files': {'shard1': str(l.shard1), 'shard2': str(l.shard2)},
            'host': '127.0.0.1', 'display_name': 'Tyne-Q4_K_M', 'custom_bytes': 1, 'custom_source': str(l.models),
            'args_written': list(args), 'mtp': False, 'state_epoch': 1}


class ManifestTests(unittest.TestCase):
    def test_pins_are_complete_sha256(self):
        m = layout.manifest()
        found = []

        def walk(value, path):
            if isinstance(value, dict):
                for key, item in value.items():
                    walk(item, f'{path}.{key}')
            elif 'sha256' in path:
                found.append(path)
                self.assertRegex(value, r'^[0-9a-f]{64}$', path)
        walk(m, 'strata')
        self.assertGreater(len(found), 12)
        self.assertTrue(m['release']['feed'].endswith('/'+m['release']['tag']))
        self.assertRegex(m['mtp']['revision'], r'^[0-9a-f]{40}$')
        self.assertIn(m['release']['control_version'], m['release']['control_archive']['name'])

    def test_layout_stays_inside_home_and_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            l = Layout(home=Path(tmp)/'home', models=Path(tmp)/'models')
            for name, value in vars(l).items():
                if isinstance(value, Path) and name not in ('home', 'models'):
                    self.assertTrue(value.is_relative_to(l.home) or value.is_relative_to(l.models), name)
            self.assertEqual(l.shard2.name, 'Qwen4-35B-A3B-Heretic-t78-Q4_K_M-00002-of-00002.gguf')
            env = l.env()
            for key in ('STRATA_DATA_DIR', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME'):
                self.assertTrue(Path(env[key]).is_relative_to(l.home))
            self.assertEqual(env['STRATA_UPDATE_FEED'], l.manifest['release']['feed'])   # else Strata fetches the newest engine
            self.assertFalse(l.home.exists())


SUMS = """d67f9fb21904dad2f19909452e67b79ba7f0fc93454b9447c3a02b91fc0002e4  install.sh
0bc5d71cad5a5a1ec324878bb16538413d9d5725e549c46a070baafdb90f7566  strata-control-0.1.77-macos-arm64.tar.gz
"""
INSTALL_MANIFEST = """linux-x86_64 0.1.78 strata-control-0.1.78-linux-x86_64.tar.gz 5b24 96682154
macos-arm64 0.1.77 strata-control-0.1.77-macos-arm64.tar.gz 0bc5d71cad5a5a1ec324878bb16538413d9d5725e549c46a070baafdb90f7566 43839840
"""
FEED = {'sequence': 154, 'shape_engines': {'packages': [
    {'shape': 'q4_lite', 'platform': 'linux-x86_64', 'backend': 'cuda', 'variant': 'cuda13', 'version': '0.1.78', 'url': 'x.tar.gz', 'size': 1, 'sha256': 'aa'},
    {'shape': 'q4_lite', 'platform': 'macos-arm64', 'backend': 'metal', 'variant': '', 'version': '0.1.75.1', 'url': 'old.tar.gz', 'size': 2, 'sha256': 'bb'},
    {'shape': 'q4_lite', 'platform': 'macos-arm64', 'backend': 'metal', 'variant': '', 'version': '0.1.77',
     'url': 'strata-q4-lite-0.1.77-macos-arm64-metal.tar.gz', 'size': 2943456, 'sha256': '16438884c4b57e53494457bb6ab0bf825bfd81db132d725e9383519efca408ab'},
    {'shape': 'hy4', 'platform': 'macos-arm64', 'backend': 'metal', 'variant': '', 'version': '0.1.99', 'url': 'h.tar.gz', 'size': 3, 'sha256': 'cc'}]}}


class ReleaseTests(unittest.TestCase):
    def test_newest_release_is_read_from_its_own_files(self):
        r = layout.parse_release('v0.2.29', 'https://example.invalid/v0.2.29', SUMS, INSTALL_MANIFEST, FEED)
        self.assertEqual((r['mode'], r['tag'], r['control_version'], r['engine_version']), ('latest', 'v0.2.29', '0.1.77', '0.1.77'))
        self.assertEqual(r['engine_dir'], '0.1.77-macos-arm64-metal')            # the newest Mac engine of this shape, not another shape's
        self.assertEqual(r['control_archive'], {'name': 'strata-control-0.1.77-macos-arm64.tar.gz', 'size': 43839840,
                                                 'sha256': '0bc5d71cad5a5a1ec324878bb16538413d9d5725e549c46a070baafdb90f7566'})
        self.assertEqual(r['installer']['sha256'], 'd67f9fb21904dad2f19909452e67b79ba7f0fc93454b9447c3a02b91fc0002e4')
        self.assertNotIn('engine_binary_sha256', r)                              # nothing to hold a newer release to
        with self.assertRaises(ValueError):
            layout.parse_release('v1', 'f', SUMS, 'linux-x86_64 0.1.78 a.tar.gz 5b24 1\n', FEED)
        with self.assertRaises(ValueError):
            layout.parse_release('v1', 'f', SUMS, INSTALL_MANIFEST, {'shape_engines': {'packages': FEED['shape_engines']['packages'][:1]}})
        with self.assertRaises(ValueError):
            layout.parse_release('v1', 'f', 'abc  other.sh\n', INSTALL_MANIFEST, FEED)

    def test_home_keeps_the_release_it_was_installed_with(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)/'home'
            fresh = Layout(home=home, models=Path(tmp)/'models')
            pinned = layout.manifest()['release']
            self.assertTrue(fresh.strict and not fresh.recorded)
            self.assertEqual(fresh.terminal.name, pinned['control_version'])
            self.assertFalse(home.exists())
            r = layout.parse_release('v0.2.29', 'https://example.invalid/v0.2.29', SUMS, INSTALL_MANIFEST, FEED)
            fresh.record(dict(r, base_config='strata-custom.json'))
            again = Layout(home=home, models=Path(tmp)/'models')
            self.assertTrue(again.recorded and not again.strict)
            self.assertEqual((again.terminal.name, again.engine.parent.name, again.base_config.name),
                             ('0.1.77', '0.1.77-macos-arm64-metal', 'strata-custom.json'))
            self.assertEqual(again.env()['STRATA_UPDATE_FEED'], 'https://example.invalid/v0.2.29')   # the release it has, not the newest


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.l = Layout(home=Path(self.tmp.name)/'home', models=Path(self.tmp.name)/'models')
        self.base = base_config(self.l)

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_settings(self):
        before = json.dumps(self.base)
        cfg = render(self.base, self.l, SETTINGS, 123, 'ab'*32)
        self.assertEqual(json.dumps(self.base), before)   # the setup-written config is not modified
        merged, pack, a = str(self.l.merged_trunk), str(self.l.pack), cfg['args']
        self.assertEqual(a[:6], ['--pack', pack, '--native', merged, '--native-dense-gguf', merged])
        self.assertEqual(a[a.index('--ple-gguf')+1], str(self.l.shard2))
        self.assertEqual(a[a.index('--spec')+1], '3')
        self.assertEqual(a[-4:], ['--mtp', str(self.l.mtp_rt), '--conversation-cache-min-free-mib', '512'])
        self.assertEqual((cfg['mtp'], cfg['drafting'], cfg['parallel']), (True, 'mtp', 2))
        self.assertEqual(cfg['model_name'], 'qwen4-35b-a3b-tyne-kor-multilingual')
        self.assertEqual(cfg['tokenizer'], pack+'/tokenizer')
        self.assertEqual(cfg['own_gguf_files'], {'shard1': merged, 'shard2': str(self.l.shard2)})
        self.assertEqual(cfg['merged_adapter']['head_sha256'], 'ab'*32)
        self.assertEqual(cfg['custom_bytes'], 123)
        self.assertEqual(cfg['args_written'][cfg['args_written'].index('--spec')+1], '2')
        self.assertNotIn('--mtp', cfg['args_written'])
        self.assertEqual(list(cfg)[-3:], ['merged_adapter', 'undeclared_tool_calls', 'parallel'])

    def test_mtp_off_one_slot(self):
        s = dict(SETTINGS, mtp=False, slots=1, context=32768, reasoning_effort='high', conversation_cache_min_free_mib=2560, vram_reserve_mib=1024)
        cfg = render(self.base, self.l, s, 1, 'cd'*32)
        a = cfg['args']
        self.assertNotIn('--mtp', a)
        self.assertEqual(a[a.index('--spec')+1], '2')
        self.assertEqual(a[a.index('--max-context')+1], '32768')
        self.assertEqual(a[a.index('--vram-reserve-mib')+1], '1024')
        self.assertEqual(a[-2:], ['--conversation-cache-min-free-mib', '2560'])
        self.assertEqual((cfg['mtp'], cfg['drafting'], cfg['effort']), (False, 'off', 'high'))
        self.assertNotIn('parallel', cfg)

    def test_models_folder_can_move(self):
        moved = Layout(home=self.l.home, models=Path(self.tmp.name)/'elsewhere')
        cfg = render(self.base, moved, SETTINGS, 1, 'ab'*32)       # the base config still names the old folder
        old, new = str(self.l.models), str(moved.models)
        self.assertEqual(cfg['args'][cfg['args'].index('--ple-gguf')+1], str(moved.shard2))
        self.assertEqual(cfg['own_gguf_files']['shard2'], str(moved.shard2))
        self.assertEqual(cfg['merged_adapter']['path'], str(moved.adapter))
        self.assertNotIn(old, json.dumps(cfg))
        self.assertIn(new, json.dumps(cfg))

    def test_rendering_twice_is_stable(self):
        once = render(self.base, self.l, SETTINGS, 5, 'ef'*32)
        self.assertEqual(render(once, self.l, SETTINGS, 5, 'ef'*32), once)
        self.assertEqual(sum(x == '--mtp' for x in once['args']), 1)

    def test_undeclared_tool_calls_is_written_only_when_on(self):
        self.assertEqual(SETTINGS['undeclared_tool_calls'], 'call')                                   # this repository's default
        on = render(self.base, self.l, SETTINGS, 5, 'ef'*32)
        self.assertEqual(on['undeclared_tool_calls'], 'call')
        text = dict(SETTINGS, undeclared_tool_calls='text')                                           # Strata's own default
        self.assertNotIn('undeclared_tool_calls', render(self.base, self.l, text, 5, 'ef'*32))
        self.assertNotIn('undeclared_tool_calls', render(on, self.l, text, 5, 'ef'*32))               # and it can be turned off again


class SettingsTests(unittest.TestCase):
    def test_local_override_and_validation(self):
        real = layout.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'strata').mkdir()
            (root/'config').mkdir()
            (root/'strata/settings.json').write_text(json.dumps(SETTINGS))
            layout.ROOT = root
            try:
                self.assertEqual(layout.settings(), SETTINGS)
                (root/'config/strata.local.json').write_text('{"slots": 1, "mtp": false}')
                self.assertEqual((layout.settings()['slots'], layout.settings()['mtp']), (1, False))
                for bad in ('{"slotz": 1}', '{"slots": 0}', '{"reasoning_effort": "medium"}', '{"bridge_port": 18086}', '{"reasoning_effort_cap": "high"}'):
                    (root/'config/strata.local.json').write_text(bad)
                    with self.assertRaises(SystemExit, msg=bad):
                        layout.settings()
            finally:
                layout.ROOT = real


class InstallerTests(unittest.TestCase):
    def test_check_reports_and_writes_nothing(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('strata_install', ROOT/'strata/install.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            l = Layout(home=Path(tmp)/'home', models=Path(tmp)/'models')
            args = argparse.Namespace(check=True, step=None, full_hash=False, allow_hash_mismatch=False, pinned=False)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                module.Installer(l, args).main()
            self.assertEqual(stop.exception.code, 1)
            lines = [line for line in out.getvalue().splitlines() if line.startswith('[')]
            self.assertEqual([re.match(r'\[\w+\]\s+([\w-]+):', line).group(1) for line in lines], module.STEPS)
            for step in ('models', 'terminal', 'prepare', 'merge', 'pack', 'mtp', 'config'):
                self.assertTrue(any(line.startswith(f'[todo] {step}:') for line in lines), step)
            self.assertIn('will install the newest release', out.getvalue())
            args.pinned = True
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                module.Installer(l, args).main()
            self.assertIn('will install the pinned v0.2.28', out.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])


FAKE_SERVER = """import argparse, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
p = argparse.ArgumentParser()
for flag in ('--engine', '--config'): p.add_argument(flag)
p.add_argument('--port', type=int)
a = p.parse_args()
class H(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        body = json.dumps({'status': 'ok', 'service': 'strata', 'loaded': True}).encode()
        self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
ThreadingHTTPServer(('127.0.0.1', a.port), H).serve_forever()
"""


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def fetch(port, path):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=2) as response:
        return json.load(response)


class InstallerModeTests(unittest.TestCase):
    def test_pinned_is_refused_on_a_home_installed_from_another_release(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('strata_install_modes', ROOT/'strata/install.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            l = Layout(home=Path(tmp)/'home', models=Path(tmp)/'models')
            l.record(layout.parse_release('v0.2.29', 'https://example.invalid/v0.2.29', SUMS, INSTALL_MANIFEST, FEED))
            args = argparse.Namespace(check=True, step=None, full_hash=False, allow_hash_mismatch=False, pinned=True)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                module.Installer(l, args).main()
            self.assertIn('v0.2.29', str(stop.exception))
            self.assertIn('QWEN4_STRATA_HOME', str(stop.exception))
            installer = module.Installer(l, argparse.Namespace(check=True, step=None, full_hash=False, allow_hash_mismatch=False, pinned=False))
            self.assertTrue(installer.pinned('thing', 'aa', None) and installer.pinned('thing', 'aa', 'aa'))
            with contextlib.redirect_stdout(io.StringIO()) as note:
                self.assertFalse(installer.pinned('thing', 'aa', 'bb'))      # newest release: a difference is reported, not fatal
            self.assertIn('differs', note.getvalue())
            strict = Layout(home=Path(tmp)/'other', models=Path(tmp)/'models')
            with self.assertRaises(SystemExit):
                module.Installer(strict, args).pinned('thing', 'aa', 'bb')   # pinned: it must match

    def test_cleanup_removes_only_what_the_merge_needed(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('strata_install_cleanup', ROOT/'strata/install.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            l = Layout(home=Path(tmp)/'home', models=Path(tmp)/'models')
            l.record(layout.parse_release('v0.2.29', 'https://example.invalid/v0.2.29', SUMS, INSTALL_MANIFEST, FEED))
            base_pack = l.pack.parent/'plain-model-pack'
            for path in (l.trunk, l.merged_trunk, l.expert_profile, l.engine, Path(str(l.trunk)+'.prepared.json'),
                         l.pack/'index.txt', base_pack/'index.txt', l.base_config):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('x')
            # setup wrote the base config when the home was somewhere else: only the pack's name is used
            l.base_config.write_text(json.dumps({'args': ['--pack', '/elsewhere/packs/plain-model-pack', '--native', 'x']}))
            installer = module.Installer(l, argparse.Namespace(check=False, step='cleanup', full_hash=False, allow_hash_mismatch=False, pinned=False))
            installer.pack_done = lambda: (True, 'pack')
            installer.merge_done = lambda: (False, 'the merged trunk has an unknown head')
            self.assertFalse(installer.cleanup_done()[0])
            with self.assertRaises(SystemExit):
                installer.cleanup_do()                                        # the merge is not validated: nothing is removed
            self.assertTrue(l.trunk.is_file() and base_pack.is_dir())
            installer.merge_done = lambda: (True, 'head')
            with contextlib.redirect_stdout(io.StringIO()):
                installer.cleanup_do()
            self.assertFalse(l.trunk.exists() or base_pack.exists())
            self.assertTrue(l.merged_trunk.is_file() and (l.pack/'index.txt').is_file() and l.expert_profile.is_file())
            self.assertTrue(installer.cleanup_done()[0])
            done, detail = installer.prepare_done()                           # and prepare is not run again for it
            self.assertTrue(done and 'removed after the merge' in detail, detail)
            installer.merge_done = lambda: (False, 'unknown head')
            self.assertEqual(installer.prepare_done(), (False, 'the prepared trunk is missing'))


class StackTests(unittest.TestCase):
    """Start and stop the real stack.py and the real bridge against a stand-in for Strata's server."""

    def test_launch_bridge_and_stop(self):
        import stack
        if any(stack.occupied(port) for port in stack.LLAMA_PORTS):
            self.skipTest('the llama.cpp stack is running; stack.py refuses to start beside it')
        with tempfile.TemporaryDirectory() as tmp:
            l = Layout(home=Path(tmp)/'home', models=Path(tmp)/'models')
            (l.terminal/'serve').mkdir(parents=True)
            l.python.parent.mkdir(parents=True)
            l.python.symlink_to(sys.executable)
            (l.terminal/'serve/server.py').write_text(FAKE_SERVER)
            port, bridge, codex = free_port(), free_port(), free_port()
            l.config.write_text(json.dumps({'port': port, 'model_name': 'stand-in'}))
            override = Path(tmp)/'settings.json'
            override.write_text(json.dumps({'port': port, 'bridge_port': bridge, 'codex_port': codex}))
            env = dict(os.environ, QWEN4_STRATA_HOME=str(l.home), QWEN4_MODELS_DIR=str(l.models), QWEN4_STRATA_SETTINGS=str(override))
            proc = subprocess.Popen([sys.executable, str(ROOT/'strata/stack.py')], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                info = None
                for _ in range(100):
                    try:
                        info = fetch(bridge, '/__compat/info')
                        break
                    except OSError:
                        self.assertIsNone(proc.poll(), 'stack.py exited early')
                        time.sleep(0.1)
                self.assertIsNotNone(info, 'the bridge never came up')
                self.assertEqual((info['backend_port'], info['reasoning_effort_cap'], info['listen_host']), (port, 'low', '127.0.0.1'))
                self.assertEqual(fetch(bridge, '/health')['service'], 'strata')    # the bridge forwards to the server
                tools = None
                for _ in range(50):
                    try:
                        tools = fetch(codex, '/_local_tool_proxy_health')
                        break
                    except OSError:
                        time.sleep(0.1)
                self.assertEqual(tools, {'service': stack.CODEX_MARKER, 'upstream': f'http://127.0.0.1:{port}'})
                self.assertEqual(fetch(codex, '/health')['service'], 'strata')     # the Codex tool bridge forwards to the server too
                self.assertTrue((l.logs/'codex-tool-proxy.pid').is_file())
                pids = {name: int((l.logs/f'strata-{name}.pid').read_text()) for name in ('stack', 'server', 'bridge')}
                self.assertEqual(pids['stack'], proc.pid)
                second = subprocess.run([sys.executable, str(ROOT/'strata/stack.py')], env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(second.returncode, 0)                                # a second launch reports and leaves it alone
                self.assertIn(f'http://127.0.0.1:{port}', second.stdout)
                stop = subprocess.run([sys.executable, str(ROOT/'strata/stack.py'), '--stop'], env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(stop.returncode, 0, stop.stdout+stop.stderr)
                self.assertEqual(proc.wait(timeout=30), 0)
                self.assertFalse(stack.occupied(port) or stack.occupied(bridge) or stack.occupied(codex))
                self.assertEqual([p.name for p in l.logs.glob('*.pid')], [])
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=30)
                proc.stdout.close()

    def test_refuses_before_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, QWEN4_STRATA_HOME=str(Path(tmp)/'home'), QWEN4_MODELS_DIR=str(Path(tmp)/'models'))
            env.pop('QWEN4_STRATA_SETTINGS', None)
            run = subprocess.run([sys.executable, str(ROOT/'strata/stack.py')], env=env, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn('strata/install.sh', run.stderr)
            self.assertEqual(list(Path(tmp).iterdir()), [])


class BenchAndCodexTests(unittest.TestCase):
    def test_tool_bridge_declares_only_discovered_tools(self):
        from tool_proxy import promote_discovered
        body = {'tools': [{'type': 'function', 'name': 'shell'}, {'type': 'namespace', 'name': 'fs', 'tools': [{'name': 'read'}]}],
                'input': [{'type': 'message'}, {'type': 'tool_search_output', 'tools': [
                    {'type': 'function', 'name': 'shell'}, {'type': 'function', 'name': 'fetch_issue'},
                    {'type': 'namespace', 'name': 'fs', 'tools': [{'name': 'read'}, {'name': 'list'}]}]}]}
        out = promote_discovered(body)
        self.assertEqual([t['name'] for t in out['tools']], ['shell', 'fs', 'fetch_issue'])
        self.assertEqual([t['name'] for t in out['tools'][1]['tools']], ['read', 'list'])
        self.assertEqual(promote_discovered({'input': 'text'}), {'input': 'text', 'tools': []})

    def test_codex_profile_matches_the_launcher_settings(self):
        import tomllib
        import launch
        s = dict(layout.settings(), codex_port=18555, context=32768, reasoning_effort='high')
        values = launch.codex_settings(s, 'some-model')
        text = launch.profile_text(values)
        self.assertEqual(tomllib.loads(text), values)                      # the profile file says exactly what the launcher passes
        self.assertEqual(values['model_providers']['strata']['base_url'], 'http://127.0.0.1:18555/v1')
        self.assertEqual(values['features'], {'apps': False, 'plugins': True})   # account connectors stay off for the local model
        self.assertEqual((values['model_context_window'], values['model_auto_compact_token_limit']), (32768, 24576))
        self.assertTrue(Path(values['model_catalog_json']).is_file())
        flags = dict(launch.flat(values))
        self.assertEqual(flags['model_providers.strata.wire_api'], 'responses')
        self.assertEqual(launch.toml_value(False), 'false')
        with tempfile.TemporaryDirectory() as tmp:
            target = launch.install_profile(values, home=tmp)
            self.assertEqual((target.name, target.read_text()), ('strata.config.toml', text))
            launch.install_profile(dict(values, model='other'), home=tmp)    # its own file is rewritten
            self.assertIn('model = "other"', target.read_text())
            target.write_text('model = "mine"\n')
            with self.assertRaises(SystemExit):
                launch.install_profile(values, home=tmp)                       # someone else's profile is left alone
            self.assertEqual(target.read_text(), 'model = "mine"\n')
        with tempfile.TemporaryDirectory() as tmp:
            clash = Path(tmp)/'settings.json'
            clash.write_text(json.dumps({'codex_port': layout.settings()['port']}))
            before = os.environ.get('QWEN4_STRATA_SETTINGS')
            os.environ['QWEN4_STRATA_SETTINGS'] = str(clash)
            try:
                with self.assertRaises(SystemExit):
                    layout.settings()                                          # the three ports must differ
            finally:
                os.environ.pop('QWEN4_STRATA_SETTINGS') if before is None else os.environ.update(QWEN4_STRATA_SETTINGS=before)

    def test_notice_names_the_codex_prompt_in_the_catalog(self):
        prompt = json.loads((ROOT/'strata/codex/models.json').read_text())['models'][0]['model_messages']['instructions_template']
        notice = (ROOT/'NOTICE.md').read_text()
        self.assertIn(hashlib.sha256(prompt.encode()).hexdigest(), notice)     # a changed prompt needs a changed notice
        self.assertIn('Apache License', (ROOT/'licenses/Apache-2.0.txt').read_text()[:400])

    def test_charts_are_current_and_their_numbers_are_in_the_benchmark_tables(self):
        check = subprocess.run([sys.executable, str(ROOT/'bench/make_charts.py'), '--check'], capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)       # docs/img matches bench/charts.json
        tables = (ROOT/'docs/benchmarks.md').read_text()
        charts = json.loads((ROOT/'bench/charts.json').read_text())['charts']
        bars = [bar for chart in charts for panel in chart['panels'] for row in panel['rows'] for bar in row['bars']]
        self.assertEqual(len(bars), 24)
        for bar in bars:
            self.assertIn(bar['source'], tables)                                  # every plotted number is in the table view
            for value in bar.get('mean_of', [bar.get('value')]):
                self.assertIn(f'{value:,}', bar['source'].replace(' /', ''))       # and is the number that text shows
        for doc in ('README.md', 'README.ko.md', 'docs/benchmarks.md', 'docs/benchmarks.ko.md'):
            text = (ROOT/doc).read_text()
            for chart in charts:
                self.assertIn(chart['file'], text, doc)

    def test_effort_cases_grade_against_executed_code(self):
        import effort_cases as cases
        buggy = cases.run_tests(cases.BUGGY)
        self.assertLess(buggy['passed'], buggy['total'])
        fixed = ("def average(values):\n    present = [x for x in values if x is not None]\n"
                 "    return float(sum(present) / len(present)) if present else None\n\n"
                 "def rolling_average(values, window):\n    if type(window) is not int or window <= 0:\n        raise ValueError('window')\n"
                 "    return [average(values[i:i+window]) for i in range(len(values)-window+1)]\n")
        self.assertEqual(cases.run_tests(fixed)['passed'], len(cases.TESTS))
        with self.assertRaises(ValueError):
            cases.validate_code('import os\n')
        self.assertEqual([c['id'] for c in cases.analysis_cases()], ['analysis_tenant_cache', 'analysis_path_patch', 'analysis_retry_inventory'])
        self.assertEqual(cases.score({'a': True, 'b': [1]}, {'a': 1, 'b': [1]}), (1, 2))   # 1 is not accepted for a bool
        real = json.loads((ROOT/'bench/fixtures/real_source_case.json').read_text())
        self.assertEqual(len(real['expected']), 8)


if __name__ == '__main__':
    unittest.main()
