"""Tests for live.py (real-time receive loop)."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock

import can
import pytest

from vehicle_diag.live import can_msg_to_frame, receive_loop
from vehicle_diag.model import Direction


def _make_msg(
    arbitration_id: int = 0x18DADAF9,
    data: bytes = b"\x02\x10\x01",
    is_extended_id: bool = True,
    is_rx: bool | None = True,
    is_error_frame: bool = False,
    timestamp: float = 0.1,
) -> can.Message:
    return can.Message(
        arbitration_id=arbitration_id,
        data=data,
        is_extended_id=is_extended_id,
        is_rx=is_rx,  # type: ignore[arg-type]
        is_error_frame=is_error_frame,
        timestamp=timestamp,
    )


# ---------------------------------------------------------------------------
# can_msg_to_frame: 方向変換
# ---------------------------------------------------------------------------

def test_can_msg_to_frame_rx() -> None:
    msg = _make_msg(is_rx=True)
    frame = can_msg_to_frame(msg)
    assert frame.direction == Direction.RX


def test_can_msg_to_frame_tx() -> None:
    msg = _make_msg(is_rx=False)
    frame = can_msg_to_frame(msg)
    assert frame.direction == Direction.TX


def test_can_msg_to_frame_unknown_direction() -> None:
    msg = _make_msg(is_rx=None)
    frame = can_msg_to_frame(msg)
    assert frame.direction == Direction.UNKNOWN


# ---------------------------------------------------------------------------
# can_msg_to_frame: フィールド変換
# ---------------------------------------------------------------------------

def test_can_msg_to_frame_fields() -> None:
    msg = _make_msg(
        arbitration_id=0x18FECA00,
        data=b"\xFE\xCA\x00",
        is_extended_id=True,
        timestamp=1.234,
    )
    frame = can_msg_to_frame(msg)
    assert frame.can_id == 0x18FECA00
    assert frame.data == b"\xFE\xCA\x00"
    assert frame.is_extended is True
    assert frame.timestamp == pytest.approx(1.234)
    assert frame.is_error is False


def test_can_msg_to_frame_error_frame() -> None:
    msg = _make_msg(is_error_frame=True)
    frame = can_msg_to_frame(msg)
    assert frame.is_error is True


def test_can_msg_to_frame_standard_id() -> None:
    msg = _make_msg(arbitration_id=0x123, is_extended_id=False)
    frame = can_msg_to_frame(msg)
    assert frame.is_extended is False


# ---------------------------------------------------------------------------
# receive_loop: 停止イベント
# ---------------------------------------------------------------------------

def test_receive_loop_exits_when_stop_set() -> None:
    """stop_event が事前にセットされていれば即終了する。"""
    stop = threading.Event()
    stop.set()
    mock_bus = MagicMock()
    received: list[object] = []

    receive_loop(mock_bus, received.append, stop)

    mock_bus.recv.assert_not_called()
    assert received == []


def test_receive_loop_calls_callback_on_message() -> None:
    """メッセージを受信したらコールバックが呼ばれる。"""
    stop = threading.Event()
    received: list[object] = []
    msg = _make_msg()

    call_count = 0

    def fake_recv(timeout: float) -> can.Message | None:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return msg
        stop.set()
        return None

    mock_bus = MagicMock()
    mock_bus.recv.side_effect = fake_recv

    receive_loop(mock_bus, received.append, stop)

    assert len(received) == 1


def test_receive_loop_skips_none_recv() -> None:
    """recv が None を返した場合（タイムアウト）はコールバックを呼ばない。"""
    stop = threading.Event()
    received: list[object] = []
    call_count = 0

    def fake_recv(timeout: float) -> can.Message | None:
        nonlocal call_count
        call_count += 1
        stop.set()
        return None  # タイムアウト

    mock_bus = MagicMock()
    mock_bus.recv.side_effect = fake_recv

    receive_loop(mock_bus, received.append, stop)

    assert received == []


