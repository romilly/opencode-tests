#!/usr/bin/env bash
# Run OpenCode in a container against one project.
#
#   run-opencode.sh PROJECT_DIR                         # interactive TUI
#   run-opencode.sh PROJECT_DIR run --auto "a task"     # unattended; args go to opencode
#
# The container sees only the project (read-write), your global CLAUDE.md and skills
# (read-only), and this directory's config (read-only). No SSH keys, git or gh
# credentials, or other files from your home directory are mounted, so the agent can
# commit but can't push, and can't reach other projects.
#
# Settings (environment variables):
#   HELPERS_DIR       claude-code-helpers clone (default ~/git/active/claude-code-helpers)
#   OPENCODE_MODEL    model to use, e.g. ollama/qwen4-200k (":latest" is added to an
#                     untagged Ollama name), or llamacpp/qwen4 with llamacpp/serve.sh
#                     running (default: as in opencode.json)
#   OPENCODE_TIMEOUT  stop the run after this long (default 4h; any `timeout` duration)
#   OPENCODE_MEMORY   memory limit (default 16g)
#   OPENCODE_CPUS     CPU limit (default 8)
#   ANTHROPIC_API_KEY passed into the container, by name only (never on the command line),
#                     when set: for anthropic/... models. Only the model needs it.
#   OPENCODE_WEB=1    let the agent use OpenCode's websearch and webfetch tools, which
#                     opencode.json otherwise denies. (The shell can still reach the
#                     network either way; this governs only OpenCode's own web tools.)
#   REBUILD=1         rebuild the image, e.g. to pick up a new OpenCode release

set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "usage: $0 PROJECT_DIR [opencode arguments...]" >&2
    exit 2
fi

PROJECT=$(readlink -f "$1")
shift
HERE=$(dirname "$(readlink -f "$0")")
HELPERS=$(readlink -f "${HELPERS_DIR:-$HOME/git/active/claude-code-helpers}")
IMAGE=opencode-agent

if ! git -C "$PROJECT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "$PROJECT is not a git repository; refusing to let an agent loose on it." >&2
    exit 1
fi

if [[ "${REBUILD:-0}" == 1 ]]; then
    docker build --no-cache --build-arg UID="$(id -u)" --build-arg GID="$(id -g "$(id -un)")" \
        -t "$IMAGE" "$HERE"
elif ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    docker build --build-arg UID="$(id -u)" --build-arg GID="$(id -g "$(id -un)")" -t "$IMAGE" "$HERE"
fi

# A different model, or web access, means a copy of the config with those changes.
# OpenCode names untagged Ollama models with ":latest" (ollama/qwen4-200k:latest), so add
# it if missing. Web access removes the deny rules for OpenCode's web tools.
CONFIG="$HERE/opencode.json"
if [[ ${OPENCODE_MODEL:-} == ollama/* && ${OPENCODE_MODEL#*/} != *:* ]]; then
    OPENCODE_MODEL="$OPENCODE_MODEL:latest"
fi
if [[ -n "${OPENCODE_MODEL:-}" || "${OPENCODE_WEB:-}" == 1 ]]; then
    CONFIG=$(mktemp --suffix=.json)
    trap 'rm -f "$CONFIG"' EXIT
    python3 -c 'import json, sys
config = json.load(open(sys.argv[1]))
if sys.argv[2]:
    config["model"] = sys.argv[2]
if sys.argv[3] == "1":
    config["permissions"] = [rule for rule in config["permissions"]
                             if rule["action"] not in ("websearch", "webfetch")]
json.dump(config, open(sys.argv[4], "w"), indent=2)' \
        "$HERE/opencode.json" "${OPENCODE_MODEL:-}" "${OPENCODE_WEB:-}" "$CONFIG"
    chmod 644 "$CONFIG"
fi

# The agent commits under its own identity, naming the model, so its commits are easy
# to tell apart from yours. (Passing an empty name, as happened when the host's git
# config had no user.name, makes every commit fail.)
MODEL_NAME=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["model"])' "$CONFIG")
AGENT_NAME="OpenCode agent ($MODEL_NAME)"
AGENT_EMAIL="opencode-agent@$(hostname)"

# Allocate a terminal only when there is one (not under cron).
TTY_FLAGS=()
[[ -t 0 && -t 1 ]] && TTY_FLAGS=(-it)

# The project is mounted at the same path as on the host, because the scripts in a
# venv/ have the venv's absolute path in their #! line.
# start-opencode.sh waits until OpenCode can see the model before starting it; see that
# script for why.
# A cloud model's key goes in by name, so its value never appears in the process list.
KEY_ARGS=()
[[ -n "${ANTHROPIC_API_KEY:-}" ]] && KEY_ARGS+=(-e ANTHROPIC_API_KEY)

timeout --foreground "${OPENCODE_TIMEOUT:-4h}" docker run --rm --init "${TTY_FLAGS[@]}" "${KEY_ARGS[@]}" \
    --name "opencode-$(basename "$PROJECT")-$$" \
    --add-host=host.docker.internal:host-gateway \
    --memory "${OPENCODE_MEMORY:-16g}" --cpus "${OPENCODE_CPUS:-8}" --pids-limit 1024 \
    --cap-drop ALL --security-opt no-new-privileges \
    -e GIT_AUTHOR_NAME="$AGENT_NAME" -e GIT_AUTHOR_EMAIL="$AGENT_EMAIL" \
    -e GIT_COMMITTER_NAME="$AGENT_NAME" -e GIT_COMMITTER_EMAIL="$AGENT_EMAIL" \
    -v "$PROJECT:$PROJECT" -w "$PROJECT" \
    -v "$HELPERS/resources/CLAUDE.md:/home/agent/.claude/CLAUDE.md:ro" \
    -v "$HELPERS/resources/skills:/home/agent/.claude/skills:ro" \
    -v "$CONFIG:/etc/opencode/opencode.json:ro" \
    -v "$HERE/unattended.md:/home/agent/.config/opencode/unattended.md:ro" \
    -v opencode-agent-data:/home/agent/.local/share/opencode \
    -v "$HERE/start-opencode.sh:/home/agent/start-opencode.sh:ro" \
    --entrypoint /home/agent/start-opencode.sh \
    "$IMAGE" "$@"
