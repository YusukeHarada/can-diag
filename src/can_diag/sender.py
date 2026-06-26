"""CAN frame send utilities: raw / ISO-TP (UDS) / J1939."""

from __future__ import annotations

import can


def build_j1939_can_id(priority: int, pgn: int, sa: int) -> int:
    """PGN/SA/優先度から 29-bit J1939 CAN ID を計算する。"""
    return ((priority & 0x07) << 26) | ((pgn & 0x3FFFF) << 8) | (sa & 0xFF)


def build_isotp_frames(data: bytes) -> list[bytes]:
    """UDS ペイロードを ISO-TP CAN フレーム列（8バイト固定）に変換する。

    SF: 7バイト以下。FF+CF: 8バイト以上。
    """
    total = len(data)
    if total <= 7:
        payload = bytes([total]) + data
        return [payload.ljust(8, b"\x00")]

    frames: list[bytes] = []
    # First Frame
    ff = bytes([0x10 | (total >> 8), total & 0xFF]) + data[:6]
    frames.append(ff)
    # Consecutive Frames
    sn = 1
    offset = 6
    while offset < total:
        chunk = data[offset : offset + 7]
        cf = bytes([0x20 | (sn & 0x0F)]) + chunk
        frames.append(cf.ljust(8, b"\x00"))
        sn += 1
        offset += 7
    return frames


def send_raw_frame(
    bus: can.BusABC,
    can_id: int,
    data: bytes,
    is_extended: bool = True,
) -> None:
    """CAN フレームを 1 枚送信する。"""
    msg = can.Message(
        arbitration_id=can_id,
        data=data,
        is_extended_id=is_extended,
    )
    bus.send(msg)


def send_isotp(bus: can.BusABC, can_id: int, data: bytes) -> None:
    """ISO-TP フレーム列を送信する（FC 待ちなし・単純送信）。"""
    for frame in build_isotp_frames(data):
        send_raw_frame(bus, can_id, frame)


def recv_response(bus: can.BusABC, timeout: float) -> can.Message | None:
    """応答フレームを 1 枚受信する。タイムアウト時は None。"""
    return bus.recv(timeout=timeout)
