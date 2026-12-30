"""Common data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Direction(StrEnum):
    RX = "RX"
    TX = "TX"
    UNKNOWN = "?"


@dataclass(frozen=True)
class CanFrame:
    timestamp: float       # seconds since epoch or relative
    can_id: int            # 29-bit extended or 11-bit standard
    data: bytes
    direction: Direction = Direction.UNKNOWN
    is_extended: bool = True
    is_error: bool = False


@dataclass
class IsoTpMessage:
    """Reassembled ISO 15765-2 message."""
    timestamp: float       # timestamp of FF (or SF)
    src_id: int
    dst_id: int
    payload: bytes         # reassembled UDS payload
    direction: Direction = Direction.UNKNOWN
    frames: list[CanFrame] = field(default_factory=list)
