#!/usr/bin/env bash
# Unload every Ollama model so llama.cpp gets the whole GPU. Ollama itself keeps running.
for model in $(ollama ps | awk 'NR>1{print $1}'); do
    echo "Unloading $model from Ollama"
    ollama stop "$model"
done
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
