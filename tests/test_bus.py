"""Tests for bus.py (CAN bus factory)."""

from __future__ import annotations

import can

from vehicle_diag.bus import _normalize_channel, open_bus


def test_open_bus_virtual_returns_bus() -> None:
    """virtual インターフェースでバスが生成できること。"""
    bus = open_bus("virtual", "test_open_bus", 500000)
    assert isinstance(bus, can.BusABC)
    bus.shutdown()


def test_open_bus_as_context_manager() -> None:
    """with 文でバスを開いて正常に閉じられること。"""
    with open_bus("virtual", "test_ctx", 500000) as bus:
        assert isinstance(bus, can.BusABC)


def test_open_bus_channel_int_converted_to_str() -> None:
    """channel が整数でも文字列に変換されてバスが開けること。"""
    bus = open_bus("virtual", 0, 500000)
    assert isinstance(bus, can.BusABC)
    bus.shutdown()


# ---------------------------------------------------------------------------
# _normalize_channel
# ---------------------------------------------------------------------------

def test_normalize_channel_kvaser_str_to_int() -> None:
    """kvaser は文字列 channel を int に変換すること。"""
    result = _normalize_channel("kvaser", "0")
    assert result == 0
    assert isinstance(result, int)


def test_normalize_channel_virtual_str_to_int() -> None:
    """virtual は文字列 channel を int に変換すること。"""
    result = _normalize_channel("virtual", "1")
    assert result == 1
    assert isinstance(result, int)


def test_normalize_channel_kvaser_int_stays_int() -> None:
    """kvaser は既に int の channel はそのまま返すこと。"""
    result = _normalize_channel("kvaser", 2)
    assert result == 2
    assert isinstance(result, int)


def test_normalize_channel_kvaser_non_numeric_stays_as_is() -> None:
    """kvaser で数値変換できない channel はそのまま返すこと。"""
    result = _normalize_channel("kvaser", "PCAN_USBBUS1")
    assert result == "PCAN_USBBUS1"


def test_normalize_channel_pcan_str_stays_str() -> None:
    """pcan は文字列 channel をそのまま返すこと。"""
    result = _normalize_channel("pcan", "PCAN_USBBUS1")
    assert result == "PCAN_USBBUS1"
    assert isinstance(result, str)


def test_normalize_channel_socketcan_str_stays_str() -> None:
    """socketcan は文字列 channel をそのまま返すこと。"""
    result = _normalize_channel("socketcan", "can0")
    assert result == "can0"
    assert isinstance(result, str)


def test_normalize_channel_pcan_int_converted_to_str() -> None:
    """pcan で int channel が渡された場合は文字列に変換すること。"""
    result = _normalize_channel("pcan", 0)
    assert result == "0"
    assert isinstance(result, str)


def test_normalize_channel_case_insensitive() -> None:
    """interface 名の大文字小文字を区別しないこと。"""
    result = _normalize_channel("Kvaser", "0")
    assert result == 0
    assert isinstance(result, int)


def test_normalize_channel_usb2can_to_int() -> None:
    result = _normalize_channel("usb2can", "3")
    assert result == 3


def test_normalize_channel_neovi_to_int() -> None:
    result = _normalize_channel("neovi", "0")
    assert result == 0
