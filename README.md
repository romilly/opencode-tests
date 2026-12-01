# opencode-tests

Experiments with [OpenCode](https://opencode.ai) driving a local model, to learn how unattended coding works on an always-on machine.

The setup is OpenCode 2.x with `qwen3.6:35b-200k` (Qwen3.6-35B-A3B, Q4_K_M, 200K context) served by Ollama on an RTX 3060 (12 GB) with 128 GB of RAM. See [docs/opencode-notes.md](docs/opencode-notes.md) for the setup details, what happened, and the lessons so far.

## Contents

| File | What it is |
|---|---|
| `acronym_bucket.py` | Code written by OpenCode: extracts acronyms from text and returns them grouped by length (`bucket_acronyms`) or as counts (`bucket_acronyms_by_count`). |
| `docs/opencode-notes.md` | Notes on the first session: setup, the acronym task, Git and GitHub behaviour, lessons and next steps. |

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

- A pytest suite for the acronym spec, written first, for OpenCode to make pass without help.
- An `AGENTS.md` with house conventions (`venv`, `main` branch, tests first).
- Non-interactive runs with `opencode run`, then scheduled runs.

## Licence

MIT. See [LICENSE](LICENSE).
