"""Today's experiments: both models, 8 repeats each.

Run from the repo root inside tmux, with the repo's venv:

    venv/bin/python experiments.py

Results go to results/<experiment>/; the summary of each is printed at the end.
"""

from experiment import run_experiment, summarise

MODELS = ["ollama/qwen3.6:35b-200k", "ollama/qwen4-200k"]
REPEATS = 8

EXPERIMENTS = [
    ("refactor-acronyms-2", "tasks/refactor-acronyms",
     ("Apply the refactorings in REFACTOR.md one row at a time, following the refactoring "
      "skill. You are working unattended. The baseline is already recorded and tagged.")),
    ("pdf-duplicates", "tasks/pdf-duplicates",
     "Create src/pdf_duplicates.py so the tests in tests/ pass. Don't change the tests."),
]

if __name__ == "__main__":
    for name, task, prompt in EXPERIMENTS:
        run_experiment(name, task, prompt, MODELS, repeats=REPEATS)
    for name, _, _ in EXPERIMENTS:
        print()
        summarise(name)
