"""Today's experiment: version 2 of the typing task, Qwen4 at reasoning effort low and high.

Run from the repo root inside tmux, with the repo's venv, keeping a copy of the output
(-u stops Python holding the output back while it goes through the pipe to tee):

    venv/bin/python -u experiments.py 2>&1 | tee results/experiments-$(date +%Y%m%d-%H%M).log

The harness starts llama-server itself (checking the effort reaches the prompt), runs all
of one model's repeats before the next model's, and stops the server at the end. Results
go to results/type-fp2md-2/; summarise() and compare() are printed at the end.
"""
from experiment import LlamaCpp, compare, run_experiment, summarise

# Qwen4 served by llama.cpp with the tuned settings (experiment.LLAMACPP_MODELS): low
# effort first, since it's quicker, then the default (high).
MODELS = ["llamacpp/qwen4-low", "llamacpp/qwen4"]
REPEATS = 4
EXPERIMENTS = [
    ("type-fp2md-2", "tasks/type-fp2md-2",
     ("Add type annotations to every function and method in src/ and convert.py, so that "
      "`venv/bin/ty check` reports no errors. Where the type checker shows a real bug "
      "(code that would crash or misbehave), fix it: first add a test that fails because "
      "of the bug, then fix the code, and note the bug and your fix in NOTES.md. Don't "
      "change the existing tests, and don't otherwise change what the code does. You are "
      "working unattended.")),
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
        compare(name, *MODELS)
