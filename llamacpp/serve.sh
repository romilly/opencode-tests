#!/usr/bin/env bash
# Serve a model with llama-server on port 8080 (OpenAI-compatible API at /v1).
# Usage: serve.sh MODEL       e.g. NCMOE=28 serve.sh qwen4-200k
# Settings (environment):
#   NCMOE   layers whose MoE experts stay in system RAM (default 99 = all)
#   CTX     context length (default 65536)
#   LAZY    on/off: read tensors such as Qwen4's Engram table from disk on demand (default on)
#   MTP     set to 1 for speculative decoding with the model's MTP layer
#           (Qwen4 has it built into the main file, as layer 40 "nextn")
#   MTP_N   tokens to draft per step (default 2)
#   MTP_FILE a separate MTP head file, for models that ship it on its own
#   REASONING_PRESERVE  set to 1 to keep earlier turns' reasoning in the context (off by
#           default: Qwen4 thinks at length, and keeping it could push long agent runs past
#           the context; the Ollama runs it's compared with peaked at 79K without it)
#   EFFORT  reasoning effort given to the chat template, e.g. low (default: the template's own;
#           Qwen4's is high and it also accepts xhigh, low and off)
#   ALIAS   the model name the server reports and OpenCode asks for (default MODEL)
#   MODEL_FILE (default: Ollama's GGUF for MODEL), EXTRA_ARGS (anything else)
# Listens on all interfaces so the OpenCode container can reach it via host.docker.internal.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${LLAMACPP_DIR:-$HOME/git/external/llama.cpp}"
MODEL="${1:?usage: serve.sh MODEL}"
FILE="${MODEL_FILE:-$("$HERE/model-file.sh" "$MODEL" | head -1)}"
ARGS=(-lzm "${LAZY:-on}")
[ -n "${REASONING_PRESERVE:-}" ] || ARGS+=(--no-reasoning-preserve)
[ -z "${EFFORT:-}" ] || ARGS+=(--reasoning-effort "$EFFORT")
if [ -n "${MTP:-}" ]; then
    ARGS+=(--spec-type draft-mtp --spec-draft-n-max "${MTP_N:-2}")
    [ -z "${MTP_FILE:-}" ] || ARGS+=(-md "$MTP_FILE")
fi

"$HERE/free-gpu.sh"
exec "$DIR/build/bin/llama-server" -m "$FILE" --alias "${ALIAS:-$MODEL}" \
    --host 0.0.0.0 --port 8080 --jinja --metrics \
    -ngl 99 --n-cpu-moe "${NCMOE:-99}" -fa on -np 1 \
    -c "${CTX:-65536}" -ctk q8_0 -ctv q8_0 "${ARGS[@]}" ${EXTRA_ARGS:-}
