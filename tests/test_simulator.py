"""Tests for the simulated ECU."""

import socket
import struct
import threading

import pytest

from vehicle_diag.simulator import DoIPSimulator, SimulatedEcu


@pytest.mark.parametrize(
    ("request_hex", "response_hex"),
    [
        ("1003", "5003001901F4"),
        ("1004", "7F1012"),
        ("10", "7F1013"),
        ("1101", "5101"),
        ("1105", "7F1112"),
        ("14FFFFFF", "54"),
        ("14FF", "7F1413"),
        ("190201", "5902FF00ABCD09"),
        ("190A", "590AFF0123450800ABCD09"),
        ("1902", "7F1913"),
        ("1901", "7F1912"),
        ("22F186", "62F18601"),
        ("22F1", "7F2213"),
        ("229999", "7F2231"),
        ("2EF19041", "6EF190"),
        ("2EF190", "7F2E13"),
        ("2EF18C41", "7F2E31"),
        ("31010201", "71010201"),
        ("31030201", "7103020100"),
        ("31040201", "7F3112"),
        ("310102", "7F3113"),
        ("31019999", "7F3131"),
        ("3E00", "7E00"),
        ("3E01", "7F3E12"),
        ("2701", "7F2711"),
    ],
)
def test_responses(request_hex: str, response_hex: str) -> None:
    response = SimulatedEcu().handle(bytes.fromhex(request_hex))
    assert response == bytes.fromhex(response_hex)


def test_suppress_bit_hides_only_positive_responses() -> None:
    ecu = SimulatedEcu()
    assert ecu.handle(b"\x3e\x80") is None
    assert ecu.handle(b"\x10\x84") == b"\x7f\x10\x12"


def test_state_changes() -> None:
    ecu = SimulatedEcu()
    ecu.handle(b"\x10\x03")
    assert ecu.handle(b"\x22\xf1\x86") == b"\x62\xf1\x86\x03"
    ecu.handle(b"\x11\x01")
    assert ecu.handle(b"\x22\xf1\x86") == b"\x62\xf1\x86\x01"
    ecu.handle(b"\x14\x01\x23\x45")
    assert ecu.dtcs == [(0x00ABCD, 0x09)]


def test_drops_invalid_header_and_ignores_unknown_messages() -> None:
    sim = DoIPSimulator(port=0)
    thread = threading.Thread(target=sim.serve_forever)
    thread.start()
    try:
        with socket.create_connection(("127.0.0.1", sim.port), timeout=2) as sock:
            sock.sendall(struct.pack(">BBHI", 2, 0xFD, 0x4001, 0))  # 未対応の種別は無視
            sock.sendall(struct.pack(">BBHI", 2, 0x00, 0x0005, 0))  # 不正ヘッダで切断
            assert sock.recv(1) == b""
    finally:
        sim.stop()
        thread.join()


def test_client_reset_is_not_an_error() -> None:
    lines: list[str] = []
    sim = DoIPSimulator(port=0, on_log=lines.append)

    class ResetSocket(socket.socket):
        def makefile(self, *_a: object, **_k: object) -> None:  # type: ignore[override]
            raise ConnectionResetError

    sim._serve_client(ResetSocket())
    sim.stop()
    sim.serve_forever()
    assert lines == ["接続", "切断"]
