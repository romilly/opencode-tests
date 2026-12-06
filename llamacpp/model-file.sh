#!/usr/bin/env bash
# Print the GGUF file(s) Ollama stores for a model, so llama.cpp can use them without a download.
# Usage: model-file.sh MODEL     e.g. model-file.sh qwen4-200k
set -euo pipefail
ollama show --modelfile "${1:?usage: model-file.sh MODEL}" | awk '/^FROM \//{print $2}'
