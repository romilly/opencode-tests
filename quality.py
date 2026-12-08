"""Code-quality scores for an agent's finished project: CRAP per function, and mutation score.

Correctness (tests passing) no longer separates the models, so these measure how risky the
code is to change and how much of it the tests actually pin down:

    quality_scores(Path("~/agent-runs/refactor-acronyms-2/qwen4-1").expanduser())

Both use the project's own tests/ as the agent left them, and the code under src/. They run
in a temporary copy, so the project itself is never changed. The Python running this needs
pytest, coverage and radon; packages the project installed in its own venv/ (for example
lxml for a task that uses it) are added to its path.

CRAP (Savoia and Evans, 2007) = CC² × (1 − cov)³ + CC, where CC is the function's
cyclomatic complexity (from radon) and cov the fraction of its statements the tests run
(from coverage.py). Above 30 is the usual warning level.

LCOM4 (Hitz and Montazeri, 1995) measures how well each class under src/ holds together:
the number of separate groups among its methods, where two methods are joined if they
use the same instance attribute or one calls the other. 1 is a cohesive class; 2 or more
suggests it does separate jobs and may need splitting; 0 means no methods to measure.
Constructors are left out, since they usually set every attribute and would join every
method, and so are abstract methods, which have no body to share anything. Adapted from
romilly/code-di.

Mutation testing makes one small change at a time to src/ (flip a comparison, swap and/or,
drop a `not`, swap + and -, * and /, change a number or True/False) and runs the tests. A
change the tests don't notice is a mutant that survived. Some mutants change nothing that
matters (equivalent mutants), so 100% isn't always possible; the score is for comparing
runs, not an absolute standard.
"""

import ast
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from radon.visitors import ComplexityVisitor

CRAP_THRESHOLD = 30
CONSTRUCTORS = frozenset({"__init__"})
# Not measured: static and class methods (no self), overload stubs, and abstract methods
# (no body, so nothing to share; otherwise every interface would look splittable).
SKIPPED_DECORATORS = frozenset({"staticmethod", "classmethod", "overload", "abstractmethod"})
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
    paths = venv_site_packages(project)
    with tempfile.TemporaryDirectory() as tmp:
        work = _copy(project, Path(tmp))
        functions, line_coverage = _crap_scores(work, paths)
        mutation = _mutation_score(work, paths)
    craps = [f.crap for f in functions]
    lcom4 = [value for path in _sources(project)
             for _, value in lcom4_scores(path.read_text(errors="replace"))]
    return {
        "functions": len(functions),
        "crap_max": round(max(craps), 1) if craps else None,
        "crap_over_30": sum(c > CRAP_THRESHOLD for c in craps),
        "line_coverage": line_coverage,
        "lcom4_max": max(lcom4) if lcom4 else None,
        "lcom4_split": sum(v >= 2 for v in lcom4),
        **mutation,
    }


def crap_scores(project: Path) -> list[FunctionScore]:
    """CRAP score for every function and method under src/."""
    with tempfile.TemporaryDirectory() as tmp:
        return _crap_scores(_copy(project, Path(tmp)), venv_site_packages(project))[0]


def mutation_score(project: Path) -> dict:
    """Mutants made, mutants killed by the tests, and the fraction killed.

    All None if there's no code under src/ or the tests don't pass to begin with.
    """
    with tempfile.TemporaryDirectory() as tmp:
        return _mutation_score(_copy(project, Path(tmp)), venv_site_packages(project))


def surviving_mutants(project: Path) -> list[str]:
    """The mutants the project's tests don't catch, one line each:

        src/pdf_duplicates.py:41: chunk = f.read(65536)  ->  chunk = f.read(65537)

    The line number and the left side are from the original file; the right side is the
    changed line as Python prints it. Raises RuntimeError if the tests don't pass as they
    stand, since then every mutant would look killed.
    """
    paths = venv_site_packages(project)
    with tempfile.TemporaryDirectory() as tmp:
        work = _copy(project, Path(tmp))
        if _sources(work) and _run(work, PYTEST, paths) != 0:
            raise RuntimeError(f"The tests don't pass in {project}, so mutants can't be judged")
        survivors = []
        for path, line, original, mutant, killed in _mutant_runs(work, paths):
            if not killed:
                before = original.splitlines()[line - 1].strip()
                survivors.append(f"{path.relative_to(work)}:{line}: {before}  ->  "
                                 f"{_changed_lines(original, mutant)}")
        return survivors


def mutants(source: str) -> list[str]:
    """Every single-change mutant of `source`, as source text."""
    return [text for _, text in _mutants_with_lines(source)]


def _mutants_with_lines(source: str) -> list[tuple[int, str]]:
    """(line of the changed node in `source`, mutant source text) for every mutant."""
    count = _Mutator(-1)
    count.visit(ast.parse(source))
    result = []
    for target in range(count.sites):
        mutator = _Mutator(target)
        mutated = mutator.visit(ast.parse(source))
        result.append((mutator.hit_line,
                       ast.unparse(ast.fix_missing_locations(mutated)) + "\n"))
    return result


