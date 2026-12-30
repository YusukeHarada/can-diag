"""Tests for sender.py (frame build / send utilities)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import can
import pytest
from pytest import approx as pytest_approx

from vehicle_diag.sender import (
    _stmin_to_seconds,
    build_isotp_frames,
    build_j1939_can_id,
    recv_isotp_response,
    recv_response,
    send_isotp,
    send_raw_frame,
)

# ---------------------------------------------------------------------------
# build_j1939_can_id
# ---------------------------------------------------------------------------

def test_j1939_can_id_basic() -> None:
    # Priority=6, PGN=0xDADA, SA=0xF9 → 0x18DADAF9
    result = build_j1939_can_id(priority=6, pgn=0xDADA, sa=0xF9)
    assert result == 0x18DADAF9


def test_j1939_can_id_broadcast() -> None:
    # Priority=6, PGN=0xFECA, SA=0x00 → 0x18FECA00
    result = build_j1939_can_id(priority=6, pgn=0xFECA, sa=0x00)
    assert result == 0x18FECA00


def test_j1939_can_id_priority_masked() -> None:
    # Priority は 3-bit (0-7) のみ有効
    result = build_j1939_can_id(priority=0xFF, pgn=0x0000, sa=0x00)
    # 0xFF & 0x07 = 7 → 7 << 26 = 0x1C000000
    assert result == 0x1C000000


def test_j1939_can_id_priority_zero() -> None:
    result = build_j1939_can_id(priority=0, pgn=0x0000, sa=0x00)
    assert result == 0x00000000


# ---------------------------------------------------------------------------
# build_isotp_frames: Single Frame (SF)
# ---------------------------------------------------------------------------

def test_isotp_sf_1byte() -> None:
    frames = build_isotp_frames(b"\x3E")
    assert len(frames) == 1
    assert frames[0][0] == 0x01          # PCI: SF, len=1
    assert frames[0][1] == 0x3E
    assert len(frames[0]) == 8           # CAN フレームは 8 バイト固定


def test_isotp_sf_7bytes() -> None:
    data = bytes(range(7))
    frames = build_isotp_frames(data)
    assert len(frames) == 1
    assert frames[0][0] == 0x07
    assert frames[0][1:8] == data
    assert len(frames[0]) == 8


def test_isotp_sf_padding() -> None:
    frames = build_isotp_frames(b"\x22\xF1\x90")
    assert len(frames[0]) == 8
    assert frames[0][4:] == b"\x00\x00\x00\x00"  # 残りはゼロパディング


# ---------------------------------------------------------------------------
# build_isotp_frames: Multi Frame (FF + CF)
# ---------------------------------------------------------------------------

def test_isotp_ff_plus_one_cf() -> None:
    # 8 バイトのペイロード → FF + 1 CF
    data = bytes(range(8))
    frames = build_isotp_frames(data)
    assert len(frames) == 2
    # FF: PCI=0x10, length=8, 最初の 6 バイト
    assert frames[0][0] == 0x10
    assert frames[0][1] == 0x08
    assert frames[0][2:8] == data[:6]
    # CF: PCI=0x21 (SN=1), 残り 2 バイト + パディング
    assert frames[1][0] == 0x21
    assert frames[1][1:3] == data[6:8]
    assert len(frames[1]) == 8


def test_isotp_ff_length_field() -> None:
    # total=256 → FF[0]=0x11, FF[1]=0x00 (12-bit length)
    data = bytes(256)
    frames = build_isotp_frames(data)
    assert frames[0][0] == 0x11
    assert frames[0][1] == 0x00


def test_isotp_sn_wraps_at_16() -> None:
    # CF SN は 4-bit (0-15) でラップアラウンドする
    # FF + 17 CF になるデータ: 6 + 7*17 = 125 バイト
    # frames[16] が 16 番目の CF (SN=16 & 0x0F=0) → PCI=0x20
    data = bytes(6 + 7 * 17)
    frames = build_isotp_frames(data)
    assert frames[16][0] == 0x20   # SN wrap: 16 & 0x0F = 0


def test_isotp_all_frames_8bytes() -> None:
    data = bytes(100)
    for frame in build_isotp_frames(data):
        assert len(frame) == 8


# ---------------------------------------------------------------------------
# _stmin_to_seconds
# ---------------------------------------------------------------------------

def test_stmin_zero() -> None:
    assert _stmin_to_seconds(0x00) == 0.0


def test_stmin_ms_range() -> None:
    # 0x01 = 1ms, 0x7F = 127ms
    assert _stmin_to_seconds(0x01) == 0.001
    assert _stmin_to_seconds(0x7F) == 0.127


def test_stmin_us_range() -> None:
    # 0xF1 = 100μs, 0xF9 = 900μs
    assert _stmin_to_seconds(0xF1) == pytest_approx(0.0001)
    assert _stmin_to_seconds(0xF9) == pytest_approx(0.0009)


def test_stmin_reserved_returns_zero() -> None:
    # 0x80-0xF0 は予約済み → 0.0 を返す
    assert _stmin_to_seconds(0x80) == 0.0
    assert _stmin_to_seconds(0xF0) == 0.0
    assert _stmin_to_seconds(0xFA) == 0.0


# ---------------------------------------------------------------------------
# send_raw_frame
# ---------------------------------------------------------------------------

def test_send_raw_frame_extended() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    send_raw_frame(mock_bus, 0x18FF0001, b"\x01\x02\x03")
    mock_bus.send.assert_called_once()
    msg: can.Message = mock_bus.send.call_args[0][0]
    assert msg.arbitration_id == 0x18FF0001
    assert bytes(msg.data) == b"\x01\x02\x03"
    assert msg.is_extended_id is True


def test_send_raw_frame_standard() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    send_raw_frame(mock_bus, 0x123, b"\xAA", is_extended=False)
    msg: can.Message = mock_bus.send.call_args[0][0]
    assert msg.is_extended_id is False


# ---------------------------------------------------------------------------
# send_isotp
# ---------------------------------------------------------------------------

def test_send_isotp_single_frame() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    send_isotp(mock_bus, 0x18DADAF9, b"\x22\xF1\x90")
    assert mock_bus.send.call_count == 1


def _make_fc(fs: int = 0, block_size: int = 0, stmin: int = 0) -> can.Message:
    """Flow Control フレームを生成するヘルパー。"""
    return can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x30 | fs, block_size, stmin, 0, 0, 0, 0, 0]),
        is_extended_id=True,
    )


def test_send_isotp_multi_frame_cts() -> None:
    """FC CTS(fs=0) を受信して FF+2CF 合計 3 フレーム送信できること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_fc(fs=0, block_size=0, stmin=0)
    send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    # FF + 2 CF = 3 send 呼び出し
    assert mock_bus.send.call_count == 3


