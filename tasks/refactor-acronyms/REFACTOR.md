# Refactoring Plan

Line numbers refer to `src/acronym_bucket.py` at the commit tagged `refactor-baseline`, before any row is applied. Rows that build on earlier rows say so in their note.

Status: draft, not yet reviewed

The baseline gate output accepts three issues: ruff `PLR2004` (line 41), `RUF010` (line 83) and `C901` (`report`, line 86). Rows 2, 3 and 7 remove them.

## Refactorings

| # | File | Lines | Smell | Technique | Mode |
| --- | --- | --- | --- | --- | --- |
| 1 | `src/acronym_bucket.py` | 90 | Redundant comprehension | Inline Variable | any |
| 2 | `src/acronym_bucket.py` | 41 | Magic numbers | Replace Magic Literal | any |
| 3 | `src/acronym_bucket.py` | 83 | Implicit conversion in f-string | Use the explicit `!s` flag | any |
| 4 | `src/acronym_bucket.py` | 140–141 | Repeated literals | Replace Magic Literal | any |
| 5 | `src/acronym_bucket.py` | 58–69 | Duplicated code | Extract Function | any |
| 6 | `src/acronym_bucket.py` | 87–93 | Repeated conditionals; wasted work | 1 (dictionary dispatch) | any |
| 7 | `src/acronym_bucket.py` | 95–108 | Long function (C901) | 1 (dictionary dispatch), Extract Function | any |

### Notes

1. In the JSON payload, `{k: v for k, v in bucket_by_first_letter(acronyms).items()}` copies a dict into an identical dict. Replace it with `bucket_by_first_letter(acronyms)`. Leave the `length` entry alone: its comprehension converts the keys to strings, which JSON output depends on.
2. `is_acronym` compares with a bare `2`. Add a module constant `MIN_ACRONYM_LENGTH = 2` next to the regular expressions and use it. Clears ruff `PLR2004`.
3. `_print_buckets` formats `str(key)` inside an f-string. Write `{key!s:<8}` instead; the output is identical. Clears ruff `RUF010`.
4. The four mode names appear as a literal list in the `--by` choices. Add a module constant `MODES = ("flat", "frequency", "first-letter", "length")` and use `choices=MODES`. Don't change the comparisons in `report`; rows 6 and 7 replace them.
5. `bucket_by_first_letter` and `bucket_by_length` differ only in the key. Extract `_bucket_by(acronyms, key)` taking the key function, and make both public functions one-line calls to it. Each must still return a plain `dict` (not a `defaultdict`) with its keys in sorted order.
6. The JSON branch builds all four payloads and then picks one. Replace it with a module-level dictionary mapping each mode to a function that builds only that payload, and look the mode up in it. An unknown mode must still raise `KeyError` (bug B2). Builds on rows 1 and 4.
7. Move each text report into its own function (`_print_flat`, `_print_frequency`, `_print_first_letter`, `_print_length`) and choose between them with a module-level dictionary, as in row 6. An unknown mode must still print nothing (bug B2), so look it up with `.get` and do nothing if it's missing. The output of every mode must stay exactly the same. Builds on row 6. Clears ruff `C901`.

## Bugs

Not to be fixed during refactoring.

| # | File | Lines | Trigger | Current behaviour | Pinning test |
| --- | --- | --- | --- | --- | --- |
| B1 | `src/acronym_bucket.py` | 146–147 | Piped input containing acronyms | `main` reads its input twice to compare the two extraction methods; piped input is empty the second time, so the `assert` fails | `test_main_with_piped_input_fails_its_own_check` |
| B2 | `src/acronym_bucket.py` | 86–108 | `report()` with a mode not in `MODES` | Text: prints nothing. JSON: raises `KeyError` | Preserve both behaviours exactly |
| B3 | `src/acronym_bucket.py` | 148–149 | `--unique` with `--by frequency` | Duplicates are removed before counting, so every count is 1 | `test_main_unique_with_frequency_counts_every_acronym_once` |

## Out of Scope

- Removing `extract_acronyms_scan` or the `assert` in `main`: that would fix B1, which changes behaviour.
- Splitting the command-line interface from the library code into separate modules: that would move tests between files.
- Unicode support: the module is ASCII-only by design.
