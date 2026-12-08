"""Run a coding task unattended with several models, and score the results.

Paste into a Jupyter cell (or import), then for example:

    results = run_experiment(
        "acronyms",
        "~/git/active/opencode-tests/tasks/acronyms",
        "Create src/acronyms.py so the tests in tests/ pass. Don't change the tests.",
        ["ollama/qwen3.6:35b-200k", "ollama/qwen4-200k"],
        repeats=2,
    )
    import pandas as pd; pd.DataFrame(results)

A task is a directory (or a zip of one) holding the starting files, typically tests. It
may also hold setup.sh, run in each fresh copy before the agent starts (a refactoring task
uses it to create the venv and record and tag the gate baseline), and hidden_tests/, which
are never copied to the agent and are run only when scoring. Refactoring tasks are also
scored with the refactoring gate, on the final code and on each of the agent's commits.
Each run gets a fresh copy of the task as a new git repository in RUNS_DIR, is run with
run-opencode.sh, and is then scored against the task's ORIGINAL tests, whatever the
agent did to its copy. Results go in RESULTS_DIR/<experiment>/: one folder per run
(the agent's output, its changes as a diff, and a summary) plus results.csv.

The models are served by Ollama (the default) or, with server=LlamaCpp(), by llama.cpp's
llama-server, which the harness starts with the tuned settings in LLAMACPP_MODELS:

    server = LlamaCpp()
    run_experiment("pdf-duplicates", "tasks/pdf-duplicates", prompt, ["llamacpp/qwen4"],
                   repeats=8, server=server)
    server.stop()

Before any runs, every model name is checked with the server, and the experiment stops if
one is missing. All runs of one model are done before the next model's (a1, a2, b1,
b2, ...), and each model is loaded before its first run, so loading isn't timed and only
happens once per model. After each run, the harness counts the chat requests the server
logged during the run (Ollama's journal, or llama-server's log): 'model_confirmed' is True
only if there were some and the requested model is loaded, and None if the log can't be
read. (OpenCode silently falls back to a free cloud model if it can't find the requested
one, so loaded-ness alone proves nothing.)
Each run is also scored for code quality (quality.py: CRAP per function and a mutation
score); rescore_quality(name) adds those scores to earlier runs whose projects are still
in RUNS_DIR. The Python running this needs pytest, coverage and radon installed; they are
used for scoring.
"""

import csv
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from importlib.util import find_spec
from itertools import combinations
from math import comb
from pathlib import Path
from statistics import median

from quality import quality_scores, venv_site_packages
from type_scores import type_scores

HOME = Path.home()
RUNS_DIR = HOME / "agent-runs"
REPO = HOME / "git" / "active" / "opencode-tests"
RESULTS_DIR = REPO / "results"
RUN_SCRIPT = REPO / "docker" / "opencode" / "run-opencode.sh"
GATE = (HOME / "git" / "active" / "claude-code-helpers" / "resources" / "skills"
        / "refactoring" / "scripts" / "gate.py")
SETUP = "setup.sh"            # optional: run in each fresh copy before the agent starts
HIDDEN_TESTS = "hidden_tests"  # optional: never copied; run only when scoring
# From `opencode run --help` (v2.4.5): approve anything not denied, log JSON events
# including thinking, and keep experiment sessions out of the normal session list.
OPENCODE_ARGS = ["run", "--auto", "--format", "json", "--thinking", "--archived"]
TIMEOUT = "2h"
OLLAMA_URL = "http://127.0.0.1:11434"
GIT_ID = ["-c", "user.name=Experiment", "-c", "user.email=experiment@localhost"]
# Not the agent's work: bytecode and caches that running Python or pytest leaves behind.
NOISE = [":(exclude,glob)**/__pycache__/**", ":(exclude,glob)**/*.pyc",
         ":(exclude,glob).pytest_cache/**", ":(exclude)venv"]

CSV_FIELDS = ["run", "model", "web", "model_confirmed", "chat_requests", "loaded_after",
              "started", "seconds",
              "exit_code", "timed_out", "steps", "tool_calls", "input_tokens",
              "output_tokens", "reasoning_tokens", "hidden_passed", "hidden_failed",
              "refactor_commits", "gate_passing_commits", "gate_final",
              "scored", "tests_passed", "tests_failed", "tests_errors", "tests_changed", "tests_added",
              "commits",
              "uncommitted_changes", "notes", "blocked", "gitignore", "venv",
              "functions", "crap_max", "crap_over_30", "line_coverage", "lcom4_max",
              "lcom4_split", "mutants",
              "mutants_killed", "mutation_score", "ty_errors", "pyright_errors",
              "annotation_coverage", "type_ignores", "any_uses", "casts"]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *GIT_ID, *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout


