"""Install the pinned official Apple Silicon engine and optional model artifacts."""
import argparse
import json
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile
from download_models import ROOT, download, install_models, sha256


def install_engine():
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise SystemExit('The pinned engine requires macOS on Apple Silicon (arm64).')
    manifest = json.loads((ROOT/'manifests/engine.json').read_text())
    archive = download(manifest['url'], ROOT/'downloads'/manifest['asset'], manifest['size'], manifest['sha256'])
    (ROOT/'bin').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'bin', prefix='.install-') as tmp:
        staging = Path(tmp)
        with tarfile.open(archive) as tar:
            tar.extractall(staging, filter='data')
        extracted = staging/('llama-'+manifest['version'])
        binary = extracted/'llama-server'
        if not binary.is_file():
            raise ValueError('Pinned engine archive layout changed')
        if sha256(binary) != manifest['binary_sha256']:
            raise ValueError('Extracted engine SHA256 mismatch')
        target = ROOT/manifest['binary']
        if target.parent.exists():
            # Never replace an existing engine tree while a server could be using it.
            incoming = {p.relative_to(extracted):sha256(p) for p in extracted.rglob('*') if p.is_file()}
            existing = {p.relative_to(target.parent):sha256(p) for p in target.parent.rglob('*') if p.is_file()}
            if incoming != existing:
                raise ValueError('Existing engine differs; stop it and move its directory before reinstalling')
        else:
            shutil.move(str(extracted), str(target.parent))
    subprocess.run([str(target), '--version'], check=True)
    print(f'Engine verified: {manifest["version"]}', flush=True)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--engine-only', action='store_true')
    group.add_argument('--models-only', action='store_true')
    parser.add_argument('--external-mtp', action='store_true')
    args = parser.parse_args()
    if not args.models_only:
        install_engine()
    if not args.engine_only:
        install_models(args.external_mtp)


if __name__ == '__main__':
    main()
