"""
acronym_bucket.py -- collect ("bucket") the acronyms in a body of text.

An *acronym* is a run of ASCII letters and digits that

  * starts with a capital letter, and
  * is followed by a string containing at least one capital letter or digit.

    NASA, US, A1, IBM360, SPUTNIK   ->  acronyms
    abc, Abc, In, Internet, 1969, A ->  not acronyms
    ("Abc" is not one: nothing after its leading capital is a capital/digit)
"""

from __future__ import annotations

import re
import string
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import TypeVar

MIN_ACRONYM_LENGTH = 2
K = TypeVar("K", str, int)


def is_acronym(token: str) -> bool:
    """True if the whole of *token* is an acronym."""
    if len(token) < MIN_ACRONYM_LENGTH or token[0] not in string.ascii_uppercase:
        return False
    if not all(c in string.ascii_letters or c in string.digits for c in token):
        return False
    return any(c in string.ascii_uppercase or c in string.digits for c in token[1:])


# --------------------------------------------------------------- extracting --
def extract_acronyms(text: str) -> list[str]:
    """Every acronym in *text*, in order of appearance."""
    return [word for word in re.findall(r"\w+", text) if is_acronym(word)]


# ----------------------------------------------------------------- bucketing --
def _bucket_by(acronyms: list[str], key: Callable[[str], K]) -> dict[K, list[str]]:
    buckets: dict[K, list[str]] = defaultdict(list)
    for a in acronyms:
        buckets[key(a)].append(a)
    return dict(sorted(buckets.items()))


def bucket_by_first_letter(acronyms: list[str]) -> dict[str, list[str]]:
    return _bucket_by(acronyms, lambda a: a[0])


def bucket_by_length(acronyms: list[str]) -> dict[int, list[str]]:
    return _bucket_by(acronyms, len)


def bucket_by_frequency(acronyms: list[str]) -> list[tuple[str, int]]:
    return Counter(acronyms).most_common()
