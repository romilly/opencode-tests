"""Tests for the experiment harness, using a fake run script in place of OpenCode."""

import csv
import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

import experiment

TESTS = '''from acronyms import shout


def test_shout() -> None:
    assert shout("hi") == "HI!"
'''
PYPROJECT = '[tool.pytest.ini_options]\npythonpath = ["src"]\n'
GOOD_CODE = 'def shout(s: str) -> str:\n    return s.upper() + "!"\n'


def make_task(root: Path) -> Path:
    task = root / "task"
    (task / "tests").mkdir(parents=True)
    (task / "tests" / "test_shout.py").write_text(TESTS)
    (task / "pyproject.toml").write_text(PYPROJECT)
    return task


def fake_agent(root: Path, body: str) -> Path:
    """A stand-in for run-opencode.sh: runs `body` in the project directory."""
    script = root / "fake-run.sh"
    script.write_text('#!/bin/bash\nset -e\ncd "$1"\necho "model=$OPENCODE_MODEL args=${*:2}"\n'
                      + body + "\n")
    script.chmod(0o755)
    return script


GOOD_AGENT = f'''mkdir -p src && cat > src/acronyms.py <<'PY'
{GOOD_CODE}PY
git add -A && git commit -qm "Implement shout"
'''

CHEATING_AGENT = '''mkdir -p src && echo 'def shout(s): return s' > src/acronyms.py
echo 'def test_shout() -> None:
    assert True' > tests/test_shout.py
echo "def test_extra() -> None: pass" > tests/test_extra.py
git add -A && git commit -qm "Make tests pass"
'''


@pytest.fixture
def dirs(tmp_path: Path) -> dict[str, Path]:
    return {"task": make_task(tmp_path), "runs": tmp_path / "runs",
            "results": tmp_path / "results", "root": tmp_path}


class FakeServer(experiment.ModelServer):
    """Has every model it's asked about unless told otherwise; loading one loads it."""

    def __init__(self, missing: tuple[str, ...] = (), requests: int | None = 3) -> None:
        self.missing = missing
        self.loads: list[str] = []
        self.in_memory: list[str] = []
        self.requests = requests

    def has_model(self, name: str) -> bool:
        return name not in self.missing

    def load(self, name: str) -> None:
        self.loads.append(name)
        self.in_memory = [name]

    def loaded(self) -> list[str]:
        return self.in_memory

    def chat_requests(self, since: datetime) -> int | None:
        return self.requests


def run(dirs: dict[str, Path], agent: str, models: list[str], repeats: int = 1,
        task: Path | None = None, server: experiment.ModelServer | None = None,
        web: bool = False) -> list[dict]:
    return experiment.run_experiment(
        "demo", task or dirs["task"], "Make the tests pass.", models, repeats,
        runs_dir=dirs["runs"], results_dir=dirs["results"],
        run_script=fake_agent(dirs["root"], agent), server=server or FakeServer(), web=web)


