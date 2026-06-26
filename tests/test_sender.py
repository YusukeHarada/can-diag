"""Tests for sender.py (frame build / send utilities)."""

from __future__ import annotations

from unittest.mock import MagicMock, call

import can
import pytest

from can_diag.sender import (
    build_isotp_frames,
    build_j1939_can_id,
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


def test_send_isotp_multi_frame() -> None:
    mock_bus = MagicMock(spec=can.BusABC)
    send_isotp(mock_bus, 0x18DADAF9, bytes(20))
    # FF + ceil((20-6)/7) = FF + 2 CF = 3 フレーム
    assert mock_bus.send.call_count == 3


# ---------------------------------------------------------------------------
# recv_response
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
