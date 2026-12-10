"""Install Strata (Metal) with the Tyne-kor model, the multilingual LoRA merged into the output head, and the MTP draft layer.

  strata/install.sh                 run every step that is not done yet, with the newest Strata release
  strata/install.sh --pinned        install the Strata versions pinned in manifests/strata.json instead
  strata/install.sh --check         report the state of each step; change nothing
  strata/install.sh --step merge    run one step (models, llama-tools, terminal, prepare, merge, pack, mtp, config, cleanup)
  strata/install.sh --full-hash     also hash the 23 GB trunk(s) against the manifest (about two minutes each)

Every step checks its own result first and is skipped when it is already in place, so a stopped install
is resumed by running the same command again. Nothing outside the Strata home and the models folder is written.

A new home gets the newest Strata release; the release it got is recorded in <home>/release.json and later
runs keep using it. With --pinned, and only then, files produced by the install must match the hashes in the
manifest; with the newest release they are compared and reported, and the numerical check of the merge decides.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import urllib.parse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/'scripts'))
from download_models import download, install_models, sha256  # noqa: E402
from layout import ROOT, Layout, _get, resolve_latest, settings, sha256_bytes  # noqa: E402
from render_config import render  # noqa: E402

STEPS = ['models', 'llama-tools', 'terminal', 'prepare', 'merge', 'pack', 'mtp', 'config', 'cleanup']
LLAMA = ROOT/'bin/llama-b12987'
PREPARE_FREE_GIB = 32   # setup writes about 27 GB of prepared files
MERGE_FREE_GIB = 4      # head files (2.1 GB, removed afterwards) + the 0.5 GB the clone diverges by


class Installer:
    def __init__(self, layout, args):
        self.l = layout
        self.m = layout.manifest
        self.args = args
        self.s = settings()

    # ---- helpers
    def say(self, text):
        print(text, flush=True)

    def free_gib(self, path):
        path = Path(path)
        while not path.exists():
            path = path.parent
        return shutil.disk_usage(path).free / 2**30

    def need_space(self, path, gib, what):
        free = self.free_gib(path)
        if free < gib:
            raise SystemExit(f'{what} needs about {gib} GiB free at {path}; only {free:.1f} GiB is free.')

    def run(self, cmd, log, **kwargs):
        """Run a command with its output in logs/<log>; on failure show the end of that log."""
        self.l.logs.mkdir(parents=True, exist_ok=True)
        path = self.l.logs/log
        with path.open('ab') as stream:
            stream.write(('\n$ ' + ' '.join(map(str, cmd)) + '\n').encode())
            stream.flush()
            code = subprocess.run([str(c) for c in cmd], stdout=stream, stderr=subprocess.STDOUT, **kwargs).returncode
        if code:
            tail = path.read_text(errors='replace').splitlines()[-25:]
            raise SystemExit(f'Command failed ({code}); see {path}\n' + '\n'.join(tail))
        return path

    def head_tool(self, *argv):
        out = subprocess.run([str(self.l.python), '-I', str(HERE/'gguf_head.py'), '--gguf-py', str(self.l.gguf_py), *map(str, argv)],
                             capture_output=True, text=True)
        if out.returncode:
            raise SystemExit(f'gguf_head.py {argv[0]} failed:\n{out.stdout}{out.stderr}')
        return json.loads(out.stdout.strip().splitlines()[-1])

    def pinned(self, what, actual, expected):
        """Compare a produced file with the validated one. Only a pinned install has to match."""
        if not expected or actual == expected:
            return True
        if self.l.strict and not self.args.allow_hash_mismatch:
            raise SystemExit(f'{what}: SHA-256 {actual} differs from the pinned {expected}\n'
                             'Re-run with --allow-hash-mismatch to continue anyway (the numerical check still applies).')
        note = 'differs from the pinned one' if self.l.strict else f"differs from the one validated with {self.m['release']['tag']}"
        self.say(f'  [i] {what} {note} ({actual[:12]})')
        return False

    # ---- steps: each has done() -> (bool, detail) and do()
    def models_done(self):
        try:
            for path in (self.l.shard1, self.l.shard2, self.l.adapter):
                if not path.is_file():
                    return False, f'{path.name} is missing in {self.l.models}'
            return True, str(self.l.models)
        except OSError as exc:
            return False, str(exc)

    def models_do(self):
        install_models(False)   # resumes partial downloads; verifies size and SHA-256 of all three files

    def llama_tools_done(self):
        missing = [n for n in ('llama-export-lora', 'llama-quantize') if not (LLAMA/n).is_file()]
        return (not missing, 'bin/llama-b12987' if not missing else 'missing ' + ', '.join(missing))

    def llama_tools_do(self):
        # The pinned llama.cpp archive also carries the two merge tools. Loaded by path: this file is named install.py too.
        spec = importlib.util.spec_from_file_location('llama_install', ROOT/'scripts/install.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.install_engine()

    def terminal_done(self):
        if not self.l.recorded:
            which = f"the pinned {self.m['release']['tag']}" if self.args.pinned else 'the newest release'
            return False, f'Strata Terminal is not installed (will install {which})'
        version = self.l.terminal/'VERSION'
        ok = version.is_file() and version.read_text().strip() == self.l.release['control_version'] and self.l.python.is_file()
        label = f"{self.l.release['tag']} / Control {self.l.release['control_version']} ({self.l.release.get('mode', 'pinned')})"
        return ok, label if ok else f'Strata Terminal {label} is not installed'

    def choose_release(self):
        """Which Strata release this home uses: the one it already recorded, else the pinned or the newest one."""
        if self.l.recorded:
            return self.l.release
        if self.args.pinned:
            release = dict(self.m['release'], mode='pinned')
        else:
            self.say('  looking up the newest Strata release')
            try:
                release = resolve_latest(self.m['release']['repo'])
            except (OSError, ValueError, KeyError) as exc:
                raise SystemExit(f'Could not read the newest Strata release ({exc}). Check the network and run again, '
                                 f"or install the pinned {self.m['release']['tag']} with --pinned.")
        self.say(f"  Strata {release['tag']}: Control {release['control_version']}, Metal engine {release['engine_version']}")
        return release

    def terminal_do(self):
        if platform.system() != 'Darwin' or platform.machine() != 'arm64':
            raise SystemExit('This Strata build requires macOS on Apple Silicon (arm64).')
        release = self.choose_release()
        self.l.use(release)
        installer = self.l.downloads/release['installer']['name']
        if 'size' in release['installer']:
            # Pinned: fetch the archives ourselves first; the official installer only checks them against its own manifest.
            for item in (release['installer'], release['control_archive'], release['engine_archive']):
                download(f"{release['feed']}/{item['name']}", self.l.downloads/item['name'], item['size'], item['sha256'])
        else:
            data, _ = _get(f"{release['feed']}/{release['installer']['name']}")
            if sha256_bytes(data) != release['installer']['sha256']:
                raise SystemExit("install.sh does not match the release's SHA256SUMS.txt; nothing was run.")
            installer.parent.mkdir(parents=True, exist_ok=True)
            installer.write_bytes(data)
        env = dict(self.l.env(), STRATA_BIN_DIR=str(self.l.home/'bin'), STRATA_FEED=release['feed'])
        self.run(['/bin/sh', installer], 'strata-install.log', env=env, cwd=self.l.home)
        version = self.l.terminal/'VERSION'
        if not (version.is_file() and version.read_text().strip() == release['control_version'] and self.l.python.is_file()):
            raise SystemExit(f"The installer finished but {self.l.terminal} is not version {release['control_version']}; "
                             'the release feed may have moved. See logs/strata-install.log.')
        self.l.record(release)

    def prepare_done(self):
        prep = self.m['prepare']
        note = ''
        if self.l.trunk.is_file():
            size = self.l.trunk.stat().st_size
            if size != prep['trunk_size'] and (self.l.strict or size == 0):
                return False, f'{self.l.trunk.name} has an unexpected size (an interrupted prepare?)'
        elif self.l.merged_trunk.is_file() and self.merge_done()[0]:
            note = ' (the prepared trunk was removed after the merge)'    # only the merge reads it; see cleanup
        else:
            return False, 'the prepared trunk is missing'
        for path in (Path(str(self.l.trunk)+'.prepared.json'), self.l.expert_profile, self.l.base_config, self.l.engine):
            if not path.exists():
                return False, f'{path.name} is missing'
        return True, str(self.l.prepared) + note

    def prepare_do(self):
        prep = self.m['prepare']
        self.need_space(self.l.data, PREPARE_FREE_GIB, 'Preparing the model')
        cmd = [self.l.python, self.l.terminal/'setup.py', '--family', prep['family'], '--model', prep['base_model'],
               '--custom-label', prep['custom_label'], '--gguf-dir', self.l.models,
               '--gguf-file', f'shard1={self.l.shard1}', '--gguf-file', f'shard2={self.l.shard2}',
               '--data-dir', self.l.data, '--context', str(self.s['context']), '--kv', 'int8',
               '--effort', 'low', '--thinking', 'on', '--mtp', 'off', '--drafter', 'off', '--loop', 'off', '--vision', 'none',
               '--parallel', '1', '--host', '127.0.0.1', '--port', str(self.s['port']), '--yes', '--no-start', '--no-browser']
        self.say('  preparing the trunk view and the pack (a few minutes; progress in logs/strata-prepare.log)')
        self.run(cmd, 'strata-prepare.log', env=dict(self.l.env(), STRATA_CONTROL_INSTALL='1'), cwd=self.l.home)
        self.find_base_config()
        ok, detail = self.prepare_done()
        if not ok:
            others = sorted(p.name for p in self.l.engine.parent.parent.glob('*') if p.is_dir()) if self.l.engine.parent.parent.is_dir() else []
            if others and self.l.engine.parent.name not in others:
                raise SystemExit(f"setup installed engine {', '.join(others)} but the manifest pins {self.l.engine.parent.name}. "
                                 'The release feed moved; see "Pinned versions" in docs/strata.md.')
            raise SystemExit(f'setup finished but {detail}; see logs/strata-prepare.log')
        self.pinned('Strata engine binary', sha256(self.l.engine), self.l.release.get('engine_binary_sha256'))
        self.pinned('Expert profile', sha256(self.l.expert_profile), prep.get('expert_profile_sha256'))

    def find_base_config(self):
        """The run config setup wrote for the plain custom model. Its file name is Strata's choice and has changed between versions."""
        if self.l.base_config.is_file():
            return
        label, found = self.m['prepare']['custom_label'], []
        for path in self.l.terminal.glob('*.json'):
            if path.name == self.m['serve']['config'] or '.previous' in path.name:
                continue
            try:
                cfg = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if isinstance(cfg, dict) and cfg.get('custom') and cfg.get('display_name') == label and '--native' in cfg.get('args', []):
                found.append(path)
        if not found:
            return
        newest = max(found, key=lambda path: path.stat().st_mtime)
        self.l.record(dict(self.l.release, base_config=newest.name))
        self.say(f'  run config written by setup: {newest.name}')

    def merge_done(self):
        if not self.l.merged_trunk.is_file():
            return False, 'the merged trunk is missing'
        actual = self.head_tool('sha', '--gguf', self.l.merged_trunk)['sha256']
        want = self.m['merge']['head_q8_sha256']
        if actual == want:
            return True, f'head {actual[:12]} matches the pinned merged head'
        report = self.l.merged_dir/'lora-validation.json'
        if report.is_file() and json.loads(report.read_text()).get('head_sha256') == actual:
            return True, f'head {actual[:12]} (not the pinned one, but it passed the numerical check)'
        return False, f'merged trunk has an unknown head {actual[:12]}'

    def merge_do(self):
        merge = self.m['merge']
        if self.l.merged_trunk.exists():
            raise SystemExit(f'{self.l.merged_trunk} exists but is not a validated merge; move it away and run again.')
        self.need_space(self.l.data, MERGE_FREE_GIB, 'Merging the LoRA')
        work = self.l.tmp/'merge'
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        self.l.merged_dir.mkdir(parents=True, exist_ok=True)
        try:
            base = self.head_tool('extract', '--trunk', self.l.trunk, '--out', work/'head-base-q8.gguf')
            self.pinned('Prepared output head', base['sha256'], self.m['prepare']['base_head_sha256'])
            self.run([LLAMA/'llama-export-lora', '-m', work/'head-base-q8.gguf', '--lora', self.l.adapter,
                      '-t', str(merge['threads']), '-o', work/'head-f16.gguf'], 'strata-lora-merge.log')
            self.run([LLAMA/'llama-quantize', '--pure', '--output-tensor-type', 'q8_0', work/'head-f16.gguf',
                      work/'head-q8.gguf', 'Q8_0', str(merge['threads'])], 'strata-lora-merge.log')
            partial = Path(str(self.l.merged_trunk)+'.partial')
            partial.unlink(missing_ok=True)
            report = self.head_tool('splice', '--trunk', self.l.trunk, '--head-q8', work/'head-q8.gguf',
                                    '--head-f16', work/'head-f16.gguf', '--out', partial)
            self.pinned('Merged F16 head', report['head_f16_sha256'], merge['head_f16_sha256'])
            report['matches_pinned_head'] = self.pinned('Merged Q8 head', report['head_sha256'], merge['head_q8_sha256'])
            partial.replace(self.l.merged_trunk)
            (self.l.merged_dir/'lora-validation.json').write_text(json.dumps(report, indent=2)+'\n')
            self.say(f"  merged head {report['head_sha256'][:12]}, cosine to the LoRA correction {report['lora_delta_cosine_after_q8']:.6f}")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def pack_done(self):
        needed = ['index.txt', 'conversions.json', 'dense.bin', 'tokenizer/tokenizer.json']
        missing = [n for n in needed if not (self.l.pack/n).is_file()]
        if missing:
            return False, 'missing ' + ', '.join(missing)
        differ = [name for name, want in self.m['merge']['pack_sha256'].items()
                  if not (self.l.pack/name).is_file() or sha256(self.l.pack/name) != want]
        if differ and self.l.strict:
            return False, f'{differ[0]} differs from the pinned pack'
        note = '' if not differ else f" ({len(differ)} of {len(self.m['merge']['pack_sha256'])} files differ from the build validated with {self.m['release']['tag']})"
        return True, str(self.l.pack) + note

    def pack_do(self):
        if self.l.pack.exists():
            raise SystemExit(f'{self.l.pack} exists but is incomplete or different; move it away and run again.')
        partial = Path(str(self.l.pack)+'.partial')
        shutil.rmtree(partial, ignore_errors=True)
        self.run([self.l.python, '-u', self.l.terminal/'tools/iq_pack.py', '--gguf', self.l.merged_trunk, '--out', partial, '--compat-bf16'],
                 'strata-pack.log', env=self.l.env(), cwd=self.l.terminal)
        partial.replace(self.l.pack)
        ok, detail = self.pack_done()
        if not ok:
            if not self.args.allow_hash_mismatch:
                raise SystemExit(f'pack built but {detail}. Re-run with --allow-hash-mismatch to accept it.')
            self.say(f'  [!] pack built but {detail}')

    def mtp_done(self):
        mtp = self.m['mtp']
        note = self.l.mtp_dir/'mtp-source.txt'
        if not self.l.mtp_gguf.is_file() or self.l.mtp_gguf.stat().st_size == 0 or \
                (self.l.strict and self.l.mtp_gguf.stat().st_size != mtp['gguf_size']):
            return False, 'the draft layer is not converted'
        if not (self.l.mtp_rt/'draft_vocab.bin').is_file() or not note.is_file():
            return False, 'rt/draft_vocab.bin or mtp-source.txt is missing'
        # The converted file leaves the routed experts in the .strata and refers to it by path.
        if note.read_text() != str(self.l.mtp_source) or not self.l.mtp_source.is_file():
            return False, 'the .strata source the draft layer points at is not in place'
        origin = self.l.mtp_dir/'mtp-origin.json'
        which = f" (draft layer {json.loads(origin.read_text())['sha256'][:12]})" if origin.is_file() else ''
        return True, str(self.l.mtp_dir) + which

    def mtp_source_spec(self):
        """Which draft-layer file to fetch. Pinned: the manifest's. Otherwise the one the installed Strata itself pins,
        so a newer Strata brings the draft layer it was released with."""
        mtp = self.m['mtp']
        pinned = {'url': f"https://huggingface.co/{mtp['repo']}/resolve/{mtp['revision']}/{urllib.parse.quote(mtp['name'])}",
                  'size': mtp['size'], 'sha256': mtp['sha256'], 'origin': 'manifest'}
        if self.l.strict:
            return pinned
        code = ("import sys, json; sys.path.insert(0, '.'); from strata_control import qwen4_family as q; n = q.MTP_FILE; "
                "size, sha = q.FILES[n]; print(json.dumps({'name': n, 'size': size, 'sha256': sha, "
                "'remote': getattr(q, 'REMOTE_NAMES', {}).get(n, n), 'repo': q.HF_REPO}))")
        out = subprocess.run([str(self.l.python), '-I', '-c', code], capture_output=True, text=True, cwd=self.l.terminal,
                             env=dict(self.l.env(), STRATA_CONTROL_INSTALL='1'))
        try:
            found = json.loads(out.stdout.strip().splitlines()[-1])
            if out.returncode or found['name'] != mtp['name'] or not found['sha256']:
                raise ValueError('unexpected answer')
        except (ValueError, IndexError, KeyError, TypeError):
            self.say("  [i] this Strata does not say which draft-layer file it uses; taking the manifest's")
            return pinned
        return {'url': f"https://huggingface.co/{found['repo']}/resolve/main/{urllib.parse.quote(found['remote'])}",
                'size': int(found['size']), 'sha256': found['sha256'], 'origin': f"Strata Control {self.l.release['control_version']}"}

    def mtp_do(self):
        mtp = self.m['mtp']
        spec = self.mtp_source_spec()
        if spec['sha256'] != mtp['sha256']:
            self.say(f"  draft layer {spec['sha256'][:12]} from {spec['origin']} (the manifest's is {mtp['sha256'][:12]})")
        download(spec['url'], self.l.mtp_source, spec['size'], spec['sha256'])
        self.l.mtp_rt.mkdir(parents=True, exist_ok=True)
        partial = Path(str(self.l.mtp_gguf)+'.partial')
        partial.unlink(missing_ok=True)
        self.run([self.l.python, self.l.terminal/'tools/qwen4_mtp_strata_to_gguf.py', '--strata', self.l.mtp_source, '--out', partial],
                 'strata-mtp.log', env=self.l.env(), cwd=self.l.terminal)
        partial.replace(self.l.mtp_gguf)
        (self.l.mtp_dir/'mtp-source.txt').write_text(str(self.l.mtp_source))
        (self.l.mtp_dir/'mtp-origin.json').write_text(json.dumps(spec, indent=2)+'\n')
        vocab = self.l.terminal/'data/draft_vocab.bin'
        self.pinned('draft_vocab.bin', sha256(vocab), mtp['draft_vocab_sha256'])
        shutil.copyfile(vocab, self.l.mtp_rt/'draft_vocab.bin')

    def wanted_config(self):
        base = json.loads(self.l.base_config.read_text())
        head = self.head_tool('sha', '--gguf', self.l.merged_trunk)['sha256']
        return render(base, self.l, self.s, self.l.merged_trunk.stat().st_size, head)

    def config_done(self):
        if not self.l.config.is_file():
            return False, 'the serving config is not written'
        if not (self.l.base_config.is_file() and self.l.merged_trunk.is_file()):
            return False, 'earlier steps are not complete'
        same = json.loads(self.l.config.read_text()) == self.wanted_config()
        return same, str(self.l.config) if same else 'the serving config differs from strata/settings.json'

    def config_do(self):
        cfg = self.wanted_config()
        if self.l.config.exists():
            backup = self.l.config.with_suffix('.previous.json')
            shutil.copyfile(self.l.config, backup)
            self.say(f'  previous config kept as {backup.name} (restart the server to apply the new one)')
        self.l.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)+'\n')
        self.l.logs.mkdir(parents=True, exist_ok=True)

    def intermediate(self):
        """What only the merge read: the prepared trunk, and the pack setup built for the model without the LoRA.

        The server reads the merged trunk and the merged pack. The merged trunk is an APFS clone of the prepared one,
        so the two look like twice 23 GB in the folder while sharing all but about 0.5 GB on disk.
        """
        found = [self.l.trunk] if self.l.trunk.is_file() else []
        try:
            args = json.loads(self.l.base_config.read_text())['args']
            pack = self.l.pack.parent/Path(args[args.index('--pack')+1]).name
        except (OSError, ValueError, KeyError, TypeError):
            return found
        return found + ([pack] if pack != self.l.pack and pack.is_dir() else [])

    def cleanup_done(self):
        left = self.intermediate()
        return (not left, 'only the merge needed ' + ', '.join(p.name for p in left) if left else 'nothing is left over from the merge')

    def cleanup_do(self):
        for step in ('merge', 'pack'):
            ok, detail = getattr(self, step+'_done')()
            if not ok:
                raise SystemExit(f'Nothing was removed: {step} is not complete ({detail}).')
        for path in self.intermediate():
            shutil.rmtree(path) if path.is_dir() else path.unlink()
            self.say(f'  removed {path}')

    # ---- driver
    def full_hash(self):
        for what, path, want in (('prepared trunk', self.l.trunk, self.m['prepare']['trunk_sha256']),
                                 ('merged trunk', self.l.merged_trunk, self.m['merge']['merged_trunk_sha256'])):
            if path.is_file() and want:
                self.say(f'hashing the {what} ...')
                actual = sha256(path)
                self.say(f"  [{'ok' if actual == want else '!!'}] {what}: {actual}" + ('' if actual == want else f' (pinned {want})'))

    def main(self):
        self.say(f'Strata home: {self.l.home}\nModels:      {self.l.models}')
        if self.l.recorded and self.args.pinned and not self.l.strict:
            raise SystemExit(f"This home was installed with Strata {self.l.release['tag']}. To install the pinned "
                             f"{self.m['release']['tag']}, use a new folder: QWEN4_STRATA_HOME=/path ./strata/install.sh --pinned")
        steps = [self.args.step] if self.args.step else STEPS
        failed = False
        for step in steps:
            name = step.replace('-', '_')
            try:
                done, detail = getattr(self, name+'_done')()
            except (OSError, SystemExit, ValueError) as exc:
                done, detail = False, f'cannot check yet ({str(exc).splitlines()[0]})'
            if done:
                self.say(f'[ok]   {step}: {detail}')
                continue
            if self.args.check:
                self.say(f'[todo] {step}: {detail}')
                failed = True
                continue
            self.say(f'[run]  {step}: {detail}')
            getattr(self, name+'_do')()
            done, detail = getattr(self, name+'_done')()
            if not done:
                raise SystemExit(f'{step} ran but is still not complete: {detail}')
            self.say(f'[ok]   {step}: {detail}')
        if self.args.full_hash:
            self.full_hash()
        if self.args.check:
            raise SystemExit(1 if failed else 0)
        if not self.args.step:
            self.say('\nInstalled. Start it with: strata/launch.sh')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='report only; change nothing')
    parser.add_argument('--pinned', action='store_true',
                        help='install the Strata versions pinned in the manifest instead of the newest release')
    parser.add_argument('--step', choices=STEPS)
    parser.add_argument('--full-hash', action='store_true', help='also hash the 23 GB trunk(s) against the manifest')
    parser.add_argument('--allow-hash-mismatch', action='store_true',
                        help='continue when a produced artifact differs from the pinned hash (numerical checks still apply)')
    args = parser.parse_args()
    Installer(Layout(), args).main()


if __name__ == '__main__':
    main()
