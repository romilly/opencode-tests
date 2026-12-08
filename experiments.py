"""Today's experiment: calibrating typing task version 2 with Claude Haiku 5.5.

Version 2 asks the agent to add types to fp2md and fix the real bugs the type checker
shows; Qwen4 fixed the one ty reports outright but rarely the others, while Claude
Sonnet 5.5 fixed all three in both of its runs. This runs the same task, prompt, container
and scoring with Claude Haiku 5.5, the cheapest current Claude model, to see where it falls.

Needs ANTHROPIC_API_KEY in the environment (run-opencode.sh passes it into the container
by name). Run from the repo root inside tmux, keeping a copy of the output (-u stops
Python holding the output back while it goes through the pipe to tee):

    venv/bin/python -u experiments.py 2>&1 | tee results/experiments-$(date +%Y%m%d-%H%M).log

Results go to results/type-fp2md-2/, next to Qwen4's runs; summarise() and compare()
are printed at the end. A run counts as confirmed only if its log shows steps that cost
something; check the Console's usage page afterwards as well.
"""
from experiment import Cloud, compare, run_experiment, summarise

MODEL = "anthropic/claude-haiku-5-5"
BASELINES = ["llamacpp/qwen4", "anthropic/claude-sonnet-5-5"]
REPEATS = 2
NAME, TASK = "type-fp2md-2", "tasks/type-fp2md-2"
PROMPT = ("Add type annotations to every function and method in src/ and convert.py, so that "
          "`venv/bin/ty check` reports no errors. Where the type checker shows a real bug "
          "(code that would crash or misbehave), fix it: first add a test that fails because "
          "of the bug, then fix the code, and note the bug and your fix in NOTES.md. Don't "
          "change the existing tests, and don't otherwise change what the code does. You are "
          "working unattended.")

if __name__ == "__main__":
    run_experiment(NAME, TASK, PROMPT, [MODEL], repeats=REPEATS, server=Cloud("anthropic"))
    print()
    summarise(NAME)
    print()
    for baseline in BASELINES:
        compare(NAME, baseline, MODEL)
        print()
