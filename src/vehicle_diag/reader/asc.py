"""Vector ASC log format reader (via python-can)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import can

from vehicle_diag.model import CanFrame, Direction


def _direction(msg: can.Message) -> Direction:
    if msg.is_rx is True:
        return Direction.RX
    if msg.is_rx is False:
        return Direction.TX
    return Direction.UNKNOWN


def read(path: Path) -> Iterator[CanFrame]:
    with can.ASCReader(str(path)) as reader:
        for msg in reader:
            if msg.is_error_frame:
                yield CanFrame(
                    timestamp=msg.timestamp,
                    can_id=msg.arbitration_id,
                    data=bytes(msg.data),
                    direction=_direction(msg),
                    is_extended=msg.is_extended_id,
                    is_error=True,
                )
            else:
                yield CanFrame(
                    timestamp=msg.timestamp,
                    can_id=msg.arbitration_id,
                    data=bytes(msg.data),
                    direction=_direction(msg),
                    is_extended=msg.is_extended_id,
                )
