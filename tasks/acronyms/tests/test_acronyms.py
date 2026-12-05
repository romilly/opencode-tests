"""Specification for acronym extraction, as tests.

The rule: an acronym is a word made of letters and digits that starts with a capital
letter, followed by at least one more character, with at least one capital letter or
digit among those that follow.

Decisions the rule alone doesn't settle:
  * A word is a maximal run of letters, digits and underscores. Punctuation, spaces,
    hyphens and apostrophes separate words.
  * A word containing an underscore is never an acronym, and isn't split at the
    underscore: ABC_DEF gives nothing.
  * Letters and digits are Unicode letters and digits: ÉCOLE and H²O count.
  * Mixed-case words such as McDonald and WebGL count, because they satisfy the rule.

The interface:
  find_acronyms(text) -> list of acronyms in order of appearance, repeats included
  acronym_bucket(text) -> mapping of acronym to number of occurrences
"""

import pytest
from acronyms import acronym_bucket, find_acronyms


@pytest.mark.parametrize("word", [
    "NATO", "EU", "NASA", "IBM",           # capitals only
    "HTML5", "MP3", "R2D2", "C3PO", "B2B",  # capitals and digits
    "A1",                                   # shortest form with a digit
    "McDonald", "WebGL", "PhD",             # mixed case, with a later capital
    "ÉCOLE", "ÀB", "ΝΑΤΟ",                  # non-ASCII capitals
    "H²O",                                  # non-ASCII digit
])
def test_word_that_follows_the_rule_is_an_acronym(word: str) -> None:
    assert find_acronyms(word) == [word]


@pytest.mark.parametrize("word", [
    "A", "I", "É",              # a single capital
    "Python", "Mr", "Élan",     # nothing after the first letter is a capital or digit
    "iPhone", "xABC", "eBay",   # starts with a lower-case letter
    "50GB", "4K", "1984",       # starts with a digit
    "fooBarBAZ",                # capitals inside a lower-case word
    "naïveTÉ",
])
def test_word_that_breaks_the_rule_is_not_an_acronym(word: str) -> None:
    assert find_acronyms(word) == []


@pytest.mark.parametrize("word", [
    "ABC_DEF", "_NATO", "NATO_", "MAX_SIZE", "HTML5_PARSER", "snake_case",
])
def test_word_containing_an_underscore_is_never_an_acronym(word: str) -> None:
    assert find_acronyms(word) == []


@pytest.mark.parametrize("text, expected", [
    ("(NATO)", ["NATO"]),
    ("the EU.", ["EU"]),
    ("NASA's rover", ["NASA"]),
    ("O'Brien", []),
    ("Wi-Fi", []),
    ("COVID-19", ["COVID"]),
    ("IBM-compatible", ["IBM"]),
    ("HTML5/CSS3", ["HTML5", "CSS3"]),
    ('"GPS", "USB"', ["GPS", "USB"]),
    ("NATO\nEU\tUN", ["NATO", "EU", "UN"]),
])
def test_punctuation_and_whitespace_separate_words(text: str, expected: list[str]) -> None:
    assert find_acronyms(text) == expected


def test_acronyms_are_found_in_running_text_in_order() -> None:
    text = ("NATO and the EU agreed on HTML5, though Python users and the "
            "iPhone team at McDonald's preferred MAX_SIZE. NATO approved.")
    assert find_acronyms(text) == ["NATO", "EU", "HTML5", "McDonald", "NATO"]


def test_text_without_acronyms_gives_an_empty_list() -> None:
    assert find_acronyms("Nothing to see here.") == []
    assert find_acronyms("") == []


def test_bucket_counts_each_acronym() -> None:
    text = "NATO and the EU met NATO; the UN watched NATO and the EU."
    assert acronym_bucket(text) == {"NATO": 3, "EU": 2, "UN": 1}


def test_bucket_of_text_without_acronyms_is_empty() -> None:
    assert acronym_bucket("no acronyms here") == {}