def test_send_isotp_multi_frame_fc_timeout() -> None:
    """FC 受信タイムアウト時に TimeoutError を送出すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = None
    with pytest.raises(TimeoutError):
        send_isotp(mock_bus, 0x18DADAF9, bytes(20), fc_timeout=0.1)


def test_send_isotp_multi_frame_fc_overflow() -> None:
    """FC Overflow(fs=2) 受信時に ValueError を送出すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_fc(fs=2)
    with pytest.raises(ValueError, match="Overflow"):
        send_isotp(mock_bus, 0x18DADAF9, bytes(20))


def test_send_isotp_multi_frame_fc_wait_then_cts() -> None:
    """FC Wait(fs=1) の後に CTS を受信してフレームを送信すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.side_effect = [
        _make_fc(fs=1),        # Wait
        _make_fc(fs=0),        # CTS
    ]
    send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    assert mock_bus.send.call_count == 3


def test_send_isotp_multi_frame_fc_wait_timeout() -> None:
    """FC Wait 後の再受信でタイムアウトした場合に TimeoutError を送出すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.side_effect = [_make_fc(fs=1), None]
    with pytest.raises(TimeoutError):
        send_isotp(mock_bus, 0x18DADAF9, bytes(20))


def test_send_isotp_multi_frame_invalid_pci() -> None:
    """FC 以外の PCI を受信した場合に ValueError を送出すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    bad_fc = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x10, 0x00, 0x00, 0, 0, 0, 0, 0]),  # FF PCI
        is_extended_id=True,
    )
    mock_bus.recv.return_value = bad_fc
    with pytest.raises(ValueError, match="Flow Control"):
        send_isotp(mock_bus, 0x18DADAF9, bytes(20))


def test_send_isotp_block_size_limits_cf() -> None:
    """BlockSize=1 のとき CF を 1 枚送るごとに FC を待つこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    # 2 CF → FC を 2 回受信
    mock_bus.recv.side_effect = [
        _make_fc(fs=0, block_size=1),
        _make_fc(fs=0, block_size=1),
    ]
    send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    assert mock_bus.recv.call_count == 2
    assert mock_bus.send.call_count == 3  # FF + CF1 + CF2


