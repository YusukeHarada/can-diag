"""Tests for bus.py (CAN bus factory)."""

from __future__ import annotations

import can

from can_diag.bus import open_bus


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
