"""Tests for replay.py."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import can

from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.replay import compute_delays, replay_frames


def _frame(ts: float, can_id: int = 0x18FF0001, data: bytes = b"\x01") -> CanFrame:
    return CanFrame(
        timestamp=ts, can_id=can_id, data=data,
        direction=Direction.TX, is_extended=True,
    )


# ---------------------------------------------------------------------------
# compute_delays
# ---------------------------------------------------------------------------

def test_compute_delays_empty() -> None:
    assert compute_delays([]) == []


def test_compute_delays_single() -> None:
    assert compute_delays([_frame(1.0)]) == [0.0]


def test_compute_delays_two_frames() -> None:
    delays = compute_delays([_frame(1.0), _frame(1.5)])
    assert delays == [0.0, 0.5]


def test_compute_delays_three_frames() -> None:
    delays = compute_delays([_frame(0.0), _frame(0.1), _frame(0.3)])
    assert len(delays) == 3
    assert delays[0] == 0.0
    assert abs(delays[1] - 0.1) < 1e-9
    assert abs(delays[2] - 0.2) < 1e-9


def test_compute_delays_negative_delta_clamped_to_zero() -> None:
    # タイムスタンプが逆転した場合は 0.0 にクランプする
    delays = compute_delays([_frame(1.0), _frame(0.9)])
    assert delays == [0.0, 0.0]


# ---------------------------------------------------------------------------
# replay_frames: 送信動作
# ---------------------------------------------------------------------------

def test_replay_sends_all_frames() -> None:
    """stop_event 未セット時に全フレームを送信すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    frames = [_frame(0.0), _frame(0.0), _frame(0.0)]
    delays = [0.0, 0.0, 0.0]
    sent: list[CanFrame] = []
    stop = threading.Event()

    replay_frames(mock_bus, frames, delays, speed=1.0, on_send=sent.append, stop_event=stop)

    assert len(sent) == 3
    assert mock_bus.send.call_count == 3


def test_replay_stop_event_aborts_immediately() -> None:
    """stop_event が事前にセットされていれば 1 フレームも送信しないこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    frames = [_frame(0.0), _frame(0.0)]
    delays = [0.0, 0.0]
    stop = threading.Event()
    stop.set()

    sent: list[CanFrame] = []
    replay_frames(mock_bus, frames, delays, speed=1.0, on_send=sent.append, stop_event=stop)

    assert sent == []
    mock_bus.send.assert_not_called()


def test_replay_stop_event_aborts_during_sleep() -> None:
    """スリープ中に stop_event がセットされると残りフレームを送信しないこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    frames = [_frame(0.0), _frame(10.0)]  # 2フレーム目まで 10 秒の遅延
    delays = [0.0, 10.0]
    stop = threading.Event()
    sent: list[CanFrame] = []

    def stop_after_first(frame: CanFrame) -> None:
        sent.append(frame)
        stop.set()  # 1フレーム目送信後に停止

    replay_frames(mock_bus, frames, delays, speed=1.0, on_send=stop_after_first, stop_event=stop)

    assert len(sent) == 1
    assert mock_bus.send.call_count == 1


def test_replay_speed_divides_delay() -> None:
    """speed=2.0 のとき wait が delay/2 で呼ばれること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    frames = [_frame(0.0), _frame(1.0)]
    delays = [0.0, 1.0]
    stop = threading.Event()

    with patch.object(stop, "wait", wraps=stop.wait) as mock_wait:
        replay_frames(mock_bus, frames, delays, speed=2.0, on_send=lambda f: None, stop_event=stop)

    mock_wait.assert_called_once_with(timeout=0.5)


def test_replay_zero_speed_defaults_to_1() -> None:
    """speed=0.0 は 1.0 として扱われること（ゼロ除算防止）。"""
    mock_bus = MagicMock(spec=can.BusABC)
    frames = [_frame(0.0), _frame(1.0)]
    delays = [0.0, 1.0]
    stop = threading.Event()

    with patch.object(stop, "wait", wraps=stop.wait) as mock_wait:
        replay_frames(mock_bus, frames, delays, speed=0.0, on_send=lambda f: None, stop_event=stop)

    mock_wait.assert_called_once_with(timeout=1.0)


def test_replay_on_send_called_with_frame() -> None:
    """on_send に送信したフレームが渡されること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    f = _frame(0.0, can_id=0x18DADAF9, data=b"\x01\x02")
    sent: list[CanFrame] = []
    stop = threading.Event()

    replay_frames(mock_bus, [f], [0.0], speed=1.0, on_send=sent.append, stop_event=stop)

    assert sent == [f]


def test_replay_correct_can_id_and_data_sent() -> None:
    """bus.send に正しい CAN ID とデータが渡されること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    f = _frame(0.0, can_id=0x18FF0001, data=b"\xAB\xCD")
    stop = threading.Event()

    replay_frames(mock_bus, [f], [0.0], speed=1.0, on_send=lambda _: None, stop_event=stop)

    msg: can.Message = mock_bus.send.call_args[0][0]
    assert msg.arbitration_id == 0x18FF0001
    assert bytes(msg.data) == b"\xAB\xCD"
    assert msg.is_extended_id is True


def test_replay_stop_after_sleep_aborts_next_frame() -> None:
    """wait 中に stop_event がセットされると次フレームを送信しないこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    stop = threading.Event()

    # wait を呼ぶとその場で stop をセットして終了させる
    original_wait = stop.wait
    def set_and_wait(timeout: float) -> bool:
        stop.set()
        return original_wait(timeout=0)

    frames = [_frame(0.0), _frame(1.0), _frame(2.0)]
    delays = [0.0, 1.0, 1.0]
    sent: list[CanFrame] = []

    with patch.object(stop, "wait", side_effect=set_and_wait):
        replay_frames(
            mock_bus, frames, delays, speed=1.0,
            on_send=sent.append, stop_event=stop,
        )

    # 1フレーム目は delay=0 で即送信、2フレーム目の wait 中に停止
    assert len(sent) == 1
