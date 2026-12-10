#!/bin/bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$ROOT/scripts/common.sh"
ENGINE="${QWEN4_ENGINE:-$ROOT/bin/llama-b12987/llama-server}"
MODELS="${QWEN4_MODELS_DIR:-$ROOT/models}"
MODEL="$MODELS/Qwen4-35B-A3B-Heretic-t78-Q4_K_M-00001-of-00002.gguf"
PORT="$QWEN4_BACKEND_PORT"
CONTEXT="${QWEN4_CONTEXT}"
SLOTS="${QWEN4_SLOTS}"
CACHE_RAM="${QWEN4_CACHE_RAM}"
KV_TYPE="${QWEN4_KV_TYPE}"
if [[ ! "$CONTEXT" =~ ^[1-9][0-9]*$ || ! "$SLOTS" =~ ^[1-9][0-9]*$ ]]; then
  echo 'QWEN4_CONTEXT와 QWEN4_SLOTS에는 양의 정수를 사용하세요.' >&2; exit 2
fi
TOTAL_CONTEXT=$((CONTEXT * SLOTS))
REASONING="${QWEN4_REASONING}"
EFFORT="${QWEN4_REASONING_EFFORT}"
SPEC="${QWEN4_SPEC_MODE}"
MULTILINGUAL="${QWEN4_MULTILINGUAL}"
adapter=()
case "$MULTILINGUAL" in
  1) adapter=(--lora "$MODELS/qwen4-multilingual-fix.gguf") ;;
  0) ;;
  *) echo 'QWEN4_MULTILINGUAL: 1 또는 0을 사용하세요.' >&2; exit 2 ;;
esac
extra=(--spec-type none)
case "$SPEC" in
  mtp) extra=(--spec-type draft-mtp --spec-draft-n-max 2) ;;
  external) extra=(--spec-type draft-mtp --spec-draft-n-max 2 -md "$MODELS/mtp-Qwen4-35B-A3B-Heretic-t78-Q8_0.gguf") ;;
  none) ;;
  *) echo 'QWEN4_SPEC_MODE: mtp, external, none 중 하나를 사용하세요.' >&2; exit 2 ;;
esac
sampling=(--temp 0.7 --top-p 0.8 --top-k 20 --min-p 0 --presence-penalty 1.5)
thinking=(--reasoning "$REASONING")
if [[ "$REASONING" == on ]]; then
  sampling=(--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --presence-penalty 0)
  thinking+=(--reasoning-effort "$EFFORT")
fi
if [[ "${QWEN4_DRY_RUN:-0}" != 1 ]] && [[ ! -f "$MODEL" || ! -f "$MODELS/Qwen4-35B-A3B-Heretic-t78-Q4_K_M-00002-of-00002.gguf" ]]; then
  echo '모델 다운로드가 완료되지 않았습니다.' >&2; exit 1
fi
if [[ "${QWEN4_DRY_RUN:-0}" != 1 ]] && pgrep -f '[/]llama-server .*Qwen4-35B' >/dev/null; then
  echo '다른 Qwen4 서버가 실행 중입니다. 해당 서버를 종료한 뒤 실행하세요.' >&2
  echo '36GB 메모리에서 두 모델을 동시에 실행하지 않도록 확인합니다.' >&2
  exit 1
fi
echo "Tyne-kor Qwen4 Heretic Q4_K_M: http://127.0.0.1:$PORT"
echo "Context per slot: $CONTEXT; slots: $SLOTS; total context: $TOTAL_CONTEXT; prompt cache RAM: ${CACHE_RAM} MiB"
echo "KV cache: $KV_TYPE; Flash Attention $QWEN4_FLASH_ATTN; micro-batch $QWEN4_UBATCH"
echo "MTP: $SPEC; thinking: $REASONING; effort: $EFFORT; multilingual LoRA: $MULTILINGUAL"
echo 'Backend is loopback-only. Use the public proxy port for web/ARTEX access.'
args=(-m "$MODEL" --alias qwen4-heretic-tyne-kor \
  --host 127.0.0.1 --port "$PORT" --cors-origins "${QWEN4_CORS_ORIGINS:-localhost}" \
  -c "$TOTAL_CONTEXT" -np "$SLOTS" --no-kv-unified --cont-batching --cache-ram "$CACHE_RAM" \
  --cache-type-k "$KV_TYPE" --cache-type-v "$KV_TYPE" \
  --cache-type-k-draft "$KV_TYPE" --cache-type-v-draft "$KV_TYPE" --flash-attn "$QWEN4_FLASH_ATTN" -ub "$QWEN4_UBATCH" \
  -ngl all --load-mode mmap --lazy-mode on \
  -ot per_layer_token_embd=CPU --jinja "${thinking[@]}" \
  "${sampling[@]}" --perf -lv 3 "${extra[@]}" "${adapter[@]}")
if [[ "${QWEN4_DRY_RUN:-0}" == 1 ]]; then
  "$PYTHON_BIN" -c 'import json,sys; print(json.dumps(sys.argv[1:]))' "$ENGINE" "${args[@]}"
  exit 0
fi
exec "$ENGINE" "${args[@]}"