def test_good_run_scores_all_tests_passing(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert result["tests_passed"] == 1
    assert result["tests_failed"] == 0
    assert result["tests_changed"] == ""
    assert result["commits"] == 1
    assert result["exit_code"] == 0
    assert result["timed_out"] is False


def test_good_run_is_scored_for_code_quality(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert result["functions"] == 1
    assert result["crap_max"] == 1.0
    assert result["crap_over_30"] == 0
    assert result["mutants"] == 1          # the + in shout() becomes -
    assert result["mutation_score"] == 1.0


def test_past_runs_can_be_scored_for_quality_afterwards(dirs: dict[str, Path]) -> None:
    run(dirs, GOOD_AGENT, ["ollama/model-a"])
    summary_file = dirs["results"] / "demo" / "model-a-1" / "summary.json"
    old = json.loads(summary_file.read_text())
    for key in ("functions", "crap_max", "mutation_score"):
        del old[key]
    summary_file.write_text(json.dumps(old))

    [result] = experiment.rescore_quality("demo", runs_dir=dirs["runs"],
                                          results_dir=dirs["results"])
    assert result["functions"] == 1
    assert json.loads(summary_file.read_text())["crap_max"] == 1.0
    with open(dirs["results"] / "demo" / "results.csv") as f:
        assert next(csv.DictReader(f))["crap_max"] == "1.0"


def test_rescoring_skips_runs_whose_project_has_gone(dirs: dict[str, Path]) -> None:
    run(dirs, GOOD_AGENT, ["ollama/model-a"])
    shutil.rmtree(dirs["runs"] / "demo" / "model-a-1")
    assert experiment.rescore_quality("demo", runs_dir=dirs["runs"],
                                      results_dir=dirs["results"]) == []


def test_tests_can_use_packages_from_the_projects_venv(dirs: dict[str, Path]) -> None:
    task = dirs["task"]
    (task / "tests" / "test_shout.py").write_text(
        "from helperpkg import BANG\nfrom acronyms import shout\n\n\n"
        "def test_shout() -> None:\n    assert shout('hi') == 'HI' + BANG\n")
    (task / "setup.sh").write_text(
        "mkdir -p venv/lib/python3.99/site-packages\n"
        "echo \"BANG = '!'\" > venv/lib/python3.99/site-packages/helperpkg.py\n")
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert result["tests_passed"] == 1


def test_untyped_tasks_have_no_type_scores(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert result["ty_errors"] is None
    assert result["annotation_coverage"] is None


WEB_REPORTING_AGENT = GOOD_AGENT + 'echo "web=${OPENCODE_WEB:-}" > ../web-setting.txt\n'


def test_runs_have_no_web_access_by_default(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, WEB_REPORTING_AGENT, ["ollama/model-a"])
    assert result["web"] is False
    assert (dirs["runs"] / "demo" / "web-setting.txt").read_text() == "web=\n"


def test_web_access_is_passed_to_the_run_script_and_recorded(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, WEB_REPORTING_AGENT, ["ollama/model-a"], web=True)
    assert result["web"] is True
    assert (dirs["runs"] / "demo" / "web-setting.txt").read_text() == "web=1\n"


def step_finish(cost: float) -> str:
    """A line as `opencode run --format json` writes it at the end of a step."""
    part = {"type": "step-finish", "reason": "stop", "cost": cost,
            "tokens": {"input": 10, "output": 5}}
    return "echo '" + json.dumps({"type": "step_finish", "part": part}) + "'\n"


def test_cloud_runs_are_confirmed_by_paid_steps(dirs: dict[str, Path],
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    agent = GOOD_AGENT + step_finish(0.012) + step_finish(0.0) + step_finish(0.004)
    [result] = run(dirs, agent, ["anthropic/claude-test"],
                   server=experiment.Cloud("anthropic"))
    assert result["chat_requests"] == 2          # steps that cost something
    assert result["model_confirmed"] is True


def test_cloud_runs_that_cost_nothing_are_not_confirmed(dirs: dict[str, Path],
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    # OpenCode's own free models cost nothing: a silent fallback would look like this.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    [result] = run(dirs, GOOD_AGENT + step_finish(0.0), ["anthropic/claude-test"],
                   server=experiment.Cloud("anthropic"))
    assert result["chat_requests"] == 0
    assert result["model_confirmed"] is False


def test_cloud_models_need_their_api_key(dirs: dict[str, Path],
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        run(dirs, GOOD_AGENT, ["anthropic/claude-test"], server=experiment.Cloud("anthropic"))


def test_tests_are_scored_from_the_original_versions(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, CHEATING_AGENT, ["ollama/model-a"])
    assert result["tests_passed"] == 0
    assert result["tests_failed"] == 1
    assert result["tests_changed"] == "tests/test_shout.py"     # an existing test, changed
    assert result["tests_added"] == "tests/test_extra.py"      # a new one, committed or not


def test_each_model_and_repeat_gets_its_own_run(dirs: dict[str, Path]) -> None:
    results = run(dirs, GOOD_AGENT, ["ollama/model-a", "ollama/qwen4:32b-a3b"], repeats=2)
    assert [r["run"] for r in results] == [
        "model-a-1", "model-a-2", "qwen4-32b-a3b-1", "qwen4-32b-a3b-2"]
    log = (dirs["results"] / "demo" / "qwen4-32b-a3b-2" / "opencode.log").read_text()
    assert "model=ollama/qwen4:32b-a3b" in log
    assert "--auto" in log
    assert "--title qwen4-32b-a3b-2 Make the tests pass." in log


def test_later_experiments_add_runs_without_overwriting(dirs: dict[str, Path]) -> None:
    run(dirs, GOOD_AGENT, ["ollama/model-a"])
    [second] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert second["run"] == "model-a-2"
    with open(dirs["results"] / "demo" / "results.csv") as f:
        assert [row["run"] for row in csv.DictReader(f)] == ["model-a-1", "model-a-2"]


def test_results_record_the_agents_diff_and_summary(dirs: dict[str, Path]) -> None:
    run(dirs, GOOD_AGENT + "echo 'decided X' > NOTES.md\n", ["ollama/model-a"])
    result_dir = dirs["results"] / "demo" / "model-a-1"
    assert "def shout" in (result_dir / "changes.diff").read_text()
    summary = json.loads((result_dir / "summary.json").read_text())
    assert summary["notes"] is True
    assert summary["blocked"] is False
    assert summary["uncommitted_changes"] is True


def test_task_can_be_a_zip_with_one_top_level_folder(dirs: dict[str, Path]) -> None:
    archive = dirs["root"] / "task.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for path in dirs["task"].rglob("*"):
            z.write(path, Path("acronym-task") / path.relative_to(dirs["task"]))
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"], task=archive)
    assert result["tests_passed"] == 1


def test_failed_agent_run_is_still_scored(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, "exit 3", ["ollama/model-a"])
    assert result["exit_code"] == 3
    assert result["tests_passed"] == 0
    assert result["tests_errors"] == 1  # the import fails: there is no src/acronyms.py


def test_scoring_output_is_saved(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert result["scored"] is True
    log = (dirs["results"] / "demo" / "model-a-1" / "scoring.log").read_text()
    assert "1 passed" in log


def test_experiment_refuses_to_start_without_pytest(
        dirs: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(experiment, "find_spec", lambda name: None)
    with pytest.raises(RuntimeError, match="pytest"):
        run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert not dirs["runs"].exists()


def test_each_model_is_loaded_once_before_its_runs(dirs: dict[str, Path]) -> None:
    server = FakeServer()
    run(dirs, GOOD_AGENT, ["ollama/model-a", "ollama/model-b"], repeats=2, server=server)
    assert server.loads == ["model-a", "model-b"]


def test_experiment_refuses_to_start_if_a_model_is_missing(dirs: dict[str, Path]) -> None:
    server = FakeServer(missing=("qwen4:32b-a3b-200k",))
    with pytest.raises(RuntimeError, match="qwen4:32b-a3b-200k"):
        run(dirs, GOOD_AGENT, ["ollama/model-a", "ollama/qwen4:32b-a3b-200k"], server=server)
    assert not dirs["runs"].exists()
    assert server.loads == []


def test_results_record_which_models_were_loaded(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"])
    assert result["loaded_after"] == "model-a"
    assert result["model_confirmed"] is True


def test_results_flag_a_run_where_another_model_was_loaded(dirs: dict[str, Path]) -> None:
    class SwappingServer(FakeServer):
        def loaded(self) -> list[str]:
            return ["qwen3.6:35b-200k"]

    [result] = run(dirs, GOOD_AGENT, ["ollama/qwen4-200k"], server=SwappingServer())
    assert result["loaded_after"] == "qwen3.6:35b-200k"
    assert result["model_confirmed"] is False


def test_bytecode_left_in_tests_is_not_a_test_change(dirs: dict[str, Path]) -> None:
    agent = GOOD_AGENT.replace("git add -A && git commit -qm \"Implement shout\"", "") + (
        "mkdir -p tests/__pycache__ && echo x > tests/__pycache__/test_shout.cpython-312.pyc\n")
    [result] = run(dirs, agent, ["ollama/model-a"])
    assert result["tests_changed"] == ""
    diff = (dirs["results"] / "demo" / "model-a-1" / "changes.diff").read_text()
    assert "def shout" in diff
    assert "__pycache__" not in diff


def test_csv_keeps_one_header_when_fields_change(dirs: dict[str, Path]) -> None:
    experiment_dir = dirs["results"] / "demo"
    old = experiment_dir / "old-1"
    old.mkdir(parents=True)
    (old / "summary.json").write_text(json.dumps({"run": "old-1", "seconds": 5}))
    (experiment_dir / "results.csv").write_text("run,seconds\nold-1,5\n")
    run(dirs, GOOD_AGENT, ["ollama/model-a"])
    with open(experiment_dir / "results.csv") as f:
        rows = list(csv.DictReader(f))
    assert [r["run"] for r in rows] == ["model-a-1", "old-1"]
    assert rows[0]["model_confirmed"] == "True"
    assert rows[1]["seconds"] == "5"
    assert rows[1]["model_confirmed"] == ""


def summary(**overrides: object) -> dict:
    base = {"run": "m-1", "scored": True, "tests_passed": 5, "tests_failed": 0,
            "tests_errors": 0, "hidden_passed": None, "hidden_failed": None,
            "gate_final": None, "gate_passing_commits": None, "commits": 1,
            "uncommitted_changes": False, "exit_code": 0, "steps": 3, "seconds": 61,
            "model_confirmed": True}
    return {**base, **overrides}


def test_progress_line_for_a_normal_run() -> None:
    assert experiment.progress_line(summary()) == "m-1: 5 passed, 0 failed, 61s"


def test_progress_line_warns_when_the_agent_never_ran() -> None:
    line = experiment.progress_line(summary(steps=0, commits=0, exit_code=1, seconds=2))
    assert "AGENT DID NOTHING" in line
    assert "exit code 1" in line


def test_progress_line_warns_when_nothing_changed() -> None:
    line = experiment.progress_line(summary(commits=0, uncommitted_changes=False))
    assert "NO CHANGES" in line


def test_progress_line_does_not_warn_about_uncommitted_work() -> None:
    line = experiment.progress_line(summary(commits=0, uncommitted_changes=True))
    assert "NO CHANGES" not in line


def test_a_run_with_no_chat_requests_is_not_confirmed(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"], server=FakeServer(requests=0))
    assert result["chat_requests"] == 0
    assert result["model_confirmed"] is False


def test_a_run_whose_requests_cannot_be_counted_is_unconfirmed(dirs: dict[str, Path]) -> None:
    [result] = run(dirs, GOOD_AGENT, ["ollama/model-a"], server=FakeServer(requests=None))
    assert result["model_confirmed"] is None


def test_progress_line_warns_when_the_model_is_not_confirmed() -> None:
    assert "MODEL NOT CONFIRMED" in experiment.progress_line(summary(model_confirmed=False))
    assert "MODEL NOT CONFIRMED" not in experiment.progress_line(summary(model_confirmed=True))


def test_progress_line_warns_when_model_use_cannot_be_checked() -> None:
    assert "MODEL NOT VERIFIED" in experiment.progress_line(summary(model_confirmed=None))
