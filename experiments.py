"""Today's experiments: Qwen4 on llama.cpp, 8 repeats each.

Run from the repo root inside tmux, with the repo's venv:

    venv/bin/python experiments.py

The harness starts llama-server itself and stops it at the end.
Results go to results/<experiment>/; the summary of each is printed at the end.
"""
from experiment import LlamaCpp, run_experiment, summarise

# Qwen4 served by llama.cpp with the tuned settings (experiment.LLAMACPP_MODELS).
# The Ollama runs of 6 December (qwen3.6:35b-200k, qwen4-200k) are in the same results
# folders, so summarise() compares all three. For Ollama runs, drop server=... and use
# models such as "ollama/qwen4-200k".
MODELS = ["llamacpp/qwen4"]
REPEATS = 8
EXPERIMENTS = [
    ("refactor-acronyms-2", "tasks/refactor-acronyms",
     ("Apply the refactorings in REFACTOR.md one row at a time, following the refactoring "
      "skill. You are working unattended. The baseline is already recorded and tagged.")),
    ("pdf-duplicates", "tasks/pdf-duplicates",
     "Create src/pdf_duplicates.py so the tests in tests/ pass. Don't change the tests."),
]

if __name__ == "__main__":
    server = LlamaCpp()
    try:
        for name, task, prompt in EXPERIMENTS:
            run_experiment(name, task, prompt, MODELS, repeats=REPEATS, server=server)
    finally:
        server.stop()
    for name, _, _ in EXPERIMENTS:
        print()
        summarise(name)
