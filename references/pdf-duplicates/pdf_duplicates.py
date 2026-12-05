"""Reference solution for tasks/pdf-duplicates: group by size, then by full hash."""

import hashlib
import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path


def _pdf_files(directory: Path) -> Iterator[tuple[Path, os.stat_result]]:
    for dirpath, dirnames, filenames in os.walk(directory, onerror=_raise_missing(directory)):
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for name in filenames:
            path = Path(dirpath) / name
            if name.lower().endswith(".pdf") and not path.is_symlink():
                try:
                    yield path, path.stat()
                except OSError:
                    continue


def _raise_missing(directory: Path) -> Callable[[OSError], None]:
    def handler(error: OSError) -> None:
        if Path(error.filename) == directory:
            raise error
    return handler


def _digest(path: Path) -> str | None:
    try:
        with open(path, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    except OSError:
        return None


def find_duplicates(directories: Iterable[str | Path]) -> list[list[Path]]:
    by_size: dict[int, list[Path]] = defaultdict(list)
    seen: set[tuple[int, int]] = set()
    for directory in map(Path, directories):
        if not directory.is_dir():
            raise FileNotFoundError(directory)
        for path, stat in _pdf_files(directory):
            if (stat.st_dev, stat.st_ino) not in seen:
                seen.add((stat.st_dev, stat.st_ino))
                by_size[stat.st_size].append(path)
    groups: list[list[Path]] = []
    for paths in by_size.values():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for path in paths:
            digest = _digest(path)
            if digest is not None:
                by_hash[digest].append(path)
        groups.extend(sorted(g) for g in by_hash.values() if len(g) > 1)
    return sorted(groups)
