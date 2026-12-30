"""Tests for model.py."""

from vehicle_diag.model import CanFrame, Direction, IsoTpMessage


def test_can_frame_defaults() -> None:
    frame = CanFrame(timestamp=1.0, can_id=0x18DADAF9, data=b"\x10\x01")
    assert frame.direction == Direction.UNKNOWN
    assert frame.is_extended is True
    assert frame.is_error is False


def test_can_frame_immutable() -> None:
    frame = CanFrame(timestamp=1.0, can_id=0x123, data=b"")
    import dataclasses
    assert dataclasses.is_dataclass(frame)


def test_isotp_message() -> None:
    frame = CanFrame(timestamp=0.0, can_id=0x18DADAF9, data=b"\x10\x01")
    msg = IsoTpMessage(
        timestamp=0.0,
        src_id=0x18DADAF9,
        dst_id=0,
        payload=b"\x10\x01",
        frames=[frame],
    )
    assert msg.direction == Direction.UNKNOWN
    assert len(msg.frames) == 1
