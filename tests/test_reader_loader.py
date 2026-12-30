"""Tests for loader dispatch."""

from pathlib import Path

import pytest

from vehicle_diag.reader.loader import load


def test_unsupported_format_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported file format"):
        list(load(Path("trace.xyz")))


def test_supported_extensions() -> None:
    fixtures = Path(__file__).parent / "fixtures"
    frames = list(load(fixtures / "sample.log"))
    assert len(frames) > 0

    frames_csv = list(load(fixtures / "sample.csv"))
    assert len(frames_csv) > 0


def test_unreadable_lines_are_reported(tmp_path: Path) -> None:
    path = tmp_path / "t.log"
    path.write_text(
        "(1.0) can0 123#0102 R\n"
        "(1.1) can0 123##10102\n"  # CAN FD
        "(1.2) can0 123#R\n"       # リモートフレーム
        "(1.3) can0 123#012\n",    # 桁が半端
        encoding="utf-8",
    )
    warnings: list[str] = []
    assert [f.data for f in load(path, warnings.append)] == [b"\x01\x02"]
    assert len(warnings) == 1
    assert "3 行飛ばしました（最初は 2 行目" in warnings[0]


def test_file_without_frames_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "t.log"
    path.write_text("  can0  123   [2]  01 02\n", encoding="utf-8")
    warnings: list[str] = []
    assert list(load(path, warnings.append)) == []
    assert "フレームが 1 つもありません" in warnings[-1]