def _changed_lines(original: str, mutant: str) -> str:
    """The mutant's lines that differ from the original (both as Python prints them)."""
    before = ast.unparse(ast.parse(original)).splitlines()
    after = mutant.splitlines()
    changed = [line.strip()
               for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, before, after).get_opcodes()
               if tag != "equal" for line in after[j1:j2]]
    return " / ".join(changed) or "(no visible change)"


def lcom4_scores(source: str) -> list[tuple[str, int]]:
    """(class name, LCOM4) for every class in `source`, nested ones as Outer.Inner."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    return [(name, _lcom4(node)) for name, node in _classes(tree, "")]


def _classes(node: ast.AST, prefix: str) -> list[tuple[str, ast.ClassDef]]:
    found = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            name = prefix + child.name
            found.append((name, child))
            found += _classes(child, name + ".")
        elif not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found += _classes(child, prefix)
    return found


def _lcom4(cls: ast.ClassDef) -> int:
    """Connected groups among the instance methods (constructors left out)."""
    methods: dict[str, tuple[set[str], set[str]]] = {}      # name: (attributes, calls)
    for node in cls.body:
        if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name not in CONSTRUCTORS and _is_instance_method(node)):
            attributes: set[str] = set()
            calls: set[str] = set()
            for child in ast.walk(node):
                if isinstance(child, ast.Call) and (called := _self_attribute(child.func)):
                    calls.add(called)
                elif attribute := _self_attribute(child):
                    attributes.add(attribute)
            methods[node.name] = (attributes - calls, calls)
    links = {name: set() for name in methods}
    names = list(methods)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if methods[a][0] & methods[b][0]:
                links[a].add(b)
                links[b].add(a)
        for called in methods[a][1] & methods.keys():
            links[a].add(called)
            links[called].add(a)
    groups, seen = 0, set()
    for name in names:
        if name not in seen:
            groups += 1
            todo = [name]
            while todo:
                current = todo.pop()
                if current not in seen:
                    seen.add(current)
                    todo += links[current] - seen
    return groups


def _is_instance_method(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    decorators = {d.id if isinstance(d, ast.Name) else d.attr
                  for d in node.decorator_list if isinstance(d, (ast.Name, ast.Attribute))}
    params = node.args.posonlyargs + node.args.args
    return not decorators & SKIPPED_DECORATORS and bool(params) and params[0].arg == "self"


def _self_attribute(node: ast.AST) -> str | None:
    """`x` for `self.x`, else None."""
    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.value.id == "self"):
        return node.attr
    return None


def venv_site_packages(project: Path) -> list[str]:
    """The site-packages folders of the project's own venv/, if it has one."""
    return sorted(str(p) for p in project.glob("venv/lib/python*/site-packages"))


def _copy(project: Path, tmp: Path) -> Path:
    work = tmp / "work"
    shutil.copytree(project, work, ignore=IGNORE)
    return work


def _sources(work: Path) -> list[Path]:
    src = work / "src"
    return sorted(src.rglob("*.py")) if src.is_dir() else []


def _run(work: Path, args: list[str], paths: list[str],
         timeout: float | None = None) -> int:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if paths:
        env["PYTHONPATH"] = os.pathsep.join([*paths, env.get("PYTHONPATH", "")]).rstrip(
            os.pathsep)
    try:
        return subprocess.run([sys.executable, *args], cwd=work, capture_output=True,
                              check=False, timeout=timeout, env=env).returncode
    except subprocess.TimeoutExpired:
        return -1


PYTEST = ["-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"]


def _crap_scores(work: Path, paths: list[str]) -> tuple[list[FunctionScore], float | None]:
    sources = _sources(work)
    if not sources:
        return [], None
    _run(work, ["-m", "coverage", "run", "--source=src", *PYTEST], paths)
    _run(work, ["-m", "coverage", "json", "-q", "-o", "coverage.json"], paths)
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


def _mutation_score(work: Path, paths: list[str]) -> dict:
    none = {"mutants": None, "mutants_killed": None, "mutation_score": None}
    sources = _sources(work)
    if not sources or _run(work, PYTEST, paths) != 0:
        return none
    made = killed = 0
    for *_, was_killed in _mutant_runs(work, paths):
        made += 1
        killed += was_killed
    return {"mutants": made, "mutants_killed": killed,
            "mutation_score": killed / made if made else None}


def _mutant_runs(work: Path, paths: list[str]
                 ) -> Iterator[tuple[Path, int, str, str, bool]]:
    """Each mutant in turn: (file, line, original source, mutant source, killed?)."""
    for path in _sources(work):
        original = path.read_text()
        try:
            for line, mutant in _mutants_with_lines(original):
                path.write_text(mutant)
                yield path, line, original, mutant, _run(work, PYTEST, paths,
                                                         timeout=MUTANT_TIMEOUT) != 0
        finally:
            path.write_text(original)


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
        self.hit_line = 0
        self.node_line = 0

    def visit(self, node: ast.AST) -> ast.AST:
        self.node_line = getattr(node, "lineno", self.node_line)
        return super().visit(node)

    def _hit(self) -> bool:
        hit = self.sites == self.target
        if hit:
            self.hit_line = self.node_line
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
