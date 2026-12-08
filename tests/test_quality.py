"""Tests for quality.py: CRAP scores and mutation scores for an agent's finished project."""

from pathlib import Path

import pytest

import quality

PYPROJECT = '[tool.pytest.ini_options]\npythonpath = ["src"]\n'

# One simple function, fully tested; one complex function (CC 4), never called.
CODE = '''def double(x):
    return x * 2


def classify(n):
    if n < 0:
        return "negative"
    if n == 0:
        return "zero"
    if n > 100:
        return "big"
    return "small"
'''
TESTS = '''from things import double


def test_double():
    assert double(3) == 6
'''


def make_project(root: Path, code: str = CODE, tests: str = TESTS) -> Path:
    project = root / "project"
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "src" / "things.py").write_text(code)
    (project / "tests" / "test_things.py").write_text(tests)
    (project / "pyproject.toml").write_text(PYPROJECT)
    return project


@pytest.mark.parametrize(("cc", "cov", "expected"), [
    (1, 1.0, 1),          # fully covered: CRAP equals the complexity
    (4, 0.0, 20),         # 4² × 1 + 4
    (10, 0.5, 22.5),      # 100 × 0.125 + 10
    (6, 0.0, 42),         # over the usual threshold of 30
])
def test_crap_formula(cc: int, cov: float, expected: float) -> None:
    assert quality.crap(cc, cov) == pytest.approx(expected)


def test_crap_scores_per_function(tmp_path: Path) -> None:
    scores = {f.name: f for f in quality.crap_scores(make_project(tmp_path))}
    assert set(scores) == {"double", "classify"}
    assert scores["double"].complexity == 1
    assert scores["double"].coverage == 1.0
    assert scores["double"].crap == pytest.approx(1)
    assert scores["classify"].complexity == 4
    assert scores["classify"].coverage == 0.0
    assert scores["classify"].crap == pytest.approx(20)


def test_methods_are_scored_with_their_class_name(tmp_path: Path) -> None:
    code = "class Box:\n    def size(self):\n        return 1\n"
    project = make_project(tmp_path, code, "def test_nothing():\n    pass\n")
    [score] = quality.crap_scores(project)
    assert score.name == "Box.size"
    assert score.coverage == 0.0


def test_mutants_cover_the_usual_operators() -> None:
    source = "def f(a, b):\n    return a < b and not a + 1 == 2 or True\n"
    mutated = quality.mutants(source)
    # <, and, not, +, ==, or, the constants 1, 2 and True
    assert len(mutated) == 9
    assert all(m != source for m in mutated)
    assert "a >= b" in mutated[0] or any("a >= b" in m for m in mutated)
    assert any("False" in m for m in mutated)


def test_strings_and_docstrings_are_not_mutated() -> None:
    assert quality.mutants('def f():\n    """Doc."""\n    return "text"\n') == []


def test_good_tests_kill_every_mutant(tmp_path: Path) -> None:
    code = "def is_small(n):\n    return n < 10\n"
    tests = ("from things import is_small\n\n\ndef test_edges():\n"
             "    assert is_small(9)\n    assert not is_small(10)\n")
    result = quality.mutation_score(make_project(tmp_path, code, tests))
    assert result == {"mutants": 2, "mutants_killed": 2, "mutation_score": 1.0}


def test_a_test_that_asserts_nothing_kills_nothing(tmp_path: Path) -> None:
    code = "def is_small(n):\n    return n < 10\n"
    tests = ("from things import is_small\n\n\ndef test_runs():\n"
             "    print(is_small(3))\n")
    result = quality.mutation_score(make_project(tmp_path, code, tests))
    assert result["mutants_killed"] == 0
    assert result["mutation_score"] == 0.0


