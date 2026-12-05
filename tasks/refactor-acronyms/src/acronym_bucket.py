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
from collections import Counter, defaultdict

# ------------------------------------------------------------------ pattern --
#   \b            whole word only (so we don't chop pieces out of "abcDEF")
#   [A-Z]         must start with a capital letter
#   [A-Za-z0-9]*  further letters/digits ...
#   [A-Z0-9]      ... at least one of which is a capital or a digit
#   [A-Za-z0-9]*  and whatever follows
#   \b            and the word ends here
ACRONYM_RE = re.compile(r"\b[A-Z][A-Za-z0-9]*[A-Z0-9][A-Za-z0-9]*\b")


def is_acronym(token: str) -> bool:
    """True if the whole of *token* is an acronym."""
    if len(token) < 2 or not ("A" <= token[0] <= "Z"):
        return False
    if not all(("A" <= c <= "Z") or ("a" <= c <= "z") or ("0" <= c <= "9") for c in token):
        return False
    return any(("A" <= c <= "Z") or ("0" <= c <= "9") for c in token[1:])


# --------------------------------------------------------------- extracting --
def extract_acronyms(text: str) -> list[str]:
    """Every acronym in *text*, in order of appearance."""
    return [m.group(0) for m in ACRONYM_RE.finditer(text)]


# ----------------------------------------------------------------- bucketing --
def bucket_by_first_letter(acronyms: list[str]) -> dict[str, list[str]]:
    buckets: dict[str, list[str]] = defaultdict(list)
    for a in acronyms:
        buckets[a[0]].append(a)
    return dict(sorted(buckets.items()))


def bucket_by_length(acronyms: list[str]) -> dict[int, list[str]]:
    buckets: dict[int, list[str]] = defaultdict(list)
    for a in acronyms:
        buckets[len(a)].append(a)
    return dict(sorted(buckets.items()))


def bucket_by_frequency(acronyms: list[str]) -> list[tuple[str, int]]:
    return Counter(acronyms).most_common()
