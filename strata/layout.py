"""Where the Strata install lives, which Strata release it uses, and the settings install and launch read.

Standard library only: this module is imported by the system Python (3.14+).
"""
import hashlib
import json
import os
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SETTING_KEYS = {'host', 'port', 'bridge_port', 'codex_port', 'context', 'slots', 'mtp', 'mtp_spec', 'thinking',
                'reasoning_effort', 'reasoning_effort_cap', 'conversation_cache_min_free_mib', 'vram_reserve_mib',
                'undeclared_tool_calls'}
PLATFORM = 'macos-arm64'
SHAPE = 'q4_lite'           # the engine build Qwen4-35B-A3B needs


def manifest():
    return json.loads((ROOT/'manifests/strata.json').read_text())


def settings():
    """strata/settings.json, overridden key by key by config/strata.local.json (not in Git).

    QWEN4_STRATA_SETTINGS names another override file instead, for example a one-slot profile.
    """
    values = json.loads((ROOT/'strata/settings.json').read_text())
    named = os.environ.get('QWEN4_STRATA_SETTINGS')
    local = Path(named) if named else ROOT/'config/strata.local.json'
    if named and not local.is_file():
        raise SystemExit(f'QWEN4_STRATA_SETTINGS: {local} does not exist')
    if local.exists():
        override = json.loads(local.read_text())
        unknown = set(override) - SETTING_KEYS
        if unknown:
            raise SystemExit(f'{local.name}: unknown keys {sorted(unknown)}')
        values.update(override)
    if values['thinking'] not in ('on', 'off') or values['reasoning_effort'] not in ('off', 'low', 'high', 'xhigh'):
        raise SystemExit('thinking must be on/off and reasoning_effort one of off/low/high/xhigh')
    if values['reasoning_effort_cap'] not in ('none', 'low', 'off'):
        raise SystemExit('reasoning_effort_cap must be none, low or off')
    if values['undeclared_tool_calls'] not in ('text', 'call'):
        raise SystemExit('undeclared_tool_calls must be text or call')
    for key in ('port', 'bridge_port', 'codex_port', 'context', 'slots', 'mtp_spec', 'conversation_cache_min_free_mib', 'vram_reserve_mib'):
        if type(values[key]) is not int or values[key] <= 0:
            raise SystemExit(f'{key} must be a positive integer')
    if len({values['port'], values['bridge_port'], values['codex_port']}) != 3:
        raise SystemExit('port, bridge_port and codex_port must differ')
    return values


def _get(url, limit=4 * 1024 * 1024):
    request = urllib.request.Request(url, headers={'User-Agent': 'qwen4-35b-macos'})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(limit+1)
        if len(data) > limit:
            raise ValueError(f'{url} is larger than expected')
        return data, response.geturl()


def parse_release(tag, feed, sums_text, install_manifest_text, feed_json):
    """Turn a release's own published files into the fields the installer needs (pure: no network)."""
    sums = {}
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            sums[parts[1].lstrip('*')] = parts[0]
    if 'install.sh' not in sums:
        raise ValueError('the release lists no checksum for install.sh')
    control = next((line.split() for line in install_manifest_text.splitlines() if line.split()[:1] == [PLATFORM]), None)
    if not control or len(control) != 5:
        raise ValueError(f'the release has no Strata Terminal for {PLATFORM}')
    _, control_version, control_name, control_sha, control_size = control
    packages = feed_json.get('shape_engines', {})
    packages = packages.get('packages', []) if isinstance(packages, dict) else packages
    engines = [p for p in packages if p.get('shape') == SHAPE and p.get('platform') == PLATFORM]
    if not engines:
        raise ValueError(f'the release has no {SHAPE} engine for {PLATFORM}')
    engine = max(engines, key=lambda p: [int(x) if x.isdigit() else 0 for x in p['version'].split('.')])
    suffix = f"-{engine['variant']}" if engine.get('variant') else ''
    return {
        'mode': 'latest', 'repo': 'Niko1221/Strata', 'tag': tag, 'feed': feed,
        'installer': {'name': 'install.sh', 'sha256': sums['install.sh']},
        'control_version': control_version,
        'control_archive': {'name': control_name, 'size': int(control_size), 'sha256': control_sha},
        'engine_version': engine['version'],
        'engine_dir': f"{engine['version']}-{PLATFORM}-{engine['backend']}{suffix}",
        'engine_archive': {'name': engine['url'], 'size': int(engine['size']), 'sha256': engine['sha256']},
    }


