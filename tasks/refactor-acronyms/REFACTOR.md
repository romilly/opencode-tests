# Refactoring Plan

Line numbers refer to `src/acronym_bucket.py` at the commit tagged `refactor-baseline`, before any row is applied. Rows that build on earlier rows say so in their note.

Status: reviewed by Romilly Cocking on 5 December 2026

The baseline gate output accepts one issue: ruff `PLR2004` (line 31). Row 1 removes it.

## Refactorings

| # | File | Lines | Smell | Technique | Mode |
| --- | --- | --- | --- | --- | --- |
| 1 | `src/acronym_bucket.py` | 31 | Magic numbers | Replace Magic Literal | any |
| 2 | `src/acronym_bucket.py` | 31–35 | Complex condition | 2 (named constants) | any |
| 3 | `src/acronym_bucket.py` | 45–56 | Duplicated code | Extract Function | any |
| 4 | `src/acronym_bucket.py` | 19–26, 41 | Duplicated code: the rule is written twice | Substitute Algorithm | any |

### Notes

1. `is_acronym` compares with a bare `2`. Add a module constant `MIN_ACRONYM_LENGTH = 2` and use it. Clears ruff `PLR2004`.
2. `is_acronym` spells out the character ranges `"A" <= c <= "Z"`, `"a" <= c <= "z"` and `"0" <= c <= "9"` six times, on lines 31, 33 and 35. Import `string` and use membership in `string.ascii_uppercase`, `string.ascii_letters` and `string.digits` instead. Keep it ASCII-only: don't use `str.isupper`, `str.isalnum` or `str.isdigit`, which also accept letters and digits from other scripts (`É`, `²`).
3. `bucket_by_first_letter` and `bucket_by_length` differ only in the key. Extract `_bucket_by(acronyms, key)` taking the key function, and make both public functions one-line calls to it. Each must still return a plain `dict` (not a `defaultdict`), with its keys in sorted order and the acronyms in each bucket in their original order.
4. The rule for an acronym is written twice: once in `is_acronym` and again in the regular expression `ACRONYM_RE`. Make `extract_acronyms` split the text into words with `re.findall(r"\w+", text)` and keep the words for which `is_acronym` is true; then delete `ACRONYM_RE` and the comment block above it. Splitting on `\w+` matters: like the `\b` in the old pattern, it treats underscores and non-ASCII letters as part of a word, so `ABC_DEF` and `éABC` still give no acronyms. Builds on row 2.

## Known Bugs

None.

## Out of Scope

- Unicode support: the module is ASCII-only by design.
- `bucket_by_frequency` returns a list of pairs where the other two bucket functions return dicts. Changing that would change the interface.