def test_send_isotp_stmin_respected() -> None:
    """STmin > 0 のとき time.sleep が呼ばれること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_fc(fs=0, block_size=0, stmin=0x0A)  # 10ms
    with patch("vehicle_diag.sender.time.sleep") as mock_sleep:
        send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    assert mock_sleep.call_count == 2  # CF 2 枚分


# ---------------------------------------------------------------------------
# recv_isotp_response
# ---------------------------------------------------------------------------

def _make_sf(data: bytes, arb_id: int = 0x18DAF9DA) -> can.Message:
    payload = bytes([len(data)]) + data
    return can.Message(
        arbitration_id=arb_id,
        data=payload.ljust(8, b"\x00"),
        is_extended_id=True,
    )


def test_recv_isotp_response_single_frame() -> None:
    """Single Frame 応答を受信して再組立てした Message を返すこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_sf(b"\x62\xF1\x90\x31\x32\x33")
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is not None
    assert bytes(result.data) == b"\x62\xF1\x90\x31\x32\x33"


def test_recv_isotp_response_timeout_returns_none() -> None:
    """受信タイムアウト時に None を返すこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = None
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9, timeout=0.1)
    assert result is None


def test_recv_isotp_response_multi_frame() -> None:
    """FF+CF を受信して結合した Message を返すこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    payload = bytes(range(13))  # 13 バイト → FF(6) + CF(7)
    total = len(payload)
    ff = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x10 | (total >> 8), total & 0xFF]) + payload[:6],
        is_extended_id=True,
    )
    cf = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x21]) + payload[6:],
        is_extended_id=True,
    )
    mock_bus.recv.side_effect = [ff, cf]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is not None
    assert bytes(result.data) == payload
    # FC フレームを送信していること
    fc_call = mock_bus.send.call_args[0][0]
    assert fc_call.data[0] == 0x30  # ContinueToSend


def test_recv_isotp_response_cf_timeout_returns_none() -> None:
    """FF 受信後に CF がタイムアウトした場合 None を返すこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    payload = bytes(13)
    ff = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x10, 13]) + payload[:6],
        is_extended_id=True,
    )
    mock_bus.recv.side_effect = [ff, None]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is None


def test_recv_isotp_response_wrong_sn_returns_none() -> None:
    """CF のシーケンス番号が不一致の場合 None を返すこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    payload = bytes(13)
    ff = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x10, 13]) + payload[:6],
        is_extended_id=True,
    )
    bad_cf = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x22]) + payload[6:],  # SN=2 (expected=1)
        is_extended_id=True,
    )
    mock_bus.recv.side_effect = [ff, bad_cf]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is None


def test_recv_isotp_response_skips_flow_control() -> None:
    """応答の先頭になり得ないフレーム (FC) は読み飛ばすこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    fc_msg = can.Message(
        arbitration_id=0x18DAF9DA, data=bytes([0x30, 0, 0]), is_extended_id=True
    )
    mock_bus.recv.side_effect = [fc_msg, _make_sf(b"\x50\x03")]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is not None
    assert bytes(result.data) == b"\x50\x03"


def test_recv_isotp_response_skips_unrelated_ids() -> None:
    """応答以外の CAN ID・エラーフレーム・空フレームを応答とみなさないこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    error = _make_sf(b"\x50\x01")
    error.is_error_frame = True
    mock_bus.recv.side_effect = [
        _make_sf(b"\x50\x02", arb_id=0x18FEF100),
        error,
        can.Message(arbitration_id=0x18DAF9DA, is_extended_id=True),
        _make_sf(b"\x50\x03"),
    ]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is not None
    assert bytes(result.data) == b"\x50\x03"


