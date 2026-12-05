#!/usr/bin/env bash
# Run by experiment.py in a fresh copy of this task, before the agent starts.
# Leaves the project as phase 3 of the refactoring skill expects: tests committed,
# baseline recorded, committed and tagged refactor-baseline.
set -euo pipefail
GATE=${GATE:-$HOME/git/active/claude-code-helpers/resources/skills/refactoring/scripts/gate.py}
python3 -m venv venv
venv/bin/pip install -q -r requirements-test.txt
venv/bin/python "$GATE" baseline
git add REFACTOR-baseline.json
git commit -q -m "Refactoring baseline"
git tag -f refactor-baseline