def test_mutation_leaves_the_project_unchanged(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    quality.mutation_score(project)
    assert (project / "src" / "things.py").read_text() == CODE
    assert not list(project.rglob("__pycache__"))


def test_failing_tests_mean_no_mutation_score(tmp_path: Path) -> None:
    tests = "from things import double\n\n\ndef test_wrong():\n    assert double(3) == 7\n"
    result = quality.mutation_score(make_project(tmp_path, tests=tests))
    assert result == {"mutants": None, "mutants_killed": None, "mutation_score": None}


def test_quality_scores_summarise_both(tmp_path: Path) -> None:
    result = quality.quality_scores(make_project(tmp_path))
    assert result["functions"] == 2
    assert result["crap_max"] == pytest.approx(20)
    assert result["crap_over_30"] == 0
    # 10 statements; importing runs the two def lines, and the test runs double's return
    assert result["line_coverage"] == pytest.approx(3 / 10)
    assert result["mutants"] > 0
    assert 0 < result["mutation_score"] < 1


def test_quality_scores_without_src(tmp_path: Path) -> None:
    project = tmp_path / "empty"
    project.mkdir()
    result = quality.quality_scores(project)
    assert result["functions"] == 0
    assert result["crap_max"] is None
    assert result["mutation_score"] is None


def test_surviving_mutants_are_listed_with_their_line(tmp_path: Path) -> None:
    code = "def is_small(n):\n    # under ten\n    return n < 10\n"
    tests = ("from things import is_small\n\n\ndef test_runs():\n"
             "    print(is_small(3))\n")
    survivors = quality.surviving_mutants(make_project(tmp_path, code, tests))
    assert survivors == [
        "src/things.py:3: return n < 10  ->  return n >= 10",
        "src/things.py:3: return n < 10  ->  return n < 11",
    ]


def test_no_survivors_when_the_tests_kill_everything(tmp_path: Path) -> None:
    code = "def is_small(n):\n    return n < 10\n"
    tests = ("from things import is_small\n\n\ndef test_edges():\n"
             "    assert is_small(9)\n    assert not is_small(10)\n")
    assert quality.surviving_mutants(make_project(tmp_path, code, tests)) == []


def test_survivors_need_passing_tests(tmp_path: Path) -> None:
    tests = "from things import double\n\n\ndef test_wrong():\n    assert double(3) == 7\n"
    with pytest.raises(RuntimeError, match="tests don't pass"):
        quality.surviving_mutants(make_project(tmp_path, tests=tests))


def test_the_projects_own_packages_are_available(tmp_path: Path) -> None:
    """Code that imports a package installed only in the project's venv can be scored."""
    code = "from helperpkg import TEN\n\n\ndef is_small(n):\n    return n < TEN\n"
    tests = ("from things import is_small\n\n\ndef test_edges():\n"
             "    assert is_small(9)\n    assert not is_small(10)\n")
    project = make_project(tmp_path, code, tests)
    site = project / "venv" / "lib" / "python3.99" / "site-packages"
    site.mkdir(parents=True)
    (site / "helperpkg.py").write_text("TEN = 10\n")
    assert quality.venv_site_packages(project) == [str(site)]
    result = quality.quality_scores(project)
    assert result["mutation_score"] == 1.0
    assert result["crap_max"] == pytest.approx(1)


SPLITTABLE = '''class ShoppingCart:
    def __init__(self):
        self.items = []
        self.discount = 0

    def add_item(self, item):
        self.items.append(item)

    def set_discount(self, percent):
        self.discount = percent
'''


@pytest.mark.parametrize(("code", "expected"), [
    ("class Empty:\n    pass\n", 0),
    ("class OnlyInit:\n    def __init__(self):\n        self.x = 0\n", 0),
    ("class One:\n    def f(self):\n        return self.x\n", 1),
    (SPLITTABLE, 2),                                       # __init__ doesn't join them
    (("class Calls:\n    def a(self):\n        self.b()\n\n    def b(self):\n"
     "        return 1\n"), 1),                            # a calls b
    (("class Shared:\n    def a(self):\n        return self.x\n\n    def b(self):\n"
     "        self.x = 2\n"), 1),                           # both use self.x
    (("class Mixed:\n    def a(self):\n        return self.x\n\n    @staticmethod\n"
     "    def s():\n        return 1\n\n    @classmethod\n    def c(cls):\n"
     "        return cls\n\n    def b(self):\n        return self.y\n"), 2),
])
def test_lcom4(code: str, expected: int) -> None:
    [(_name, value)] = quality.lcom4_scores(code)
    assert value == expected


def test_lcom4_scores_every_class_including_nested_ones() -> None:
    code = SPLITTABLE + "\n\nclass Outer:\n    class Inner:\n        def f(self):\n" \
                        "            return self.x\n"
    assert dict(quality.lcom4_scores(code)) == {"ShoppingCart": 2, "Outer": 0,
                                                "Outer.Inner": 1}


def test_quality_scores_report_lcom4(tmp_path: Path) -> None:
    project = make_project(tmp_path, SPLITTABLE + "\n\n" + CODE)
    result = quality.quality_scores(project)
    assert result["lcom4_max"] == 2
    assert result["lcom4_split"] == 1          # classes that may need splitting


def test_no_classes_means_no_lcom4(tmp_path: Path) -> None:
    result = quality.quality_scores(make_project(tmp_path))
    assert result["lcom4_max"] is None
    assert result["lcom4_split"] == 0


def test_abstract_methods_are_left_out() -> None:
    """An interface's abstract methods have no bodies, so can't share anything."""
    code = ("from abc import ABC, abstractmethod\n\n\nclass Filer(ABC):\n"
            "    @abstractmethod\n    def file(self, name):\n        pass\n\n"
            "    @abc.abstractmethod\n    def copy(self, source):\n        pass\n\n"
            "    def describe(self):\n        return self.target\n")
    assert quality.lcom4_scores(code) == [("Filer", 1)]
