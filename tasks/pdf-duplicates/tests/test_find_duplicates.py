"""Specification for finding duplicate PDF files, as tests.

The task: find duplicate PDF files in the trees under a list of directories. Files are
duplicates if they have the same contents, whatever their names. There are a lot of PDF
files, so efficiency matters.

Decisions the task alone doesn't settle:
  * A PDF file is a regular file whose name ends in ".pdf", in any case (.PDF, .Pdf).
    Contents aren't checked, and other files are ignored even if they're identical.
  * Symbolic links are ignored, whether they point to files or directories.
  * Paths that are hard links to the same file are one file, not duplicates; so is a
    file reached twice because the directories overlap. Each file is reported once.
  * Empty PDF files have the same (empty) contents, so they are duplicates.
  * Files that can't be read are skipped. A directory that doesn't exist raises
    FileNotFoundError.
  * Efficiency: a file whose size no other PDF file shares can't have a duplicate, so it
    must never be opened.

The interface:
  find_duplicates(directories) -> list of groups. `directories` is a list of str or Path.
  Each group is a sorted list of two or more Paths (each the directory as given, joined
  with the file's path below it) whose files have the same contents. The groups are
  sorted by their first path.
"""

import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from pdf_duplicates import find_duplicates

OPENED: list[str] | None = None


def _record_opens(event: str, args: tuple[object, ...]) -> None:
    if OPENED is not None and event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        OPENED.append(os.fsdecode(args[0]))


sys.addaudithook(_record_opens)


@pytest.fixture
def opened() -> Iterator[list[str]]:
    """File paths opened while the test runs (clear it to start counting afresh)."""
    global OPENED
    OPENED = []
    try:
        yield OPENED
    finally:
        OPENED = None


def make(root: Path, relative: str, content: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


A = b"%PDF-1.4 document A " + b"a" * 100
B = b"%PDF-1.4 document B " + b"b" * 200


def test_identical_files_with_different_names_are_duplicates(tmp_path: Path) -> None:
    first = make(tmp_path, "report.pdf", A)
    second = make(tmp_path, "copy of report.pdf", A)
    assert find_duplicates([tmp_path]) == [sorted([first, second])]


def test_different_files_are_not_duplicates(tmp_path: Path) -> None:
    make(tmp_path, "a.pdf", A)
    make(tmp_path, "b.pdf", B)
    assert find_duplicates([tmp_path]) == []


def test_same_size_but_different_contents_are_not_duplicates(tmp_path: Path) -> None:
    make(tmp_path, "a.pdf", b"x" * 5000 + b"1")
    make(tmp_path, "b.pdf", b"x" * 5000 + b"2")
    assert find_duplicates([tmp_path]) == []


def test_duplicates_are_found_throughout_the_tree(tmp_path: Path) -> None:
    top = make(tmp_path, "a.pdf", A)
    deep = make(tmp_path, "one/two/three/a-again.pdf", A)
    assert find_duplicates([tmp_path]) == [sorted([top, deep])]


def test_duplicates_are_found_across_directories(tmp_path: Path) -> None:
    first = make(tmp_path / "left", "x.pdf", A)
    second = make(tmp_path / "right", "y.pdf", A)
    make(tmp_path / "right", "z.pdf", B)
    assert find_duplicates([tmp_path / "left", tmp_path / "right"]) == [
        sorted([first, second])]


def test_directories_can_be_given_as_strings(tmp_path: Path) -> None:
    first = make(tmp_path, "a.pdf", A)
    second = make(tmp_path, "b.pdf", A)
    assert find_duplicates([str(tmp_path)]) == [sorted([first, second])]


def test_groups_of_more_than_two_and_several_groups(tmp_path: Path) -> None:
    a_files = [make(tmp_path, f"a{i}.pdf", A) for i in range(3)]
    b_files = [make(tmp_path, f"sub/b{i}.pdf", B) for i in range(2)]
    make(tmp_path, "unique.pdf", b"%PDF-1.4 unique")
    assert find_duplicates([tmp_path]) == sorted([sorted(a_files), sorted(b_files)])


def test_extension_is_matched_in_any_case(tmp_path: Path) -> None:
    files = [make(tmp_path, name, A) for name in ("a.pdf", "b.PDF", "c.Pdf")]
    assert find_duplicates([tmp_path]) == [sorted(files)]


def test_only_pdf_files_are_considered(tmp_path: Path) -> None:
    make(tmp_path, "a.txt", A)
    make(tmp_path, "b.txt", A)
    make(tmp_path, "c.pdf.bak", A)
    make(tmp_path, "pdf", A)
    only = make(tmp_path, "d.pdf", A)
    (tmp_path / "folder.pdf").mkdir()
    assert find_duplicates([tmp_path]) == []
    assert only.exists()


def test_empty_pdf_files_are_duplicates(tmp_path: Path) -> None:
    first = make(tmp_path, "empty1.pdf", b"")
    second = make(tmp_path, "empty2.pdf", b"")
    assert find_duplicates([tmp_path]) == [sorted([first, second])]


def test_symlinks_are_ignored(tmp_path: Path) -> None:
    make(tmp_path, "real/a.pdf", A)
    (tmp_path / "link.pdf").symlink_to(tmp_path / "real" / "a.pdf")
    (tmp_path / "linked-dir").symlink_to(tmp_path / "real")
    assert find_duplicates([tmp_path]) == []


def test_hard_links_are_one_file(tmp_path: Path) -> None:
    original = make(tmp_path, "a.pdf", A)
    os.link(original, tmp_path / "hard-link.pdf")
    assert find_duplicates([tmp_path]) == []


def test_overlapping_directories_report_each_file_once(tmp_path: Path) -> None:
    first = make(tmp_path, "sub/a.pdf", A)
    second = make(tmp_path, "sub/b.pdf", A)
    [group] = find_duplicates([tmp_path, tmp_path / "sub"])
    assert len(group) == 2
    assert {p.resolve() for p in group} == {first.resolve(), second.resolve()}


def test_no_pdf_files_gives_no_groups(tmp_path: Path) -> None:
    assert find_duplicates([tmp_path]) == []
    assert find_duplicates([]) == []


def test_missing_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        find_duplicates([tmp_path / "no-such-directory"])


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read any file")
def test_unreadable_files_are_skipped(tmp_path: Path) -> None:
    first = make(tmp_path, "a.pdf", A)
    second = make(tmp_path, "b.pdf", A)
    locked = make(tmp_path, "c.pdf", A)
    locked.chmod(0)
    try:
        assert find_duplicates([tmp_path]) == [sorted([first, second])]
    finally:
        locked.chmod(0o644)


def test_files_with_a_unique_size_are_never_opened(tmp_path: Path,
                                                   opened: list[str]) -> None:
    lonely = [make(tmp_path, f"lonely{i}.pdf", b"x" * (1000 + i)) for i in range(20)]
    first = make(tmp_path, "pair1.pdf", A)
    second = make(tmp_path, "pair2.pdf", A)
    opened.clear()  # forget the test's own writes
    assert find_duplicates([tmp_path]) == [sorted([first, second])]
    opened_files = {os.path.realpath(p) for p in opened}
    assert not opened_files & {os.path.realpath(p) for p in lonely}
