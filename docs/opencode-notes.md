# OpenCode with a local model: notes from a first session

*1 December 2026, polwarth (RTX 3060 12 GB, 128 GB RAM, Linux Mint)*

## Why

The aim is to learn how unattended coding works on an always-on machine, using a local model. Interactive coding stays with Claude and Claude Code. Speed matters less than reliability: a slow agent that checks its own work is more useful here than a fast one that doesn't.

## Setup

- **Model:** `qwen3.6:35b-200k`, Qwen3.6-35B-A3B at Q4_K_M, served by Ollama. The 200K context comes from a derived model, since `/set parameter num_ctx` did not take effect: a Modelfile containing `FROM qwen3.6:35b` and `PARAMETER num_ctx 204800`, built with `ollama create`. It's a 35B mixture-of-experts model with about 3B active parameters, so it runs at roughly 37–39 tok/s on the 3060 even though the 22 GB of weights don't all fit in VRAM.
- **Harness:** OpenCode 2.x. Version 2 had a long public beta but has been OpenCode's main release since October 2026; some docs and guides online still say "beta".
- **Connecting OpenCode to Ollama:** a config copied from a v1-era web guide didn't make the model appear. OpenCode 2 is meant to find a local Ollama on `127.0.0.1:11434` by itself, with no config. That didn't work at first; after the v1 config was moved aside and polwarth was updated and rebooted, discovery worked. `ollama launch opencode --model qwen3.6:35b-200k` worked throughout as a fallback.
- **Check the model and its context** with `ollama ps` while OpenCode is working. The `CONTEXT` column should show 204800.

## The acronym task

The prompt: write a Python program to create a bucket of the acronyms in a body of text, where an acronym is a sequence of letters and digits that starts with a capital letter, followed by a string containing at least one capital letter or digit.

- **First version:** the regex had no word boundaries, so it found acronyms inside other words: "xABC" gave "ABC", "50GB" gave "GB", "fooBarBAZ" gave "BarBAZ". Its lookahead looked as if it enforced the rule but did nothing (the leading capital always satisfied it); a separate `any(...)` check did the real work. It interpreted "bucket" as acronyms grouped by length, and also gave counts. Its sample text contained only standalone acronyms, so it never exposed the bug.
- **After one precise bug report:** it added proper boundaries with `(?<![A-Za-z0-9])` and `(?![A-Za-z0-9])`, removed the useless lookahead, and broke nothing else.
- **Still open:** accented capitals at the start of a word ("ÉCOLE" gives "COLE", because the boundary checks are ASCII-only; `(?<!\w)` and `(?!\w)` would fix that); "ABC_DEF" gives "ABC" and "DEF", which the spec doesn't settle; and its "boundary test" is a `print`, not an assertion, so it can never fail.
- **Comparison:** the same model in plain `ollama run` reasoned through the edge cases in its thinking and wrote a correct regex first time. But its "example output" included a result the code cannot produce, because it predicted the output instead of running the code. Inside the harness, it wrote faster but deliberated less. That's one sample each, so it's suggestive only.

## Git and GitHub

- Asked to initialise a repository, it ran `git init` and offered to commit. It did **not** suggest a `.gitignore`. When prompted, it created a Python one and committed it first, before any code. Good, but it had to be told.
- It asked before every commit. That's right for interactive use; unattended runs will need that behaviour set deliberately.
- The branch was named `master` (git's default with nothing configured). GitHub uses `main`, so set `git config --global init.defaultBranch main`.
- Commits run as the local user, so they carry my normal git identity.
- **GitHub:** OpenCode kept hitting an authentication problem when trying to create the remote repository, so I created it myself. Credentials should stay with me anyway: authenticate `gh` or git once by hand, and let the agent only push to remotes that already exist.

## Lessons so far

1. **The harness doesn't verify anything unless something makes it.** Both the plain model and the harness produced plausible but unchecked results (made-up output, a check that could never fail). The fix is to give the agent a failing test suite and the instruction "make these tests pass": TDD for the agent.
2. **Precise feedback works.** A specific bug report produced a clean, targeted fix. The next step is to replace my bug reports with tests, so the loop runs without me.
3. **State conventions explicitly.** Things like `.gitignore`, branch names and `venv` (not `.venv`) aren't defaults the agent picks up by itself. Put them in the project instructions (an `AGENTS.md` file) so every run sees them.
4. **Keep the agent away from secrets and from account-level actions** (creating repos, changing visibility). Do those by hand.
5. **The harness slows each step down; the model doesn't get slower.** Speed held at about 37–39 tok/s throughout, but agent steps add up: tool calls, re-reading files and thinking all generate tokens.

## Next steps

- Write a pytest file for the acronym spec covering word boundaries, McDonald-style CamelCase, digits, single capitals, Unicode and underscores, and see whether OpenCode can make it pass without help.
- Add an `AGENTS.md` with house conventions.
- Try a non-interactive run with `opencode run "..."` and see what it does without anyone to ask.
- Later: run it from cron as an unprivileged user, and compare with Pi or Hermes Agent.
