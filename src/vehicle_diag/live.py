"""Real-time CAN receive loop."""

from __future__ import annotations

import threading
from collections.abc import Callable

import can

from vehicle_diag.model import CanFrame, Direction


def can_msg_to_frame(msg: can.Message) -> CanFrame:
    """Convert a python-can Message to a CanFrame."""
    if msg.is_rx is True:
        direction = Direction.RX
    elif msg.is_rx is False:
        direction = Direction.TX
    else:
        direction = Direction.UNKNOWN
    return CanFrame(
        timestamp=msg.timestamp,
        can_id=msg.arbitration_id,
        data=bytes(msg.data),
        direction=direction,
        is_extended=msg.is_extended_id,
        is_error=msg.is_error_frame,
    )


def receive_loop(
    bus: can.BusABC,
    on_frame: Callable[[CanFrame], None],
    stop_event: threading.Event,
    timeout: float = 1.0,
) -> None:
    """Receive CAN frames until stop_event is set, calling on_frame for each."""
    while not stop_event.is_set():
        msg = bus.recv(timeout=timeout)
        if msg is not None:
            on_frame(can_msg_to_frame(msg))
