"""Tests for type_scores.py: how well an agent's project is typed."""

import subprocess
import sys
from pathlib import Path

import pytest

import type_scores

PYPROJECT = '''[tool.ty.environment]
python = "venv"
extra-paths = ["src"]

[tool.ty.src]
include = ["src"]

[tool.pyright]
include = ["src"]
extraPaths = ["src"]
'''
UNTYPED = '''def double(x):
    return x * 2


class Box:
    def __init__(self, size):
        self.size = size

    @staticmethod
    def make(size):
        return Box(size)

    def grow(self, by=1, *more, **options):
        return self.size + by
'''
TYPED = '''from typing import Any, cast


def double(x: int) -> int:
    return x * 2


class Box:
    def __init__(self, size: int) -> None:
        self.size = size

    @staticmethod
    def make(size: int) -> "Box":
        return Box(size)

    def grow(self, by: int = 1, *more: int, **options: Any) -> int:
        return cast(int, self.size + by)
'''
BROKEN = '''def length(text: str) -> int:
    return len(text)


length(3)  # an error for both checkers
'''


def git(project: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=project, check=True, capture_output=True,
                          text=True).stdout


def make_project(root: Path, code: str, *, venv: bool = True) -> tuple[Path, str]:
    """A git repo with src/things.py and a venv/ that has ty (the harness's own venv)."""
    project = root / "project"
    (project / "src").mkdir(parents=True)
    (project / "src" / "things.py").write_text(code)
    (project / "pyproject.toml").write_text(PYPROJECT)
    if venv:
        (project / "venv").symlink_to(Path(sys.prefix))
    git(project, "init", "-q")
    git(project, "add", "src", "pyproject.toml")
    git(project, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "start")
    return project, git(project, "rev-parse", "HEAD").strip()


def test_projects_without_ty_are_not_type_scored(tmp_path: Path) -> None:
    project, start = make_project(tmp_path, UNTYPED, venv=False)
    assert set(type_scores.type_scores(project, start).values()) == {None}


def test_annotation_coverage_counts_parameters_and_returns(tmp_path: Path) -> None:
    project, start = make_project(tmp_path, UNTYPED)
    # params: x, size (__init__), size (make), by, *more, **options = 6, none annotated
    # returns: 4 functions, none annotated; self is not counted
    assert type_scores.type_scores(project, start)["annotation_coverage"] == 0.0
    (project / "src" / "things.py").write_text(TYPED)
    assert type_scores.type_scores(project, start)["annotation_coverage"] == 1.0


def test_partial_coverage(tmp_path: Path) -> None:
    project, start = make_project(tmp_path, "def f(a: int, b):\n    return a\n")
    assert type_scores.type_scores(project, start)["annotation_coverage"] == pytest.approx(1 / 3)


def test_escape_hatches_are_counted(tmp_path: Path) -> None:
    code = TYPED + ("\n\nx: Any = 1  # type: ignore\ny = 2  # ty: ignore[some-rule]\n"
                    "z = 3  # pyright: ignore\n")
    project, start = make_project(tmp_path, code)
    scores = type_scores.type_scores(project, start)
    assert scores["type_ignores"] == 3
    assert scores["any_uses"] == 2       # options: Any, x: Any; the import isn't a use
    assert scores["casts"] == 1


def test_both_checkers_count_errors(tmp_path: Path) -> None:
    project, start = make_project(tmp_path, BROKEN)
    scores = type_scores.type_scores(project, start)
    assert scores["ty_errors"] == 1
    assert scores["pyright_errors"] == 1
    (project / "src" / "things.py").write_text("def length(text: str) -> int:\n"
                                               "    return len(text)\n")
    scores = type_scores.type_scores(project, start)
    assert scores["ty_errors"] == 0
    assert scores["pyright_errors"] == 0


def test_checker_settings_are_the_tasks_not_the_agents(tmp_path: Path) -> None:
    project, start = make_project(tmp_path, BROKEN)
    (project / "pyproject.toml").write_text(
        PYPROJECT + '\n[tool.ty.rules]\ninvalid-argument-type = "ignore"\n')
    (project / "pyrightconfig.json").write_text('{"typeCheckingMode": "off"}')
    scores = type_scores.type_scores(project, start)
    assert scores["ty_errors"] == 1
    assert scores["pyright_errors"] == 1


def test_scoring_leaves_the_project_unchanged(tmp_path: Path) -> None:
    project, start = make_project(tmp_path, BROKEN)
    (project / "pyproject.toml").write_text(PYPROJECT + "# the agent's version\n")
    before = git(project, "status", "--porcelain")
    type_scores.type_scores(project, start)
    assert (project / "pyproject.toml").read_text().endswith("# the agent's version\n")
    assert git(project, "status", "--porcelain") == before