def resolve_latest(repo='Niko1221/Strata'):
    """The newest Strata release, resolved to its tag so the whole install reads one release."""
    _, final = _get(f'https://github.com/{repo}/releases/latest', limit=8 * 1024 * 1024)
    tag = final.rstrip('/').rsplit('/', 1)[-1]
    if '/releases/tag/' not in final or not tag:
        raise ValueError(f'could not find the newest release of {repo} (got {final})')
    feed = f'https://github.com/{repo}/releases/download/{tag}'
    sums, _ = _get(f'{feed}/SHA256SUMS.txt')
    install_manifest, _ = _get(f'{feed}/install-manifest.txt')
    feed_json, _ = _get(f'{feed}/strata-feed.json')
    return parse_release(tag, feed, sums.decode(), install_manifest.decode(), json.loads(feed_json))


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class Layout:
    """Every path of one Strata home. Reads <home>/release.json when the home is installed; touches nothing else.

    A home that is not installed yet is laid out with the pinned release of the manifest until the installer
    records which release it actually installed.
    """

    def __init__(self, home=None, models=None, m=None, release=None):
        m = m or manifest()
        self.manifest = m
        self.home = Path(home or os.environ.get('QWEN4_STRATA_HOME') or ROOT/'strata-home').resolve()
        self.models = Path(models or os.environ.get('QWEN4_MODELS_DIR') or ROOT/'models').resolve()
        self.release_file = self.home/'release.json'
        self.recorded = self.release_file.is_file()
        if release is None:
            release = json.loads(self.release_file.read_text()) if self.recorded else dict(m['release'], mode='pinned')
        self.use(release)

    def use(self, release):
        m, prep, merge, mtp = self.manifest, self.manifest['prepare'], self.manifest['merge'], self.manifest['mtp']
        self.release = release
        self.strict = release.get('mode', 'pinned') == 'pinned'   # pinned: produced files must match the manifest's hashes
        self.logs = self.home/'logs'
        self.tmp = self.home/'tmp'
        self.downloads = self.home/'downloads'
        self.data = self.home/'data'
        self.terminal = self.home/'runtime/terminal'/release['control_version']
        self.python = self.terminal/'python/bin/python3'
        self.gguf_py = self.terminal/'third_party/strata-gguf-py'
        self.engine = self.home/'share/strata/components/shapes'/SHAPE/'engine'/release['engine_dir']/'strata'
        self.base_config = self.terminal/release.get('base_config', prep['base_config'])
        self.prepared = self.data/'models'/prep['family']/'prepared'/prep['base_model']
        self.trunk = self.prepared/prep['trunk']
        self.expert_profile = self.prepared/'expert-profile-40x256.bin'
        self.merged_dir = self.data/'models'/merge['merged_dir']
        self.merged_trunk = self.merged_dir/merge['merged_trunk']
        self.pack = self.data/'packs'/merge['pack']
        self.adapter = self.models/merge['adapter']
        self.mtp_source = self.data/'models'/prep['family']/'mtp-source'/mtp['name']
        self.mtp_dir = self.prepared/'mtp'
        self.mtp_gguf = self.mtp_dir/mtp['gguf']
        self.mtp_rt = self.mtp_dir/'rt'
        self.config = self.terminal/m['serve']['config']
        self.engine_log = self.logs/'strata-engine.log'
        shards = [f['name'] for f in json.loads((ROOT/'manifests/model.json').read_text()) if not f.get('optional')]
        self.shard1, self.shard2 = (self.models/name for name in shards)

    def record(self, release):
        """Remember which release this home uses, so later steps and the launcher read the same one."""
        self.home.mkdir(parents=True, exist_ok=True)
        self.release_file.write_text(json.dumps(release, indent=2)+'\n')
        self.recorded = True
        self.use(release)

    def env(self):
        """The environment Strata's own tools need: stay inside this home, and read this home's release feed.

        Without STRATA_UPDATE_FEED Strata falls back to the feed it remembers and then to the newest release,
        which can fetch a different engine than the one this home was installed with.
        """
        return dict(os.environ, STRATA_DATA_DIR=str(self.home/'runtime'), XDG_CONFIG_HOME=str(self.home/'config'),
                    XDG_CACHE_HOME=str(self.home/'cache'), XDG_DATA_HOME=str(self.home/'share'),
                    STRATA_UPDATE_FEED=self.release['feed'])
