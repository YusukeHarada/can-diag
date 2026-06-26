"""python-can Bus factory."""

from __future__ import annotations

import can


def open_bus(interface: str, channel: str | int, bitrate: int) -> can.BusABC:
    """Open a CAN bus connection.

    Use interface="virtual" for hardware-free development and testing.
    """
    return can.Bus(interface=interface, channel=str(channel), bitrate=bitrate)