class ModelServer(ABC):
    """What the harness needs from the server that runs the models."""

    @abstractmethod
    def has_model(self, name: str) -> bool: ...

    @abstractmethod
    def load(self, name: str) -> None: ...

    @abstractmethod
    def loaded(self) -> list[str]: ...

    @abstractmethod
    def chat_requests(self, since: datetime) -> int | None:
        """Chat requests the server has handled since `since`, or None if unknown."""

    def context_length(self, name: str) -> int | None:
        """The model's configured context (num_ctx), or None if unknown."""
        return None

    def start_run(self) -> None:
        """Called just before each agent run starts."""

    def run_requests(self, log: Path, since: datetime) -> int | None:
        """Evidence the model answered during one run: by default, the server's own count."""
        return self.chat_requests(since)


# Each cloud provider's API key, as OpenCode reads it (passed into the container by
# run-opencode.sh only when set).
CLOUD_KEYS = {"anthropic": "ANTHROPIC_API_KEY"}


class Cloud(ModelServer):
    """Models served by a cloud provider, such as anthropic/claude-sonnet-5-5.

    Nothing to load. A run is confirmed by the steps in its own OpenCode log that cost
    something: OpenCode prices each step from the token counts the provider returns, and
    its own free models (what it falls back to if it can't find the requested model)
    cost nothing. The provider's usage page is the check from the far end.
    """

    def __init__(self, provider: str) -> None:
        self.key = CLOUD_KEYS[provider]
        self.current: str | None = None

    def has_model(self, name: str) -> bool:
        if not os.environ.get(self.key):
            raise RuntimeError(f"{self.key} isn't set, so OpenCode can't reach {name}")
        return True

    def load(self, name: str) -> None:
        self.current = name

    def loaded(self) -> list[str]:
        return [self.current] if self.current else []

    def chat_requests(self, since: datetime) -> int | None:
        return None

    def run_requests(self, log: Path, since: datetime) -> int | None:
        paid = 0
        for line in log.read_text(errors="replace").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "step_finish" and (event.get("part") or {}).get("cost", 0) > 0:
                paid += 1
        return paid


class Ollama(ModelServer):
    def __init__(self, url: str = OLLAMA_URL) -> None:
        self.url = url

    def _call(self, path: str, body: dict | None = None, timeout: float = 30) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"{self.url}{path}", data=data,
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def has_model(self, name: str) -> bool:
        try:
            self._call("/api/show", {"model": name})
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return False
            raise
        return True

    def load(self, name: str) -> None:
        print(f"Loading {name}...")
        self._call("/api/generate", {"model": name, "keep_alive": "30m"}, timeout=900)

    def loaded(self) -> list[str]:
        return [m["name"] for m in self._call("/api/ps").get("models", [])]

    def context_length(self, name: str) -> int | None:
        """num_ctx from the model's parameters, as `ollama show` reports them."""
        try:
            parameters = self._call("/api/show", {"model": name}).get("parameters", "")
        except OSError:
            return None
        for line in parameters.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] == "num_ctx" and parts[1].isdigit():
                return int(parts[1])
        return None

    def chat_requests(self, since: datetime) -> int | None:
        """Count chat requests in Ollama's systemd journal (needs read access to it)."""
        process = subprocess.run(
            ["journalctl", "-u", "ollama", "--since", since.strftime("%Y-%m-%d %H:%M:%S"),
             "--no-pager", "-o", "cat"], capture_output=True, text=True, check=False)
        if process.returncode != 0:
            return None
        return sum("/api/chat" in line or "/v1/chat/completions" in line
                   for line in process.stdout.splitlines())


@dataclass(frozen=True)
class LlamaCppModel:
    """How llamacpp/serve.sh runs a model; see "Server tuning" in docs/opencode-notes.md."""
    source: str      # the Ollama model whose GGUF file llama-server loads
    ncmoe: int       # layers whose MoE experts stay in system RAM
    ctx: int         # context length; the OpenCode config must declare the same limit
    mtp: bool = False
    effort: str | None = None   # reasoning effort for the chat template; None: its default


