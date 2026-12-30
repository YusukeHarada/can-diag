"""1 つの CAN 接続の共有のテスト。"""

from unittest.mock import MagicMock

import can
import pytest

from vehicle_diag.shared_bus import SharedBus


def frame(data: bytes = b"\x01") -> can.Message:
    return can.Message(arbitration_id=0x123, data=data, is_extended_id=False)


def make() -> tuple[MagicMock, list[can.Message], SharedBus]:
    bus = MagicMock(spec=can.BusABC)
    seen: list[can.Message] = []
    return bus, seen, SharedBus(bus, seen.append)


def test_received_frames_go_to_every_tap() -> None:
    bus, seen, shared = make()
    bus.recv.side_effect = [frame(), None, frame(b"\x02")]
    with shared.tap() as first, shared.tap() as second:
        shared.pump(0.1)
        shared.pump(0.1)  # 受信なし
        for tap in (first, second):
            msg = tap.recv(0)
            assert msg is not None
            assert msg.data == b"\x01"
            assert tap.recv(0.01) is None
        second.shutdown()
        shared.pump(0.1)
        assert first.recv(0) is not None
    assert len(seen) == 2
    bus.shutdown.assert_not_called()


def test_sent_frames_are_reported_as_tx() -> None:
    bus, seen, shared = make()
    with shared.tap() as tap:
        tap.send(frame())
        assert tap.recv(0.01) is None  # 自分の送信は受信しない
    bus.send.assert_called_once()
    assert seen[0].is_rx is False
    assert seen[0].timestamp > 0


def test_close_interrupts_taps() -> None:
    bus, _seen, shared = make()
    with shared.tap() as tap:
        shared.close()
        for _ in range(2):
            with pytest.raises(can.CanOperationError):
                tap.recv(5)
        with pytest.raises(can.CanOperationError):
            tap.send(frame())
    with shared.tap() as late, pytest.raises(can.CanOperationError):
        late.recv(5)
    bus.send.assert_not_called()
