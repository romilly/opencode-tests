"""Measure how fast a model server reads a prompt and generates tokens.

Paste into a notebook or call from Python on polwarth, for example:

    from bench import bench_ollama, bench_llamacpp
    bench_ollama("qwen4-200k", label="ollama default")
    bench_llamacpp("ncmoe 30, fa, kv q8")      # with llamacpp/serve.sh running
    for n in (28, 24):                         # or let it start and stop the server
        trial_llamacpp("qwen4-200k", ncmoe=n, mtp=True)

Every result is appended to results/bench/bench.csv.
The prompt is real Python code (this repo's experiment.py), because agents mostly
read and write code, and speculative decoding (MTP) speeds code up more than prose.
"""
import csv
import json
import os
import statistics
import subprocess
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable

REPO = Path(__file__).resolve().parent
CSV_PATH = REPO / "results" / "bench" / "bench.csv"
OLLAMA_URL = "http://127.0.0.1:11434"
LLAMACPP_URL = "http://127.0.0.1:8080"
CHARS_PER_TOKEN = 4
MEASURES = ("prompt_tokens", "prompt_tps", "gen_tokens", "gen_tps")

Post = Callable[..., dict]


def _post(url: str, body: dict | None, timeout: float = 1800) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def code_prompt(tokens: int, nonce: str) -> str:
    """About `tokens` tokens of Python, starting with a nonce so no server can reuse a cached prompt."""
    source = (REPO / "experiment.py").read_text()
    size = tokens * CHARS_PER_TOKEN
    body = (source * (size // len(source) + 1))[:size]
    return (f"Run {nonce}.\n```python\n{body}\n```\n"
            "Rewrite the module above, adding a docstring to every function.")


def from_ollama(response: dict) -> dict:
    return {"prompt_tokens": response["prompt_eval_count"],
            "prompt_tps": round(response["prompt_eval_count"]
                                / (response["prompt_eval_duration"] / 1e9), 1),
            "gen_tokens": response["eval_count"],
            "gen_tps": round(response["eval_count"] / (response["eval_duration"] / 1e9), 1)}


def from_llamacpp(response: dict) -> dict:
    timings = response["timings"]
    return {"prompt_tokens": timings["prompt_n"],
            "prompt_tps": round(timings["prompt_per_second"], 1),
            "gen_tokens": timings["predicted_n"],
            "gen_tps": round(timings["predicted_per_second"], 1)}


def median_of(runs: list[dict]) -> dict:
    return {key: statistics.median(run[key] for run in runs) for key in MEASURES}


def append_csv(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        if new:
            writer.writeheader()
        writer.writerow(row)


def _messages(prompt_tokens: int) -> list[dict]:
    return [{"role": "user", "content": code_prompt(prompt_tokens, uuid.uuid4().hex[:8])}]


def _report(result: dict, csv_path: Path, show: bool) -> dict:
    append_csv(csv_path, result)
    if show:
        share = result.get("gpu_share")
        gpu = f", {share:.0%} on GPU" if share is not None else ""
        print(f"{result['server']} {result['model']} [{result['label']}]: "
              f"prompt {result['prompt_tps']} tok/s, generation {result['gen_tps']} tok/s{gpu}")
    return result


def bench_ollama(model: str, label: str = "", *, repeats: int = 3, prompt_tokens: int = 8000,
                 gen_tokens: int = 500, options: dict | None = None, url: str = OLLAMA_URL,
                 csv_path: Path = CSV_PATH, post: Post = _post, show: bool = True) -> dict:
    """One warm-up request (which also loads the model), then the median of `repeats`."""
    runs = []
    for _ in range(repeats + 1):
        body = {"model": model, "messages": _messages(prompt_tokens), "stream": False,
                "keep_alive": "30m",
                "options": {"num_predict": gen_tokens, "temperature": 0, **(options or {})}}
        runs.append(from_ollama(post(f"{url}/api/chat", body)))
    loaded = post(f"{url}/api/ps", None).get("models", [])
    share = next((m["size_vram"] / m["size"] for m in loaded
                  if m["name"].split(":")[0] == model.split(":")[0]), None)
    result = {"when": datetime.now().isoformat(timespec="seconds"), "server": "ollama",
              "model": model, "label": label, **median_of(runs[1:]), "gpu_share": share}
    return _report(result, csv_path, show)


def bench_llamacpp(label: str = "", *, model: str = "llama-server", repeats: int = 3, prompt_tokens: int = 8000,
                   gen_tokens: int = 500, url: str = LLAMACPP_URL, csv_path: Path = CSV_PATH,
                   post: Post = _post, show: bool = True) -> dict:
    """The same measurement against a running llama-server (serve-llamacpp.sh)."""
    runs = []
    for _ in range(repeats + 1):
        body = {"messages": _messages(prompt_tokens), "max_tokens": gen_tokens,
                "temperature": 0, "cache_prompt": False}
        runs.append(from_llamacpp(post(f"{url}/v1/chat/completions", body)))
    result = {"when": datetime.now().isoformat(timespec="seconds"), "server": "llama.cpp",
              "model": model, "label": label, **median_of(runs[1:]),
              "gpu_share": None}
    return _report(result, csv_path, show)


def trial_label(ncmoe: int, lazy: str, mtp: bool, mtp_n: int, ctx: int = 65536) -> str:
    return f"ctx{ctx // 1024}k-ncmoe{ncmoe}-lazy-{lazy}" + (f"-mtp{mtp_n}" if mtp else "")


def server_ready(server: subprocess.Popen, url: str, wait: float) -> bool:
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if server.poll() is not None:
            return False
        try:
            if _post(f"{url}/health", None, timeout=5).get("status") == "ok":
                return True
        except OSError:
            pass
        time.sleep(2)
    return False


def trial_llamacpp(model: str, *, ncmoe: int = 99, lazy: str = "on", mtp: bool = False,
                   mtp_n: int = 2, ctx: int = 65536, wait: float = 900,
                   url: str = LLAMACPP_URL, log_dir: Path = CSV_PATH.parent,
                   command: list[str] | None = None, show: bool = True, **bench_args) -> dict | None:
    """Start llamacpp/serve.sh with these settings, benchmark it, and stop it.

    Returns None if the server doesn't start (usually out of GPU memory); its log says why.
    """
    label = trial_label(ncmoe, lazy, mtp, mtp_n, ctx)
    env = {**os.environ, "NCMOE": str(ncmoe), "LAZY": lazy, "CTX": str(ctx),
           "MTP": "1" if mtp else "", "MTP_N": str(mtp_n)}
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / f"server-{model.replace(':', '-')}-{label}.log"
    with log.open("w") as out:
        server = subprocess.Popen(command or [str(REPO / "llamacpp" / "serve.sh"), model],
                                  env=env, stdout=out, stderr=subprocess.STDOUT)
    try:
        if not server_ready(server, url, wait):
            if show:
                print(f"{model} [{label}]: server didn't start, see {log}")
            return None
        try:
            return bench_llamacpp(label, model=model, url=url, show=show, **bench_args)
        except OSError as error:
            if show:
                print(f"{model} [{label}]: server failed during the benchmark ({error}), see {log}")
            return None
    finally:
        server.terminate()
        try:
            server.wait(60)
        except subprocess.TimeoutExpired:
            server.kill()
