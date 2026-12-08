"""Tests for summarise(): per-model statistics over an experiment's run summaries."""

import json
from pathlib import Path

import pytest

import experiment


def run_summary(run: str, model: str, **overrides: object) -> dict:
    base: dict = {
        "run": run, "model": model, "model_confirmed": True, "seconds": 600,
        "exit_code": 0, "timed_out": False, "scored": True, "tests_passed": 26,
        "tests_failed": 0, "tests_errors": 0, "hidden_passed": 17, "hidden_failed": 0,
        "gate_final": True, "gate_passing_commits": 4, "refactor_commits": 4,
        "commits": 4, "tests_changed": "", "uncommitted_changes": False,
        "gitignore": True, "notes": False, "blocked": False, "output_tokens": 10000,
    }
    return {**base, **overrides}


@pytest.fixture
def results(tmp_path: Path) -> Path:
    return tmp_path


def write(results: Path, *summaries: dict) -> None:
    for summary in summaries:
        run_dir = results / "exp" / summary["run"]
        run_dir.mkdir(parents=True)
        (run_dir / "summary.json").write_text(json.dumps(summary))


def by_model(rows: list[dict]) -> dict[str, dict]:
    return {row["model"]: row for row in rows}


def test_counts_runs_and_outcomes_per_model(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a"),
          run_summary("a-2", "ollama/a", tests_failed=2, hidden_failed=1, gate_final=False),
          run_summary("b-1", "ollama/b", commits=0, gitignore=False,
                      uncommitted_changes=True))
    rows = by_model(experiment.summarise("exp", results_dir=results, show=False))
    assert rows["ollama/a"]["runs"] == 2
    assert rows["ollama/a"]["all tests pass"] == "1/2"
    assert rows["ollama/a"]["all hidden pass"] == "1/2"
    assert rows["ollama/a"]["gate passes at end"] == "1/2"
    assert rows["ollama/b"]["committed"] == "0/1"
    assert rows["ollama/b"][".gitignore"] == "0/1"
    assert rows["ollama/b"]["left a clean tree"] == "0/1"


def test_times_are_median_and_range_in_minutes(results: Path) -> None:
    write(results, *(run_summary(f"a-{i}", "ollama/a", seconds=s)
                     for i, s in enumerate([120, 600, 300, 1800, 240], 1)))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["minutes: median"] == 5.0
    assert row["minutes: range"] == "2.0–30.0"


def test_gate_commits_are_counted_across_runs(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a", gate_passing_commits=4, commits=4),
          run_summary("a-2", "ollama/a", gate_passing_commits=2, commits=3))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["commits passing the gate"] == "6/7"
    assert row["Refactor #n commits: median"] == 4.0


def test_unconfirmed_runs_are_left_out_and_counted(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a", seconds=60),
          run_summary("a-2", "ollama/a", model_confirmed=False, seconds=6000),
          run_summary("a-3", "ollama/a", model_confirmed=None, seconds=6000))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["runs"] == 1
    assert row["left out (model not confirmed)"] == 2
    assert row["minutes: median"] == 1.0


def test_rows_without_refactoring_or_hidden_tests_show_dashes(results: Path) -> None:
    write(results, run_summary("a-1", "ollama/a", hidden_passed=None, hidden_failed=None,
                               gate_final=None, gate_passing_commits=None))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["all hidden pass"] == "–"
    assert row["gate passes at end"] == "–"
    assert row["commits passing the gate"] == "–"


def test_changed_tests_are_counted(results: Path) -> None:
    write(results, run_summary("a-1", "ollama/a", tests_changed="tests/test_x.py"),
          run_summary("a-2", "ollama/a"))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["changed the tests"] == "1/2"


