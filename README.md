# opencode-tests

Experiments with [OpenCode](https://opencode.ai) driving a local model, to learn how unattended coding works on an always-on machine.

The setup is OpenCode 2.x with `qwen3.6:35b-200k` (Qwen3.6-35B-A3B, Q4_K_M, 200K context) served by Ollama on an RTX 3060 (12 GB) with 128 GB of RAM. See [docs/opencode-notes.md](docs/opencode-notes.md) for the setup details, what happened, and the lessons so far.

## Contents

| Path | What it is |
|---|---|
| `docker/opencode/` | Runs OpenCode in a container against one project, with no credentials and only that project writable. See its README. |
| `experiment.py` | `run_experiment()`: runs a task unattended with several models, scores each run against the task's original tests, and records logs, diffs and `results/<experiment>/results.csv`. |
| `tasks/acronyms/` | The acronym spec as 51 pytest tests, for an agent to make pass. |
| `tasks/refactor-acronyms/` | The extraction and bucketing functions from Qwen4's `acronym_bucket.py` (its unrequested command line removed), with characterization tests, hidden tests and a four-row `REFACTOR.md` for the agent to apply. |
| `tasks/pdf-duplicates/` | The PDF duplicates spec (`docs/specs.md`) as 17 pytest tests, plus 8 hidden tests, for an agent to make pass. |
| `references/` | Worked solutions, kept out of `tasks/` so agents never see them. |
| `tests/` | Tests for `experiment.py`. |
| `acronym_bucket.py` | Code written by OpenCode in the first session (see below). |
| `docs/opencode-notes.md` | Notes: setup, what happened, lessons and next steps. |

## Running an experiment

From a notebook or Python prompt in this directory, with `pytest` installed:

```python
from experiment import run_experiment
results = run_experiment(
    "acronyms",
    "tasks/acronyms",
    "Create src/acronyms.py so the tests in tests/ pass. Don't change the tests.",
    ["ollama/qwen3.6:35b-200k", "ollama/qwen4:32b-a3b-200k"],
    repeats=2,
)
```

Run copies go in `~/agent-runs/acronyms/`; results go in `results/acronyms/`.

For the PDF duplicates task, the prompt is "Create src/pdf_duplicates.py so the tests in
tests/ pass. Don't change the tests." Its test file's docstring records the decisions the
spec left open: `.pdf` in any case, symlinks ignored, hard links count as one file.

`summarise("acronyms")` prints a table of per-model statistics for an experiment (pass
rates, rule-following, median and range of times, tokens), leaving out runs where the
model wasn't confirmed; it also returns the rows, for a pandas DataFrame.
`experiments.py` holds the current batch of experiments and summarises them at the end.

## GVS5H: ledger-based self-orchestration

`gvs5h.py` runs [GVS5H](https://github.com/slee-persis/GVS5H)'s benchmark with local
Ollama models: its `single` engine (one call per problem) against its `multiagent` engine
(fresh instances of the model coordinating through a plan, notes and solution on disk),
on the first few of its 100 hard LiveCodeBench problems.

```bash
git clone https://github.com/slee-persis/GVS5H ~/git/external/GVS5H   # once; needs uv
```

```python
from gvs5h import run_gvs5h
run_gvs5h(["ollama/qwen3.8-27b-128k"], problems=1)   # time one problem first
```

Use models with a large `num_ctx` (it checks, and stops if the context is too small for
`max_tokens`). Results go to `results/gvs5h/`; finished runs are skipped on a rerun.

To share results, `./bundle-results.sh` packs every experiment in `results/` (or just
the ones named) into `~/results-<date-time>.tgz`.

A refactoring experiment works the same way:

```python
run_experiment(
    "refactor-acronyms",
    "tasks/refactor-acronyms",
    "Apply the refactorings in REFACTOR.md one row at a time, following the refactoring "
    "skill. You are working unattended. The baseline is already recorded and tagged.",
    ["ollama/qwen3.6:35b-200k", "ollama/qwen4-200k"],
    repeats=3,
)
```

Its `setup.sh` creates the venv and records the gate baseline before the agent starts, so
it needs the claude-code-helpers clone (for `gate.py`) and network access for pip. Each run
is also scored with the hidden tests and the gate, on the final code and on each commit.

## The acronym task

The prompt:

> Write a python program to create a bucket of the acronyms in a body of text. An acronym is a sequence of letters and digits that starts with a capital letter, followed by a string containing at least one capital letter or digit.

`acronym_bucket.py` is the version after one round of feedback, which fixed matches inside longer words (for example "xABC" giving "ABC"). Known remaining issues:

- Word boundaries are ASCII-only, so "ÉCOLE" gives "COLE".
- "ABC_DEF" gives "ABC" and "DEF"; the spec doesn't say whether that's right.
- The "boundary test" in `__main__` prints its results rather than asserting them, so it can't fail.

## Usage

```python
from acronym_bucket import bucket_acronyms, bucket_acronyms_by_count

text = "NASA and the ESA launched a B2B service on EC2."
bucket_acronyms(text)           # {4: {'NASA'}, 3: {'B2B', 'EC2', 'ESA'}}  (set order varies)
bucket_acronyms_by_count(text)  # [('NASA', 1), ('ESA', 1), ('B2B', 1), ('EC2', 1)]
```

## Next steps

- First unattended runs of the acronym task with Qwen3.6 and Qwen4.
- The refactoring skill on Real Python's to-do app, scored with the refactoring gate.
- Scheduled runs.

## Licence

MIT. See [LICENSE](LICENSE).
