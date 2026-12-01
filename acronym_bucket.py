"""Extract acronyms from text and bucket them by length."""

import re
from collections import defaultdict


# Starts with a capital letter, followed by one or more letters/digits,
# where the remainder (after the first character) contains at least
# one capital letter or digit.  Must not be part of a larger alnum token.
ACRONYM_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9]+(?![A-Za-z0-9])"
)


def bucket_acronyms(text: str) -> dict[int, set[str]]:
    """Return acronyms from *text*, grouped by their length.

    An acronym is a word-like token that:
      1. Starts with an uppercase letter (A-Z).
      2. Contains only letters and digits thereafter.
      3. Has at least one more uppercase letter or digit after the
         initial capital character.

    Returns a dict mapping length -> set of unique acronyms found.
    """
    buckets: dict[int, set[str]] = defaultdict(set)

    for match in ACRONYM_PATTERN.finditer(text):
        word = match.group()
        # Verify the "followed by contains at least one cap/digit" constraint
        remainder = word[1:]
        if any(c.isdigit() or c.isupper() for c in remainder):
            buckets[len(word)].add(word)

    return dict(buckets)


def bucket_acronyms_by_count(text: str) -> list[tuple[str, int]]:
    """Return (acronym, count) sorted by frequency descending."""
    counts: dict[str, int] = defaultdict(int)

    for match in ACRONYM_PATTERN.finditer(text):
        word = match.group()
        if any(c.isdigit() or c.isupper() for c in word[1:]):
            counts[word] += 1

    return sorted(counts.items(), key=lambda item: -item[1])


if __name__ == "__main__":
    sample = """
    The AWS SDK provides an S3 bucket API. Developers use EC2 and
    Lambda services alongside DynamoDB. A new RDS instance was
    provisioned with 50GB of storage (DynamoDB-50). Even HTTP/2
    and REST APIs are involved in the APIGateway module. The AWS
    service has a lot of acronym coverage: EC2, S3, Lambda, DynamoDB.
    """

    # Word-boundary check: xABC should NOT yield ABC
    boundary_test = "xABC defABC yABC1 z"
    result_boundary = bucket_acronyms(boundary_test)

    print("=== Word-boundary test (should be empty or only valid tokens)")
    for length in sorted(result_boundary):
        acronyms = result_boundary[length]
        if acronyms:
            print(f"  {length} chars: {sorted(acronyms)}")
        else:
            print(f"  {length} chars: (none)")

    print("\n=== Acronyms by length ===")
    for length in sorted(bucket_acronyms(sample)):
        acronyms = bucket_acronyms(sample)[length]
        print(f"  {length} chars: {sorted(acronyms)}")

    print("\n=== Acronyms by frequency ===")
    for acronym, count in bucket_acronyms_by_count(sample):
        print(f"  {acronym}: {count}")
