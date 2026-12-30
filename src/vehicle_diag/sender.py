"""CAN frame send utilities: raw / ISO-TP (UDS) / J1939."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator

import can

from vehicle_diag.addressing import IdFilter, flow_control_id, response_filter
from vehicle_diag.uds.definitions import is_response_pending
from vehicle_diag.uds.service import DEFAULT_PENDING_TIMEOUT

_ISOTP_MAX_LENGTH = 0xFFF
_MAX_FC_WAITS = 10  # 連続して受け入れる FC(Wait) の回数 (N_WFTmax)
_CF_TIMEOUT = 1.0  # 次の CF を待つ時間 [s] (N_Cr)


def build_j1939_can_id(priority: int, pgn: int, sa: int) -> int:
    """PGN/SA/優先度から 29-bit J1939 CAN ID を計算する。"""
    return ((priority & 0x07) << 26) | ((pgn & 0x3FFFF) << 8) | (sa & 0xFF)


def build_isotp_frames(data: bytes) -> list[bytes]:
    """UDS ペイロードを ISO-TP CAN フレーム列（8バイト固定）に変換する。

    SF: 7バイト以下。FF+CF: 8バイト以上。
    """
    total = len(data)
    if total > _ISOTP_MAX_LENGTH:
        raise ValueError(f"ISO-TP で送信できるのは {_ISOTP_MAX_LENGTH} バイトまでです: {total}")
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


def _recv_matching(
    bus: can.BusABC,
    timeout: float,
    id_filter: IdFilter | None,
    accept: Callable[[can.Message], bool] = lambda _msg: True,
    *,
    is_extended: bool = True,
) -> can.Message | None:
    """条件に合うフレームを待つ。無関係なフレームが流れ続けても timeout 秒で打ち切る。"""
    deadline = time.monotonic() + timeout
    while True:
        remaining = max(0.0, deadline - time.monotonic())
        msg = bus.recv(timeout=remaining)
        if msg is None:
            return None
        if (
            not msg.is_error_frame
            and msg.data
            and msg.is_extended_id == is_extended
            and (id_filter is None or id_filter.match(msg.arbitration_id))
            and accept(msg)
        ):
            return msg
        if remaining == 0.0:
            return None


def send_isotp(
    bus: can.BusABC,
    can_id: int,
    data: bytes,
    fc_timeout: float = 2.0,
    response_id: int | None = None,
    is_extended: bool = True,
) -> None:
    """ISO-TP フレーム列を送信する。

    マルチフレーム送信時は ECU からの Flow Control (FC) を待ち、
    BlockSize / STmin を守って Consecutive Frame を送出する。
    FC の送信元 ID は response_id、省略時は can_id から導出した ID で確認する。
    """
    frames = build_isotp_frames(data)

    if len(frames) == 1:
        send_raw_frame(bus, can_id, frames[0], is_extended)
        return

    # --- マルチフレーム送信 ---
    send_raw_frame(bus, can_id, frames[0], is_extended)  # First Frame

    fc_filter = response_filter(can_id, response_id)
    cf_frames = frames[1:]
    cf_idx = 0

    waits = 0
    while cf_idx < len(cf_frames):
        # Flow Control を待つ
        fc = _recv_matching(
            bus, fc_timeout, fc_filter, lambda m: len(m.data) >= 3, is_extended=is_extended
        )
        if fc is None:
            raise TimeoutError("ISO-TP Flow Control フレームの受信タイムアウト")

        if fc.data[0] & 0xF0 != 0x30:
            raise ValueError(
                f"Flow Control フレームを期待しましたが PCI={fc.data[0]:02X} を受信しました"
            )

        fs = fc.data[0] & 0x0F   # Flow Status: 0=CTS, 1=Wait, 2=Overflow
        if fs == 1:
            waits += 1
            if waits > _MAX_FC_WAITS:
                raise TimeoutError("ISO-TP Flow Control の Wait が続いたため中断しました")
            continue
        if fs == 2:
            raise ValueError("ECU が ISO-TP Overflow を返しました")
        if fs != 0:
            raise ValueError(f"ISO-TP Flow Status が不正です: {fs}")
        waits = 0

        block_size = fc.data[1]           # 0=全フレーム送信, N=N枚ごとに FC 待ち
        stmin_s = _stmin_to_seconds(fc.data[2])

        # BlockSize 分の CF を送信
        sent_in_block = 0
        while cf_idx < len(cf_frames):
            if stmin_s > 0:
                time.sleep(stmin_s)
            send_raw_frame(bus, can_id, cf_frames[cf_idx], is_extended)
            cf_idx += 1
            sent_in_block += 1
            if block_size > 0 and sent_in_block >= block_size:
                break  # 次の FC を待つためにループを抜ける


def recv_isotp_response(
    bus: can.BusABC,
    fc_can_id: int,
    timeout: float = 2.0,
    is_extended: bool = True,
    response_id: int | None = None,
) -> can.Message | None:
    """ISO-TP 応答を受信して再組立てした can.Message を返す。

    Single Frame は即返す。First Frame の場合は Flow Control を送信して
    全 Consecutive Frame を受信・再組立てしてから返す。
    応答以外の CAN ID のフレームと、応答の先頭になり得ないフレームは読み飛ばす。

    Args:
        bus:        CAN バス
        fc_can_id:  Flow Control 送信先 CAN ID（通常はリクエスト送信元 ID と同じ）
        timeout:    応答の最初のフレームを待つ時間 [s]
        is_extended: 29-bit ID で通信するか（False なら 11-bit）
        response_id: 応答の CAN ID。省略時は fc_can_id から導出し、
                     導出できない場合は CAN ID を確認しない
    """
    msg = _recv_matching(
        bus,
        timeout,
        response_filter(fc_can_id, response_id),
        # SF / FF。FF は必ず 8 バイト
        lambda m: m.data[0] & 0xF0 == 0x00 or (m.data[0] & 0xF0 == 0x10 and len(m.data) == 8),
        is_extended=is_extended,
    )
    if msg is None:
        return None

    if (msg.data[0] & 0xF0) == 0x00:
        # Single Frame
        length = msg.data[0] & 0x0F
        return _with_payload(msg, bytes(msg.data[1 : 1 + length]))

    # First Frame — FC を送信して CF を収集
    total_len = ((msg.data[0] & 0x0F) << 8) | msg.data[1]
    buf = bytearray(msg.data[2:8])

    # Flow Control: ContinueToSend, BlockSize=0, STmin=0
    fc_frame = can.Message(
        arbitration_id=flow_control_id(fc_can_id, msg.arbitration_id),
        data=bytes([0x30, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]),
        is_extended_id=is_extended,
    )
    bus.send(fc_frame)

    sender = IdFilter(msg.arbitration_id)
    sn_expected = 1
    while len(buf) < total_len:
        cf = _recv_matching(
            bus, _CF_TIMEOUT, sender, lambda m: (m.data[0] & 0xF0) == 0x20, is_extended=is_extended
        )
        if cf is None:
            return None  # タイムアウト
        if (cf.data[0] & 0x0F) != (sn_expected & 0x0F):
            return None  # シーケンス番号不一致
        buf.extend(cf.data[1:])
        sn_expected += 1

    return _with_payload(msg, bytes(buf[:total_len]))


def recv_uds_responses(
    bus: can.BusABC,
    request_id: int,
    timeout: float,
    is_extended: bool = True,
    response_id: int | None = None,
) -> Iterator[can.Message]:
    """UDS の応答を順に返す。応答保留 (NRC 0x78) も返し、最終応答まで続ける。

    最後まで受け取れなければ TimeoutError。
    """
    while True:
        msg = recv_isotp_response(bus, request_id, timeout, is_extended, response_id)
        if msg is None:
            raise TimeoutError(f"タイムアウト ({timeout}s): 応答なし")
        yield msg
        if not is_response_pending(bytes(msg.data)):
            return
        timeout = max(timeout, DEFAULT_PENDING_TIMEOUT)


def _with_payload(msg: can.Message, payload: bytes) -> can.Message:
    """msg の ID・時刻・方向を引き継ぎ、データを UDS ペイロードに置き換える。"""
    return can.Message(
        timestamp=msg.timestamp,
        arbitration_id=msg.arbitration_id,
        data=payload,
        is_extended_id=msg.is_extended_id,
        is_rx=msg.is_rx,
    )


def recv_response(bus: can.BusABC, timeout: float) -> can.Message | None:
    """応答フレームを 1 枚受信する（後方互換用・非推奨）。

    実 ECU との UDS 通信には recv_isotp_response を使用すること。
    """
    return bus.recv(timeout=timeout)
