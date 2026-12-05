#!/usr/bin/env bash
# Container entrypoint: start OpenCode only once it can see the configured model.
#
# OpenCode discovers Ollama's models in the background a few seconds after it starts.
# Without this wait, a run that starts straight away can't find the model and silently
# falls back to one of OpenCode's free cloud models. If the model never appears, stop
# with an error rather than run with the wrong model.
set -euo pipefail

CONFIG=${OPENCODE_CONFIG_FILE:-/etc/opencode/opencode.json}
WAIT=${OPENCODE_MODEL_WAIT:-120}
MODEL=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["model"])' "$CONFIG")

for ((waited = 0; waited < WAIT; waited += 2)); do
    if opencode models 2>/dev/null | grep -qxF "$MODEL"; then
        exec opencode "$@"
    fi
    sleep "${OPENCODE_POLL:-2}"
done

echo "start-opencode: OpenCode still can't see $MODEL after ${WAIT}s, so not starting." >&2
echo "start-opencode: the models it can see are:" >&2
opencode models >&2 || true
exit 3
