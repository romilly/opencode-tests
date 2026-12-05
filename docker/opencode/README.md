# OpenCode in Docker

Runs [OpenCode](https://opencode.ai) against one project at a time, inside a container,
using a model served by Ollama on the host. Intended for unattended runs on an
always-on machine.

The global `CLAUDE.md` and skills come from a clone of
[claude-code-helpers](https://github.com/romilly/claude-code-helpers), by default
`~/git/active/claude-code-helpers` (set `HELPERS_DIR` to change it).

OpenCode's default permissions allow every action, including shell commands with your
full authority and access outside the project. The container is what limits the damage.

## What the container can and can't do

| Can | Can't |
| --- | --- |
| Read and write the project directory | See the rest of your home directory |
| Commit, using your name and email | Push, change remotes, move tags (no credentials, and denied in config) |
| Read your global `CLAUDE.md` and skills | Change them (mounted read-only) |
| Reach the network, including Ollama and PyPI | Use more than 16 GB of memory or 8 CPUs, or run longer than 4 hours (defaults) |

The worst case is a mess in one project's working tree, which git recovers. Giving the
agent its own clone or worktree makes even that harmless.

## Files

- `Dockerfile` - Ubuntu 24.04 (matching Linux Mint 22, so the project's `venv/` works
  inside the container), Python, Node (for pyright), git, ripgrep, uv and OpenCode.
- `opencode.json` - mounted at `/etc/opencode/opencode.json`, which takes precedence
  over a project's own `opencode.json`. Sets the Ollama address and model, loads
  `unattended.md`, and denies `git push`, `git remote`, `git tag`, `git config` and `gh`.
  Deny rules still apply when a run uses `--auto`.
- `unattended.md` - extra instructions for working with nobody to ask. Loaded after
  `CLAUDE.md`.
- `run-opencode.sh` - builds the image if needed and runs it.
- `start-opencode.sh` - the container's entry point. OpenCode discovers Ollama's models
  a few seconds after it starts; a run that starts sooner can't find the model and
  silently falls back to one of OpenCode's free cloud models. This script waits until
  OpenCode lists the configured model, and exits with an error after two minutes if it
  never does. Mounted at run time, so changing it needs no rebuild.

## Before the first run

1. **Ollama must accept connections from containers.** By default it listens only on
   127.0.0.1. Check with `ss -ltn | grep 11434`. To change it:

   ```bash
   sudo systemctl edit ollama
   # add:
   # [Service]
   # Environment="OLLAMA_HOST=0.0.0.0"
   sudo systemctl restart ollama
   ```

   `0.0.0.0` also exposes Ollama to your LAN, so check your firewall.
2. **Check the model name** in `opencode.json` matches `ollama list`.
3. **Make sure the user running the script can use Docker** (is in the `docker` group).

## Usage

```bash
# Interactive
docker/opencode/run-opencode.sh ~/git/active/some-project

# Unattended
docker/opencode/run-opencode.sh ~/git/active/some-project run --auto "Apply REFACTOR.md"

# Another model
OPENCODE_MODEL=ollama/qwen4:32b-a3b-200k docker/opencode/run-opencode.sh ~/agent-runs/x run --auto "..."
```

Everything after the project directory is passed to `opencode`. Settings such as the
timeout and limits are environment variables; see the top of `run-opencode.sh`.

`REBUILD=1` rebuilds the image from scratch, which picks up a new OpenCode release.

## Things to check on the first build

The OpenCode documentation doesn't cover all of these, so check them in a shell in the
container (`docker run --rm -it --entrypoint bash opencode-agent`) or in the first run:

- `opencode run --help` shows `--auto`. Without it, a run with no terminal rejects
  permission requests.
- `opencode debug paths` shows the config and data paths used above.
- In an interactive session, `/models` lists the Ollama model and the skills are
  available. OpenCode names untagged models with `:latest`
  (`ollama/qwen4-200k:latest`); `run-opencode.sh` adds it to `OPENCODE_MODEL` if missing.
- While it runs, `ollama ps` on the host shows the full context length.

If you use claude.ai skill sync, `resources/skills/synced/` is mounted too, and its
skills will be offered to the model. If that turns out to distract a small model, mount
the individual skill folders instead.
