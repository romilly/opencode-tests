#!/usr/bin/env bash
# Build llama.cpp with CUDA for polwarth's RTX 3060 (compute capability 8.6).
# Rerun to update: new model architectures get fixes for weeks.
set -euo pipefail
DIR="${LLAMACPP_DIR:-$HOME/git/external/llama.cpp}"

# NVIDIA's CUDA packages install nvcc under /usr/local/cuda*/bin, which isn't on the PATH.
if ! command -v nvcc >/dev/null; then
    CUDA_BIN="$(ls -d /usr/local/cuda*/bin 2>/dev/null | sort -V | tail -1)"
    [ -n "$CUDA_BIN" ] && export PATH="$CUDA_BIN:$PATH"
fi

for tool in nvcc cmake git; do
    command -v "$tool" >/dev/null || {
        echo "$tool not found. Install with: sudo apt install nvidia-cuda-toolkit cmake build-essential git" >&2
        exit 1; }
done

[ -d "$DIR" ] || git clone https://github.com/ggml-org/llama.cpp "$DIR"
git -C "$DIR" pull --ff-only
cmake -S "$DIR" -B "$DIR/build" -DCMAKE_BUILD_TYPE=Release \
    -DGGML_CUDA=ON -DGGML_NATIVE=ON -DCMAKE_CUDA_ARCHITECTURES=86 -DLLAMA_CURL=OFF
nvcc --version | tail -1
cmake --build "$DIR/build" -j"$(nproc)" --target llama-server llama-bench
"$DIR/build/bin/llama-server" --version
