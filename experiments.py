"""Today's experiments: Qwen4 on llama.cpp at reasoning effort "low", 8 repeats each.

Run from the repo root inside tmux, with the repo's venv:

    venv/bin/python experiments.py

The harness starts llama-server itself, checks that its prompt really says "Reasoning
effort is set to low", and stops it at the end. Results go to results/<experiment>/, next
to the earlier runs, so summarise() shows all the models; compare() then sets Qwen4 at low
effort against Qwen4 at its default (high) on the same server.
"""
from experiment import LlamaCpp, compare, run_experiment, summarise

# Qwen4 served by llama.cpp with the tuned settings (experiment.LLAMACPP_MODELS); the
# earlier runs of llamacpp/qwen4 (effort high, 7 December) are the comparison. For Ollama
# runs, drop server=... and use models such as "ollama/qwen4-200k".
MODELS = ["llamacpp/qwen4-low"]
BASELINE = "llamacpp/qwen4"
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
        print()
        for model in MODELS:
            compare(name, BASELINE, model)
