"""CAN (ISO-TP) での診断のテスト。仮想バスでシミュレータと通信する。"""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import can
import pytest
from click.testing import CliRunner, Result

from vehicle_diag.bus import open_bus
from vehicle_diag.cli import main
from vehicle_diag.config import BusConfig
from vehicle_diag.simulator import CanSimulator
from vehicle_diag.transport.can import CanTransport
from vehicle_diag.uds.service import DiagnosticService

CHANNEL = "77"
VIN = b"SIMVIN00000000001"


@contextmanager
def running_simulator(
    request_id: int, response_id: int | None = None, pending: int = 0
) -> Iterator[CanSimulator]:
    with open_bus("virtual", CHANNEL, 500000) as bus:
        sim = CanSimulator(bus, request_id, response_id, pending=pending)
        thread = threading.Thread(target=sim.serve_forever)
        thread.start()
        try:
            yield sim
        finally:
            sim.stop()
            thread.join()


def invoke(*args: str) -> Result:
    return CliRunner().invoke(main, ["diag", "--channel", CHANNEL, *args])


@pytest.mark.parametrize(
    ("request_id", "response_id"),
    [(0x18DA10F1, None), (0x7E0, None), (0x700, 0x708)],
    ids=["29bit", "11bit", "explicit"],
)
def test_multi_frame_read(request_id: int, response_id: int | None) -> None:
    extra = [] if response_id is None else ["--response-id", f"{response_id:X}"]
    with running_simulator(request_id, response_id, pending=1):
        result = invoke("--id", f"{request_id:X}", *extra, "rdbi", "F190")
    assert result.exit_code == 0, result.output
    assert VIN.hex(" ").upper() in result.output


def test_multi_frame_write_and_negative_response() -> None:
    with running_simulator(0x7E0) as sim:
        assert invoke("--id", "7E0", "wdbi", "F190", "--data", "41" * 30).exit_code == 0
        assert sim.ecu.dids[0xF190] == b"A" * 30
        assert invoke("--id", "7E0", "rdbi", "9999").exit_code == 2
        assert invoke("--id", "7E0", "tester-present", "--suppress").exit_code == 0


def test_no_response_exits_1() -> None:
    result = invoke("--id", "7E0", "--timeout", "0.05", "rdbi", "F190")
    assert result.exit_code == 1
    assert "応答がありません" in result.output


@pytest.mark.parametrize(
    "args",
    [[], ["--ip", "127.0.0.1", "--id", "7E0"], ["--id", "123"], ["--id", "FFFFFFFF"]],
    ids=["none", "both", "unknown-response-id", "out-of-range"],
)
def test_bad_target_exits_1(args: list[str]) -> None:
    assert invoke(*args, "rdbi", "F190").exit_code == 1


def test_connect_failures_are_connection_errors() -> None:
    for error in (can.CanInitializationError("x"), ImportError("x")):
        with (
            patch("vehicle_diag.transport.can.open_bus", side_effect=error),
            pytest.raises(ConnectionError),
        ):
            CanTransport(BusConfig(), 0x7E0).connect()


def test_bus_failures_are_connection_errors() -> None:
    bus = MagicMock(spec=can.BusABC)
    bus.send.side_effect = can.CanOperationError("x")
    bus.recv.side_effect = can.CanOperationError("x")
    with patch("vehicle_diag.transport.can.open_bus", return_value=bus):
        transport = CanTransport(BusConfig(), 0x7E0)
        with pytest.raises(ConnectionError):
            transport.send(b"\x3e\x00")  # 未接続
        with transport:
            with pytest.raises(ConnectionError):
                transport.send(b"\x3e\x00")
            with pytest.raises(ConnectionError):
                transport.receive(0.1)
        transport.disconnect()
    bus.shutdown.assert_called_once()


def test_simulator_needs_physical_id() -> None:
    bus = MagicMock(spec=can.BusABC)
    for request_id in (0x123, 0x7DF, 0x18DB33F1):
        with pytest.raises(ValueError, match="response-id"):
            CanSimulator(bus, request_id)
    assert CanSimulator(bus, 0x18DA10F1).response_id == 0x18DAF110


def test_simulator_survives_aborted_transfer() -> None:
    """相手が Flow Control を返さなくても、シミュレータは次の要求に応答する。"""
    with patch("vehicle_diag.simulator.send_isotp", side_effect=[TimeoutError, None]) as send:
        bus = MagicMock(spec=can.BusABC)
        sim = CanSimulator(bus, 0x7E0)
        request = can.Message(arbitration_id=0x7E0, data=b"\x02\x3e\x00", is_extended_id=False)
        empty = can.Message(arbitration_id=0x7E0, data=b"\x00", is_extended_id=False)

        def recv(timeout: float) -> can.Message:
            if send.call_count == 2:
                sim.stop()
                return empty
            return request

        bus.recv.side_effect = recv
        sim.serve_forever()
    assert send.call_count == 2


def test_simulate_command_on_can() -> None:
    args = ["simulate", "--channel", CHANNEL, "--id"]
    with patch.object(CanSimulator, "serve_forever"):
        result = CliRunner().invoke(main, [*args, "7E0"])
    assert result.exit_code == 0
    assert "応答=0x7E8" in result.output
    assert CliRunner().invoke(main, [*args, "123"]).exit_code == 1


def test_send_uds_waits_through_response_pending() -> None:
    with running_simulator(0x7E0, pending=1):
        result = CliRunner().invoke(
            main, ["send", "uds", "--channel", CHANNEL, "--id", "7E0", "22", "F1", "90"]
        )
    assert result.exit_code == 0, result.output
    assert "requestCorrectlyReceivedResponsePending" in result.output
    assert "53 49 4D" in result.output


def test_functional_multi_frame_uses_physical_flow_control() -> None:
    """11-bit 機能アドレス (7DF) への複数フレーム応答には、物理アドレスで FC を返す。"""
    sent: list[can.Message] = []
    frames = [
        can.Message(arbitration_id=0x7E9, data=data, is_extended_id=False)
        for data in (bytes([0x10, 8]) + b"\x62\xf1\x90ABC", bytes([0x21]) + b"DE")
    ]
    bus = MagicMock(spec=can.BusABC)
    bus.recv.side_effect = frames
    record: Callable[[can.Message], None] = sent.append
    bus.send.side_effect = record
    with (
        patch("vehicle_diag.transport.can.open_bus", return_value=bus),
        CanTransport(BusConfig(), 0x7DF) as transport,
    ):
        assert DiagnosticService(transport).read_data(0xF190).data == b"ABCDE"
    assert [(m.arbitration_id, m.is_extended_id) for m in sent] == [(0x7DF, False), (0x7E1, False)]
