"""Tests for gvs5h.py, using a fake run_bench.py and a fake model server."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import gvs5h
from tests.test_experiment import FakeServer

# Stands in for codebase/v2-current/escalation/run_bench.py: records its arguments and
# environment, and writes a results file with one passing and one failing problem.
FAKE_BENCH = '''import json, os, sys
args = sys.argv[1:]
out = args[args.index("--out") + 1]
seen = {"args": args, "env": {k: os.environ.get(k) for k in (
    "MULTIAGENT_MODEL", "ESCALATION_OPENAI_BASE", "GROQ_API_KEY", "ESCALATION_GROQ_REASONING",
    "ESCALATION_CLOUD_MAX_TOKENS", "LCB_RELEASE", "MULTIAGENT_WS")}}
records = [
    {"question_id": "p1", "passed": True, "status": "ok", "n_calls": 3, "completion_tokens": 900},
    {"question_id": "p2", "passed": False, "status": "ok", "n_calls": 5, "completion_tokens": 1100},
]
json.dump({"benchmark": "livecodebench", "records": records, "seen": seen}, open(out, "w"))
print("LiveCodeBench pass@1 = 50.0%")
'''


class ContextServer(FakeServer):
    def __init__(self, context: int | None = 131072, missing: tuple[str, ...] = (),
                 requests: int | None = 3) -> None:
        super().__init__(missing=missing, requests=requests)
        self.context = context

    def context_length(self, name: str) -> int | None:
        return self.context


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    escalation = tmp_path / "GVS5H" / "codebase" / "v2-current" / "escalation"
    escalation.mkdir(parents=True)
    (escalation / "run_bench.py").write_text(FAKE_BENCH)
    return tmp_path / "GVS5H"


def run(tmp_path: Path, repo: Path, models: list[str], server: ContextServer | None = None,
        **kwargs: Any) -> list[dict]:
    return gvs5h.run_gvs5h(models, repo=repo, results_dir=tmp_path / "results",
                           python=[sys.executable], server=server or ContextServer(), **kwargs)


def test_runs_each_engine_for_each_model(tmp_path: Path, repo: Path) -> None:
    rows = run(tmp_path, repo, ["ollama/qwen3.8-27b-128k", "ollama/other"])
    assert [(r["model"], r["engine"]) for r in rows] == [
        ("ollama/qwen3.8-27b-128k", "single"), ("ollama/qwen3.8-27b-128k", "multiagent"),
        ("ollama/other", "single"), ("ollama/other", "multiagent")]


def test_points_the_benchmark_at_local_ollama(tmp_path: Path, repo: Path) -> None:
    run(tmp_path, repo, ["ollama/qwen3.8-27b-128k"], engines=("single",), problems=3,
        max_tokens=20000)
    seen = json.loads((tmp_path / "results" / "qwen3.8-27b-128k-single.json").read_text())["seen"]
    assert seen["env"]["MULTIAGENT_MODEL"] == "groq:qwen3.8-27b-128k:latest"
    assert seen["env"]["ESCALATION_OPENAI_BASE"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert seen["env"]["GROQ_API_KEY"]
    assert seen["env"]["ESCALATION_GROQ_REASONING"] == ""
    assert seen["env"]["ESCALATION_CLOUD_MAX_TOKENS"] == "20000"
    assert seen["env"]["LCB_RELEASE"] == "release_v6"
    args = seen["args"]
    assert args[args.index("--engine") + 1] == "single"
    assert args[args.index("--lcb") + 1] == "3"
    assert args[args.index("--parallel") + 1] == "1"


def test_scores_each_run(tmp_path: Path, repo: Path) -> None:
    [row] = run(tmp_path, repo, ["ollama/m"], engines=("multiagent",))
    assert row["passed"] == 1
    assert row["problems"] == 2
    assert row["pass@1"] == 50.0
    assert row["model calls"] == 8
    assert row["completion tokens"] == 2000
    assert row["model_confirmed"] is True


def test_finished_runs_are_skipped_on_a_rerun(tmp_path: Path, repo: Path,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, repo, ["ollama/m"], engines=("single",))
    run(tmp_path, repo, ["ollama/m"], engines=("single",))
    assert "already done" in capsys.readouterr().out


def test_missing_model_stops_before_any_run(tmp_path: Path, repo: Path) -> None:
    with pytest.raises(RuntimeError, match="nope"):
        run(tmp_path, repo, ["ollama/nope"], server=ContextServer(missing=("nope:latest",)))
    assert not (tmp_path / "results").exists()


def test_short_context_stops_before_any_run(tmp_path: Path, repo: Path) -> None:
    with pytest.raises(RuntimeError, match="context"):
        run(tmp_path, repo, ["ollama/qwen3.8:27b"], server=ContextServer(context=4096),
            max_tokens=32000)


def test_unconfirmed_model_use_is_flagged(tmp_path: Path, repo: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    [row] = run(tmp_path, repo, ["ollama/m"], engines=("single",),
                server=ContextServer(requests=0))
    assert row["model_confirmed"] is False
    assert "MODEL NOT CONFIRMED" in capsys.readouterr().out


def test_missing_repository_gives_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="git clone"):
        gvs5h.run_gvs5h(["ollama/m"], repo=tmp_path / "nowhere", results_dir=tmp_path / "r",
                        python=[sys.executable], server=ContextServer())


def test_model_names_get_latest_when_untagged() -> None:
    assert gvs5h.ollama_name("ollama/qwen3.8-27b-128k") == "qwen3.8-27b-128k:latest"
    assert gvs5h.ollama_name("ollama/qwen3.8:27b") == "qwen3.8:27b"