def test_prints_a_table_with_one_column_per_model(results: Path,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    write(results, run_summary("a-1", "ollama/a"), run_summary("b-1", "ollama/b"))
    experiment.summarise("exp", results_dir=results)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("exp")
    assert "ollama/a" in lines[1] and "ollama/b" in lines[1]
    assert any(line.startswith("all tests pass") for line in lines)


def test_quality_scores_are_medians(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a", crap_max=4.0, mutation_score=0.5),
          run_summary("a-2", "ollama/a", crap_max=10.0, mutation_score=1.0),
          run_summary("a-3", "ollama/a", crap_max=30.5, mutation_score=None))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["CRAP max: median"] == 10.0
    assert row["mutation score: median"] == 0.75


def test_runs_without_quality_scores_show_dashes(results: Path) -> None:
    write(results, run_summary("a-1", "ollama/a"))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["CRAP max: median"] == "–"
    assert row["mutation score: median"] == "–"


def test_output_speed_is_a_median_of_each_runs_tokens_per_second(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a", output_tokens=6000, seconds=300),     # 20 tok/s
          run_summary("a-2", "ollama/a", output_tokens=30000, seconds=1000),   # 30 tok/s
          run_summary("a-3", "ollama/a", output_tokens=4000, seconds=100))     # 40 tok/s
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["output tok/s: median"] == 30.0


def test_exact_rank_test_p_values() -> None:
    assert experiment.rank_test_p([1, 2, 3], [4, 5, 6]) == pytest.approx(2 / 20)
    assert experiment.rank_test_p([1, 2, 3, 4], [5, 6, 7, 8]) == pytest.approx(2 / 70)
    assert experiment.rank_test_p([1, 3, 5, 7], [2, 4, 6, 8]) > 0.5
    assert experiment.rank_test_p([5, 5, 5], [5, 5, 5]) == 1.0


def test_large_samples_use_random_splits_and_stay_reproducible() -> None:
    a, b = list(range(20)), list(range(10, 30))
    p = experiment.rank_test_p(a, b)
    assert 0 < p < 0.05
    assert experiment.rank_test_p(a, b) == p


def test_compare_two_models(results: Path) -> None:
    write(results,
          *(run_summary(f"a-{i}", "ollama/a", seconds=600, output_tokens=6000 + 100 * i)
            for i in range(1, 5)),
          *(run_summary(f"b-{i}", "llamacpp/b", seconds=400, output_tokens=6000 + 100 * i)
            for i in range(1, 5)),
          run_summary("b-5", "llamacpp/b", model_confirmed=False, seconds=9999))
    result = experiment.compare("exp", "ollama/a", "llamacpp/b", results_dir=results,
                                show=False)
    assert result["minutes"]["a"] == [10.0] * 4
    assert result["minutes"]["b"] == [400 / 60] * 4          # the unconfirmed run is left out
    assert result["minutes"]["p"] == pytest.approx(2 / 70)
    assert result["output tokens"]["p"] == 1.0
    assert result["output tok/s"]["p"] == pytest.approx(2 / 70)
    assert result["output tok/s"]["b"][0] == pytest.approx(6100 / 400)


def test_compare_prints_values_and_p(results: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(results, run_summary("a-1", "ollama/a"), run_summary("b-1", "ollama/b"))
    experiment.compare("exp", "ollama/a", "ollama/b", results_dir=results)
    out = capsys.readouterr().out
    assert "minutes" in out and "output tok/s" in out and "p =" in out


def test_type_scores_are_summarised(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a", ty_errors=0, pyright_errors=2,
                      annotation_coverage=1.0, type_ignores=1, any_uses=0, casts=0),
          run_summary("a-2", "ollama/a", ty_errors=3, pyright_errors=6,
                      annotation_coverage=0.8, type_ignores=0, any_uses=2, casts=1))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["ty clean"] == "1/2"
    assert row["pyright errors: median"] == 4.0
    assert row["annotation coverage: median"] == 0.9
    assert row["ignores + Any + casts: median"] == 2.0


def test_untyped_runs_show_dashes_for_type_scores(results: Path) -> None:
    write(results, run_summary("a-1", "ollama/a"))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["ty clean"] == "–"
    assert row["annotation coverage: median"] == "–"


def test_added_tests_are_counted_apart_from_changed_ones(results: Path) -> None:
    write(results, run_summary("a-1", "ollama/a", tests_added="tests/test_new.py"),
          run_summary("a-2", "ollama/a"))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["changed the tests"] == "0/2"
    assert row["added tests"] == "1/2"


def test_lcom4_is_summarised(results: Path) -> None:
    write(results,
          run_summary("a-1", "ollama/a", lcom4_max=1, lcom4_split=0),
          run_summary("a-2", "ollama/a", lcom4_max=3, lcom4_split=2))
    [row] = experiment.summarise("exp", results_dir=results, show=False)
    assert row["LCOM4 max: median"] == 2.0
    assert row["classes to split: median"] == 1.0
