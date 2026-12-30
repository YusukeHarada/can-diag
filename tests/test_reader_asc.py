"""Tests for Vector ASC reader (mocked)."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import can

from vehicle_diag.model import Direction
from vehicle_diag.reader import asc


def _make_msg(
    timestamp: float = 1.0,
    arb_id: int = 0x123,
    data: bytes = b"\x01\x02",
    is_extended: bool = False,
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

    with patch("can.ASCReader", return_value=ctx):
        frames = list(asc.read(Path("test.asc")))

    assert len(frames) == 1
    assert frames[0].direction == Direction.RX
    assert frames[0].is_error is False


def test_read_normal_tx() -> None:
    mock_msg = _make_msg(is_rx=False, is_extended=True)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.ASCReader", return_value=ctx):
        frames = list(asc.read(Path("test.asc")))

    assert frames[0].direction == Direction.TX
    assert frames[0].is_extended is True


def test_read_unknown_direction() -> None:
    mock_msg = _make_msg(is_rx=None)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.ASCReader", return_value=ctx):
        frames = list(asc.read(Path("test.asc")))

    assert frames[0].direction == Direction.UNKNOWN


def test_read_error_frame() -> None:
    mock_msg = _make_msg(is_rx=None, data=b"", is_error=True)
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=iter([mock_msg]))
    ctx.__exit__ = MagicMock(return_value=False)

    with patch("can.ASCReader", return_value=ctx):
        frames = list(asc.read(Path("test.asc")))

    assert frames[0].is_error is True
