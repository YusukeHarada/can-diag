"""Dispatch log file to the correct reader by extension."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

from vehicle_diag.model import CanFrame
from vehicle_diag.reader import asc, blf, candump, csv_reader

_READERS = {
    ".asc": asc.read,
    ".blf": blf.read,
    ".csv": csv_reader.read,
}


def load(
    path: Path, on_warning: Callable[[str], None] = lambda _message: None
) -> Iterator[CanFrame]:
    """ログを読む。読み取れない部分があれば、読み終えたときに on_warning で知らせる。"""
    suffix = path.suffix.lower()
    skipped: list[tuple[int, str]] = []
    count = 0
    if suffix == ".log":
        frames = candump.read(path, lambda number, line: skipped.append((number, line)))
    elif suffix in _READERS:
        frames = _READERS[suffix](path)
    else:
        raise ValueError(
            f"Unsupported file format: {path.suffix!r}. "
            f"Supported: {sorted([*_READERS, '.log'])}"
        )
    for frame in frames:
        count += 1
        yield frame
    if skipped:
        number, line = skipped[0]
        on_warning(
            f"読めない行を {len(skipped)} 行飛ばしました（最初は {number} 行目: {line[:60]}）"
        )
    if count == 0:
        on_warning("フレームが 1 つもありません。ファイルの形式を確認してください")
