#!/usr/bin/env bash
# Serve a model with llama-server on port 8080 (OpenAI-compatible API at /v1).
# Usage: serve.sh MODEL       e.g. NCMOE=28 serve.sh qwen4-200k
# Settings (environment):
#   NCMOE   layers whose MoE experts stay in system RAM (default 99 = all)
#   CTX     context length (default 65536)
#   LAZY    on/off: read tensors such as Qwen4's Engram table from disk on demand (default on)
#   MTP     set to 1 to use Ollama's second file for the model as an MTP draft head
#   MTP_N   tokens to draft per step (default 2)
#   MODEL_FILE (default: Ollama's GGUF for MODEL), EXTRA_ARGS (anything else)
# Listens on all interfaces so the OpenCode container can reach it via host.docker.internal.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${LLAMACPP_DIR:-$HOME/git/external/llama.cpp}"
MODEL="${1:?usage: serve.sh MODEL}"
FILE="${MODEL_FILE:-$("$HERE/model-file.sh" "$MODEL" | head -1)}"
ARGS=(-lzm "${LAZY:-on}")
if [ -n "${MTP:-}" ]; then
    DRAFT="$("$HERE/model-file.sh" "$MODEL" | sed -n 2p)"
    [ -n "$DRAFT" ] || { echo "No second file for $MODEL, so no MTP head" >&2; exit 1; }
    ARGS+=(-md "$DRAFT" --spec-type draft-mtp --spec-draft-n-max "${MTP_N:-2}")
fi

"$HERE/free-gpu.sh"
exec "$DIR/build/bin/llama-server" -m "$FILE" --alias "$MODEL" \
    --host 0.0.0.0 --port 8080 --jinja --metrics \
    -ngl 99 --n-cpu-moe "${NCMOE:-99}" -fa on -np 1 \
    -c "${CTX:-65536}" -ctk q8_0 -ctv q8_0 "${ARGS[@]}" ${EXTRA_ARGS:-}
