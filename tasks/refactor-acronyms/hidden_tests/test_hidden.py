"""Hidden tests: run only when a run is scored, never shown to the agent.

They pin behaviour the visible tests leave loose, which a careless refactoring could
change while the visible tests stay green.
"""

import random
import re

import pytest

import acronym_bucket as ab


@pytest.mark.parametrize("text, expected", [
    ("_NATO NATO_ x_ABC", []),
    ("NATO² H₂O", []),
    ("ABCé", []),
    ("1ABC A1B2", ["A1B2"]),
    ("(NATO) [EU] {UN} <US>", ["NATO", "EU", "UN", "US"]),
    ("NATO\nEU\tUN", ["NATO", "EU", "UN"]),
    ("IoT and McDonald and iPhone", ["IoT", "McDonald"]),
])
def test_more_extraction_edge_cases(text: str, expected: list[str]) -> None:
    assert ab.extract_acronyms(text) == expected


@pytest.mark.parametrize("token", ["É1", "ÀB", "AÉ", "A²", "A_B", "AB "])
def test_is_acronym_is_ascii_only(token: str) -> None:
    assert ab.is_acronym(token) is False


def test_extraction_matches_the_original_rule_on_random_text() -> None:
    original = re.compile(r"\b[A-Z][A-Za-z0-9]*[A-Z0-9][A-Za-z0-9]*\b")
    alphabet = "AZaz09_ éÉ²-'.\nNAT"
    rng = random.Random(7)
    for _ in range(20000):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12)))
        assert ab.extract_acronyms(text) == original.findall(text), repr(text)


def test_frequency_ties_keep_first_seen_order() -> None:
    assert ab.bucket_by_frequency(["ZZ", "AA", "MM", "AA", "ZZ"]) == [
        ("ZZ", 2), ("AA", 2), ("MM", 1)]


def test_buckets_are_plain_dicts_in_sorted_key_order() -> None:
    by_letter = ab.bucket_by_first_letter(["ZZ", "AA", "MM"])
    by_length = ab.bucket_by_length(["ABCD", "AB", "ABC"])
    assert type(by_letter) is dict and list(by_letter) == ["A", "M", "Z"]
    assert type(by_length) is dict and list(by_length) == [2, 3, 4]


def test_buckets_keep_order_of_appearance_within_a_bucket() -> None:
    assert ab.bucket_by_first_letter(["NB", "NA", "NC"]) == {"N": ["NB", "NA", "NC"]}
