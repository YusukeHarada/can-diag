"""live が保存したログを analyze / replay で読めることのテスト。"""

from pathlib import Path

import pytest

from vehicle_diag.log_writer import open_log_writer
from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.reader.loader import load

FRAMES = [
    CanFrame(1.0, 0x18DADAF9, b"\x02\x3e\x00", Direction.RX, is_extended=True),
    CanFrame(1.5, 0x123, b"\x01", Direction.RX, is_extended=False),
    CanFrame(2.0, 0x123, b"", Direction.RX, is_extended=True),
]


@pytest.mark.parametrize("suffix", [".log", ".asc"])
def test_saved_log_can_be_loaded(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / f"trace{suffix}"
    with open_log_writer(path) as writer:
        for frame in FRAMES:
            writer.write(frame)
    loaded = [(f.timestamp, f.can_id, f.data, f.is_extended) for f in load(path)]
    assert loaded == [(f.timestamp, f.can_id, f.data, f.is_extended) for f in FRAMES]


def test_logs_saved_by_older_versions_can_be_loaded(tmp_path: Path) -> None:
    path = tmp_path / "old.log"
    path.write_text("(1.000000) pcan 18DADAF9X#023E00\n", encoding="utf-8")
    (frame,) = load(path)
    assert (frame.can_id, frame.is_extended) == (0x18DADAF9, True)
