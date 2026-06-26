"""Tests for filter.py."""

from can_diag.filter import FrameFilter, apply, _pgn_from_can_id
from can_diag.model import CanFrame, Direction


def _frame(ts: float, can_id: int, data: bytes = b"\x00") -> CanFrame:
    return CanFrame(timestamp=ts, can_id=can_id, data=data)


def test_no_filter_passes_all() -> None:
    filt = FrameFilter()
    frames = [_frame(1.0, 0x18DADAF9), _frame(2.0, 0x18FECA00)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 2


def test_can_id_filter() -> None:
    filt = FrameFilter(can_ids=frozenset({0x18DADAF9}))
    frames = [_frame(1.0, 0x18DADAF9), _frame(2.0, 0x18FECA00)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 1
    assert result[0].can_id == 0x18DADAF9


def test_timestamp_filter() -> None:
    filt = FrameFilter(ts_start=1.5, ts_end=2.5)
    frames = [_frame(1.0, 0x100), _frame(2.0, 0x100), _frame(3.0, 0x100)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 1
    assert result[0].timestamp == 2.0


def test_pgn_filter_broadcast() -> None:
    # 0x18FECA00: PF=0xFE >= 0xF0 → broadcast PGN=0xFECA
    can_id = 0x18FECA00
    pgn = _pgn_from_can_id(can_id)
    assert pgn == 0xFECA

    filt = FrameFilter(pgns=frozenset({0xFECA}))
    frames = [_frame(1.0, 0x18FECA00), _frame(2.0, 0x18DADAF9)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 1


def test_pgn_filter_peer_to_peer() -> None:
    # 0x18DADAF9: PF=0xDA < 0xF0 → PDU1, PGN = 0xDA00 (DA=0xDA zeroed)
    can_id = 0x18DADAF9
    pgn = _pgn_from_can_id(can_id)
    assert pgn == 0xDA00

    filt = FrameFilter(pgns=frozenset({0xDA00}))
    frames = [_frame(1.0, 0x18DADAF9), _frame(2.0, 0x18FECA00)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 1


def test_can_id_not_in_filter_but_pgns_none() -> None:
    # can_ids set, frame NOT in can_ids, pgns=None → filtered out
    filt = FrameFilter(can_ids=frozenset({0x18DADAF9}))
    frames = [_frame(1.0, 0x18FECA00)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 0


def test_can_id_not_in_filter_but_pgn_matches() -> None:
    # both can_ids and pgns set; frame NOT in can_ids but PGN IS in pgns → pass
    filt = FrameFilter(can_ids=frozenset({0xDEAD}), pgns=frozenset({0xFECA}))
    frames = [_frame(1.0, 0x18FECA00)]
    result = list(apply(iter(frames), filt))
    assert len(result) == 1


def test_pgn_not_match_but_can_id_matches() -> None:
    # pgns set and pgn NOT in pgns, but can_id IS in can_ids → pass
    filt = FrameFilter(can_ids=frozenset({0x18DADAF9}), pgns=frozenset({0xFECA}))
    frames = [_frame(1.0, 0x18DADAF9)]  # PGN=0xDA00, not in pgns; but can_id matches
    result = list(apply(iter(frames), filt))
    assert len(result) == 1
