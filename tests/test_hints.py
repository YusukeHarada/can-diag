"""hints.py のテスト。"""

import errno

import pytest

from vehicle_diag.bus import open_bus
from vehicle_diag.hints import explain


@pytest.mark.parametrize(("exc", "expected"), [
    (ConnectionRefusedError("[WinError 10061]"), "IP アドレスとポート"),
    (ConnectionRefusedError("Activation Request failed with code 0"), "--source-address"),
    (OSError("Diagnostic request rejected with negative acknowledge code: 3"), "--target-address"),
    (OSError(errno.EHOSTUNREACH, "No route to host"), "配線"),
    (TimeoutError("timed out"), "配線"),
    (TimeoutError("ECU failed to respond in time"), "--timeout"),
    (NameError("name 'canGetNumberOfChannels' is not defined"), "ドライバ"),
])
def test_hint_is_added(exc: Exception, expected: str) -> None:
    first, second = explain(exc).split("\n")
    assert first == str(exc)
    assert expected in second


def test_unknown_error_is_unchanged() -> None:
    assert explain(OSError("something else")) == "something else"


def test_open_bus_unifies_errors() -> None:
    with pytest.raises(ConnectionError) as info:
        open_bus("no_such_interface", 0, 500000)
    assert "interface の名前" in explain(info.value)
