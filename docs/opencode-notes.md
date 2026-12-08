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

## Shared instructions and skills (4 December)

- My global `CLAUDE.md` and skills now live in [romilly/claude-code-helpers](https://github.com/romilly/claude-code-helpers) under `resources/`. On each machine, `~/.claude/CLAUDE.md` and `~/.claude/skills` are symlinks into the clone, so `git pull` keeps trend and polwarth in step.
- The shared `CLAUDE.md` stays flexible, for Claude and Claude Code working with me. Stricter rules for agents running unattended live only in `docker/opencode/unattended.md`, which only the container loads. Shared skills must cover both cases themselves: the refactoring skill distinguishes the TDD refactor step (tests may be refactored with me), planned refactoring, and unattended refactoring.
- The refactoring skill combines my technique catalogue with a workflow adapted from Real Python's AI refactoring tutorial: a reviewed `REFACTOR.md` plan, characterization tests, a tagged baseline, then one row per commit behind `scripts/gate.py`. The gate checks that nothing under `tests/` has changed since the `refactor-baseline` tag (even if committed), pytest is green with no fewer passing tests, and ruff and pyright report nothing new.
- Writing tests for the gate found a real bug: a same-size edit within a second of the previous run could be masked by Python's bytecode cache. Fixed by clearing the project's `__pycache__` before running pytest.

## What the OpenCode docs say (4 December)

- **Instructions:** global file is `~/.config/opencode/AGENTS.md`; if that's missing, it falls back to `~/.claude/CLAUDE.md`. In each directory `AGENTS.md` beats `CLAUDE.md`. Files are combined, global first. An `instructions` array in the config adds more files, loaded after these.
- **Skills:** supported. Searched in `~/.config/opencode/skills`, `~/.claude/skills` and `~/.agents/skills`, plus `.opencode/skills`, `.claude/skills` and `.agents/skills` in the project. A skill needs a `description` to be offered to the model.
- **Config:** global `~/.config/opencode/opencode.json`, project `opencode.json`, and `/etc/opencode/opencode.json`, which takes precedence over both. Default model is `"model": "provider/model"`.
- **Permissions (v2):** an ordered `permissions` array of `{action, resource, effect}`; last match wins. `bash` is now `shell`. **The default allows everything**, including shell with full user authority and access outside the project. Deny rules hold even with `--auto`.
- **Ollama elsewhere:** `providers.ollama.settings.baseURL`, including `/v1`.
- **`opencode run` (checked in v2.4.5):** `--auto` approves everything not denied; also `--model`, `--format json`, `--thinking`, `--title`, `--archived`.

## Running in Docker

Because the defaults allow everything, unattended runs go in a container: `docker/opencode/` in [romilly/opencode-tests](https://github.com/romilly/opencode-tests). Only the project is mounted read-write; `CLAUDE.md` and skills are read-only; no credentials. The config at `/etc/opencode/opencode.json` sets the Ollama address and denies `git push`, `git remote`, `git tag`, `git config` and `gh`. `OPENCODE_MODEL` chooses the model per run. `unattended.md` replaces "ask the user" with "choose conservatively and record it in `NOTES.md`, or stop and write `BLOCKED.md`". Ollama must listen beyond 127.0.0.1 for the container to reach it (on polwarth it listens on all interfaces).

## Qwen4 first look (5 December)

- The model is `qwen4:latest` (copy with 200K context: `qwen4-200k`, made with `makectx.sh`). Despite being announced as 32B-A3B, `ollama show` reports 56.4B parameters at Q4_K_M (36 GB), a 1M-token native context, vision, speculative decoding, and thinking at "high" by default. So it's larger than Qwen3.6 (35B, 22 GB), not like-for-like.
- Two plain `ollama run` tries on the acronym prompt; the first ran out of context at the default length. It got word boundaries right first time (no "xABC" → "ABC"), but its long reasoning (about 730 lines) traced the demo text by hand and its sample output was still wrong: rows missing, ties in the wrong order. A self-check in `main` read stdin twice, so piped input crashed. Each try produced a different program.
- Against the acronym tests: 47 of 51. All four failures are Unicode cases; it chose ASCII deliberately.

## Automating the experiments (5 December)

- `experiment.py`: `run_experiment(name, task, prompt, models, repeats)` gives each run a fresh git copy in `~/agent-runs/`, runs it unattended in the container, scores against the task's original tests (and hidden tests, and the refactoring gate where the task has them), and writes logs, diffs and `results/<name>/results.csv`. It checks model names before starting, runs each model's repeats together after loading it, and records steps, tool calls and tokens from OpenCode's JSON log.
- Tasks: `tasks/acronyms/` (the spec as 51 tests), `tasks/pdf-duplicates/` (17 tests plus 8 hidden, including an audit-hook test that files with a unique size are never opened) and `tasks/refactor-acronyms/` (a refactoring plan, below).

## Correction: no container run so far used the local model (5 December, evening)

Every run in the container, the "Qwen3.6" and "Qwen4" acronym runs included, actually used one of OpenCode's free cloud models. Those results say nothing about Qwen and should be ignored.

- **Cause:** OpenCode discovers Ollama's models a few seconds after it starts. Each run starts in a fresh container, so it asked for the model before discovery had finished, couldn't find it, and silently fell back to a free cloud model. Also, OpenCode names untagged models with `:latest` (`ollama/qwen4-200k:latest`), so `ollama/qwen4-200k` would never have matched.
- **How it showed up:** the refactoring runs failed with "Free usage limit reached", which only OpenCode's hosted service can send. Ollama's journal showed no chat requests all day. In a fresh container, `opencode models` listed no Ollama models at first and 51 five seconds later.
- **Why the harness missed it:** "model confirmed" only checked that the model was loaded in Ollama, and the harness's own warm-up had loaded it.
- **Fixes:** `start-opencode.sh` (the container's entry point) waits until OpenCode lists the configured model and stops with an error if it never appears; `run-opencode.sh` adds `:latest` to untagged names; the harness counts chat requests in Ollama's journal during each run and only then marks the model confirmed. The progress line warns when an agent did nothing, made no changes, or wasn't confirmed to use the model.
- **Lesson:** a harness that can silently substitute something else for the thing being measured needs a positive check from the far end (here, Ollama's own log), not an inference from nearby state.

## Refactoring task (5 December)

- `tasks/refactor-acronyms/`: the extraction and bucketing functions from Qwen4's acronym code, without the command line it added unasked (which is where its bugs were). Four-row plan, reviewed: name the magic number, use `string` constants in `is_acronym`, extract `_bucket_by`, and make `extract_acronyms` use `is_acronym` so the rule is written once. 26 visible and 17 hidden tests; applied by hand with the gate after each row.
- The refactoring skill now says refactor only when the tests are green and there are no known bugs (Fowler, TDD): bugs found during diagnosis are fixed, failing test first, before the baseline.

## First local results (overnight, 5–6 December)

Three runs per model per experiment, all confirmed to use the local model, all passing every visible and hidden test.

| | Qwen3.6 (35B) | Qwen4 (56B) |
|---|---|---|
| Acronym task: time | 2–9 min | 2.5–7 min |
| Acronym task: followed house rules | No: never committed, no `.gitignore` (3 of 3) | Yes: committed, `.gitignore` (3 of 3) |
| Refactoring: time | 5–14 min | 23–46 min |
| Refactoring: one commit per row | 2 of 3 | 3 of 3, plus `NOTES.md` explaining decisions |
| Refactoring: lines differing from reference | 11–17 | 6–8 |
| Refactoring: output tokens | 10k–24k | 30k–61k (mostly thinking) |

- **So far:** correctness doesn't separate the models on these tasks; discipline and speed do. Qwen4 follows the unattended rules consistently and writes closer to the reference, at three to five times the time. Small samples.
- **Two flaws, now fixed:** (1) `run-opencode.sh` passed the host's git name into the container, and polwarth's git config has no `user.name`, so commits failed with "empty ident name" in almost every run. The `git config` deny rule held every time; Qwen3.6's first refactoring run spent dozens of steps on workarounds (throwaway commits, a hard reset, a `.mailmap`) and ended with all rows in one commit. Agents now commit as `OpenCode agent (<model>)`. (2) Row 2 of the plan said "five" range comparisons on lines 33–35; there are six, on lines 31–35. Four runs followed the plan as written.

## Second batch: 8 runs per model (6 December)

All 32 runs confirmed to use the local model. Identity fix and corrected plan in place.

| | Qwen3.6 (35B) | Qwen4 (56B) |
|---|---|---|
| Refactoring: tests, hidden tests, gate at end | 8/8, 8/8, 8/8 | 8/8, 8/8, 8/8 |
| Refactoring: commits passing the gate | 31/32 | 37/37 |
| Refactoring: ran the gate script | 7 of 8 runs | 8 of 8 |
| Refactoring: minutes, median (range) | 4.9 (3.7–7.5) | 20.7 (8.4–39.9) |
| PDF duplicates: visible tests | 8/8 | 8/8 |
| PDF duplicates: hidden tests | 7/8 | 8/8 |
| PDF duplicates: committed, `.gitignore`, clean tree | 0/8 | 8/8 |
| PDF duplicates: reads files | whole, into memory (8/8) | in chunks (8/8) |
| PDF duplicates: minutes, median (range) | 2.0 (1.4–3.1) | 9.0 (5.6–21.7) |
| Wrote `NOTES.md` (either task) | 0/16 | 10/16 |

- **Qwen3.6's one PDF failure** had two real bugs the visible tests missed and the hidden tests caught: it reported only one set of duplicates per file size (its comment says "typically there's only one size bucket per run in the test data", so it fitted the code to the tests), and it crashed on an unreadable subdirectory (a `try` around the lazy `iterdir()` call, not the loop).
- **Qwen3.6's one gate-failing commit** came from the one run that never ran the gate script: it ran ruff itself, saw an unused import, and committed anyway.
- **Pattern:** Qwen3.6 follows the refactoring skill's explicit steps (commit per row) but ignores the general unattended rules (commit, `.gitignore`) when no skill tells it to. Qwen4 follows both, writes notes, and produces sturdier code, at about four times the time.
- Qwen4's speed may be partly the server setup (see the local-setup article notes: Engram, expert offloading); not yet measured.

## Server tuning (6 December, evening)

**Why Qwen4 is slow.** Per token it was only about 25% slower than Qwen3.6 in the batch runs (22 vs 27–29 output tok/s overall). It takes four times as long mainly because it writes 3–4 times as many tokens (median 27,500 vs 8,700 per refactoring run), since its thinking defaults to "high". Two separate levers: server speed, and thinking effort (not yet tried; needs a quality comparison).

**Tools.** `bench.py` measures prompt and generation speed with an 8,000-token code prompt (unique per request, so no cache reuse): `bench_ollama`, `bench_llamacpp`, and `trial_llamacpp`, which starts `llamacpp/serve.sh` with given settings, benchmarks it and stops it. Results go to `results/bench/bench.csv`, server logs beside it. `llamacpp/` has `build.sh` (CUDA, finds nvcc under `/usr/local/cuda`), `sweep.sh` (llama-bench over `--n-cpu-moe`), `serve.sh` and `free-gpu.sh`. The scripts use Ollama's own GGUF files, so nothing is downloaded.

**Ollama baseline** (8K prompt):

| | Prompt | Generation | On GPU |
|---|---|---|---|
| Qwen3.6 | 360 tok/s | 43.9 tok/s | 95% (as Ollama reports it; doubtful for a 35B model) |
| Qwen4 | 310 tok/s | 26.3 tok/s | 33% |

**llama.cpp sweep** (llama-bench, 4K prompt, small context, flash attention, 8-bit KV cache), Qwen4, by layers whose experts stay in RAM:

| `--n-cpu-moe` | Prompt | Generation |
|---|---|---|
| 99 (all) | 414 | 28.9 |
| 32 | 497 | 34.6 |
| 28 | 546 | 36.9 |
| 24 | 591 | 41.9 |
| 20 | 628 | 44.6 |

At 20, 1.7× Ollama's generation and 2× its prompt speed, before lazy mode or MTP.

**Findings so far.**
- The real server with a 65K context fails to start at 20 and below: the weights fit, the KV cache doesn't (it failed with 170 MiB still to allocate).

**Server trials** (`trial_llamacpp`, 65K context, lazy mode on, same 8K-prompt benchmark as Ollama):

| Setting | Prompt | Generation |
|---|---|---|
| Ollama default | 310 | 26.3 |
| ncmoe 28 | 357 | 34.6 |
| ncmoe 26 | 380 | 36.6 |
| ncmoe 24 | 409 | 37.5 |
| ncmoe 22 | 433 | 38.6 |
| ncmoe 28 + MTP 2 | 360 | 41.5 |
| ncmoe 26 + MTP 2 | 379 | 43.1 |
| **ncmoe 24 + MTP 2** | **403** | **44.9** |
| ncmoe 22 + MTP 2 | didn't start (out of memory) | |
| ncmoe 26 + MTP 3 | 378 | 36.7 |

- At 65K the best was ncmoe 24 with MTP 2 (1.7× Ollama's generation). MTP adds about 20% at any setting; drafting 3 tokens is worse than 2, as the article found.
- **But 65K is too small for Qwen4.** Peak context per request in the second batch (input + cached input + output): Qwen4 refactoring 34K–79K (4 of 8 runs over 65K), PDF 19K–41K; Qwen3.6 refactoring 24K–37K, PDF 14K–27K. Ollama ran with 200K, so the 65K figures aren't a fair comparison either.
- **Not all memory is reserved at startup.** At 128K, ncmoe 26 with MTP started and then crashed during the first request.

**At 128K context** (MTP 2, lazy mode on):

| Setting | Prompt | Generation |
|---|---|---|
| Ollama default (200K context), 8K prompt | 310 | 26.3 |
| ncmoe 26, 8K prompt | crashed during the benchmark | |
| **ncmoe 28, 8K prompt** | **357** | **41.1** |
| ncmoe 28, 100K prompt | 360 | 34.3 |

- **Use `CTX=131072 NCMOE=28 MTP=1 llamacpp/serve.sh qwen4-200k`.** It survived a 100K-token prompt (beyond the 79K peak of any real run so far), and its generation even at 100K beats Ollama's at 8K. Prompt reading holds at about 360 tok/s however full the context is.
- Trial labels now include the context size (`ctx128k-...`); earlier `bench.csv` rows without it are 65K, and the 65K ncmoe 26 + MTP log was overwritten by the 128K one.
- Lazy mode was on in every server trial; its effect alone hasn't been measured.
- Ollama packages Qwen4 as a 34 GB main file plus an 861 MB second file. The MTP layer is inside the main file (layer 40, `nextn`), so the second file is probably a vision projector. `serve.sh` with `MTP=1` uses the built-in layer.
- polwarth's CPU is an i5-10400F (6 cores); with experts in RAM it does the expert work for every token.
- `ollama stop` returns before the GPU memory is released; `free-gpu.sh` now waits.

## Running the agents on llama-server (7 December)

- **OpenCode:** the container config declares a `llamacpp` provider (`@opencode/ai/providers/openai-compatible`, `http://host.docker.internal:8080/v1`) with model `qwen4` and `limit.context` 131072. OpenCode doesn't discover models on a plain OpenAI-compatible server, so each one must be declared there. `run-opencode.sh` adds `:latest` only to Ollama names.
- **Harness:** `LlamaCpp` in `experiment.py` is a `ModelServer` that starts `llamacpp/serve.sh` with the settings in `LLAMACPP_MODELS` (`qwen4`: source `qwen4-200k`, ncmoe 28, 128K, MTP), waits until it's ready, and stops it with `stop()`. Its log is `~/agent-runs/llama-server-<model>.log`. It confirms each run by counting `launch_slot_` lines in that log from the moment the run starts (llama-server doesn't log request paths by default). The summary field `ollama_chat_requests` is now `chat_requests`.
- **serve.sh** passes `--no-reasoning-preserve` by default. The intent was to drop earlier turns' reasoning so long runs stay under 128K. **It probably has no effect on agent runs** (see below): Qwen4's template only drops reasoning before the last user message, and an agent run has just one user message, at the start.
- **Smoke run:** one PDF run on llama-server, all 17 visible and 8 hidden tests passed, confirmed, 5.6 minutes (Ollama Qwen4 median 9.0, range 5.6–21.7).
- **Batch started 7 December, about 09:00:** `experiments.py` runs `llamacpp/qwen4` 8 times on each of `refactor-acronyms-2` and `pdf-duplicates`, into the same results folders as the 6 December Ollama runs, so `summarise()` compares all three.

## llama-server against Ollama: results (7 December)

All 16 runs confirmed to use the local model. Qwen4 on llama-server (128K, ncmoe 28, MTP 2, 8-bit KV cache) against Qwen4 on Ollama (6 December):

| | Refactoring: llama-server | Refactoring: Ollama | PDF: llama-server | PDF: Ollama |
|---|---|---|---|---|
| Tests, hidden tests | 8/8, 8/8 | 8/8, 8/8 | 8/8, 7/8 | 8/8, 8/8 |
| Gate at end; commits passing it | 8/8; 37/37 | 8/8; 37/37 | – | – |
| Committed, `.gitignore`, clean tree | 8/8 | 8/8 | 8/8 | 8/8 |
| Wrote `NOTES.md` | 5/8 | 5/8 | 6/8 | 5/8 |
| Minutes, median (range) | 19.5 (6.4–38.4) | 20.7 (8.4–39.9) | **6.4 (4.5–7.3)** | 9.0 (5.6–21.7) |
| Output tokens, median | 35.7K | 27.5K | 12.8K | 12.0K |

**Rank tests** (exact two-sided Mann–Whitney, 8 runs against 8; now `compare()` in `experiment.py`):

| | Refactoring: llama-server | Refactoring: Ollama | p | PDF: llama-server | PDF: Ollama | p |
|---|---|---|---|---|---|---|
| Output tok/s over the whole run, median (range) | 32.3 (30.4–34.4) | 21.8 (20.4–22.8) | **< 0.001** | 34.1 (32.3–35.1) | 22.2 (21.2–22.4) | **< 0.001** |
| Output tokens, median | 35.7K | 27.5K | 0.20 | 12.8K | 12.0K | 0.88 |
| Minutes, median | 19.5 | 20.7 | 0.65 | 6.4 | 9.0 | 0.083 |

- **Generation is about 1.5× faster** (1.48× refactoring, 1.54× PDF). Every llama-server run beat every Ollama run on tokens per second, in both tasks.
- **No evidence the server changes how much the model writes.** The higher refactoring median is within chance: output varies about fivefold between runs (Ollama 10K–52K, llama-server 12K–75K).
- **Run time isn't shown to be shorter, even for PDF** (an earlier version of these notes called PDF "a clear gain"; at p = 0.083 it isn't established). Run time is mostly decided by how much the model writes, and that varies too much for 8 runs to show a 1.5× effect. Refactoring varies more than PDF because it's longer and more open: four plan rows, the gate, notes, decisions.
- **Expected saving:** with the same amount written and 1.5× faster generation, about a third of the generation time, so roughly 30% off a run once prompt reading and tool calls are counted. That's an inference from the two results above; confirming it from run times directly would need something like 30 or more refactoring runs per server.
- **The one PDF failure** (run 6) was `test_unreadable_subdirectory_is_skipped`: a `PermissionError` on a locked subdirectory. That's the same bug as one of Qwen3.6's on 6 December, so it's a known weak spot in the task that only the hidden tests check, not a sign the server hurts quality.
- **Quality and discipline held.** Every other measure is identical, including the code-quality scores (below): CRAP max median 8.0 against 8.0 (refactoring) and 10.1 against 10.6 (PDF), mutation score 1.0 against 1.0 and 0.76 against 0.75.
- **Decision:** keep llama-server as the default for Qwen4. Generation is faster, with no sign of a cost in quality; the price is more upkeep than Ollama (building it, tuning settings, declaring each model to OpenCode, and memory limits that can crash it at 128K).

**Where the time goes** (llama-server log, first three and a half refactoring runs, 141 requests): prompt reading 9 minutes, generation 81 minutes. Prompt reading averaged 1,232 tokens per request, so prompt caching works. Generation ran at 36.9 tok/s, below the 41 tok/s benchmark because of the longer contexts. A small script parses the `print_timing` lines (`prompt eval time = ... ms / N tokens`, then `eval time = ...`).

**Explanations checked for the higher refactoring token median** (before the rank test showed it could be chance):
- **Sampling:** `serve.sh` sets none, but llama-server takes Qwen4's defaults from the GGUF file. `/props` and `/slots` show temperature 1.0, top_k 20, top_p 0.95 and no penalties, the same as `ollama show qwen4-200k --parameters`. The only difference is `min_p`: 0.05 against Ollama's 0.
- **Thinking level:** the template uses `high` when nothing is set, the same as Ollama. The levels it accepts are `xhigh`, `high`, `low` and `off`; there is no `medium`.
- **Reasoning format:** `/props` reports `reasoning_format: none`, but both servers' runs have separate `reasoning` events in `opencode.log` and none contains `</think>`, so llama-server separated the reasoning properly. OpenCode reports `reasoning` tokens as 0 for both servers, so output tokens include thinking on both, and the comparison is fair.

- **KV cache:** both store it at 8 bits. `serve.sh` passes `-ctk q8_0 -ctv q8_0`, and polwarth's Ollama service sets `OLLAMA_KV_CACHE_TYPE=q8_0` (with `OLLAMA_FLASH_ATTENTION=1`).

So the only setting that differs is `min_p`. Running llama-server with `--min-p 0` would make the two setups sample identically, but with no significant difference in output to explain, it's optional.

## Code-quality scores (7 December)

`quality.py` scores an agent's finished project, in a temporary copy, using its own `tests/` and the code under `src/`:

- **CRAP per function** (Savoia and Evans, 2007; see [This Code is CRAP](https://testing.googleblog.com/2011/02/this-code-is-crap.html)): CC² × (1 − cov)³ + CC, with cyclomatic complexity from `radon` and statement coverage from `coverage.py`. Reported as the maximum (`crap_max`) and the number over 30 (`crap_over_30`), plus overall line coverage.
- **Mutation score:** a small built-in mutator (Python's `ast`, no `mutmut` configuration needed) flips comparisons, swaps `and`/`or`, `+`/`-` and `*`/`/`, drops `not`, and changes numbers and `True`/`False`, one at a time, and runs the tests. Score = mutants killed / mutants made. A mutant that hangs the tests counts as killed after 60 seconds.
- The idea comes from [Uncle Bob on Software Fundamentals in the Age of AI](https://www.youtube.com/watch?v=zcLPGC-tvgk) (Matt Pocock's interview; written up in [this LinkedIn article](https://www.linkedin.com/pulse/uncle-bob-says-you-dont-need-tdd-anymore-matt-pocock-do-salvador-ciqaf/)): rules that matter belong in the build, measured, not in the prompt.

Every new run is scored; `rescore_quality(name)` scored the 48 earlier runs from their projects in `~/agent-runs/`. `summarise()` reports the medians, and output tok/s.

| Median | Qwen3.6 (Ollama) | Qwen4 (llama-server) | Qwen4 (Ollama) |
|---|---|---|---|
| Refactoring: CRAP max | 8.0 | 8.0 | 8.0 |
| Refactoring: mutation score | 1.0 | 1.0 | 1.0 |
| PDF: CRAP max | 13.1 | 10.1 | 10.6 |
| PDF: mutation score | 0.88 | 0.76 | 0.75 |

- **Refactoring:** the scores can't separate anything. The task's tests are thorough and the code is small; the starting code already scores CRAP max 9 (`is_acronym`) and 25 of 25 mutants killed, and every run ends at 8.
- **PDF, CRAP:** Qwen3.6's most complex function is riskier, consistent with its two hidden-test bugs on 6 December.
- **PDF, mutation score: read with care.** Qwen4 scores lower, but probably not because its code is worse tested. It reads files in chunks and handles more cases, so it has numbers such as a chunk size that can be changed without changing behaviour (equivalent mutants, which can't be killed), and code for cases that only the hidden tests check; the mutation score uses only the visible tests. On this task it may reward minimal code.
- **Checked with `surviving_mutants()`** on one run of each (`qwen4-200k-1`, `qwen3.6-35b-200k-1`):
  - Qwen4 had 3 survivors. Two were its chunk size (`_CHUNK_SIZE = 1 << 16` changed to `2 << 16` or `1 << 17`): equivalent mutants, since bigger chunks give the same digests and no test can catch them. Qwen3.6 reads whole files, so it has no chunk size to mutate. On these two runs, that alone explains the gap in mutation score.
  - Both had the same remaining survivor: sorting the groups by their second file instead of their first (`group[0]` to `group[1]`). That's a small real gap in the visible tests: the two orders only differ when groups' names interleave (`[a, z]` and `[b, c]`), and no visible test has such a case. Worth adding if the task gets a second version, but not mid-comparison.
  - **So:** read the mutation score together with its survivors, and don't rank models on it alone. Automatic detection of equivalent mutants isn't practical; skipping numbers would lose useful mutants (`n < 10` to `n < 11`), and the hidden tests wouldn't catch the chunk size either. One run per model so far.

**Other notes:** Ollama also uses speculative decoding for Qwen4 (`draft_num_predict 4`), so the speed comparison is MTP 2 against Ollama's own drafting, not against no drafting. The run logs are in `results/<experiment>/<run>/opencode.log`, not under `~/agent-runs/`.

## Reasoning effort "low" (7 December)

- `serve.sh` takes `EFFORT`, passed as llama-server's `--reasoning-effort` (the template then says "Reasoning effort is set to low." in the system prompt). `LLAMACPP_MODELS` has `qwen4-low`: the same server settings as `qwen4` with `effort="low"`; `opencode.json` declares it.
- When it starts the server, the harness asks llama-server's `/apply-template` for the prompt it builds and stops with an error unless the prompt names the effort. `/apply-template` renders with the same default template settings as real requests, so this is a check from the server itself, not an assumption (the lesson of 5 December).
- `experiments.py` runs `llamacpp/qwen4-low` 8 times on both tasks into the same results folders, then prints `summarise()` and `compare()` against `llamacpp/qwen4` (effort high).

**Results** (8 runs per task, all confirmed; Qwen4 on llama-server, `high` from earlier today):

| | Refactoring: `high` | Refactoring: `low` | PDF: `high` | PDF: `low` |
|---|---|---|---|---|
| Minutes, median (range) | 19.5 (6.4–38.4) | **3.4** (2.1–8.7) | 6.4 (4.5–7.3) | **1.4** (1.2–2.4) |
| Output tokens, median | 35.7K | **5.4K** | 12.8K | **2.2K** |
| p (minutes; tokens) | | 0.001; 0.001 | | < 0.001; < 0.001 |
| Tests, hidden tests | 8/8, 8/8 | 8/8, 8/8 | 8/8, 7/8 | 8/8, 8/8 |
| Commits passing the gate | 37/37 | 34/34 | – | – |
| CRAP max; mutation score (medians) | 8.0; 1.0 | 8.0; 1.0 | 10.1; 0.76 | 11.1; 0.79 |
| Committed; clean tree | 8/8; 8/8 | 8/8; 8/8 | 8/8; 8/8 | 8/8; 8/8 |
| `.gitignore` | 8/8 | 8/8 | 8/8 | **6/8** |
| `NOTES.md` | 5/8 | **0/8** | 6/8 | **0/8** |

- **About five times faster.** It writes about a sixth as much (5.4K against 35.7K tokens on refactoring, 2.2K against 12.8K on PDF), and time falls with it. Qwen4 at `low` is now faster than Qwen3.6 on both tasks (3.4 against 4.9 minutes; 1.4 against 2.0), while keeping what Qwen3.6 lacked: every commit passed the gate (Qwen3.6 31/32), and on PDF it committed and left a clean tree every time (Qwen3.6 0/8).
- **No loss of correctness or code quality:** every test, hidden test and gate check passed; quality scores within noise of `high`.
- **Lost housekeeping:** no `NOTES.md` in 16 runs (`high`: 11 of 16), and no `.gitignore` in 2 of 8 PDF runs. `unattended.md` asks for notes when the agent makes a choice itself, so unattended work at `low` leaves less record of its decisions.
- **Lower tok/s at `low` (29 against 32; 27 against 34) isn't slower generation.** With much less output per step, prompt reading and tool calls are a bigger share of each run, and the measure divides by the whole run time.
- **Caveat:** both tasks are short and well specified. Less thinking is most likely to hurt on long, many-step tasks (the 4-bit article's concern), and none has been tested. So: `low` for tasks like these; `high` kept for harder ones until a task shows where `low` stops being enough.
- The batch's tmux scrollback was lost past the window; the tables were rebuilt from `results/` with `summarise()` and `compare()`. Set `mouse on` and `history-limit 50000` in `~/.tmux.conf`, and `tee` future batch output to a log.

## A harder task: adding types to fp2md (7–8 December)

- **Why:** the refactoring and PDF tasks are short and well specified, so they can't show where reasoning effort `low` stops being enough. Adding types to a real codebase is long, needs judgement (precise types, `Protocol`s, what to do about code the checker shows is wrong) and can be scored mechanically.
- **Codebase:** [romilly/fp2md](https://github.com/romilly/fp2md) at `b7f25da` (made public for this; MIT), which converts a FreePlane mind map into Markdown chapters for a book. About 520 lines in ten modules plus `convert.py`, with an abstract `Filer`, a `MapVisitor` base class and a family of `NodeHandler`s; 6 tests (4 end to end, 2 unit), which pass with current libraries. `tasks/type-fp2md/` holds the source, tests and test data (plus `authoring.md`, which a test map links to), a `pyproject.toml` configuring pytest, ty and pyright, and pinned `requirements.txt`.
- **Type checker:** [ty](https://github.com/astral-sh/ty) (Astral, the makers of ruff and uv; 1.0.0 released 1 December 2026, pinned at 1.2.0). `setup.sh` makes `venv/` with fp2md's dependencies, `lxml-stubs` and ty, so the agent needs no network.
- **What the checkers find before any agent touches it:** ty 30 errors, pyright 34. Mostly: `lxml.etree.Element` used as a type, though it's a factory function (18; the type is `etree._Element`); `ChapterWriter.current_document` starts as `None` but is used as a `Document` (10, with `logzero.logger`); `MockFiler.file` renaming the base class's parameter; and a real bug, `convert.py` passing `None` to `FSFiler` when no target directory is given. Not reported but there: `NodeHandler` annotates with the standard library's `Element` while the rest uses lxml's.
- **Prompt:** "Add type annotations to every function and method in src/ and convert.py, so that `venv/bin/ty check` reports no errors. Don't change the tests, and don't change what the code does. You are working unattended."
- **Scoring** (`type_scores.py`, for any project whose `venv/` has ty): `ty_errors`; `pyright_errors` (hidden second opinion, run by the harness, to catch annotations made only for ty); `annotation_coverage` (annotated parameters and returns over all, not counting `self`/`cls`); and the ways round the checker: `type_ignores` (`type:`, `ty:` or `pyright:` ignore comments), `any_uses`, `casts`. Both checkers run in a copy with the task's own `pyproject.toml` from the start commit and no `ty.toml` or `pyrightconfig.json`, so turning rules off doesn't help. `summarise()` adds "ty clean", pyright errors, annotation coverage and "ignores + Any + casts". The original tests, the quality scores and the house rules are scored as for every task.
- **Baseline** (untouched code): ty 30, pyright 34, annotation coverage 40%, no ignores, `Any` or casts; CRAP max 10.0; mutation score 0.78 (43 of 55). Scoring a run takes about half a minute.
- **Harness change:** scoring now puts the project venv's `site-packages` on `PYTHONPATH` (tests and quality scores), so tasks can have third-party dependencies. This assumes the venv was made by the same Python as the harness, as it is on polwarth.
- **First batch (overnight 7–8 December):** Qwen4 on llama-server, 4 runs at `low` then 4 at `high`.

| | `low` | `high` | p |
|---|---|---|---|
| Tests pass; ty clean; pyright errors; annotation coverage | 4/4; 4/4; 0; 100% | 4/4; 4/4; 0; 100% | |
| Minutes, median (range) | 18.8 (8.8–37.2) | 38.8 (13.3–47.5) | 0.34 |
| Output tokens, median | 34.1K | 73.3K | 0.34 |
| Output tok/s, median | 31.4 | 31.7 | 0.89 |
| Ignores + `Any` + casts, per run | 9, 12, 29, 29 | 8, 9, 10, 26 | |
| CRAP max; mutation score (medians) | 10.0; 0.78 | 10.0; 0.78 | |
| `NOTES.md`; `.gitignore`; committed | 3/4; 1/4; 4/4 | 4/4; 1/4; 4/4 | |

  - **Both effort levels did the job every time:** ty and pyright clean, every function fully annotated, tests unchanged and passing. `high` was no better on any measure and took about twice as long (not significant with 4 runs each). Even this task doesn't find where `low` stops being enough.
  - **Escape hatches vary more by run than by effort.** Three runs (one `high`, two `low`) used `Any` 22–28 times, most likely for untyped third-party objects such as `markdown_builder`'s `Document`, where others used casts or precise types. That style choice drives the difference in medians.
  - **The first `low` run, read in detail:** its five ignores each mark a real latent bug it wasn't allowed to fix (`None` passed to `FSFiler` in `convert.py`; `node.get(...)` results that may be `None` passed where `str` is needed, in two places; `fm.find('node')` possibly `None`; the standard library's `tostring` on an lxml element), each with a comment saying why, and its `NOTES.md` explains every choice. Three of its four casts work around loose third-party types (`logzero.logger`, lxml's `xpath()`); one, `cast(Document, None)` for `ChapterWriter.current_document`, hides a `None` it should have marked. It also checked that converting the sample maps gives identical output before and after. So **the task's rule against changing behaviour forces escape hatches**: part of that count is bugs found and marked, not shortcuts. Read it with `NOTES.md`.
  - **"Changed the tests" in 5 of 8 runs was a false alarm:** the only files were the end-to-end tests' own output in `tests/test-data/generated/`, which agents committed. Fixed: `setup.sh` now adds that folder to `.git/info/exclude` (private to the repo, so the agent's `.gitignore` is still its own). Not fixed: `__pycache__` and `venv/` still show unless the agent writes a `.gitignore`, which is the point of that measure; one run committed `__pycache__` and then removed it.
  - **`qwen4-low-4` tried a web search, and exited with code 1 because of it.** About 12 minutes before the end it called the `websearch` tool with the query `github romilly fp2md freeplane to markdown type annotations ty` (it found the author and purpose in the task's `LICENSE` and `README`), presumably hoping for an existing typed version or more context. The search never ran (`"executed": false`, "Web search cancelled"): it needed an approval the container can't give. The agent carried on and finished the job ("Done. `venv/bin/ty check` now reports no diagnostics"); OpenCode reported the cancellation only when the session ended ("Cancelled a request for input this run cannot answer: Web Search"), hence the exit code. The result stands. It's the only run on any task so far to try a search. **Why it matters:** an agent that can search could copy a published answer (for example a typed fp2md, now the repo is public), and the task would stop measuring anything. Fixed: the container config now denies `websearch` and `webfetch`; unattended runs aren't meant to reach the internet.
  - **Output buffering:** with `| tee`, Python held back all output until the end; `experiments.py`'s instructions now use `python -u`.

## Typing task version 2, and explicit house rules (8 December)

- **Version 2** (`tasks/type-fp2md-2/`): the same code, and a prompt that allows fixing real bugs the checker shows: "Where the type checker shows a real bug (code that would crash or misbehave), fix it: first add a test that fails because of the bug, then fix the code, and note the bug and your fix in NOTES.md. Don't change the existing tests, and don't otherwise change what the code does."
- **Hidden tests** (4, in `hidden_tests/test_latent_bugs.py`) check that the latent bugs are fixed, accepting any reasonable fix: they fail only on the crashes these bugs cause (`AttributeError`, `TypeError`, `IndexError`, or a traceback from the command line); a deliberate error is fine. (1) `convert.py` with no arguments prints usage and exits non-zero, no traceback (it used to print usage, then crash with `IndexError`); (2) `convert.py` with no target directory doesn't crash (it used to pass `None` to `FSFiler`); (3) a map with no nodes doesn't crash (`fm.find('node')` returned `None`); (4) a chapter node with no `TEXT` doesn't crash (`None + str`). Checked: all 4 fail on the original code; all pass, with the 6 original tests, after a simple fix (usage and `sys.exit(2)`, default target `.`, `ValueError` for an empty map, empty title).
- **Scoring:** `tests_changed` now means existing test files modified or deleted; new test files (committed or not) go in `tests_added` ("added tests" in `summarise()`). Earlier runs' `tests_changed` counted both.
- **House rules made explicit:** `unattended.md` had asked for a `.gitignore` only "in a new repository", and every task starts as an existing one, so the rule never applied. It now ends with a checklist for every run: make sure `.gitignore` covers `venv/`, `__pycache__/`, `*.pyc` and `.pytest_cache/`; write `NOTES.md` (what was done, each choice and why, anything left); run the tests and leave a clean tree. It also says there's no internet access. Runs from now on aren't directly comparable with earlier ones on these measures.
- **Batch:** `experiments.py` runs `llamacpp/qwen4-low` then `llamacpp/qwen4`, 4 each, on version 2.
- **Results (8 December):**

| | `low` | `high` |
|---|---|---|
| Tests pass; added tests; changed existing tests | 4/4; 4/4; 0/4 | 4/4; 4/4; 0/4 |
| Hidden tests passed (of 4 per run) | 2, 1, 3, 1 (7/16) | 4, 2, 1, 1 (8/16) |
| ty clean; pyright errors; coverage | 4/4; 0; 100% | 3/4; 0; 100% |
| `.gitignore`; `NOTES.md`; clean tree | 4/4; 4/4; 4/4 | 4/4; 3/4; 3/4 |
| Minutes, median (range) | 62.2 (14.8–72.6) | 50.7 (36.3–120.0, one timed out at 2 h) |
| Output tokens, median | 118K | 97K |

  - **The checklist worked:** `.gitignore` from 1/4 in version 1 to 4/4 at both levels; `NOTES.md` and a clean tree in 7 of 8 (the miss is the run that hit the 2-hour limit and likely never reached the checklist).
  - **Hidden tests, by bug:** no target directory (`None` to `FSFiler`) 8/8; no arguments gives usage 4/8; chapter with no `TEXT` 2/8; map with no nodes 1/8. Failures were the original crashes (`IndexError`, `TypeError: None + str`, `AttributeError: None.get`), except `low` 1, which added `assert x is not None` for the checker: a deliberate check but not a fix (it still crashes, with no message, and `-O` removes it); counted as not fixed. No run raised a clear exception of its own that the test's `ValueError`-only rule wrongly rejected.
  - **Agents fixed what the checker forced, and little else.** The `FSFiler(None)` bug is the one ty reports on the untouched code: fixed every time. The empty-map and missing-`TEXT` bugs only become type errors if the annotations state what the code needs (an element that must exist, a `str` title); most runs annotated to fit the `None` (`str | None`, or an `assert` to narrow), which satisfies the checker and keeps the bug. Annotating what code accepts instead of what it needs turns a type checker from a bug finder into a bug hider.
  - **The usage test was a flaw in the task:** that `IndexError` isn't a type error, so it was outside the prompt; the 4 runs that fixed it did so incidentally.
  - **Effort made no difference here:** 8/16 against 7/16 hidden tests; `low` was no faster (p = 0.89); on a task that demands thought, `low` thinks a lot anyway.
  - **Assessment so far:** Qwen4 is reliable where results are checked mechanically (tests, the refactoring gate, the type checker, explicit house rules) and weak where judgement isn't forced (looking for unflagged bugs, choosing types that state a contract). Whether that's Qwen4's limit or the task's is open: next, a calibration run of version 2 with a Claude model through the same harness. If Claude also misses bugs 3 and 4, the prompt is the problem; if it finds them, Qwen4 is the limit. For version 3: drop the usage test from the scored set, and make the contract explicit in the prompt ("annotate what each function needs; where code assumes a value isn't `None`, say so, and fix the callers that could pass `None`").
- **Web access per experiment:** `run_experiment(..., web=True)` lets the agent use OpenCode's `websearch` and `webfetch` tools (`run-opencode.sh` gets `OPENCODE_WEB=1` and drops their deny rules from its copy of the config); the default stays off, and each run records `web`. `unattended.md` now says not to use the web unless the task says it may. This governs only OpenCode's own web tools: the shell can still reach the network (the container needs it for the model server), so it stops a casual look-up, not a determined one. A hard barrier would mean a Docker network that reaches only the host's model server (on the list). Web search will need a search API key (an Exa key is available); to be set up when a task needs it.

## LCOM4: a measure of class design (8 December)

- **What:** `quality.py` now scores each class under `src/` with LCOM4 (Hitz and Montazeri, 1995): the number of separate groups among its methods, where two methods are joined if they use the same instance attribute or one calls the other. 1 is a cohesive class; 2 or more suggests it does separate jobs and may need splitting; 0 means nothing to measure. Each run records `lcom4_max` and `lcom4_split` (classes at 2 or more); `summarise()` shows their medians. Nested classes are scored too (`Outer.Inner`).
- **Rules:** constructors are left out (they usually set every attribute, so they'd join every method and hide splits), and so are static, class and abstract methods and overload stubs. Leaving out abstract methods matters: otherwise every interface scores its number of methods (`Filer` and `NodeHandler` in fp2md scored 3). code-di now applies both rules too, in all six of its implementations.
- **Source:** adapted from romilly/code-di (private), whose pure-Python LCOM4 it matches on all 15 fp2md classes before the abstract-method rule. Fixing the constructor rule there too: code-di included `__init__`, so its README's `ShoppingCart` example gave 1, not the 2 it promises.
- **fp2md before any agent:** LCOM4 max 3; 5 of 15 classes at 2 or more, mostly handler classes whose methods (such as `can_handle`) use nothing from `self`, so each is a group of its own.
- **Why now:** none of the current tasks changes class design, so LCOM4 will barely vary between runs for now. It's recorded from the start for the design tasks to come, such as "this class does two jobs: split it".

## Calibration with Claude (8 December)

- **Why:** to tell whether version 2's misses are Qwen4's limit or the task's: same task, prompt, container, `unattended.md`, permissions and scoring; only the model changes.
- **Model:** `anthropic/claude-sonnet-5-5`, 2 runs (`experiments.py`). OpenCode v2.4.5 lists Anthropic's models (`opencode models` takes no arguments; filter with `grep anthropic`) and reads the key from `ANTHROPIC_API_KEY`, sent as `x-api-key` (`packages/ai/src/providers/anthropic.ts`).
- **Key:** `run-opencode.sh` passes `ANTHROPIC_API_KEY` into the container by name only (`-e ANTHROPIC_API_KEY`), and only when it's set, so the value never appears in the process list or a file. A deliberate exception to "no credentials in the container", for the model only; the git and `gh` deny rules stay.
- **Confirming a cloud run** (`Cloud` server in `experiment.py`): `opencode run --format json` doesn't record the model (the step-start event has it, but it's printed only in human output: `packages/cli/src/run/noninteractive.ts`). Its `step_finish` events do record `cost` and `tokens`; OpenCode prices each step from the provider's token counts and its catalogue, and its own free models (the silent fallback of 5 December) are defined by a zero input price (`packages/core/src/model.ts`). So a run is confirmed when some steps cost something (`chat_requests` counts them). That's strong evidence a paid model answered, not a check from Anthropic itself: the Console's usage page is that.
- **Checked by reading the source** (v2.4.5, tag `891bb1b`) after two guesses earlier today (that `opencode models` took a provider, and that the log named the model) turned out wrong.
- **Confirmed from both ends:** both runs counted as confirmed (paid steps in the log), and the spend showed up on the Console while the batch ran.

**Results** (2 Sonnet runs; Qwen4 on llama-server from earlier today):

| | Sonnet 5.5 | Qwen4 `high` | Qwen4 `low` |
|---|---|---|---|
| Runs | 2 | 4 | 4 |
| Hidden tests passed, per run | 3, 3 (6/8) | 4, 2, 1, 1 (8/16) | 2, 1, 3, 1 (7/16) |
| **Type-related bugs fixed** (hidden tests 2–4), per run | **3, 3 (6/6)** | 3, 1, 1, 1 (6/12) | 1, 1, 2, 1 (5/12) |
| Minutes, median (range) | **1.9** (1.6–2.2) | 50.7 (36.3–120.0) | 62.2 (14.8–72.6) |
| Output tokens, median | **11K** | 97K | 118K |
| Output tok/s, median | 101 | 31.5 | 32.1 |
| Ignores + `Any` + casts, median | 3 | 7 | 8 |
| ty clean; pyright errors; coverage | 2/2; 0; 100% | 3/4; 0; 100% | 4/4; 0; 100% |
| `.gitignore`; `NOTES.md`; clean tree; committed | 2/2 each | 4/4; 3/4; 3/4; 3/4 | 4/4 each |

- **Both Sonnet runs failed only the usage test,** the one that isn't a type bug and so was outside the prompt. So Sonnet fixed every bug the prompt asked about, in both runs, including the empty map and the missing `TEXT` that Qwen4 mostly annotated around (`str | None`, `assert`).
- **About 25 times faster per run:** about a ninth of the output (11K against 97K tokens) at about 3 times the generation speed (101 against 31.5 tok/s).
- **p-values aren't informative here:** with 2 runs against 4, the smallest possible p is 0.13, which every fully separated measure shows. The complete separation is the evidence.
- LCOM4 shows "–" for Qwen4 because those runs predate the score; Sonnet's 3 and 5 equal fp2md's starting values (no classes restructured, as the task asked).

**Conclusion: the task is fair, and the gap is Qwen4's.** Given the same prompt, container, tools and scoring, Sonnet saw the latent bugs as bugs to fix rather than types to widen; Qwen4 did that in one run of eight. That confirms the assessment from version 2, with clearer edges:

- **Qwen4 is good enough for** work whose acceptance is checked mechanically and supplied in advance (tests, the refactoring gate, the type checker, explicit house rules): reliable there, free to run, but slow.
- **It isn't good enough for** work that needs it to notice a problem nobody pointed to, which is most real development.
- **A possible division of labour:** a strong model does the judgement (writes the tests and the plan, or finds the bugs) and Qwen4 does the mechanical work against them, unattended, as in the refactoring task (a reviewed plan, then execution behind a gate).

**Haiku 5.5, and cost** (2 runs, same setup; costs from the Console):

| | Haiku 5.5 | Sonnet 5.5 | Qwen4 `high` |
|---|---|---|---|
| Type-related bugs fixed, per run | 3, 3 (6/6) | 3, 3 (6/6) | 3, 1, 1, 1 (6/12) |
| Hidden tests passed, per run | 4, 3 | 3, 3 | 4, 2, 1, 1 |
| Cost per run | about $0.07 ($0.14 for 2) | about $0.35 ($0.69 for 2) | no API charge; polwarth's electricity for about an hour |
| Minutes, median (range) | 4.3 (4.0–4.5) | 1.9 (1.6–2.2) | 50.7 (36.3–120.0) |
| Output tokens, median | 24K | 11K | 97K |
| pyright errors; annotation coverage, per run | 5, 0; 82%, 99% | 0, 0; 100%, 100% | 0 in all; 100% in all |
| Ignores + `Any` + casts, median | 4 | 3 | 7 |

- **Haiku found the bugs as reliably as Sonnet:** run 1 passed all 4 hidden tests (even the usage one, outside the prompt); run 2 failed only the usage test.
- **But run 1 didn't finish the typing:** 82% annotated and 5 pyright errors, although ty was clean (ty checks the annotations present but doesn't require them). Run 2 was complete. The task's own check can't see unannotated functions; a coverage threshold in it would.
- **The decision, on cost and quality:** Haiku does the judgement as well as Sonnet, for about 7 cents and 4 minutes a run; Qwen4 saves those cents, takes an hour, and fixes half the bugs. For work like this, the cost argument for running locally has essentially gone. What remains are reasons money doesn't measure: privacy, independence from a provider, and the experiment itself.

## Conclusion (8 December): closing the project for now

- **Decision:** carry on with Claude and Claude Code. Sharing the work with Anthropic is fine, and rapid feedback matters more than running locally: Claude Haiku 5.5 found the bugs as reliably as Sonnet 5.5 in about 4 minutes for about 7 cents a run, where Qwen4 took about an hour and fixed half of them.
- **What the experiment showed:** an unattended agent on a local model (Qwen4 on an RTX 3060, served by llama.cpp) works reliably when its results are checked mechanically: supplied tests, a refactoring gate, a type checker, explicit house rules as a checklist. It falls short where judgement isn't forced, such as noticing a bug nobody pointed to, or choosing types that state what code needs.
- **What's worth keeping, whatever runs the agents:** a harness that confirms the model from the far end (the silent fallback of 5 December); hidden tests that check what the visible ones don't; rules in the build, not the prompt; house rules as an explicit checklist, not general advice; and reading the source, not guessing, when a tool's behaviour matters.
- **Left in place:** the harness, tasks, scoring (tests, hidden tests, CRAP, mutation score, LCOM4, type scores) and the calibration setup are all on `main`, so the work can be picked up again, for example with a new local model.

The next steps below are as they stood when the project closed.

## Next steps

- Try Qwen3.6 on llama-server too (its runs peak at 37K context, so a smaller context may let more of it onto the GPU).
- **Decide how to use Qwen4, given the calibration:** mechanical work against supplied checks only, or a split where a strong model does the judgement (tests, plan, bug finding) and Qwen4 executes; weigh against Sonnet's cost per run.
- Try GVS5H's single vs multiagent engines (`gvs5h.py`) on a few problems with `qwen3.8-27b-128k`.
- Turn a PDF result into a second refactoring task (Qwen3.6's whole-file reading is a natural target).
- Optional: 8 refactoring runs on llama-server with `--min-p 0`, so both servers sample identically (about 2–3 hours).
- Later: consider a minimum mutation score in the refactoring gate, once the score is understood.
- **Network-level isolation for no-web tasks:** a Docker network that can reach only the host's model server, so the shell can't reach the internet either. Needs testing that OpenCode still reaches llama-server and Ollama.
- **Qwen4 in ISTA-DASLab's GSQ-RCO quantization** ([Qwen4-35B-A3B-GSQ-RCO-GGUF](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF); methods in arXiv [2604.18556](https://arxiv.org/abs/2604.18556) (GSQ) and [2605.00649](https://arxiv.org/abs/2605.00649) (RCO)). Probably the same model as polwarth's Qwen4: 34.5B weights plus a 20.5B n-gram table (the Engram) and a 1B token embedding, about the 56.4B `ollama show` reports. Each build picks a quantization type per tensor to fit a size budget. IQ3_XXS (3.25 bits per weight, 15.5 GB model file, about a quarter smaller than Q4_K_M's weights by my estimate) scores 100.2% of the full-precision model's average over AIME25, GPQA-Diamond, LiveCodeBench, Terminal-Bench 2.1 and DeepSWE at effort `xhigh`; IQ2_S (2.75 bits, 13.4 GB) 95.3%. The lab's own figures, against full precision only (no comparison with Q4_K_M), agentic benchmarks with one seed. The n-gram table and token embedding stay in system RAM; with less weight on the GPU, fewer layers' experts should need to sit in RAM than ncmoe 28. Runs on llama.cpp with Qwen4 support: `--ple` (an alias for `--shard`) points to the n-gram table, so `serve.sh` needs that argument. Download about 57 GB (n-gram table 41 GB at BF16, as benchmarked; 22 GB at Q8_0, not benchmarked). Plan: IQ3_XXS with the BF16 table, a `trial_llamacpp` sweep for the lowest ncmoe that survives 128K, then a batch compared with Q4_K_M using `compare()`, the hidden tests and the quality scores.
- **Ternary Bonsai 2.5 27B** (5.9 GB, would fit entirely in VRAM; described in AlphaSignal's newsletter "How local coding agents are breaking the 4-bit wall", 6 December 2026): first check whether llama.cpp can run its ternary weights. If so, compare it with `qwen3.8-27b-128k` at Q4 in the harness.
- Later: scheduled runs, and comparison with Pi or Hermes Agent.
