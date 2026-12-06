#!/usr/bin/env bash
# Serve a model with llama-server on port 8080 (OpenAI-compatible API at /v1).
# Usage: serve.sh MODEL       e.g. NCMOE=28 serve.sh qwen4-200k
# Settings (environment): NCMOE (default 99 = all experts in RAM), CTX (default 65536),
# MODEL_FILE (default: Ollama's GGUF for MODEL), EXTRA_ARGS (e.g. MTP flags).
# Listens on all interfaces so the OpenCode container can reach it via host.docker.internal.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${LLAMACPP_DIR:-$HOME/git/external/llama.cpp}"
MODEL="${1:?usage: serve.sh MODEL}"
FILE="${MODEL_FILE:-$("$HERE/model-file.sh" "$MODEL" | head -1)}"

"$HERE/free-gpu.sh"
exec "$DIR/build/bin/llama-server" -m "$FILE" --alias "$MODEL" \
    --host 0.0.0.0 --port 8080 --jinja --metrics \
    -ngl 99 --n-cpu-moe "${NCMOE:-99}" -fa on -np 1 \
    -c "${CTX:-65536}" -ctk q8_0 -ctv q8_0 ${EXTRA_ARGS:-}
