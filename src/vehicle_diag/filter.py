"""Frame filtering."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from vehicle_diag.model import CanFrame, Direction


@dataclass(frozen=True)
class FrameFilter:
    can_ids: frozenset[int] | None = None       # None = all
    pgns: frozenset[int] | None = None          # None = all (J1939 PGN)
    ts_start: float | None = None
    ts_end: float | None = None
    direction: Direction | None = None          # None = all

    def match(self, frame: CanFrame) -> bool:
        if self.ts_start is not None and frame.timestamp < self.ts_start:
            return False
        if self.ts_end is not None and frame.timestamp > self.ts_end:
            return False
        if self.direction is not None and frame.direction != self.direction:
            return False
        if self.can_ids is not None and frame.can_id not in self.can_ids and self.pgns is None:
            return False
        if self.pgns is not None:
            pgn = _pgn_from_can_id(frame.can_id)
            if pgn not in self.pgns and (self.can_ids is None or frame.can_id not in self.can_ids):
                return False
        return True


def apply(frames: Iterator[CanFrame], filt: FrameFilter) -> Iterator[CanFrame]:
    for frame in frames:
        if filt.match(frame):
            yield frame


def _pgn_from_can_id(can_id: int) -> int:
    """Extract J1939 PGN from 29-bit CAN ID."""
    pgn_raw = (can_id >> 8) & 0x3FFFF
    pf = (pgn_raw >> 8) & 0xFF
    if pf < 0xF0:
        # PDU1: DA is in PS byte — zero it out for PGN
        return pgn_raw & 0x3FF00
    return pgn_raw
