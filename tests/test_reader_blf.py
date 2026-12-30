"""Tests for Vector BLF reader (mocked)."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import can

from vehicle_diag.model import Direction
from vehicle_diag.reader import blf


def _make_msg(
    timestamp: float = 1.0,
    arb_id: int = 0x123,
    data: bytes = b"\x01\x02",
    is_extended: bool = True,
    is_rx: bool | None = True,
    is_error: bool = False,
) -> can.Message:
    msg = MagicMock(spec=can.Message)
    msg.timestamp = timestamp
    msg.arbitration_id = arb_id
    msg.data = bytearray(data)
    msg.is_extended_id = is_extended
    msg.is_rx = is_rx
    msg.is_error_frame = is_error
    return msg


def test_read_normal_rx() -> None:
    mock_msg = _make_msg(is_rx=True)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.BLFReader", return_value=ctx):
        frames = list(blf.read(Path("test.blf")))

    assert len(frames) == 1
    assert frames[0].direction == Direction.RX


def test_read_tx() -> None:
    mock_msg = _make_msg(is_rx=False)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.BLFReader", return_value=ctx):
        frames = list(blf.read(Path("test.blf")))

    assert frames[0].direction == Direction.TX


def test_read_unknown_direction() -> None:
    mock_msg = _make_msg(is_rx=None)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.BLFReader", return_value=ctx):
        frames = list(blf.read(Path("test.blf")))

    assert frames[0].direction == Direction.UNKNOWN


def test_read_skips_non_message() -> None:
    non_msg = object()  # not a can.Message instance
    mock_msg = _make_msg()
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([non_msg, mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.BLFReader", return_value=ctx):
        frames = list(blf.read(Path("test.blf")))

    assert len(frames) == 1


def test_read_error_frame() -> None:
    mock_msg = _make_msg(is_error=True)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.BLFReader", return_value=ctx):
        frames = list(blf.read(Path("test.blf")))

    assert frames[0].is_error is True
