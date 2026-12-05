"""
acronym_bucket.py -- collect ("bucket") the acronyms in a body of text.

An *acronym* is a run of ASCII letters and digits that

  * starts with a capital letter, and
  * is followed by a string containing at least one capital letter or digit.

    NASA, US, A1, IBM360, SPUTNIK   ->  acronyms
    abc, Abc, In, Internet, 1969, A ->  not acronyms
    ("Abc" is not one: nothing after its leading capital is a capital/digit)

Usage
-----
    python acronym_bucket.py                            # demo text
    python acronym_bucket.py notes.txt more.txt           # files
    cat notes.txt | python acronym_bucket.py --by frequency --unique
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import TypeVar

# ------------------------------------------------------------------ pattern --
#   \b            whole word only (so we don't chop pieces out of "abcDEF")
#   [A-Z]         must start with a capital letter
#   [A-Za-z0-9]*  further letters/digits ...
#   [A-Z0-9]      ... at least one of which is a capital or a digit
#   [A-Za-z0-9]*  and whatever follows
#   \b            and the word ends here
ACRONYM_RE = re.compile(r"\b[A-Z][A-Za-z0-9]*[A-Z0-9][A-Za-z0-9]*\b")
WORD_RE = re.compile(r"[A-Za-z0-9]+")
MIN_ACRONYM_LENGTH = 2
K = TypeVar("K", str, int)
MODES = ("flat", "frequency", "first-letter", "length")


def is_acronym(token: str) -> bool:
    """Plain-Python version of the definition (used as a cross-check)."""
    if len(token) < MIN_ACRONYM_LENGTH or not ("A" <= token[0] <= "Z"):
        return False
    return any(("A" <= c <= "Z") or ("0" <= c <= "9") for c in token[1:])


# --------------------------------------------------------------- extracting --
def extract_acronyms(text: str) -> list[str]:
    """Every acronym in *text*, in order of appearance."""
    return [m.group(0) for m in ACRONYM_RE.finditer(text)]


def extract_acronyms_scan(text: str) -> list[str]:
    """Same result, but without a compiled pattern (slow version / test)."""
    return [w for w in WORD_RE.findall(text) if is_acronym(w)]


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


# ------------------------------------------------------------------ reporting --
def _print_buckets(buckets, title) -> None:
    print(title)
    for key, value in buckets.items():
        counts = Counter(value)
        items = ", ".join(f"{w}×{n}" if n > 1 else w
                          for w, n in sorted(counts.items()))
        print(f"  {key!s:<8} {items}")


_JSON_PAYLOADS: dict[str, Callable[[list[str]], object]] = {
    "flat": lambda acronyms: acronyms,
    "frequency": lambda acronyms: dict(bucket_by_frequency(acronyms)),
    "first-letter": bucket_by_first_letter,
    "length": lambda acronyms: {str(k): v for k, v in bucket_by_length(acronyms).items()},
}


def _print_flat(acronyms: list[str]) -> None:
    print(f"{len(acronyms)} acronym occurrence(s) "
          f"({len(set(acronyms))} distinct):")
    for i, a in enumerate(acronyms, 1):
        print(f"  {i:4d}. {a}")


def _print_frequency(acronyms: list[str]) -> None:
    rows = bucket_by_frequency(acronyms)
    print(f"{len(rows)} distinct acronym(s), {sum(n for _, n in rows)} occurrence(s):")
    for word, n in rows:
        print(f"  {n:4d}  {word}")


def _print_first_letter(acronyms: list[str]) -> None:
    _print_buckets(bucket_by_first_letter(acronyms), "Bucketed by first letter:")


def _print_length(acronyms: list[str]) -> None:
    _print_buckets(bucket_by_length(acronyms), "Bucketed by length:")


_TEXT_REPORTS: dict[str, Callable[[list[str]], None]] = {
    "flat": _print_flat,
    "frequency": _print_frequency,
    "first-letter": _print_first_letter,
    "length": _print_length,
}


def report(acronyms: list[str], by: str, as_json: bool) -> None:
    if as_json:
        print(json.dumps(_JSON_PAYLOADS[by](acronyms), indent=2))
        return
    print_report = _TEXT_REPORTS.get(by)
    if print_report is not None:
        print_report(acronyms)


# ----------------------------------------------------------------------- I/O --
DEMO_TEXT = """\
On 29 October 1969 the first ARPANET node came up at UCLA.  Within a year
BBN, Lincoln Labs and the US Department of Defense were exchanging packets
over it.  By 1974 Kahn and Cerf had described TCP, and the following decade
brought DNS, HTTP, SMTP and FTP to the Internet.  Hardware notes mention
things like X11, 68000, IBM360 and A1, whereas a footnote contained the
non-acronyms "abc" and "Abc" -- the latter is not one: nothing after its
leading capital is a capital letter or a digit.

Later, NASA reused ARPANET ideas for SPUTNIK-era tracking, and BBN sold
ARPANET front ends.  Jokes had it that TCP stood for "The Company's
Protocol", while HTTP, HTTP and HTTP showed up in every RFC about the Web.
"""


def read_text(files: list[str]) -> str:
    if files:
        chunks = []
        for path in files:
            with open(path, encoding="utf-8", errors="replace") as fh:
                chunks.append(fh.read())
        return "\n".join(chunks)
    return DEMO_TEXT if sys.stdin.isatty() else sys.stdin.read()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Bucket the acronyms in a body of text.")
    ap.add_argument("files", nargs="*", help="text files to scan (default: stdin or demo text)")
    ap.add_argument("--by", choices=MODES,
                    default="flat", help="how to bucket the result")
    ap.add_argument("--unique", action="store_true", help="keep first occurrence of each acronym")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args(argv)

    acronyms = extract_acronyms(read_text(args.files))
    assert acronyms == extract_acronyms_scan(read_text(args.files))  # sanity check
    if args.unique:
        acronyms = list(dict.fromkeys(acronyms))   # dedupe, preserving order
    report(acronyms, args.by, args.json)


if __name__ == "__main__":
    main()