def test_recv_isotp_response_times_out_on_busy_bus() -> None:
    """無関係なフレームが流れ続けてもタイムアウトすること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_sf(b"\x50\x03", arb_id=0x18FEF100)
    assert recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9, timeout=0.02) is None


def test_recv_isotp_response_explicit_response_id() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.side_effect = [
        _make_sf(b"\x50\x01", arb_id=0x111),
        _make_sf(b"\x50\x03", arb_id=0x222),
    ]
    result = recv_isotp_response(mock_bus, fc_can_id=0x100, response_id=0x222)
    assert result is not None
    assert result.arbitration_id == 0x222


def test_recv_isotp_response_ignores_cf_from_other_ecu() -> None:
    """機能アドレス要求で複数 ECU が応答しても混ざらず、FC は物理アドレスへ送ること。"""
    mock_bus = MagicMock(spec=can.BusABC)

    def msg(arb_id: int, data: bytes) -> can.Message:
        return can.Message(arbitration_id=arb_id, data=data, is_extended_id=True)

    mock_bus.recv.side_effect = [
        msg(0x18DAF110, bytes([0x10, 8]) + b"ABCDEF"),
        msg(0x18DAF120, bytes([0x21]) + b"xxxxxxx"),
        msg(0x18DAF110, bytes([0x21]) + b"GH"),
    ]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DB33F1)
    assert result is not None
    assert bytes(result.data) == b"ABCDEFGH"
    assert mock_bus.send.call_args[0][0].arbitration_id == 0x18DA10F1


def test_send_isotp_ignores_frames_from_other_ids_while_waiting_fc() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.side_effect = [
        _make_sf(b"\x01", arb_id=0x18FEF100),
        can.Message(arbitration_id=0x18DAF9DA, data=bytes([0x30, 0, 0]), is_extended_id=True),
    ]
    send_isotp(mock_bus, 0x18DADAF9, bytes(8))
    assert mock_bus.send.call_count == 2  # FF + CF


def test_recv_isotp_response_cf_skips_non_cf() -> None:
    """FF 受信後に non-CF フレームが混入しても無視して CF を収集すること。"""
    mock_bus = MagicMock(spec=can.BusABC)
    payload = bytes(13)
    ff = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x10, 13]) + payload[:6],
        is_extended_id=True,
    )
    noise = can.Message(
        arbitration_id=0x100,
        data=bytes([0x00, 0x00, 0, 0, 0, 0, 0, 0]),  # SF PCI → not CF (0x0X)
        is_extended_id=False,
    )
    cf = can.Message(
        arbitration_id=0x18DAF9DA,
        data=bytes([0x21]) + payload[6:],
        is_extended_id=True,
    )
    mock_bus.recv.side_effect = [ff, noise, cf]
    result = recv_isotp_response(mock_bus, fc_can_id=0x18DADAF9)
    assert result is not None
    assert bytes(result.data) == payload


# ---------------------------------------------------------------------------
# recv_response (後方互換・非推奨)
# ---------------------------------------------------------------------------

def test_recv_response_returns_message() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    mock_msg = MagicMock(spec=can.Message)
    mock_bus.recv.return_value = mock_msg
    result = recv_response(mock_bus, timeout=2.0)
    assert result is mock_msg
    mock_bus.recv.assert_called_once_with(timeout=2.0)


def test_recv_response_timeout_returns_none() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = None
    result = recv_response(mock_bus, timeout=0.5)
    assert result is None


def test_send_isotp_keeps_waiting_on_repeated_fc_wait() -> None:
    """FC(Wait) が続いても CTS を受け取るまで CF を送らないこと。"""
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.side_effect = [_make_fc(fs=1), _make_fc(fs=1), _make_fc(fs=0)]
    send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    assert mock_bus.recv.call_count == 3
    assert mock_bus.send.call_count == 3


def test_send_isotp_gives_up_on_endless_fc_wait() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_fc(fs=1)
    with pytest.raises(TimeoutError, match="Wait"):
        send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    assert mock_bus.send.call_count == 1  # FF のみ


def test_send_isotp_invalid_flow_status() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    mock_bus.recv.return_value = _make_fc(fs=3)
    with pytest.raises(ValueError, match="Flow Status"):
        send_isotp(mock_bus, 0x18DADAF9, bytes(20))


def test_isotp_length_limit() -> None:
    assert build_isotp_frames(bytes(4095))[0][:2] == b"\x1f\xff"
    with pytest.raises(ValueError, match="4095"):
        build_isotp_frames(bytes(4096))
