"""Output-head operations for the LoRA merge. Run with Strata's bundled Python (it ships numpy and gguf-py):

  gguf_head.py --gguf-py DIR sha     --gguf FILE
  gguf_head.py --gguf-py DIR extract --trunk TRUNK --out HEAD_BASE
  gguf_head.py --gguf-py DIR splice  --trunk TRUNK --head-q8 Q8 --head-f16 F16 --out MERGED

`extract` writes a small GGUF holding only output.weight (and the trunk's non-tokenizer metadata), so
llama-export-lora merges the adapter into that one tensor without copying the 23 GB trunk.
`splice` copies the trunk (APFS clone when possible), overwrites the output.weight bytes with the
quantized merged head, and prints a JSON report of the numerical check. The original trunk is never written.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

TARGET = 'output.weight'


def load(args):
    sys.path.insert(0, args.gguf_py)
    import gguf
    return gguf


def head(reader):
    return next(t for t in reader.tensors if t.name == TARGET)


def tensor_sha(tensor):
    return hashlib.sha256(tensor.data).hexdigest()


def cmd_sha(gguf, args):
    t = head(gguf.GGUFReader(args.gguf))
    print(json.dumps({'tensor': t.name, 'type': t.tensor_type.name, 'sha256': tensor_sha(t)}))


def cmd_extract(gguf, args):
    r = gguf.GGUFReader(args.trunk)
    w = gguf.GGUFWriter(args.out, r.fields['general.architecture'].contents())
    for key, field in r.fields.items():
        if key.startswith(('GGUF.', 'split.', 'tokenizer.')) or key == 'general.architecture':
            continue
        w.add_key_value(key, field.contents(), field.types[0], field.types[1] if len(field.types) > 1 else None)
    t = head(r)
    w.add_tensor(t.name, t.data, raw_dtype=t.tensor_type)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()
    print(json.dumps({'tensor': t.name, 'type': t.tensor_type.name, 'sha256': tensor_sha(t), 'tensors_in_trunk': len(r.tensors)}))


def cmd_splice(gguf, args):
    import numpy as np
    src, dst = Path(args.trunk), Path(args.out)
    if dst.exists():
        raise SystemExit(f'{dst} already exists')
    base = head(gguf.GGUFReader(src))
    q = gguf.GGUFReader(args.head_q8).tensors[0]
    f = gguf.GGUFReader(args.head_f16).tensors[0]
    if q.name != TARGET or f.name != TARGET or q.tensor_type != base.tensor_type or not np.array_equal(q.shape, base.shape):
        raise SystemExit('merged head does not match the trunk head (name, type or shape)')
    if q.data.nbytes != base.data.nbytes:
        raise SystemExit('merged head byte size differs from the trunk head')
    cloned = subprocess.run(['/bin/cp', '-c', str(src), str(dst)], capture_output=True).returncode == 0
    if not cloned:
        dst.unlink(missing_ok=True)
        shutil.copyfile(src, dst)
    if os.stat(src).st_ino == os.stat(dst).st_ino:
        raise SystemExit('copy shares an inode with the original trunk; refusing to write')
    with dst.open('r+b') as out:
        out.seek(int(base.data_offset))
        data = memoryview(q.data).cast('B')
        step = 8 * 1024 * 1024
        for offset in range(0, len(data), step):
            out.write(data[offset:offset+step])
        out.flush()
        os.fsync(out.fileno())
    merged = head(gguf.GGUFReader(dst))
    if tensor_sha(merged) != tensor_sha(q):
        raise SystemExit('spliced head does not read back as written')
    # Same sampled check as the original merge: the Q8 head must still point along the LoRA correction.
    rows = len(f.data)
    idx = np.unique(np.r_[0, rows-1, np.random.default_rng(42).choice(rows, 1024, replace=False)])
    old = gguf.dequantize(base.data[idx], base.tensor_type)
    want = f.data[idx].astype(np.float32)
    got = gguf.dequantize(q.data[idx], q.tensor_type)
    delta, error = want-old, got-want
    report = {
        'replaced_tensor': TARGET, 'type': q.tensor_type.name, 'bytes': int(q.data.nbytes), 'offset': int(base.data_offset),
        'apfs_clone': cloned, 'base_head_sha256': tensor_sha(base), 'head_f16_sha256': tensor_sha(f), 'head_sha256': tensor_sha(q),
        'sampled_rows': int(len(idx)),
        'q8_relative_rmse_to_merged_head': float(np.linalg.norm(error)/np.linalg.norm(want)),
        'q8_error_norm_over_lora_delta': float(np.linalg.norm(error)/np.linalg.norm(delta)),
        'lora_delta_cosine_after_q8': float(np.sum(delta*(got-old))/(np.linalg.norm(delta)*np.linalg.norm(got-old))),
    }
    if not report['lora_delta_cosine_after_q8'] > 0.95 or not np.isfinite(got).all():
        dst.unlink()
        raise SystemExit('numerical check failed: ' + json.dumps(report))
    print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--gguf-py', required=True)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('sha')
    p.add_argument('--gguf', required=True)
    p = sub.add_parser('extract')
    p.add_argument('--trunk', required=True)
    p.add_argument('--out', required=True)
    p = sub.add_parser('splice')
    p.add_argument('--trunk', required=True)
    p.add_argument('--head-q8', required=True)
    p.add_argument('--head-f16', required=True)
    p.add_argument('--out', required=True)
    args = parser.parse_args()
    gguf = load(args)
    {'sha': cmd_sha, 'extract': cmd_extract, 'splice': cmd_splice}[args.command](gguf, args)


if __name__ == '__main__':
    main()
