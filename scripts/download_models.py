"""Download pinned public artifacts, resume partial transfers, and verify SHA256."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(url, destination, size, digest):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    def valid(path):
        return path.stat().st_size == size and sha256(path) == digest
    if destination.exists():
        if not valid(destination):
            raise ValueError(f'Existing artifact failed verification: {destination.name}')
        print(f'Verified {destination.name}', flush=True)
        return destination
    partial = destination.with_name(destination.name + '.partial')
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > size:
        raise ValueError(f'Oversized partial artifact: {partial.name}')
    if offset < size:
        headers = {'User-Agent': 'qwen4-35b-macos', 'Accept-Encoding': 'identity'}
        if offset:
            headers['Range'] = f'bytes={offset}-'
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=120) as response:
            if response.status == 206:
                match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                if not match or int(match[1]) != offset or int(match[3]) != size or int(match[2]) != size-1:
                    raise ValueError('Unexpected Content-Range; partial artifact retained')
                mode = 'ab' if offset else 'wb'
            elif response.status == 200:
                mode, offset = 'wb', 0  # server ignored Range; restart safely
            else:
                raise ValueError(f'Unexpected download status: {response.status}')
            print(f'Downloading {destination.name} ({offset}/{size} bytes)', flush=True)
            with partial.open(mode) as stream:
                while chunk := response.read(4 * 1024 * 1024):
                    if stream.tell() + len(chunk) > size:
                        raise ValueError('Download exceeds pinned size')
                    stream.write(chunk)
    if not valid(partial):
        raise ValueError(f'Size/SHA256 mismatch: {partial.name}; remove this partial before retrying')
    partial.replace(destination)
    print(f'Installed {destination.name}', flush=True)
    return destination


def model_files(include_external=False):
    files = json.loads((ROOT/'manifests/model.json').read_text())
    files += json.loads((ROOT/'manifests/adapter.json').read_text())
    return [f for f in files if include_external or not f.get('optional')]


def install_models(include_external=False, verify_only=False):
    folder = Path(os.environ.get('QWEN4_MODELS_DIR', str(ROOT/'models')))
    for item in model_files(include_external):
        name = item.get('destination', item['name'])
        target = folder/name
        if verify_only:
            if not target.is_file() or target.stat().st_size != item['size'] or sha256(target) != item['sha256']:
                raise ValueError(f'Artifact verification failed: {name}')
            print(f'Verified {name}', flush=True)
        else:
            url = f"https://huggingface.co/{item['repo']}/resolve/{item['revision']}/{urllib.parse.quote(item['name'])}"
            download(url, target, item['size'], item['sha256'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--external-mtp', action='store_true')
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    install_models(args.external_mtp, args.verify_only)
