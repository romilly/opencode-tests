#!/usr/bin/env bash
# Try several values of --n-cpu-moe (how many layers keep their MoE experts in system RAM)
# with llama-bench, and append the results to results/bench/sweep.csv.
# Fewer layers on the CPU is faster, until the GPU runs out of memory.
# Usage: sweep.sh MODEL [NCMOE values...]    e.g. sweep.sh qwen4-200k 99 32 28 24 20
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${LLAMACPP_DIR:-$HOME/git/external/llama.cpp}"
MODEL="${1:?usage: sweep.sh MODEL [NCMOE values...]}"; shift
[ $# -gt 0 ] || set -- 99 32 28 24 20
FILE="${MODEL_FILE:-$("$HERE/model-file.sh" "$MODEL" | head -1)}"
OUT="$HERE/../results/bench/sweep.csv"
mkdir -p "$(dirname "$OUT")"

"$HERE/free-gpu.sh"
echo "Model file: $FILE"
for n in "$@"; do
    echo "--- n-cpu-moe $n"
    rows=$("$DIR/build/bin/llama-bench" -m "$FILE" -ngl 99 --n-cpu-moe "$n" -fa 1 \
        -ctk q8_0 -ctv q8_0 -p 4096 -n 256 -r 2 -o csv ${EXTRA_ARGS:-} 2>"$HERE/sweep-$n.log")
    if [ $? -ne 0 ] || [ -z "$rows" ]; then
        echo "failed (probably out of GPU memory): see llamacpp/sweep-$n.log"
        continue
    fi
    [ -s "$OUT" ] || echo "$rows" | head -1 | sed 's/^/model_name,/' > "$OUT"
    echo "$rows" | tail -n +2 | sed "s/^/$MODEL,/" | tee -a "$OUT"
done
