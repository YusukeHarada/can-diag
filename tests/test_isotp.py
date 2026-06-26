"""Tests for ISO-TP reassembler."""

from can_diag.isotp import IsoTpReassembler, reassemble
from can_diag.model import CanFrame, Direction


def _frame(can_id: int, data: bytes, ts: float = 0.0) -> CanFrame:
    return CanFrame(timestamp=ts, can_id=can_id, data=data)


class TestIsoTpReassembler:
    def test_single_frame(self) -> None:
        asm = IsoTpReassembler()
        # SF: PCI=0x0, length=3, payload=22 F1 90
        frame = _frame(0x18DADAF9, bytes([0x03, 0x22, 0xF1, 0x90]))
        msg = asm.feed(frame)
        assert msg is not None
        assert msg.payload == bytes([0x22, 0xF1, 0x90])
        assert msg.src_id == 0x18DADAF9

    def test_single_frame_zero_length_ignored(self) -> None:
        asm = IsoTpReassembler()
        frame = _frame(0x18DADAF9, bytes([0x00]))
        msg = asm.feed(frame)
        assert msg is None

    def test_multi_frame_reassembly(self) -> None:
        asm = IsoTpReassembler()
        # FF: PCI=0x1, total_len=9, first 6 bytes of payload
        payload = bytes(range(9))   # 00 01 02 03 04 05 06 07 08
        ff_data = bytes([0x10, 0x09]) + payload[:6]
        ff = _frame(0x18DADAF9, ff_data, ts=0.05)
        assert asm.feed(ff) is None

        # FC (ignored by reassembler)
        fc = _frame(0x18DAF9DA, bytes([0x30, 0x00, 0x00]))
        assert asm.feed(fc) is None

        # CF: SN=1, remaining 3 bytes
        cf_data = bytes([0x21]) + payload[6:]
        cf = _frame(0x18DADAF9, cf_data.ljust(8, b"\x00"), ts=0.05)
        msg = asm.feed(cf)
        assert msg is not None
        assert msg.payload == payload
        assert msg.timestamp == 0.05

    def test_sequence_error_discards_session(self) -> None:
        asm = IsoTpReassembler()
        payload = bytes(range(9))
        ff_data = bytes([0x10, 0x09]) + payload[:6]
        asm.feed(_frame(0x18DADAF9, ff_data))
        # Wrong SN=2 instead of 1
        cf_data = bytes([0x22]) + payload[6:]
        msg = asm.feed(_frame(0x18DADAF9, cf_data.ljust(8, b"\x00")))
        assert msg is None
        # Session should be discarded — next CF also yields None
        msg2 = asm.feed(_frame(0x18DADAF9, bytes([0x21]) + payload[6:]))
        assert msg2 is None

    def test_empty_data_ignored(self) -> None:
        asm = IsoTpReassembler()
        msg = asm.feed(_frame(0x18DADAF9, b""))
        assert msg is None

    def test_ff_too_short_ignored(self) -> None:
        asm = IsoTpReassembler()
        msg = asm.feed(_frame(0x18DADAF9, bytes([0x10])))
        assert msg is None


def test_cf_incomplete_returns_none() -> None:
    """CF that doesn't fill the expected buffer returns None."""
    asm = IsoTpReassembler()
    # FF with expected_length=20, 6 bytes initial data
    ff_data = bytes([0x10, 0x14]) + bytes(range(6))
    asm.feed(_frame(0x18DADAF9, ff_data))
    # CF SN=1 adds 7 bytes → total 13 < 20 → still incomplete
    cf_data = bytes([0x21]) + bytes(range(7))
    result = asm.feed(_frame(0x18DADAF9, cf_data))
    assert result is None


def test_reassemble_skips_none_results() -> None:
    """FC frames produce None from feed(); reassemble() skips them."""
    frames = [
        _frame(0x18DADAF9, bytes([0x03, 0x22, 0xF1, 0x90])),  # SF → message
        _frame(0x18DAF9DA, bytes([0x30, 0x00, 0x00, 0x00])),   # FC → None
    ]
    msgs = list(reassemble(iter(frames)))
    assert len(msgs) == 1


def test_reassemble_stream() -> None:
    frames = [
        _frame(0x18DADAF9, bytes([0x03, 0x22, 0xF1, 0x90]), ts=0.1),
        _frame(0x18DADAF9, bytes([0x02, 0x3E, 0x00, 0x00]), ts=0.2),
    ]
    msgs = list(reassemble(iter(frames)))
    assert len(msgs) == 2
    assert msgs[0].payload == bytes([0x22, 0xF1, 0x90])
    assert msgs[1].payload == bytes([0x3E, 0x00])
