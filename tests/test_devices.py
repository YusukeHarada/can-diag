"""CAN 機器の検索のテスト。python-can の検索結果を差し替えて確かめる。"""

import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from click.testing import CliRunner, Result

from vehicle_diag.cli import main
from vehicle_diag.devices import Device

FOUND: dict[str, list[dict[str, Any]]] = {
    "vector": [
        {"channel": i, "serial": 12345,
         "vector_channel_config": SimpleNamespace(name=f"VN1610 Channel {i + 1}")}
        for i in range(2)
    ],
    "pcan": [{"channel": "PCAN_USBBUS1", "device_name": "PCAN-USB"}],
    "kvaser": [{"channel": 0, "serial": 77, "device_name": "Kvaser Leaf"}],
    "socketcan": [{"channel": "can0"}],
}


def devices(found: dict[str, list[dict[str, Any]]], platform: str = "linux") -> Result:
    def detect(interface: str) -> list[dict[str, Any]]:
        if interface not in found:
            logging.getLogger("can.test").warning("%s なし", "driver")
            raise RuntimeError("ドライバの不具合")
        return found[interface]

    with patch("can.detect_available_configs", detect), patch("sys.platform", platform):
        return CliRunner().invoke(main, ["devices"])


def test_list() -> None:
    result = devices(FOUND)
    assert result.exit_code == 0
    lines = [line.split() for line in result.output.splitlines()]
    assert ["vector", "1", "12345", "VN1610", "Channel", "2"] in lines
    assert ["pcan", "PCAN_USBBUS1", "-", "PCAN-USB"] in lines
    assert ["kvaser", "0", "77", "Kvaser", "Leaf"] in lines
    assert ["socketcan", "can0", "-"] in lines
    assert "live --interface vector --serial 12345 --channel 0 --bitrate 500000" in result.output


def test_serial_option_is_only_for_vector() -> None:
    result = devices({**FOUND, "vector": [], "pcan": []})
    assert "live --interface kvaser --channel 0 " in result.output


def test_failure_of_one_interface_does_not_hide_others() -> None:
    result = devices({"pcan": FOUND["pcan"], "vector": []}, platform="win32")
    assert result.exit_code == 0
    assert "kvaser の機器を調べられません: ドライバの不具合" in result.output
    assert "PCAN_USBBUS1" in result.output
    assert "driver なし" not in result.output
    assert "socketcan" not in result.output  # Linux 以外では調べない


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_nothing_found(platform: str) -> None:
    result = devices({name: [] for name in FOUND}, platform)
    assert result.exit_code == 1
    assert "見つかりません" in result.output
    assert "確認:" in result.output


def test_reason_is_shown_when_nothing_found() -> None:
    result = devices({})
    assert "詳細: vector の機器を調べられません: ドライバの不具合" in result.output
    assert "詳細: driver なし" in result.output
    assert not logging.getLogger("can").handlers


def test_describe() -> None:
    assert Device("socketcan", "can0").describe() == "socketcan  can0"
    assert Device("vector", "0", 12, "VN1610").describe() == "vector  0  VN1610  シリアル番号 12"
