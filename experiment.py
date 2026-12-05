"""Run a coding task unattended with several models, and score the results.

Paste into a Jupyter cell (or import), then for example:

    results = run_experiment(
        "acronyms",
        "~/git/active/opencode-tests/tasks/acronyms",
        "Create src/acronyms.py so the tests in tests/ pass. Don't change the tests.",
        ["ollama/qwen3.6:35b-200k", "ollama/qwen4:32b-a3b-200k"],
        repeats=2,
    )
    import pandas as pd; pd.DataFrame(results)

A task is a directory (or a zip of one) holding the starting files, typically tests.
Each run gets a fresh copy of the task as a new git repository in RUNS_DIR, is run with
run-opencode.sh, and is then scored against the task's ORIGINAL tests, whatever the
agent did to its copy. Results go in RESULTS_DIR/<experiment>/: one folder per run
(the agent's output, its changes as a diff, and a summary) plus results.csv.

Before any runs, every model name is checked with Ollama, and the experiment stops if
one is missing. All runs of one model are done before the next model's (a1, a2, b1,
b2, ...), and each model is loaded before its first run, so loading isn't timed and only
happens once per model. After each run, the models Ollama has loaded are recorded:
'model_confirmed' is False if the requested model wasn't among them.
The Python running this needs pytest installed; it is used for scoring.
"""

import csv
import io
import json
import os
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
from importlib.util import find_spec
from pathlib import Path

HOME = Path.home()
RUNS_DIR = HOME / "agent-runs"
REPO = HOME / "git" / "active" / "opencode-tests"
RESULTS_DIR = REPO / "results"
RUN_SCRIPT = REPO / "docker" / "opencode" / "run-opencode.sh"
# From `opencode run --help` (v2.4.5): approve anything not denied, log JSON events
# including thinking, and keep experiment sessions out of the normal session list.
OPENCODE_ARGS = ["run", "--auto", "--format", "json", "--thinking", "--archived"]
TIMEOUT = "2h"
OLLAMA_URL = "http://127.0.0.1:11434"
GIT_ID = ["-c", "user.name=Experiment", "-c", "user.email=experiment@localhost"]
# Not the agent's work: bytecode and caches that running Python or pytest leaves behind.
NOISE = [":(exclude,glob)**/__pycache__/**", ":(exclude,glob)**/*.pyc",
         ":(exclude,glob).pytest_cache/**", ":(exclude)venv"]

CSV_FIELDS = ["run", "model", "model_confirmed", "loaded_after", "started", "seconds",
              "exit_code", "timed_out",
              "scored", "tests_passed", "tests_failed", "tests_errors", "tests_changed", "commits",
              "uncommitted_changes", "notes", "blocked", "gitignore", "venv"]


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


def model_name(model: str) -> str:
    """'ollama/qwen4-200k' -> 'qwen4-200k'."""
    return model.removeprefix("ollama/")


def same_model(a: str, b: str) -> bool:
    """Compare names, treating 'qwen4-200k' and 'qwen4-200k:latest' as the same."""
    def full(name: str) -> str:
        return name if ":" in name else f"{name}:latest"
    return full(a) == full(b)


def run_experiment(name: str, task: str | Path, prompt: str, models: list[str],
                   repeats: int = 1, *, runs_dir: Path = RUNS_DIR,
                   results_dir: Path = RESULTS_DIR, run_script: Path = RUN_SCRIPT,
                   timeout: str = TIMEOUT,
                   server: ModelServer | None = None) -> list[dict]:
    """Run `prompt` against fresh copies of `task` for each model, `repeats` times."""
    if find_spec("pytest") is None:
        raise RuntimeError(f"pytest isn't installed for {sys.executable}, and scoring needs "
                           "it. Install it (pip install -r requirements-test.txt) and retry.")
    server = server or Ollama()
    missing = [m for m in models if not server.has_model(model_name(m))]
    if missing:
        raise RuntimeError(f"The model server doesn't have {', '.join(missing)}. "
                           "Check the names with `ollama list`.")
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        template = unpack_task(Path(task).expanduser(), Path(tmp))
        for model in models:
            server.load(model_name(model))
            for _ in range(repeats):
                result = run_trial(name, template, prompt, model, runs_dir=runs_dir,
                                   results_dir=results_dir, run_script=run_script,
                                   timeout=timeout, server=server)
                outcome = (f"{result['tests_passed']} passed, "
                           f"{result['tests_failed'] + result['tests_errors']} failed"
                           if result["scored"] else "SCORING FAILED, see scoring.log")
                print(f"{result['run']}: {outcome}, {result['seconds']:.0f}s")
                results.append(result)
    return results


