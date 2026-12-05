"""Characterization tests: they pin what acronym_bucket does today.

Don't change these tests while refactoring.
"""

import pytest

import acronym_bucket as ab

TEXT = "NATO and the EU met NATO; HTTP2 and X11 joined NATO and the EU."
ACRONYMS = ["NATO", "EU", "NATO", "HTTP2", "X11", "NATO", "EU"]


@pytest.mark.parametrize("token, expected", [
    ("NATO", True), ("A1", True), ("IoT", True), ("HTTP2", True), ("McDonald", True),
    ("A", False), ("Abc", False), ("abc", False), ("1969", False), ("", False),
    ("A_B", False), ("ÉCOLE", False),     # only ASCII letters and digits
])
def test_is_acronym(token: str, expected: bool) -> None:
    assert ab.is_acronym(token) is expected


def test_extract_acronyms_in_order_with_repeats() -> None:
    assert ab.extract_acronyms(TEXT) == ACRONYMS


@pytest.mark.parametrize("text, expected", [
    ("xABC abcDEF", []),          # not inside longer words
    ("50GB", []),
    ("TCP/IP", ["TCP", "IP"]),
    ("NASA's", ["NASA"]),
    ("COVID-19", ["COVID"]),
    ("ABC_DEF", []),              # an underscore joins the word, and spoils it
    ("ÉCOLE", []),                # ASCII only
    ("éABC", []),                 # a non-ASCII letter joins the word, and spoils it
    ("", []),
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


def test_empty_buckets() -> None:
    assert ab.bucket_by_first_letter([]) == {}
    assert ab.bucket_by_length([]) == {}
    assert ab.bucket_by_frequency([]) == []