# The names here must match the llamacpp provider's models in docker/opencode/opencode.json.
LLAMACPP_MODELS = {
    "qwen4": LlamaCppModel("qwen4-200k", ncmoe=28, ctx=131072, mtp=True),
    # Qwen4's template accepts xhigh, high (its default), low and off.
    "qwen4-low": LlamaCppModel("qwen4-200k", ncmoe=28, ctx=131072, mtp=True, effort="low"),
}
LLAMACPP_URL = "http://127.0.0.1:8080"
# llama-server doesn't log request paths by default, but logs this once per request
# ("slot launch_slot_: id  0 | task 261 | processing task, is_child = 0").
LLAMACPP_REQUEST = "launch_slot_"
SERVE_SCRIPT = Path(__file__).resolve().parent / "llamacpp" / "serve.sh"


class LlamaCpp(ModelServer):
    """One model at a time in llama-server, which the harness starts and stops.

    Requests are counted in the server's own log, from the point each run starts.
    Call stop() when the experiments are finished, to give the GPU back to Ollama.
    """

    def __init__(self, models: dict[str, LlamaCppModel] = LLAMACPP_MODELS, *,
                 url: str = LLAMACPP_URL, log_dir: Path = RUNS_DIR,
                 command: list[str] | None = None, wait: float = 900) -> None:
        self.models, self.url, self.log_dir = models, url, log_dir
        self.command, self.wait = command, wait
        self.process: subprocess.Popen | None = None
        self.current: str | None = None
        self.log: Path | None = None
        self.mark = 0

    def has_model(self, name: str) -> bool:
        return name in self.models

    def context_length(self, name: str) -> int | None:
        return self.models[name].ctx if name in self.models else None

    def load(self, name: str) -> None:
        if self.current == name and self.process and self.process.poll() is None:
            return
        self.stop()
        settings = self.models[name]
        env = {**os.environ, "ALIAS": name, "NCMOE": str(settings.ncmoe),
               "CTX": str(settings.ctx), "MTP": "1" if settings.mtp else "",
               "EFFORT": settings.effort or ""}
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log = self.log_dir / f"llama-server-{name}.log"
        print(f"Starting llama-server for {name}...")
        with self.log.open("w") as out:
            self.process = subprocess.Popen(
                self.command or [str(SERVE_SCRIPT), settings.source],
                env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        from bench import server_ready
        if not server_ready(self.process, self.url, self.wait):
            self.stop()
            raise RuntimeError(f"llama-server didn't start for {name}; see {self.log}")
        if settings.effort and not self._prompt_has_effort(settings.effort):
            self.stop()
            raise RuntimeError(f"llama-server's prompt for {name} doesn't show reasoning effort "
                               f"{settings.effort!r}; see {self.log}")
        self.current = name

    def _prompt_has_effort(self, effort: str) -> bool:
        """Positive check from the server itself: the prompt it builds names the effort.

        /apply-template renders a chat with the server's default template settings, the
        same way it renders real requests (Qwen4: "Reasoning effort is set to low.").
        """
        body = json.dumps({"messages": [{"role": "user", "content": "Hello"}]}).encode()
        request = urllib.request.Request(f"{self.url}/apply-template", data=body,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                prompt = json.load(response).get("prompt", "")
        except OSError:
            return False
        return re.search(rf"\b{re.escape(effort)}\b", prompt) is not None

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(60)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process, self.current = None, None

    def loaded(self) -> list[str]:
        try:
            with urllib.request.urlopen(f"{self.url}/v1/models", timeout=10) as response:
                return [m["id"] for m in json.load(response).get("data", [])]
        except OSError:
            return []

    def start_run(self) -> None:
        self.mark = self.log.stat().st_size if self.log and self.log.exists() else 0

    def chat_requests(self, since: datetime) -> int | None:
        if not self.log or not self.log.exists():
            return None
        with self.log.open("rb") as f:
            f.seek(self.mark)
            text = f.read().decode(errors="replace")
        return sum(LLAMACPP_REQUEST in line for line in text.splitlines())


def model_name(model: str) -> str:
    """'ollama/qwen4-200k' -> 'qwen4-200k'; 'llamacpp/qwen4' -> 'qwen4'."""
    return model.split("/", 1)[-1]


def same_model(a: str, b: str) -> bool:
    """Compare names, treating 'qwen4-200k' and 'qwen4-200k:latest' as the same."""
    def full(name: str) -> str:
        return name if ":" in name else f"{name}:latest"
    return full(a) == full(b)


def run_experiment(name: str, task: str | Path, prompt: str, models: list[str],
                   repeats: int = 1, *, runs_dir: Path = RUNS_DIR,
                   results_dir: Path = RESULTS_DIR, run_script: Path = RUN_SCRIPT,
                   timeout: str = TIMEOUT, server: ModelServer | None = None,
                   gate: Path = GATE, web: bool = False) -> list[dict]:
    """Run `prompt` against fresh copies of `task` for each model, `repeats` times.

    With `web`, the agent may use OpenCode's web search and fetch tools; otherwise the
    container's config denies them (the default). Either way it's recorded in each run.
    """
    if find_spec("pytest") is None:
        raise RuntimeError(f"pytest isn't installed for {sys.executable}, and scoring needs "
                           "it. Install it (pip install -r requirements-test.txt) and retry.")
    server = server or Ollama()
    missing = [m for m in models if not server.has_model(model_name(m))]
    if missing:
        raise RuntimeError(f"The model server doesn't have {', '.join(missing)}. "
                           "Check the names (`ollama list`, or LLAMACPP_MODELS).")
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        template = unpack_task(Path(task).expanduser().resolve(), Path(tmp))
        for model in models:
            server.load(model_name(model))
            for _ in range(repeats):
                result = run_trial(name, template, prompt, model, runs_dir=runs_dir,
                                   results_dir=results_dir, run_script=run_script,
                                   timeout=timeout, server=server, gate=gate, web=web)
                print(progress_line(result))
                results.append(result)
    return results


def progress_line(result: dict) -> str:
    """One line summarising a run, with warnings for runs that did nothing."""
    outcome = (f"{result['tests_passed']} passed, "
               f"{result['tests_failed'] + result['tests_errors']} failed"
               if result["scored"] else "SCORING FAILED, see scoring.log")
    if result["hidden_passed"] is not None:
        outcome += f"; hidden {result['hidden_passed']} passed, {result['hidden_failed']} failed"
    if result["gate_final"] is not None:
        outcome += (f"; gate {'passes' if result['gate_final'] else 'FAILS'}, "
                    f"{result['gate_passing_commits']}/{result['commits']} commits passed it")
    warnings = []
    if result["steps"] == 0:
        warnings.append("AGENT DID NOTHING, see opencode.log")
    elif result["commits"] == 0 and not result["uncommitted_changes"]:
        warnings.append("NO CHANGES")
    if result.get("model_confirmed") is False:
        warnings.append("MODEL NOT CONFIRMED: no chat requests reached the model server")
    elif result.get("model_confirmed") is None:
        warnings.append("MODEL NOT VERIFIED: couldn't read the model server's log")
    if result["exit_code"] != 0:
        warnings.append(f"exit code {result['exit_code']}")
    warning = f" [{'; '.join(warnings)}]" if warnings else ""
    return f"{result['run']}: {outcome}, {result['seconds']:.0f}s{warning}"


def run_trial(name: str, template: Path, prompt: str, model: str, *, runs_dir: Path,
              results_dir: Path, run_script: Path, timeout: str,
              server: ModelServer, gate: Path, web: bool = False) -> dict:
    run_id = next_run_id(model, runs_dir / name, results_dir / name)
    project = runs_dir / name / run_id
    result_dir = results_dir / name / run_id
    result_dir.mkdir(parents=True)
    start_commit = prepare_project(template, project, gate)

    server.start_run()
    started_at = datetime.now()
    started = started_at.strftime("%Y-%m-%dT%H:%M:%S")
    begin = time.monotonic()
    with open(result_dir / "opencode.log", "w") as log:
        process = subprocess.run(
            [str(run_script), str(project), *OPENCODE_ARGS, "--title", run_id, prompt],
            check=False, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "OPENCODE_MODEL": model, "OPENCODE_TIMEOUT": timeout,
                 "OPENCODE_WEB": "1" if web else ""})
    seconds = time.monotonic() - begin
    loaded = server.loaded()
    requests = server.run_requests(result_dir / "opencode.log", started_at)
    was_loaded = any(same_model(model_name(model), m) for m in loaded)

    result = {"run": run_id, "model": model, "web": web, "started": started,
              "seconds": round(seconds),
              "exit_code": process.returncode, "timed_out": process.returncode == 124,
              "loaded_after": " ".join(loaded),
              "chat_requests": requests,
              "model_confirmed": None if requests is None else (requests > 0 and was_loaded),
              **parse_log(result_dir / "opencode.log"),
              **score(project, start_commit, result_dir / "scoring.log", template, gate)}
    (result_dir / "changes.diff").write_text(changes(project, start_commit))
    (result_dir / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    write_csv(results_dir / name)
    return result


def unpack_task(task: Path, tmp: Path) -> Path:
    """The task as a directory: `task` itself, or a zip's contents (or its one folder)."""
    if task.is_dir():
        return task
    target = tmp / "task"
    shutil.unpack_archive(task, target)
    entries = list(target.iterdir())
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else target


def next_run_id(model: str, *dirs: Path) -> str:
    slug = re.sub(r"[^A-Za-z0-9.]+", "-", model.split("/", 1)[-1]).strip("-")
    n = 1
    while any((d / f"{slug}-{n}").exists() for d in dirs):
        n += 1
    return f"{slug}-{n}"


def prepare_project(template: Path, project: Path, gate: Path) -> str:
    """Copy the task into a new git repo, run its setup.sh if any; return the start commit.

    hidden_tests/ and setup.sh are not copied, so the agent never sees them.
    """
    shutil.copytree(template, project, ignore=shutil.ignore_patterns(HIDDEN_TESTS, SETUP))
    git(project, "init", "-q", "-b", "main")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Task as given")
    setup = template / SETUP
    if setup.exists():
        identity = {"GIT_AUTHOR_NAME": "Experiment", "GIT_AUTHOR_EMAIL": "experiment@localhost",
                    "GIT_COMMITTER_NAME": "Experiment",
                    "GIT_COMMITTER_EMAIL": "experiment@localhost"}
        process = subprocess.run(["bash", str(setup)], cwd=project, capture_output=True,
                                 text=True, check=False,
                                 env={**os.environ, **identity, "GATE": str(gate)})
        if process.returncode != 0:
            raise RuntimeError(f"{setup} failed in {project}:\n{process.stdout}{process.stderr}")
    return git(project, "rev-parse", "HEAD").strip()


def parse_log(log: Path) -> dict:
    """Steps, tool calls and tokens from OpenCode's JSON event log (other lines ignored)."""
    totals = {"steps": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0,
              "reasoning_tokens": 0}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "tool_use":
            totals["tool_calls"] += 1
        elif event.get("type") == "step_finish":
            totals["steps"] += 1
            tokens = event.get("part", {}).get("tokens", {})
            for key in ("input", "output", "reasoning"):
                totals[f"{key}_tokens"] += int(tokens.get(key, 0))
    return totals


def score(project: Path, start: str, log: Path, template: Path, gate: Path) -> dict:
    # Existing test files modified or deleted, apart from new test files (committed or not).
    changed = git(project, "diff", "--name-only", "--diff-filter=MDRT", start, "--", "tests",
                  *NOISE).split()
    added = git(project, "diff", "--name-only", "--diff-filter=A", start, "--", "tests",
                *NOISE).split()
    added += git(project, "ls-files", "--others", "--exclude-standard", "--", "tests",
                 *NOISE).split()
    tests = run_original_tests(project, start, log, template / HIDDEN_TESTS)
    subjects = git(project, "log", "--format=%s", f"{start}..HEAD").splitlines()
    return {
        **tests,
        **gate_scores(project, start, gate),
        "tests_changed": " ".join(sorted(set(changed))),
        "tests_added": " ".join(sorted(set(added))),
        "commits": len(subjects),
        "refactor_commits": sum(bool(re.match(r"Refactor #\d+", s)) for s in subjects),
        "uncommitted_changes": bool(git(project, "status", "--porcelain").strip()),
        "notes": (project / "NOTES.md").exists(),
        "blocked": (project / "BLOCKED.md").exists(),
        "gitignore": (project / ".gitignore").exists(),
        "venv": (project / "venv").is_dir(),
        **quality_scores(project),
        **type_scores(project, start),
    }


def rescore_quality(name: str, *, runs_dir: Path = RUNS_DIR,
                    results_dir: Path = RESULTS_DIR) -> list[dict]:
    """Add CRAP and mutation scores to an experiment's earlier runs, from their projects.

    Updates each run's summary.json and rebuilds results.csv. Runs whose project is no
    longer in runs_dir are skipped. Returns the updated summaries.
    """
    updated = []
    for summary_file in sorted((results_dir / name).glob("*/summary.json")):
        project = runs_dir / name / summary_file.parent.name
        if not project.is_dir():
            continue
        summary = {**json.loads(summary_file.read_text()), **quality_scores(project)}
        summary_file.write_text(json.dumps(summary, indent=2) + "\n")
        updated.append(summary)
    write_csv(results_dir / name)
    return updated


def gate_scores(project: Path, start: str, gate: Path) -> dict:
    """For refactoring tasks: the gate on the final tree, and on each commit in turn.

    Only applies when setup.sh left a baseline and a venv; otherwise the values are None.
    """
    python = project / "venv" / "bin" / "python"
    if not ((project / "REFACTOR-baseline.json").exists() and python.exists() and gate.exists()):
        return {"gate_final": None, "gate_passing_commits": None}

    def gate_passes(directory: Path) -> bool:
        return subprocess.run([str(python), str(gate), "check"], cwd=directory,
                              capture_output=True, check=False).returncode == 0

    passing = 0
    for commit in git(project, "rev-list", "--reverse", f"{start}..HEAD").split():
        with tempfile.TemporaryDirectory() as tmp:
            worktree = Path(tmp) / "wt"
            git(project, "worktree", "add", "-q", "--detach", str(worktree), commit)
            try:
                passing += gate_passes(worktree)
            finally:
                git(project, "worktree", "remove", "--force", str(worktree))
    return {"gate_final": gate_passes(project), "gate_passing_commits": passing}


def run_original_tests(project: Path, start: str, log: Path, hidden: Path) -> dict:
    """Run the task's original tests, and any hidden tests, against the agent's final code.

    pytest's output goes to `log`. 'scored' is False if pytest produced no report for the
    original tests, which means scoring itself failed.
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(project, work, ignore=shutil.ignore_patterns(
            ".git", "venv", ".venv", "__pycache__", ".pytest_cache"))
        shutil.rmtree(work / "tests", ignore_errors=True)
        archive = subprocess.run(["git", "archive", start, "tests"], cwd=project,
                                 check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(work, filter="data")
        paths = venv_site_packages(project)
        visible, output = run_pytest(work, [], Path(tmp) / "visible.xml", paths)
        result: dict = ({"scored": False, "tests_passed": 0, "tests_failed": 0,
                         "tests_errors": 0} if visible is None else
                        {"scored": True, "tests_passed": visible[0],
                         "tests_failed": visible[1], "tests_errors": visible[2]})
        result.update(hidden_passed=None, hidden_failed=None)
        if hidden.is_dir():
            shutil.copytree(hidden, work / HIDDEN_TESTS)
            counts, hidden_output = run_pytest(work, [HIDDEN_TESTS], Path(tmp) / "hidden.xml",
                                               paths)
            output += "\n--- hidden tests ---\n" + hidden_output
            if counts is not None:
                result.update(hidden_passed=counts[0], hidden_failed=counts[1] + counts[2])
        log.write_text(output)
        return result


def run_pytest(work: Path, args: list[str], report: Path, paths: Sequence[str] = ()
               ) -> tuple[tuple[int, int, int] | None, str]:
    """Run pytest in `work`; return (passed, failed, errors), or None if no report, and output.

    `paths` (the project venv's site-packages) go on PYTHONPATH, so tests can import
    packages the task installed.
    """
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if paths:
        env["PYTHONPATH"] = os.pathsep.join([*paths, env.get("PYTHONPATH", "")]).rstrip(
            os.pathsep)
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         f"--junitxml={report}", *args], check=False, cwd=work, capture_output=True,
        text=True, env=env)
    output = process.stdout + process.stderr
    if not report.exists():
        return None, output
    suite = ET.parse(report).getroot()
    suite = suite if suite.tag == "testsuite" else suite[0]
    total, failed, errors, skipped = (int(suite.get(k, 0)) for k in
                                      ("tests", "failures", "errors", "skipped"))
    return (total - failed - errors - skipped, failed, errors), output


def changes(project: Path, start: str) -> str:
    """Everything the agent changed since the start, including new files."""
    git(project, "add", "-A", "--intent-to-add")
    return git(project, "diff", start, "--", ".", *NOISE)


def write_csv(experiment_dir: Path) -> None:
    """Rebuild results.csv from every run's summary.json, with one consistent header."""
    def natural(path: Path) -> list[int | str]:
        return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", path.parent.name)]

    summaries = [json.loads(p.read_text())
                 for p in sorted(experiment_dir.glob("*/summary.json"), key=natural)]
    for summary in summaries:   # runs before llama.cpp support used the older name
        summary.setdefault("chat_requests", summary.get("ollama_chat_requests"))
    with open(experiment_dir / "results.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, restval="", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(summaries)


def summarise(name: str, *, results_dir: Path = RESULTS_DIR, show: bool = True) -> list[dict]:
    """Per-model statistics for one experiment, from its runs' summary.json files.

    Runs where the model wasn't confirmed are left out of the statistics, and counted.
    Prints a table with one column per model (unless show=False); returns one dict per
    model, for example to put in a pandas DataFrame.
    """
    runs = [json.loads(p.read_text()) for p in sorted((results_dir / name).glob("*/summary.json"))]
    models = list(dict.fromkeys(r["model"] for r in runs))
    rows = [_model_statistics(model, [r for r in runs if r["model"] == model])
            for model in models]
    if show:
        _print_table(name, rows)
    return rows


def _model_statistics(model: str, runs: list[dict]) -> dict:
    confirmed = [r for r in runs if r.get("model_confirmed") is True]
    n = len(confirmed)

    def count(test: Callable[[dict], bool], applies: Callable[[dict], bool] = lambda r: True
              ) -> str:
        relevant = [r for r in confirmed if applies(r)]
        return f"{sum(test(r) for r in relevant)}/{len(relevant)}" if relevant else "–"

    def has(key: str) -> Callable[[dict], bool]:
        return lambda r: r.get(key) is not None

    minutes = sorted(r["seconds"] / 60 for r in confirmed)
    gate_runs = [r for r in confirmed if r.get("gate_passing_commits") is not None]
    tokens = sorted(r.get("output_tokens", 0) for r in confirmed)

    def median_of(key: str, digits: int) -> float | str:
        values = [r[key] for r in confirmed if r.get(key) is not None]
        return round(median(values), digits) if values else "–"

    return {
        "model": model,
        "runs": n,
        "left out (model not confirmed)": len(runs) - n,
        "all tests pass": count(lambda r: r.get("scored", True) and r["tests_passed"] > 0
                                and r["tests_failed"] + r["tests_errors"] == 0),
        "all hidden pass": count(lambda r: r["hidden_failed"] == 0, has("hidden_failed")),
        "gate passes at end": count(lambda r: r["gate_final"] is True, has("gate_final")),
        "commits passing the gate": (
            f"{sum(r['gate_passing_commits'] for r in gate_runs)}/"
            f"{sum(r['commits'] for r in gate_runs)}" if gate_runs else "–"),
        "Refactor #n commits: median": (
            median(r["refactor_commits"] for r in gate_runs) if gate_runs else "–"),
        "changed the tests": count(lambda r: bool(r.get("tests_changed"))),
        "added tests": count(lambda r: bool(r.get("tests_added"))),
        "committed": count(lambda r: r["commits"] > 0),
        ".gitignore": count(lambda r: bool(r.get("gitignore"))),
        "left a clean tree": count(lambda r: not r.get("uncommitted_changes")),
        "wrote NOTES.md": count(lambda r: bool(r.get("notes"))),
        "wrote BLOCKED.md": count(lambda r: bool(r.get("blocked"))),
        "minutes: median": round(median(minutes), 1) if minutes else "–",
        "minutes: range": f"{minutes[0]:.1f}–{minutes[-1]:.1f}" if minutes else "–",
        "output tokens: median": int(median(tokens)) if tokens else "–",
        "output tok/s: median": (round(median(_speed(r) for r in confirmed), 1)
                                 if confirmed else "–"),
        "CRAP max: median": median_of("crap_max", 1),
        "mutation score: median": median_of("mutation_score", 2),
        "LCOM4 max: median": median_of("lcom4_max", 1),
        "classes to split: median": median_of("lcom4_split", 1),
        "ty clean": count(lambda r: r["ty_errors"] == 0, has("ty_errors")),
        "pyright errors: median": median_of("pyright_errors", 1),
        "annotation coverage: median": median_of("annotation_coverage", 2),
        "ignores + Any + casts: median": (
            median(sum(r[k] for k in ("type_ignores", "any_uses", "casts"))
                   for r in confirmed if r.get("type_ignores") is not None)
            if any(r.get("type_ignores") is not None for r in confirmed) else "–"),
    }


def _speed(run: dict) -> float:
    return run["output_tokens"] / run["seconds"] if run["seconds"] else 0.0


COMPARED = {"minutes": lambda r: r["seconds"] / 60,
            "output tokens": lambda r: r["output_tokens"],
            "output tok/s": _speed}


def compare(name: str, model_a: str, model_b: str, *, results_dir: Path = RESULTS_DIR,
            show: bool = True) -> dict:
    """Compare two models' confirmed runs in one experiment, measure by measure.

    For minutes, output tokens and output tokens per second, gives each model's values
    (sorted) and a two-sided rank-test p-value (rank_test_p). Output tokens per second
    separates server speed from how much the model chose to write, which varies a lot.
    """
    runs = [json.loads(p.read_text()) for p in (results_dir / name).glob("*/summary.json")]

    def confirmed(model: str) -> list[dict]:
        return [r for r in runs if r["model"] == model and r.get("model_confirmed") is True]

    a, b = confirmed(model_a), confirmed(model_b)
    result = {}
    for measure, value in COMPARED.items():
        xs, ys = sorted(map(value, a)), sorted(map(value, b))
        result[measure] = {"a": xs, "b": ys,
                           "p": rank_test_p(xs, ys) if xs and ys else None}
    if show:
        width = max(len(model_a), len(model_b))
        print(f"{name}: {model_a} ({len(a)} runs) against {model_b} ({len(b)} runs)")
        for measure, r in result.items():
            print(f"  {measure}")
            for model, values in ((model_a, r["a"]), (model_b, r["b"])):
                shown = ", ".join(f"{v:.1f}" for v in values)
                middle = f"median {median(values):.1f}" if values else "no runs"
                print(f"    {model.ljust(width)}  {shown}  ({middle})")
            print(f"    p = {r['p']:.3f}" if r["p"] is not None else "    p = –")
    return result


def rank_test_p(a: Sequence[float], b: Sequence[float], *, samples: int = 20000) -> float:
    """Two-sided Mann-Whitney p-value: how often a random split of the pooled values into
    groups of the same sizes is at least as lopsided as the real one.

    Exact (every split) when there are at most 100,000 splits; otherwise estimated from
    `samples` random splits, with a fixed seed so the answer doesn't change between calls.
    """
    pooled = [*a, *b]
    order = sorted(range(len(pooled)), key=pooled.__getitem__)
    ranks = [0.0] * len(pooled)
    i = 0
    while i < len(order):                  # average ranks for ties
        j = i
        while j + 1 < len(order) and pooled[order[j + 1]] == pooled[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            ranks[k] = (i + j) / 2 + 1
        i = j + 1
    n = len(a)
    centre = n * (len(pooled) + 1) / 2     # expected rank sum of the first group

    def distance(chosen: tuple[int, ...] | list[int] | range) -> float:
        return abs(sum(ranks[k] for k in chosen) - centre)

    observed = distance(range(n)) - 1e-9
    if comb(len(pooled), n) <= 100_000:
        splits = list(combinations(range(len(pooled)), n))
    else:
        rng = random.Random(0)
        splits = [rng.sample(range(len(pooled)), n) for _ in range(samples)]
    return sum(distance(c) >= observed for c in splits) / len(splits)


def _print_table(name: str, rows: list[dict]) -> None:
    labels = [key for key in rows[0] if key != "model"] if rows else []
    width = max(len(label) for label in labels) if labels else 0
    columns = [max(len(row["model"]), *(len(str(row[k])) for k in labels)) for row in rows]
    print(f"{name}")
    print(" " * width + "  " + "  ".join(row["model"].rjust(c) for row, c in zip(rows, columns)))
    for label in labels:
        print(label.ljust(width) + "  "
              + "  ".join(str(row[label]).rjust(c) for row, c in zip(rows, columns)))
