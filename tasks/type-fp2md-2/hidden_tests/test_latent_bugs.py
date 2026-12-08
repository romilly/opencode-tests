"""Hidden tests: the latent bugs the type checker exposes must be fixed.

Each test accepts any reasonable fix. They check only that bad input no longer crashes
with the errors these bugs cause (AttributeError, TypeError, IndexError, or a traceback
from the command line); a deliberate, clear error (such as ValueError, or a usage
message and a non-zero exit) is fine.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from filing.filers import MockFiler
from fp2md.book.author import Author

PROJECT = Path(__file__).resolve().parent.parent
MAP = PROJECT / "tests" / "test-data" / "source" / "MyBook.mm"
CRASHES = (AttributeError, TypeError, IndexError)


def run_convert(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    path = os.pathsep.join([str(PROJECT / "src"), str(PROJECT),
                            os.environ.get("PYTHONPATH", "")])
    return subprocess.run([sys.executable, str(PROJECT / "convert.py"), *args], cwd=cwd,
                          capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONPATH": path})


def convert_map(contents: bytes) -> None:
    try:
        Author(MockFiler("out"), str(PROJECT)).visit(contents)
    except CRASHES as e:
        pytest.fail(f"crashed with {type(e).__name__}: {e}")
    except ValueError:
        pass


def test_no_arguments_gives_usage_not_a_traceback(tmp_path: Path) -> None:
    result = run_convert(cwd=tmp_path)
    assert "Traceback" not in result.stderr, result.stderr
    assert result.returncode != 0
    assert "usage" in (result.stdout + result.stderr).lower()


def test_no_target_directory_does_not_crash(tmp_path: Path) -> None:
    result = run_convert(str(MAP), cwd=tmp_path)
    assert "Traceback" not in result.stderr, result.stderr


def test_a_map_with_no_nodes_does_not_crash() -> None:
    convert_map(b'<map version="1.0.1"></map>')


def test_a_chapter_with_no_text_does_not_crash() -> None:
    convert_map(b'<map version="1.0.1"><node TEXT="A book"><node ID="x"/></node></map>')
