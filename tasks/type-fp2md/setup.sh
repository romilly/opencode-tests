#!/usr/bin/env bash
# Run by experiment.py in a fresh copy of this task, before the agent starts: a venv with
# fp2md's dependencies, the test tools and the type checker the task names (ty), pinned so
# every run sees the same versions. pyright is run only when scoring, from the harness.
set -euo pipefail
python3 -m venv venv
venv/bin/pip install -q -r requirements.txt
# The end-to-end tests write their output into tests/test-data/generated/. Keep git from
# seeing it (an exclude private to this repo, so the agent's own .gitignore is still its
# own), or committing it would look like changing the tests.
printf 'tests/test-data/generated/\n' >> .git/info/exclude
