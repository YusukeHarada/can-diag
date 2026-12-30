"""Tests for log_writer.py."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from vehicle_diag.log_writer import (
    AscWriter,
    CandumpWriter,
    JsonlWriter,
    open_log_writer,
)
from vehicle_diag.model import CanFrame, Direction


def _frame(
    timestamp: float = 1.0,
    can_id: int = 0x18DADAF9,
    data: bytes = b"\x02\x10\x01",
    direction: Direction = Direction.RX,
    is_extended: bool = True,
    is_error: bool = False,
) -> CanFrame:
    return CanFrame(
        timestamp=timestamp,
        can_id=can_id,
        data=data,
        direction=direction,
        is_extended=is_extended,
        is_error=is_error,
    )


# ---------------------------------------------------------------------------
# CandumpWriter
# ---------------------------------------------------------------------------

def test_candump_write_extended_frame() -> None:
    fp = io.StringIO()
    writer = CandumpWriter(fp, interface="vcan0")
    writer.write(_frame(timestamp=0.0001, can_id=0x18DADAF9, data=b"\x02\x10\x01"))
    line = fp.getvalue()
    assert line.startswith("(0.000100)")
    assert "vcan0" in line
    assert "18DADAF9#" in line
    assert "021001" in line


def test_candump_write_standard_frame() -> None:
    fp = io.StringIO()
    writer = CandumpWriter(fp, interface="vcan0")
    writer.write(_frame(can_id=0x123, data=b"\xAB", is_extended=False))
    line = fp.getvalue()
    assert "123#" in line
    assert "X" not in line.split("#")[0]


def test_candump_write_custom_interface() -> None:
    fp = io.StringIO()
    writer = CandumpWriter(fp, interface="can0")
    writer.write(_frame())
    assert "can0" in fp.getvalue()


def test_candump_write_empty_data() -> None:
    fp = io.StringIO()
    writer = CandumpWriter(fp)
    writer.write(_frame(data=b""))
    line = fp.getvalue()
    assert line.endswith("#\n")


def test_candump_close_closes_file() -> None:
    fp = io.StringIO()
    writer = CandumpWriter(fp)
    writer.close()
    assert fp.closed


def test_candump_context_manager() -> None:
    fp = io.StringIO()
    with CandumpWriter(fp) as writer:
        writer.write(_frame())
    assert fp.closed


# ---------------------------------------------------------------------------
# AscWriter
# ---------------------------------------------------------------------------

def test_asc_write_header() -> None:
    fp = io.StringIO()
    AscWriter(fp)
    content = fp.getvalue()
    assert "date " in content
    assert "base hex" in content
    assert "no internal events logged" in content


def test_asc_write_extended_rx_frame() -> None:
    fp = io.StringIO()
    writer = AscWriter(fp)
    writer.write(_frame(
        timestamp=0.0001, can_id=0x18DADAF9,
        data=b"\x02\x10\x01", direction=Direction.RX,
    ))
    lines = fp.getvalue().splitlines()
    data_line = lines[-1]
    assert "0.000100" in data_line
    assert "18DADAF9x" in data_line
    assert "Rx" in data_line
    assert "02 10 01" in data_line


def test_asc_write_tx_frame() -> None:
    fp = io.StringIO()
    writer = AscWriter(fp)
    writer.write(_frame(direction=Direction.TX))
    lines = fp.getvalue().splitlines()
    assert "Tx" in lines[-1]


def test_asc_write_standard_frame() -> None:
    fp = io.StringIO()
    writer = AscWriter(fp)
    writer.write(_frame(can_id=0x123, is_extended=False))
    lines = fp.getvalue().splitlines()
    last = lines[-1]
    assert "123" in last
    # 標準フレームは "x" なし
    assert "123x" not in last


def test_asc_write_dlc() -> None:
    fp = io.StringIO()
    writer = AscWriter(fp)
    writer.write(_frame(data=b"\x01\x02\x03"))
    lines = fp.getvalue().splitlines()
    assert " d 3 " in lines[-1]


def test_asc_close_writes_footer(tmp_path: Path) -> None:
    path = tmp_path / "out.asc"
    writer = AscWriter(path.open("w"))
    writer.write(_frame())
    writer.close()
    assert "end of measurement" in path.read_text()


def test_asc_context_manager(tmp_path: Path) -> None:
    path = tmp_path / "out.asc"
    with AscWriter(path.open("w")) as writer:
        writer.write(_frame())
    assert "end of measurement" in path.read_text()


def test_asc_unknown_direction_written_as_tx() -> None:
    fp = io.StringIO()
    writer = AscWriter(fp)
    writer.write(_frame(direction=Direction.UNKNOWN))
    lines = fp.getvalue().splitlines()
    assert "Tx" in lines[-1]


# ---------------------------------------------------------------------------
# JsonlWriter
# ---------------------------------------------------------------------------

def test_jsonl_write_single_frame() -> None:
    fp = io.StringIO()
    writer = JsonlWriter(fp)
    writer.write(_frame(timestamp=1.5, can_id=0x18DADAF9, data=b"\xAB\xCD"))
    record = json.loads(fp.getvalue().strip())
    assert record["timestamp"] == 1.5
    assert record["can_id"] == "18DADAF9"
    assert record["data"] == "ABCD"
    assert record["direction"] == "RX"
    assert record["is_extended"] is True
    assert record["is_error"] is False


def test_jsonl_write_multiple_frames() -> None:
    fp = io.StringIO()
    writer = JsonlWriter(fp)
    writer.write(_frame(timestamp=1.0))
    writer.write(_frame(timestamp=2.0))
    lines = [line for line in fp.getvalue().splitlines() if line]
    assert len(lines) == 2
    assert json.loads(lines[0])["timestamp"] == 1.0
    assert json.loads(lines[1])["timestamp"] == 2.0


def test_jsonl_write_error_frame() -> None:
    fp = io.StringIO()
    writer = JsonlWriter(fp)
    writer.write(_frame(is_error=True))
    record = json.loads(fp.getvalue().strip())
    assert record["is_error"] is True


def test_jsonl_close_closes_file() -> None:
    fp = io.StringIO()
    writer = JsonlWriter(fp)
    writer.close()
    assert fp.closed


def test_jsonl_context_manager() -> None:
    fp = io.StringIO()
    with JsonlWriter(fp) as writer:
        writer.write(_frame())
    assert fp.closed


# ---------------------------------------------------------------------------
# open_log_writer
# ---------------------------------------------------------------------------

def test_open_log_writer_log(tmp_path: Path) -> None:
    path = tmp_path / "out.log"
    with open_log_writer(path) as writer:
        writer.write(_frame())
    content = path.read_text()
    assert "18DADAF9#" in content


def test_open_log_writer_asc(tmp_path: Path) -> None:
    path = tmp_path / "out.asc"
    with open_log_writer(path) as writer:
        writer.write(_frame())
    content = path.read_text()
    assert "base hex" in content
    assert "18DADAF9x" in content


def test_open_log_writer_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "out.jsonl"
    with open_log_writer(path) as writer:
        writer.write(_frame())
    record = json.loads(path.read_text().strip())
    assert record["can_id"] == "18DADAF9"


def test_open_log_writer_custom_interface(tmp_path: Path) -> None:
    path = tmp_path / "out.log"
    with open_log_writer(path, interface="can0") as writer:
        writer.write(_frame())
    assert "can0" in path.read_text()


def test_open_log_writer_unsupported_extension(tmp_path: Path) -> None:
    path = tmp_path / "out.blf"
    with pytest.raises(ValueError, match="サポートされていない拡張子"):
        open_log_writer(path)


def test_open_log_writer_uppercase_extension(tmp_path: Path) -> None:
    path = tmp_path / "out.LOG"
    with open_log_writer(path) as writer:
        writer.write(_frame())
    assert path.exists()
