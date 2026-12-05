"""Characterization tests: they pin what acronym_bucket does today, bugs included.

Don't change these tests while refactoring. A test marked "pins bug" asserts current,
wrong behaviour on purpose; see the Bugs section of REFACTOR.md.
"""

import io
import json
from pathlib import Path

import pytest

import acronym_bucket as ab

TEXT = "NATO and the EU met NATO; HTTP2 and X11 joined NATO and the EU."
ACRONYMS = ["NATO", "EU", "NATO", "HTTP2", "X11", "NATO", "EU"]


@pytest.mark.parametrize("token, expected", [
    ("NATO", True), ("A1", True), ("IoT", True), ("HTTP2", True),
    ("A", False), ("Abc", False), ("abc", False), ("1969", False), ("", False),
])
def test_is_acronym(token: str, expected: bool) -> None:
    assert ab.is_acronym(token) is expected


def test_extract_acronyms_in_order_with_repeats() -> None:
    assert ab.extract_acronyms(TEXT) == ACRONYMS


def test_scan_agrees_with_regex() -> None:
    assert ab.extract_acronyms_scan(TEXT) == ACRONYMS


@pytest.mark.parametrize("text, expected", [
    ("xABC abcDEF", []),
    ("TCP/IP", ["TCP", "IP"]),
    ("ÉCOLE", []),          # ASCII only
    ("NASA's", ["NASA"]),
])
def test_extraction_edge_cases(text: str, expected: list[str]) -> None:
    assert ab.extract_acronyms(text) == expected


def test_bucket_by_first_letter() -> None:
    assert ab.bucket_by_first_letter(ACRONYMS) == {
        "E": ["EU", "EU"], "H": ["HTTP2"], "N": ["NATO", "NATO", "NATO"], "X": ["X11"]}


def test_bucket_by_length() -> None:
    assert ab.bucket_by_length(ACRONYMS) == {
        2: ["EU", "EU"], 3: ["X11"], 4: ["NATO", "NATO", "NATO"], 5: ["HTTP2"]}


def test_bucket_by_frequency() -> None:
    assert ab.bucket_by_frequency(ACRONYMS) == [
        ("NATO", 3), ("EU", 2), ("HTTP2", 1), ("X11", 1)]


def test_report_flat(capsys: pytest.CaptureFixture[str]) -> None:
    ab.report(ACRONYMS, "flat", as_json=False)
    assert capsys.readouterr().out == (
        "7 acronym occurrence(s) (4 distinct):\n"
        "     1. NATO\n     2. EU\n     3. NATO\n     4. HTTP2\n"
        "     5. X11\n     6. NATO\n     7. EU\n")


def test_report_frequency(capsys: pytest.CaptureFixture[str]) -> None:
    ab.report(ACRONYMS, "frequency", as_json=False)
    assert capsys.readouterr().out == (
        "4 distinct acronym(s), 7 occurrence(s):\n"
        "     3  NATO\n     2  EU\n     1  HTTP2\n     1  X11\n")


def test_report_first_letter(capsys: pytest.CaptureFixture[str]) -> None:
    ab.report(ACRONYMS, "first-letter", as_json=False)
    assert capsys.readouterr().out == (
        "Bucketed by first letter:\n"
        "  E        EU×2\n  H        HTTP2\n  N        NATO×3\n  X        X11\n")


def test_report_length(capsys: pytest.CaptureFixture[str]) -> None:
    ab.report(ACRONYMS, "length", as_json=False)
    assert capsys.readouterr().out == (
        "Bucketed by length:\n"
        "  2        EU×2\n  3        X11\n  4        NATO×3\n  5        HTTP2\n")


@pytest.mark.parametrize("by, expected", [
    ("flat", ACRONYMS),
    ("frequency", {"NATO": 3, "EU": 2, "HTTP2": 1, "X11": 1}),
    ("first-letter", {"E": ["EU", "EU"], "H": ["HTTP2"], "N": ["NATO"] * 3, "X": ["X11"]}),
    ("length", {"2": ["EU", "EU"], "3": ["X11"], "4": ["NATO"] * 3, "5": ["HTTP2"]}),
])
def test_report_json(by: str, expected: object, capsys: pytest.CaptureFixture[str]) -> None:
    ab.report(ACRONYMS, by, as_json=True)
    assert json.loads(capsys.readouterr().out) == expected


def test_main_reads_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first, second = tmp_path / "a.txt", tmp_path / "b.txt"
    first.write_text("NATO and EU")
    second.write_text("NATO again")
    ab.main([str(first), str(second), "--by", "frequency"])
    assert capsys.readouterr().out == (
        "2 distinct acronym(s), 3 occurrence(s):\n     2  NATO\n     1  EU\n")


def test_main_unique_keeps_first_occurrences(tmp_path: Path,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "a.txt"
    path.write_text(TEXT)
    ab.main([str(path), "--unique", "--json"])
    assert json.loads(capsys.readouterr().out) == ["NATO", "EU", "HTTP2", "X11"]


def test_main_unique_with_frequency_counts_every_acronym_once(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # pins bug B3: --unique is applied before counting
    path = tmp_path / "a.txt"
    path.write_text(TEXT)
    ab.main([str(path), "--unique", "--by", "frequency", "--json"])
    assert json.loads(capsys.readouterr().out) == {"NATO": 1, "EU": 1, "HTTP2": 1, "X11": 1}


class TerminalInput(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_main_uses_demo_text_at_a_terminal(monkeypatch: pytest.MonkeyPatch,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.stdin", TerminalInput(""))
    ab.main(["--by", "frequency"])
    assert capsys.readouterr().out.splitlines()[:3] == [
        "15 distinct acronym(s), 22 occurrence(s):", "     4  HTTP", "     3  ARPANET"]


def test_main_with_piped_input_fails_its_own_check(monkeypatch: pytest.MonkeyPatch) -> None:
    # pins bug B1: main() reads its input twice; piped input is empty the second time
    monkeypatch.setattr("sys.stdin", io.StringIO("NATO and the EU"))
    with pytest.raises(AssertionError):
        ab.main([])
