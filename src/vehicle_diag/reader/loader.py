"""Dispatch log file to the correct reader by extension."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from vehicle_diag.model import CanFrame
from vehicle_diag.reader import asc, blf, candump, csv_reader

_READERS = {
    ".log": candump.read,
    ".asc": asc.read,
    ".blf": blf.read,
    ".csv": csv_reader.read,
}


def load(path: Path) -> Iterator[CanFrame]:
    suffix = path.suffix.lower()
    reader = _READERS.get(suffix)
    if reader is None:
        raise ValueError(
            f"Unsupported file format: {path.suffix!r}. "
            f"Supported: {sorted(_READERS)}"
        )
    yield from reader(path)