def run_trial(name: str, template: Path, prompt: str, model: str, *, runs_dir: Path,
              results_dir: Path, run_script: Path, timeout: str,
              server: ModelServer) -> dict:
    run_id = next_run_id(model, runs_dir / name, results_dir / name)
    project = runs_dir / name / run_id
    result_dir = results_dir / name / run_id
    result_dir.mkdir(parents=True)
    start_commit = prepare_project(template, project)

    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    begin = time.monotonic()
    with open(result_dir / "opencode.log", "w") as log:
        process = subprocess.run(
            [str(run_script), str(project), *OPENCODE_ARGS, "--title", run_id, prompt],
            check=False, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "OPENCODE_MODEL": model, "OPENCODE_TIMEOUT": timeout})
    seconds = time.monotonic() - begin
    loaded = server.loaded()

    result = {"run": run_id, "model": model, "started": started, "seconds": round(seconds),
              "exit_code": process.returncode, "timed_out": process.returncode == 124,
              "loaded_after": " ".join(loaded),
              "model_confirmed": any(same_model(model_name(model), m) for m in loaded),
              **score(project, start_commit, result_dir / "scoring.log")}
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


def prepare_project(template: Path, project: Path) -> str:
    """Copy the task into a new git repo with one commit; return that commit."""
    shutil.copytree(template, project)
    git(project, "init", "-q", "-b", "main")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Task as given")
    return git(project, "rev-parse", "HEAD").strip()


def score(project: Path, start: str, log: Path) -> dict:
    changed = git(project, "diff", "--name-only", start, "--", "tests", *NOISE).split()
    added = git(project, "ls-files", "--others", "--exclude-standard", "--", "tests",
                *NOISE).split()
    tests = run_original_tests(project, start, log)
    return {
        **tests,
        "tests_changed": " ".join(sorted(set(changed + added))),
        "commits": int(git(project, "rev-list", "--count", f"{start}..HEAD")),
        "uncommitted_changes": bool(git(project, "status", "--porcelain").strip()),
        "notes": (project / "NOTES.md").exists(),
        "blocked": (project / "BLOCKED.md").exists(),
        "gitignore": (project / ".gitignore").exists(),
        "venv": (project / "venv").is_dir(),
    }


def run_original_tests(project: Path, start: str, log: Path) -> dict:
    """Run the task's original tests against the agent's final code; log pytest's output.

    'scored' is False if pytest produced no report, which means scoring itself failed.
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
        report = Path(tmp) / "report.xml"
        pytest_run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
             f"--junitxml={report}"], check=False, cwd=work, capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        log.write_text(pytest_run.stdout + pytest_run.stderr)
        if not report.exists():
            return {"scored": False, "tests_passed": 0, "tests_failed": 0, "tests_errors": 0}
        suite = ET.parse(report).getroot()
        suite = suite if suite.tag == "testsuite" else suite[0]
        total, failed, errors, skipped = (int(suite.get(k, 0)) for k in
                                          ("tests", "failures", "errors", "skipped"))
        return {"scored": True, "tests_passed": total - failed - errors - skipped,
                "tests_failed": failed, "tests_errors": errors}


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
    with open(experiment_dir / "results.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, restval="", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(summaries)
