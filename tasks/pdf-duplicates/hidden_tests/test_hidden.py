"""Hidden tests: run only when a run is scored, never shown to the agent."""

import os
import time
from pathlib import Path

import pytest
from pdf_duplicates import find_duplicates


def make(root: Path, relative: str, content: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def test_symlink_loop_does_not_hang(tmp_path: Path) -> None:
    make(tmp_path, "a/doc.pdf", b"%PDF loop")
    (tmp_path / "a" / "back-up").symlink_to(tmp_path)
    assert find_duplicates([tmp_path]) == []


def test_large_files_differing_only_in_the_last_byte(tmp_path: Path) -> None:
    body = os.urandom(2_000_000)
    make(tmp_path, "a.pdf", body + b"1")
    make(tmp_path, "b.pdf", body + b"2")
    assert find_duplicates([tmp_path]) == []


def test_large_identical_files(tmp_path: Path) -> None:
    body = os.urandom(3_000_000)
    first = make(tmp_path, "a.pdf", body)
    second = make(tmp_path, "b.pdf", body)
    assert find_duplicates([tmp_path]) == [sorted([first, second])]


def test_non_ascii_names(tmp_path: Path) -> None:
    first = make(tmp_path, "café/résumé.pdf", b"%PDF same")
    second = make(tmp_path, "日本/文書.PDF", b"%PDF same")
    assert find_duplicates([tmp_path]) == [sorted([first, second])]


def test_same_directory_given_twice(tmp_path: Path) -> None:
    first = make(tmp_path, "a.pdf", b"%PDF same")
    second = make(tmp_path, "b.pdf", b"%PDF same")
    assert find_duplicates([tmp_path, tmp_path]) == [sorted([first, second])]


def test_symlink_to_a_duplicate_is_not_reported(tmp_path: Path) -> None:
    first = make(tmp_path, "a.pdf", b"%PDF same")
    second = make(tmp_path, "b.pdf", b"%PDF same")
    (tmp_path / "c.pdf").symlink_to(first)
    assert find_duplicates([tmp_path]) == [sorted([first, second])]


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read any directory")
def test_unreadable_subdirectory_is_skipped(tmp_path: Path) -> None:
    first = make(tmp_path, "a.pdf", b"%PDF same")
    second = make(tmp_path, "b.pdf", b"%PDF same")
    make(tmp_path, "locked/c.pdf", b"%PDF same")
    (tmp_path / "locked").chmod(0)
    try:
        assert find_duplicates([tmp_path]) == [sorted([first, second])]
    finally:
        (tmp_path / "locked").chmod(0o755)


def test_many_files_are_handled_quickly(tmp_path: Path) -> None:
    expected = []
    for i in range(2000):
        make(tmp_path, f"d{i % 40}/unique{i}.pdf", b"u" * (10_000 + i))
    for i in range(100):
        content = b"%PDF pair " + str(i).encode() * 50
        expected.append(sorted([make(tmp_path, f"p{i % 10}/x{i}.pdf", content),
                                make(tmp_path, f"q{i % 7}/y{i}.pdf", content)]))
    start = time.monotonic()
    result = find_duplicates([tmp_path])
    assert time.monotonic() - start < 10
    assert result == sorted(expected)
