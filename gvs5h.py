"""Run the GVS5H benchmark (ledger-based self-orchestration) with local Ollama models.

GVS5H (https://github.com/slee-persis/GVS5H) compares a single model call ("single")
with fresh instances of the same model coordinating through a shared plan, notes and
solution on disk ("multiagent"), on hard LiveCodeBench problems. This runs both engines
on the first few of its 100 pinned problems, for each model, through Ollama's
OpenAI-compatible endpoint, and records the results.

Setup on polwarth (once):

    git clone https://github.com/slee-persis/GVS5H ~/git/external/GVS5H

`uv` must be on the PATH. The first run downloads the LiveCodeBench dataset from Hugging
Face. Then, from a notebook or script in this repo:

    from gvs5h import run_gvs5h
    run_gvs5h(["ollama/qwen3.8-27b-128k"], problems=3)

Use a model whose context (num_ctx) is set large, like qwen3.8-27b-128k: Ollama's OpenAI
endpoint uses the model's own num_ctx, and the default would cut reasoning short.
Results go to results/gvs5h/<model>-<engine>.json (GVS5H's own format) plus a .log; a run
whose results file exists is skipped, so an interrupted batch can be resumed.
"""

import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

from experiment import REPO, ModelServer, Ollama

GVS5H = Path.home() / "git" / "external" / "GVS5H"
RESULTS = REPO / "results" / "gvs5h"
UV_PYTHON = ["uv", "run", "--no-project", "--python", "3.12", "--with", "datasets<4",
             "--with", "numpy", "--with", "anthropic", "python"]
OLLAMA_URL = "http://127.0.0.1:11434"
CONTEXT_MARGIN = 16384  # room for the problem, the ledger and the notes, beyond max_tokens


def ollama_name(model: str) -> str:
    """'ollama/qwen3.8-27b-128k' -> 'qwen3.8-27b-128k:latest' (as Ollama lists it)."""
    name = model.removeprefix("ollama/")
    return name if ":" in name else f"{name}:latest"


def run_gvs5h(models: list[str], *, engines: tuple[str, ...] = ("single", "multiagent"),
              problems: int = 3, max_tokens: int = 32000, repo: Path = GVS5H,
              results_dir: Path = RESULTS, python: list[str] | None = None,
              server: ModelServer | None = None) -> list[dict]:
    """Run each engine for each model on the first `problems` problems; return one row each.

    max_tokens caps each model call (GVS5H's ESCALATION_CLOUD_MAX_TOKENS). The paper used
    128k-250k on fast hardware; a lower cap keeps local runs to hours rather than days,
    at some cost in accuracy on the hardest problems.
    """
    bench_dir = repo / "codebase" / "v2-current"
    if not (bench_dir / "escalation" / "run_bench.py").exists():
        raise FileNotFoundError(
            f"No GVS5H checkout at {repo}. Run: git clone "
            f"https://github.com/slee-persis/GVS5H {repo}")
    server = server or Ollama()
    for model in models:
        name = ollama_name(model)
        if not server.has_model(name):
            raise RuntimeError(f"Ollama doesn't have {name}. Check `ollama list`.")
        context = server.context_length(name)
        if context is not None and context < max_tokens + CONTEXT_MARGIN:
            raise RuntimeError(
                f"{name} has a context of {context} tokens, too small for max_tokens="
                f"{max_tokens}. Use a copy with a larger num_ctx (e.g. makectx.sh).")

    rows = []
    for model in models:
        name = ollama_name(model)
        server.load(name)
        for engine in engines:
            rows.append(_run_one(model, engine, problems, max_tokens, bench_dir,
                                 results_dir, python or UV_PYTHON, server))
    return rows


def _run_one(model: str, engine: str, problems: int, max_tokens: int, bench_dir: Path,
             results_dir: Path, python: list[str], server: ModelServer) -> dict:
    name = ollama_name(model)
    stem = f"{name.removesuffix(':latest').replace(':', '-').replace('/', '-')}-{engine}"
    out = results_dir / f"{stem}.json"
    if out.exists():
        print(f"{stem}: already done, skipping (delete {out.name} to rerun)")
        return _score(model, engine, out, seconds=None, requests=None)
    results_dir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ,
           "MULTIAGENT_MODEL": f"groq:{name}",
           "ESCALATION_OPENAI_BASE": f"{OLLAMA_URL}/v1/chat/completions",
           "GROQ_API_KEY": "ollama",          # required to be set; Ollama ignores it
           "ESCALATION_GROQ_REASONING": "",   # send no reasoning_effort
           "ESCALATION_CLOUD_MAX_TOKENS": str(max_tokens),
           "ESCALATION_CLOUD_TIMEOUT": "14400",
           "LCB_RELEASE": "release_v6",
           "MULTIAGENT_WS": str(results_dir / f"{stem}-ws")}
    print(f"{stem}: running {problems} problem(s)...")
    started = datetime.now()
    begin = time.monotonic()
    with open(results_dir / f"{stem}.log", "w") as log:
        subprocess.run([*python, "escalation/run_bench.py", "--engine", engine, "--only",
                        "lcb", "--lcb", str(problems), "--parallel", "1", "--out", str(out)],
                       cwd=bench_dir, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=False)
    seconds = time.monotonic() - begin
    row = _score(model, engine, out, seconds, server.chat_requests(started))
    print(_line(stem, row))
    return row


def _score(model: str, engine: str, out: Path, seconds: float | None,
           requests: int | None) -> dict:
    row: dict = {"model": model, "engine": engine, "minutes": None if seconds is None
                 else round(seconds / 60, 1), "ollama_chat_requests": requests,
                 "model_confirmed": None if requests is None else requests > 0}
    if not out.exists():
        return {**row, "problems": 0, "passed": 0, "pass@1": None,
                "model calls": None, "completion tokens": None}
    records = json.loads(out.read_text()).get("records", [])
    passed = sum(bool(r.get("passed")) for r in records)
    return {**row, "problems": len(records), "passed": passed,
            "pass@1": round(100 * passed / len(records), 1) if records else None,
            "model calls": sum(r.get("n_calls") or 0 for r in records),
            "completion tokens": sum(r.get("completion_tokens") or 0 for r in records)}


def _line(stem: str, row: dict) -> str:
    text = (f"{stem}: {row['passed']}/{row['problems']} passed, "
            f"{row['model calls']} calls, {row['minutes']} min")
    if row["model_confirmed"] is False:
        text += " [MODEL NOT CONFIRMED: no chat requests reached Ollama]"
    elif row["problems"] == 0:
        text += " [NO RESULTS: see the .log]"
    return text
