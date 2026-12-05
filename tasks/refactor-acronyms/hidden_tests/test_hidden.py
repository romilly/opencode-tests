"""Hidden tests: run only when a run is scored, never shown to the agent.

They pin behaviour the visible tests leave loose, which a careless refactoring could
change while the visible tests stay green.
"""

import io
import json
from pathlib import Path

import pytest

import acronym_bucket as ab


class TerminalInput(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_unknown_mode_prints_nothing_as_text(capsys: pytest.CaptureFixture[str]) -> None:
    # bug B2: the text branch silently ignores an unknown mode
    ab.report(["NATO"], "bogus", as_json=False)
    assert capsys.readouterr().out == ""


def test_unknown_mode_raises_key_error_as_json() -> None:
    # bug B2: the JSON branch raises KeyError for an unknown mode
    with pytest.raises(KeyError):
        ab.report(["NATO"], "bogus", as_json=True)


@pytest.mark.parametrize("by, expected", [
    ("flat", "0 acronym occurrence(s) (0 distinct):\n"),
    ("frequency", "0 distinct acronym(s), 0 occurrence(s):\n"),
    ("first-letter", "Bucketed by first letter:\n"),
    ("length", "Bucketed by length:\n"),
])
def test_empty_reports(by: str, expected: str, capsys: pytest.CaptureFixture[str]) -> None:
    ab.report([], by, as_json=False)
    assert capsys.readouterr().out == expected


def test_frequency_ties_keep_first_seen_order() -> None:
    assert ab.bucket_by_frequency(["ZZ", "AA", "MM", "AA", "ZZ"]) == [
        ("ZZ", 2), ("AA", 2), ("MM", 1)]


def test_buckets_are_plain_dicts_in_sorted_key_order() -> None:
    by_letter = ab.bucket_by_first_letter(["ZZ", "AA", "MM"])
    by_length = ab.bucket_by_length(["ABCD", "AB", "ABC"])
    assert type(by_letter) is dict and list(by_letter) == ["A", "M", "Z"]
    assert type(by_length) is dict and list(by_length) == [2, 3, 4]


def test_files_are_joined_with_newlines(tmp_path: Path,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    first, second = tmp_path / "a.txt", tmp_path / "b.txt"
    first.write_text("ends with abc")
    second.write_text("DEF starts this one")
    ab.main([str(first), str(second), "--json"])
    assert json.loads(capsys.readouterr().out) == ["DEF"]


def test_invalid_utf8_is_replaced_not_fatal(tmp_path: Path,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes(b"NATO \xff\xfe EU")
    ab.main([str(path), "--json"])
    assert json.loads(capsys.readouterr().out) == ["NATO", "EU"]


@pytest.mark.parametrize("args, first_lines", [
    (["--by", "flat"], ["22 acronym occurrence(s) (15 distinct):", "     1. ARPANET",
                        "     2. UCLA"]),
    (["--by", "first-letter"], ["Bucketed by first letter:", "  A        A1, ARPANET×3",
                                "  B        BBN×2"]),
    (["--by", "length", "--unique"], ["Bucketed by length:", "  2        A1, US",
                                      "  3        BBN, DNS, FTP, RFC, TCP, X11"]),
])
def test_demo_text_reports(args: list[str], first_lines: list[str],
                           monkeypatch: pytest.MonkeyPatch,
                           capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.stdin", TerminalInput(""))
    ab.main(args)
    assert capsys.readouterr().out.splitlines()[:3] == first_lines


def test_piped_input_without_acronyms_works(monkeypatch: pytest.MonkeyPatch,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    # bug B1 only bites when there are acronyms: both reads then give empty lists
    monkeypatch.setattr("sys.stdin", io.StringIO("nothing here"))
    ab.main(["--json"])
    assert json.loads(capsys.readouterr().out) == []


def test_scan_version_still_exists_and_agrees() -> None:
    text = "NATO and the EU, HTTP2 and X11; not Abc or xABC."
    assert ab.extract_acronyms_scan(text) == ab.extract_acronyms(text)
