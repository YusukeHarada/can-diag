"""Vector 製の機器への接続設定のテスト。実機がないため、python-can に渡す値を確認する。"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from can.interfaces.vector import VectorBus
from click.testing import CliRunner

from vehicle_diag.bus import open_bus
from vehicle_diag.cli import main
from vehicle_diag.hints import explain

SEND = ["send", "raw", "--id", "123", "01"]


def bus_kwargs(args: list[str]) -> dict[str, object]:
    bus = MagicMock()
    bus.__enter__.return_value = bus
    with patch("vehicle_diag.bus.can.Bus", return_value=bus) as factory:
        result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    return dict(factory.call_args.kwargs)


def test_options() -> None:
    base = [*SEND, "--interface", "vector", "--channel", "1"]
    common = {"interface": "vector", "channel": "1", "bitrate": 500000}
    assert bus_kwargs(base) == common
    assert bus_kwargs([*base, "--serial", "12345"]) == common | {"serial": 12345}
    assert bus_kwargs([*base, "--app-name", "MyApp"]) == common | {"app_name": "MyApp"}


def test_config_file(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text("{interface: vector, serial: 12345, app_name: MyApp}", encoding="utf-8")
    kwargs = bus_kwargs([*SEND, "--config", str(path), "--serial", "99"])
    assert (kwargs["serial"], kwargs["app_name"]) == (99, "MyApp")


def test_python_can_accepts_the_options() -> None:
    with patch.object(VectorBus, "__init__", return_value=None) as init:
        open_bus("vector", "0", 500000, serial=12345)
    assert init.call_args.kwargs["serial"] == 12345


def test_other_interfaces_reject_vector_options() -> None:
    with pytest.raises(ValueError, match="serial は interface が vector"):
        open_bus("pcan", "PCAN_USBBUS1", 500000, serial=1)


@pytest.mark.parametrize(("message", "expected"), [
    ("Vector HW Config: Channel '0' of application 'CANalyzer' is not assigned to any interface",
     "--serial"),
    ("No interface with serial 1 found.", "USB"),
    ("Channel 5 not found on interface with serial 1.", "CAN 1 は 0"),
    ("The Vector API has not been loaded", "XL Driver Library"),
])
def test_hints(message: str, expected: str) -> None:
    assert expected in explain(ConnectionError(message))
