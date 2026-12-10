# Pinned artifacts and sources

**English** | [한국어](artifacts.ko.md)

Each manifest records the exact revision or version, the remote file name, the size and the SHA256. `scripts/install.sh` moves only files that pass verification to their final location. Existing files are checked for size and SHA256 too. An interrupted download resumes from `.partial`, and a checksum mismatch ends with an error.

- Engine: [ggml-org/llama.cpp b12987](https://github.com/ggml-org/llama.cpp/releases/tag/b12987), the official `llama-b12987-bin-macos-arm64.tar.gz`.
- Model: [Tyne-kor/Qwen4-35B-A3B-Heretic-GGUF](https://huggingface.co/Tyne-kor/Qwen4-35B-A3B-Heretic-GGUF/tree/4a6474d9a8d229c8bd719773d77fa90930ec99c9), two Q4_K_M shards.
- Adapter: [LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA](https://huggingface.co/LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA/tree/749eb22b014dee9a6f5a0cbf900ad28f3ecc3457); the remote `qwen4-35b-a3b-multilingual-fix.gguf` is saved locally as `qwen4-multilingual-fix.gguf`.
- The separate Q8 MTP file is optional; the current default is the built-in MTP.

The model, adapter and engine binaries are not redistributed through Git or Git LFS. For the terms of use and license of each, see the pinned sources above. This repository does not train a model or perform the Heretic conversion; it runs existing artifacts.

The base runtime uses only the Python standard library. Handling zstd-compressed requests uses `compression.zstd`, which is why Python 3.14+ is required.

## Artifacts of the Strata configuration

The pinned values are in `manifests/strata.json`.

- Strata Terminal and the Metal engine q4_lite: the newest [Niko1221/Strata release](https://github.com/Niko1221/Strata/releases) by default, read from that release's own `install-manifest.txt` and `strata-feed.json`. The official `install.sh` and `setup.py` download them and check checksums and signatures; before that, this repository checks the install script against the release's `SHA256SUMS.txt`. With `--pinned` it is Terminal 0.1.75.2 and engine 0.1.75.1 from [v0.2.28](https://github.com/Niko1221/Strata/releases/tag/v0.2.28), with the install script and archives compared with the pinned SHA-256.
- MTP draft layer: `Qwen4-35B-A3B-MTP.strata` from [strata-engine/Qwen4-35B-A3B-Strata](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/be0314cb8e869650794a139c336a62af475ec561). The file the installed Strata specifies is used: Control 0.1.77 names the newer one made from Qwen's draft layer of 2026-12-07 (`33251c4b…`, stored remotely as `Qwen4-35B-A3B-MTP-ptq-e45bb9529f2e.strata`). `--pinned` uses the earlier one in the manifest (`a88c15d2…`).
- The model and the LoRA are the same files the llama.cpp configuration uses. The Strata trunk, the merged trunk and the pack are built from them at install time and are not redistributed.
- The SHA-256 of files produced during install (the prepared trunk, the output head before and after the merge, the merged trunk, the pack files) is pinned as well. The merged output head, the merged trunk and the pack files were confirmed on 2026-12-08, by two independent runs, to come out byte-identical from the same inputs and tool versions. The prepared trunk (`trunk40.gguf`) was built from the original shards on 2026-12-08 with Control 0.1.75.2 and again on 2026-12-09 with Control 0.1.77, and both builds have the same SHA-256.
