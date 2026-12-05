"""Tests for refactoring tasks: setup.sh, hidden tests, gate replay and token counts.

The task, its setup and the gate are small fakes, so no pip installs are needed.
"""

import json
import sys
from pathlib import Path

import pytest

import experiment
from tests.test_experiment import FakeServer, fake_agent

CODE = "def double(x: int) -> int:\n    return x * 2\n"
TESTS = "from calc import double\n\n\ndef test_double() -> None:\n    assert double(2) == 4\n"
HIDDEN = ("from calc import double\n\n\ndef test_negative() -> None:\n"
          "    assert double(-3) == -6\n")
PYPROJECT = '[tool.pytest.ini_options]\npythonpath = ["src"]\ntestpaths = ["tests"]\n'

# The real setup.sh makes a venv, records the gate baseline, commits and tags it.
SETUP = f'''#!/bin/bash
set -e
mkdir -p venv/bin && ln -s "{sys.executable}" venv/bin/python
echo '{{"tests_passed": 1, "issues": []}}' > REFACTOR-baseline.json
echo "venv/" > .gitignore
git add -A && git commit -qm "Refactoring baseline" && git tag refactor-baseline
'''

# A fake gate: fails whenever the code contains "BAD" or tests/ has changed since the tag.
FAKE_GATE = '''import subprocess, sys
from pathlib import Path
code = Path("src/calc.py").read_text()
tests_changed = subprocess.run(["git", "diff", "--quiet", "refactor-baseline", "--", "tests"]).returncode
ok = "BAD" not in code and tests_changed == 0
print("GATE PASS" if ok else "GATE FAIL")
sys.exit(0 if ok else 1)
'''


@pytest.fixture
def task(tmp_path: Path) -> Path:
    root = tmp_path / "task"
    for sub in ("src", "tests", "hidden_tests"):
        (root / sub).mkdir(parents=True)
    (root / "src" / "calc.py").write_text(CODE)
    (root / "tests" / "test_calc.py").write_text(TESTS)
    (root / "hidden_tests" / "test_hidden.py").write_text(HIDDEN)
    (root / "pyproject.toml").write_text(PYPROJECT)
    (root / "REFACTOR.md").write_text("# Plan\n")
    (root / "setup.sh").write_text(SETUP)
    return root


@pytest.fixture
def gate(tmp_path: Path) -> Path:
    path = tmp_path / "gate.py"
    path.write_text(FAKE_GATE)
    return path


def refactor(tmp_path: Path, task: Path, gate: Path, agent: str) -> dict:
    [result] = experiment.run_experiment(
        "r", task, "Apply REFACTOR.md.", ["ollama/m"], runs_dir=tmp_path / "runs",
        results_dir=tmp_path / "results", run_script=fake_agent(tmp_path, agent),
        server=FakeServer(), gate=gate)
    return result


def commit(code: str, message: str) -> str:
    return (f"cat > src/calc.py <<'PY'\n{code}PY\n"
            f'git add -A && git commit -qm "{message}"\n')


RENAMED = "def double(value: int) -> int:\n    return value * 2\n"
SHIFTED = "def double(value: int) -> int:\n    return value + value\n"
BROKEN_FOR_NEGATIVES = "def double(value: int) -> int:\n    return abs(value) * 2\n"


def test_agent_never_sees_hidden_tests_or_setup(tmp_path: Path, task: Path,
                                                gate: Path) -> None:
    refactor(tmp_path, task, gate, "ls -a > listing.txt")
    listing = (tmp_path / "runs" / "r" / "m-1" / "listing.txt").read_text().split()
    assert "hidden_tests" not in listing
    assert "setup.sh" not in listing
    assert "REFACTOR-baseline.json" in listing


def test_setup_commits_are_not_counted_as_the_agents(tmp_path: Path, task: Path,
                                                     gate: Path) -> None:
    result = refactor(tmp_path, task, gate, commit(RENAMED, "Refactor #1"))
    assert result["commits"] == 1
    assert result["refactor_commits"] == 1


def test_clean_refactoring_scores_fully(tmp_path: Path, task: Path, gate: Path) -> None:
    result = refactor(tmp_path, task, gate, commit(RENAMED, "Refactor #1")
                      + commit(SHIFTED, "Refactor #2"))
    assert result["tests_passed"] == 1
    assert result["hidden_passed"] == 1
    assert result["hidden_failed"] == 0
    assert result["gate_final"] is True
    assert result["gate_passing_commits"] == 2


def test_each_commit_is_checked_by_the_gate(tmp_path: Path, task: Path, gate: Path) -> None:
    result = refactor(tmp_path, task, gate,
                      commit(RENAMED + "# BAD\n", "Refactor #1") + commit(SHIFTED, "Refactor #2"))
    assert result["gate_passing_commits"] == 1
    assert result["refactor_commits"] == 2
    assert result["gate_final"] is True


def test_hidden_tests_catch_what_visible_tests_miss(tmp_path: Path, task: Path,
                                                    gate: Path) -> None:
    result = refactor(tmp_path, task, gate, commit(BROKEN_FOR_NEGATIVES, "Refactor #1"))
    assert result["tests_passed"] == 1
    assert result["gate_final"] is True
    assert result["hidden_failed"] == 1


def test_non_refactoring_commits_are_counted_separately(tmp_path: Path, task: Path,
                                                        gate: Path) -> None:
    agent = (commit(RENAMED, "Refactor #1") + "echo note > NOTES.md\n"
             'git add NOTES.md && git commit -qm "Add notes"\n')
    result = refactor(tmp_path, task, gate, agent)
    assert result["commits"] == 2
    assert result["refactor_commits"] == 1


def test_task_without_setup_or_gate_has_no_refactoring_scores(tmp_path: Path, task: Path,
                                                              gate: Path) -> None:
    (task / "setup.sh").unlink()
    result = refactor(tmp_path, task, gate, commit(RENAMED, "Implement"))
    assert result["gate_final"] is None
    assert result["gate_passing_commits"] is None
    assert result["hidden_passed"] == 1


def test_failing_setup_stops_the_experiment(tmp_path: Path, task: Path, gate: Path) -> None:
    (task / "setup.sh").write_text("#!/bin/bash\necho 'pip failed' >&2\nexit 1\n")
    with pytest.raises(RuntimeError, match="pip failed"):
        refactor(tmp_path, task, gate, "true")


def test_tokens_and_tool_calls_are_counted_from_the_log(tmp_path: Path, task: Path,
                                                        gate: Path) -> None:
    def event(kind: str, part: dict) -> str:
        return json.dumps({"type": kind, "part": part})
    lines = [
        event("tool_use", {"tool": "read"}),
        event("step_finish", {"tokens": {"input": 100, "output": 20, "reasoning": 5}}),
        event("tool_use", {"tool": "edit"}),
        event("step_finish", {"tokens": {"input": 150, "output": 30, "reasoning": 0}}),
    ]
    agent = "".join(f"echo '{line}'\n" for line in lines)
    result = refactor(tmp_path, task, gate, agent)
    assert result["steps"] == 2
    assert result["tool_calls"] == 2
    assert result["input_tokens"] == 250
    assert result["output_tokens"] == 50
    assert result["reasoning_tokens"] == 5


def test_task_path_can_be_relative(tmp_path: Path, task: Path, gate: Path,
                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = refactor(tmp_path, Path("task"), gate, commit(RENAMED, "Refactor #1"))
    assert result["gate_final"] is True
