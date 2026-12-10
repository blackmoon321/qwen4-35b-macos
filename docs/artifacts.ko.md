# 고정 artifact와 출처

[English](artifacts.md) | **한국어**

각 manifest에는 정확한 revision/version, 원격 파일명, 크기, SHA256을 기록합니다. `scripts/install.sh`는 검증을 통과한 파일만 최종 위치로 이동합니다. 기존 파일도 크기와 SHA256을 확인합니다. 중단된 download는 `.partial`에서 재개하며 checksum이 맞지 않으면 오류로 종료합니다.

- Engine: [ggml-org/llama.cpp b12987](https://github.com/ggml-org/llama.cpp/releases/tag/b12987), 공식 `llama-b12987-bin-macos-arm64.tar.gz`.
- Model: [Tyne-kor/Qwen4-35B-A3B-Heretic-GGUF](https://huggingface.co/Tyne-kor/Qwen4-35B-A3B-Heretic-GGUF/tree/4a6474d9a8d229c8bd719773d77fa90930ec99c9), Q4_K_M 두 조각.
- Adapter: [LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA](https://huggingface.co/LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA/tree/749eb22b014dee9a6f5a0cbf900ad28f3ecc3457), 원격 `qwen4-35b-a3b-multilingual-fix.gguf`를 local `qwen4-multilingual-fix.gguf`로 저장.
- 별도 Q8 MTP 파일은 optional이며 현재 기본값은 내장 MTP입니다.

Model/adapter/engine binary를 Git이나 Git LFS에 재배포하지 않습니다. 각각의 사용 조건과 라이선스는 위 고정 출처를 확인합니다. 이 repository는 별도로 model을 학습하거나 Heretic 변환을 수행하지 않고 기존 artifact를 실행합니다.

기본 런타임은 Python 표준 라이브러리만 사용합니다. zstd로 압축된 request 처리에 `compression.zstd`를 사용하므로 Python3.14+를 요구합니다.

## Strata 구성의 artifact

고정 값은 `manifests/strata.json`에 있습니다.

- Strata Terminal과 Metal engine q4_lite: 기본은 [Niko1221/Strata](https://github.com/Niko1221/Strata/releases)의 최신 release이며, 그 release의 `install-manifest.txt`와 `strata-feed.json`에서 version을 읽습니다. 공식 `install.sh`와 `setup.py`가 받아 checksum과 서명을 검사하며, 이 repository는 그 전에 install script를 release의 `SHA256SUMS.txt`와 대조합니다. `--pinned`에서는 [v0.2.28](https://github.com/Niko1221/Strata/releases/tag/v0.2.28)의 Terminal 0.1.75.2와 engine 0.1.75.1을 받고, install script와 archive의 SHA-256을 고정값과 대조합니다.
- MTP draft layer: [strata-engine/Qwen4-35B-A3B-Strata](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/be0314cb8e869650794a139c336a62af475ec561)의 `Qwen4-35B-A3B-MTP.strata`. 설치된 Strata가 지정한 파일을 씁니다. Control 0.1.77은 2026-12-07의 Qwen draft layer로 만든 새 파일(`33251c4b…`, 원격 이름 `Qwen4-35B-A3B-MTP-ptq-e45bb9529f2e.strata`)을 지정합니다. `--pinned`는 manifest의 예전 파일(`a88c15d2…`)을 씁니다.
- Model과 LoRA는 llama.cpp 구성과 같은 파일을 씁니다. Strata용 trunk, merged trunk, pack은 설치할 때 이 파일들로부터 만들어지며 재배포하지 않습니다.
- 설치 중 만들어지는 파일(준비된 trunk, merge 전후 output head, merged trunk, pack 파일)의 SHA-256도 고정해 두었습니다. Merged output head, merged trunk, pack 파일은 같은 입력과 같은 tool version에서 같은 byte가 나오는 것을 2026-12-08에 두 번의 독립 실행으로 확인했습니다. 준비된 trunk(`trunk40.gguf`)는 원본 shard에서 2026-12-08에 Control 0.1.75.2로, 2026-12-09에 Control 0.1.77로 각각 만들었고 두 결과의 SHA-256이 같습니다.
