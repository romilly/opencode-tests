#!/usr/bin/env bash
# Unload every Ollama model so llama.cpp gets the whole GPU, and wait until the memory is
# actually released (ollama stop returns before it is). Ollama itself keeps running.
for model in $(ollama ps | awk 'NR>1{print $1}'); do
    echo "Unloading $model from Ollama"
    ollama stop "$model"
done
for _ in $(seq 60); do
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
    [ "$used" -lt 1000 ] && break
    sleep 1
done
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
