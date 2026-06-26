"""CAN frame send utilities: raw / ISO-TP (UDS) / J1939."""

from __future__ import annotations

import time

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


def _stmin_to_seconds(stmin: int) -> float:
    """ISO-TP STmin バイト値を秒に変換する。"""
    if stmin <= 0x7F:
        return stmin / 1000.0
    if 0xF1 <= stmin <= 0xF9:
        return (stmin - 0xF0) * 0.0001  # 100–900 μs
    return 0.0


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


def send_isotp(
    bus: can.BusABC,
    can_id: int,
    data: bytes,
    fc_timeout: float = 2.0,
) -> None:
    """ISO-TP フレーム列を送信する。

    マルチフレーム送信時は ECU からの Flow Control (FC) を待ち、
    BlockSize / STmin を守って Consecutive Frame を送出する。
    """
    frames = build_isotp_frames(data)

    if len(frames) == 1:
        send_raw_frame(bus, can_id, frames[0])
        return

    # --- マルチフレーム送信 ---
    send_raw_frame(bus, can_id, frames[0])  # First Frame

    cf_frames = frames[1:]
    cf_idx = 0

    while cf_idx < len(cf_frames):
        # Flow Control を待つ
        fc = bus.recv(timeout=fc_timeout)
        if fc is None:
            raise TimeoutError("ISO-TP Flow Control フレームの受信タイムアウト")

        pci_nibble = fc.data[0] & 0xF0
        if pci_nibble != 0x30:
            raise ValueError(
                f"Flow Control フレームを期待しましたが PCI={fc.data[0]:02X} を受信しました"
            )

        fs = fc.data[0] & 0x0F   # Flow Status: 0=CTS, 1=Wait, 2=Overflow
        if fs == 1:
            # Wait: FC を再受信
            fc = bus.recv(timeout=fc_timeout)
            if fc is None:
                raise TimeoutError("ISO-TP Flow Control (Wait 後) の受信タイムアウト")
            fs = fc.data[0] & 0x0F
        if fs == 2:
            raise ValueError("ECU が ISO-TP Overflow を返しました")

        block_size = fc.data[1]           # 0=全フレーム送信, N=N枚ごとに FC 待ち
        stmin_s = _stmin_to_seconds(fc.data[2])

        # BlockSize 分の CF を送信
        sent_in_block = 0
        while cf_idx < len(cf_frames):
            if stmin_s > 0:
                time.sleep(stmin_s)
            send_raw_frame(bus, can_id, cf_frames[cf_idx])
            cf_idx += 1
            sent_in_block += 1
            if block_size > 0 and sent_in_block >= block_size:
                break  # 次の FC を待つためにループを抜ける


def recv_isotp_response(
    bus: can.BusABC,
    fc_can_id: int,
    timeout: float = 2.0,
    is_extended: bool = True,
) -> can.Message | None:
    """ISO-TP 応答を受信して再組立てした can.Message を返す。

    Single Frame は即返す。First Frame の場合は Flow Control を送信して
    全 Consecutive Frame を受信・再組立てしてから返す。

    Args:
        bus:        CAN バス
        fc_can_id:  Flow Control 送信先 CAN ID（通常はリクエスト送信元 ID と同じ）
        timeout:    1フレームあたりの受信タイムアウト [s]
        is_extended: FC フレームを拡張フレームとして送信するか
    """
    msg = bus.recv(timeout=timeout)
    if msg is None:
        return None

    pci_type = (msg.data[0] & 0xF0)

    if pci_type == 0x00:
        # Single Frame
        length = msg.data[0] & 0x0F
        return can.Message(
            arbitration_id=msg.arbitration_id,
            data=bytes(msg.data[1 : 1 + length]),
            is_extended_id=msg.is_extended_id,
        )

    if pci_type == 0x10:
        # First Frame — FC を送信して CF を収集
        total_len = ((msg.data[0] & 0x0F) << 8) | msg.data[1]
        buf = bytearray(msg.data[2:8])

        # Flow Control: ContinueToSend, BlockSize=0, STmin=0
        fc_frame = can.Message(
            arbitration_id=fc_can_id,
            data=bytes([0x30, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]),
            is_extended_id=is_extended,
        )
        bus.send(fc_frame)

        sn_expected = 1
        while len(buf) < total_len:
            cf = bus.recv(timeout=timeout)
            if cf is None:
                return None  # タイムアウト
            if (cf.data[0] & 0xF0) != 0x20:
                continue  # CF 以外のフレームは読み飛ばす
            sn = cf.data[0] & 0x0F
            if sn != (sn_expected & 0x0F):
                return None  # シーケンス番号不一致
            buf.extend(cf.data[1:])
            sn_expected += 1

        return can.Message(
            arbitration_id=msg.arbitration_id,
            data=bytes(buf[:total_len]),
            is_extended_id=msg.is_extended_id,
        )

    # SF/FF 以外（FC 等）はそのまま返す
    return msg


def recv_response(bus: can.BusABC, timeout: float) -> can.Message | None:
    """応答フレームを 1 枚受信する（後方互換用・非推奨）。

    実 ECU との UDS 通信には recv_isotp_response を使用すること。
    """
    return bus.recv(timeout=timeout)
