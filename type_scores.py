"""How well typed an agent's finished project is, for typing tasks.

    type_scores(project, start_commit)

Applies only to projects whose setup left the ty type checker in venv/ (the typing tasks);
for any other project every value is None. Measures the Python files under src/ and at the
top level of the project (not tests/):

- ty_errors: errors from the project's own ty, which the task asks the agent to clear.
- pyright_errors: errors from pyright, run by the harness; a second opinion that catches
  annotations made only to satisfy ty.
- annotation_coverage: annotated parameters and return types as a fraction of all of them
  (self and cls aren't counted).
- type_ignores, any_uses, casts: the ways round the checker: ignore comments (type:,
  ty: or pyright:), uses of Any, and calls to cast().

Both checkers run in a temporary copy with the task's own settings: pyproject.toml as it
was at the start commit, and no ty.toml or pyrightconfig.json, so an agent can't pass by
turning rules off. The project itself is never changed.
"""

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IGNORE_COMMENT = re.compile(r"#\s*(type|ty|pyright):\s*ignore")
AGENT_CONFIGS = ("ty.toml", "pyrightconfig.json")
KEYS = ("ty_errors", "pyright_errors", "annotation_coverage", "type_ignores", "any_uses",
        "casts")


def type_scores(project: Path, start: str) -> dict:
    if not (project / "venv" / "bin" / "ty").exists():
        return dict.fromkeys(KEYS)
    files = _source_files(project)
    with tempfile.TemporaryDirectory() as tmp:
        work = _checking_copy(project, start, Path(tmp))
        ty_errors = _ty_errors(work)
        pyright_errors = _pyright_errors(work)
    sources = [f.read_text(errors="replace") for f in files]
    trees = [tree for tree in map(_parse, sources) if tree is not None]
    return {
        "ty_errors": ty_errors,
        "pyright_errors": pyright_errors,
        "annotation_coverage": _coverage(trees),
        "type_ignores": sum(len(IGNORE_COMMENT.findall(s)) for s in sources),
        "any_uses": sum(_count(t, _is_any) for t in trees),
        "casts": sum(_count(t, _is_cast) for t in trees),
    }


def _source_files(project: Path) -> list[Path]:
    src = project / "src"
    return sorted([*(src.rglob("*.py") if src.is_dir() else []), *project.glob("*.py")])


def _checking_copy(project: Path, start: str, tmp: Path) -> Path:
    work = tmp / "work"
    shutil.copytree(project, work, ignore=shutil.ignore_patterns(
        ".git", "venv", "__pycache__", ".pytest_cache", *AGENT_CONFIGS))
    (work / "venv").symlink_to((project / "venv").resolve())
    original = subprocess.run(["git", "show", f"{start}:pyproject.toml"], cwd=project,
                              capture_output=True, text=True, check=False)
    pyproject = work / "pyproject.toml"
    if original.returncode == 0:
        pyproject.write_text(original.stdout)
    else:
        pyproject.unlink(missing_ok=True)
    return work


def _ty_errors(work: Path) -> int | None:
    process = subprocess.run([str(work / "venv" / "bin" / "ty"), "check",
                              "--output-format", "concise"],
                             cwd=work, capture_output=True, text=True, check=False)
    if process.returncode not in (0, 1):
        return None
    return sum(": error[" in line for line in process.stdout.splitlines())


def _pyright_errors(work: Path) -> int | None:
    process = subprocess.run([sys.executable, "-m", "pyright", "--outputjson",
                              "--pythonpath", str(work / "venv" / "bin" / "python")],
                             cwd=work, capture_output=True, text=True, check=False)
    try:
        return json.loads(process.stdout)["summary"]["errorCount"]
    except (json.JSONDecodeError, KeyError):
        return None


def _parse(source: str) -> ast.Module | None:
    try:
        return ast.parse(source)
    except SyntaxError:
        return None


def _coverage(trees: list[ast.Module]) -> float | None:
    annotated = total = 0
    for tree in trees:
        for function, is_method in _functions(tree):
            args = function.args
            params = [*args.posonlyargs, *args.args]
            if is_method and not _is_static(function) and params:
                params = params[1:]                     # self or cls
            params += [*args.kwonlyargs, *(a for a in (args.vararg, args.kwarg) if a)]
            annotated += sum(p.annotation is not None for p in params)
            annotated += function.returns is not None
            total += len(params) + 1
    return annotated / total if total else None


def _functions(tree: ast.AST, in_class: bool = False
               ) -> list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool]]:
    found = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append((node, in_class))
            found += _functions(node, False)
        elif isinstance(node, ast.ClassDef):
            found += _functions(node, True)
        else:
            found += _functions(node, in_class)
    return found


def _is_static(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(isinstance(d, ast.Name) and d.id == "staticmethod"
               for d in function.decorator_list)


def _count(tree: ast.AST, test) -> int:
    return sum(test(node) for node in ast.walk(tree))


def _is_any(node: ast.AST) -> bool:
    return ((isinstance(node, ast.Name) and node.id == "Any")
            or (isinstance(node, ast.Attribute) and node.attr == "Any"))


def _is_cast(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and (
        (isinstance(node.func, ast.Name) and node.func.id == "cast")
        or (isinstance(node.func, ast.Attribute) and node.func.attr == "cast"))
