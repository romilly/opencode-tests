"""Code-quality scores for an agent's finished project: CRAP per function, and mutation score.

Correctness (tests passing) no longer separates the models, so these measure how risky the
code is to change and how much of it the tests actually pin down:

    quality_scores(Path("~/agent-runs/refactor-acronyms-2/qwen4-1").expanduser())

Both use the project's own tests/ as the agent left them, and the code under src/. They run
in a temporary copy, so the project itself is never changed. The Python running this needs
pytest, coverage and radon.

CRAP (Savoia and Evans, 2007) = CC² × (1 − cov)³ + CC, where CC is the function's
cyclomatic complexity (from radon) and cov the fraction of its statements the tests run
(from coverage.py). Above 30 is the usual warning level.

Mutation testing makes one small change at a time to src/ (flip a comparison, swap and/or,
drop a `not`, swap + and -, * and /, change a number or True/False) and runs the tests. A
change the tests don't notice is a mutant that survived. Some mutants change nothing that
matters (equivalent mutants), so 100% isn't always possible; the score is for comparing
runs, not an absolute standard.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from radon.visitors import ComplexityVisitor

CRAP_THRESHOLD = 30
MUTANT_TIMEOUT = 60   # seconds; a mutant that makes the tests hang counts as killed
IGNORE = shutil.ignore_patterns(".git", "venv", ".venv", "__pycache__", ".pytest_cache",
                                ".coverage", "mutants")


@dataclass(frozen=True)
class FunctionScore:
    file: str
    name: str
    complexity: int
    coverage: float
    crap: float


def crap(complexity: int, coverage: float) -> float:
    return complexity ** 2 * (1 - coverage) ** 3 + complexity


def quality_scores(project: Path) -> dict:
    """CRAP and mutation scores for one project, as a flat dict for summary.json."""
    with tempfile.TemporaryDirectory() as tmp:
        work = _copy(project, Path(tmp))
        functions, line_coverage = _crap_scores(work)
        mutation = _mutation_score(work)
    craps = [f.crap for f in functions]
    return {
        "functions": len(functions),
        "crap_max": round(max(craps), 1) if craps else None,
        "crap_over_30": sum(c > CRAP_THRESHOLD for c in craps),
        "line_coverage": line_coverage,
        **mutation,
    }


def crap_scores(project: Path) -> list[FunctionScore]:
    """CRAP score for every function and method under src/."""
    with tempfile.TemporaryDirectory() as tmp:
        return _crap_scores(_copy(project, Path(tmp)))[0]


def mutation_score(project: Path) -> dict:
    """Mutants made, mutants killed by the tests, and the fraction killed.

    All None if there's no code under src/ or the tests don't pass to begin with.
    """
    with tempfile.TemporaryDirectory() as tmp:
        return _mutation_score(_copy(project, Path(tmp)))


def mutants(source: str) -> list[str]:
    """Every single-change mutant of `source`, as source text."""
    tree = ast.parse(source)
    count = _Mutator(-1)
    count.visit(tree)
    result = []
    for target in range(count.sites):
        mutated = _Mutator(target).visit(ast.parse(source))
        result.append(ast.unparse(ast.fix_missing_locations(mutated)) + "\n")
    return result


def _copy(project: Path, tmp: Path) -> Path:
    work = tmp / "work"
    shutil.copytree(project, work, ignore=IGNORE)
    return work


def _sources(work: Path) -> list[Path]:
    src = work / "src"
    return sorted(src.rglob("*.py")) if src.is_dir() else []


def _run(work: Path, args: list[str], timeout: float | None = None) -> int:
    try:
        return subprocess.run(
            [sys.executable, *args], cwd=work, capture_output=True, check=False,
            timeout=timeout, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).returncode
    except subprocess.TimeoutExpired:
        return -1


PYTEST = ["-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"]


def _crap_scores(work: Path) -> tuple[list[FunctionScore], float | None]:
    sources = _sources(work)
    if not sources:
        return [], None
    _run(work, ["-m", "coverage", "run", "--source=src", *PYTEST])
    _run(work, ["-m", "coverage", "json", "-q", "-o", "coverage.json"])
    report_file = work / "coverage.json"
    report = json.loads(report_file.read_text()) if report_file.exists() else {"files": {}}
    by_file = {str((work / name).resolve()): data for name, data in report["files"].items()}

    scores = []
    for path in sources:
        data = by_file.get(str(path.resolve()), {})
        executed = set(data.get("executed_lines", []))
        statements = executed | set(data.get("missing_lines", []))
        visitor = ComplexityVisitor.from_code(path.read_text())
        functions = list(visitor.functions)
        functions += [m for c in visitor.classes for m in c.methods]
        functions += [inner for f in list(functions) for inner in f.closures]
        for f in functions:
            body = {n for n in statements if f.lineno < n <= f.endline}   # not the def line
            cov = len(body & executed) / len(body) if body else 1.0
            scores.append(FunctionScore(str(path.relative_to(work)), f.fullname,
                                        f.complexity, cov, crap(f.complexity, cov)))
    totals = report.get("totals", {})
    line_coverage = (totals["covered_lines"] / totals["num_statements"]
                     if totals.get("num_statements") else None)
    return scores, line_coverage


def _mutation_score(work: Path) -> dict:
    none = {"mutants": None, "mutants_killed": None, "mutation_score": None}
    sources = _sources(work)
    if not sources or _run(work, PYTEST) != 0:
        return none
    made = killed = 0
    for path in sources:
        original = path.read_text()
        try:
            for mutant in mutants(original):
                path.write_text(mutant)
                made += 1
                killed += _run(work, PYTEST, timeout=MUTANT_TIMEOUT) != 0
        finally:
            path.write_text(original)
    return {"mutants": made, "mutants_killed": killed,
            "mutation_score": killed / made if made else None}


_COMPARE = {ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt,
            ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
            ast.Is: ast.IsNot, ast.IsNot: ast.Is}
_BINARY = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
           ast.FloorDiv: ast.Mult}
_BOOL = {ast.And: ast.Or, ast.Or: ast.And}


class _Mutator(ast.NodeTransformer):
    """Counts mutation sites in visiting order, and mutates only the one numbered `target`."""

    def __init__(self, target: int) -> None:
        self.target = target
        self.sites = 0

    def _hit(self) -> bool:
        hit = self.sites == self.target
        self.sites += 1
        return hit

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        for i, op in enumerate(node.ops):
            if type(op) in _COMPARE and self._hit():
                node.ops[i] = _COMPARE[type(op)]()
        return self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        if type(node.op) in _BINARY and self._hit():
            node.op = _BINARY[type(node.op)]()
        return self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        if self._hit():
            node.op = _BOOL[type(node.op)]()
        return self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        mutate = isinstance(node.op, ast.Not) and self._hit()
        self.generic_visit(node)
        return node.operand if mutate else node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        value = node.value
        if isinstance(value, bool):
            if self._hit():
                return ast.copy_location(ast.Constant(not value), node)
        elif isinstance(value, (int, float)) and self._hit():
            return ast.copy_location(ast.Constant(value + 1), node)
        return node
