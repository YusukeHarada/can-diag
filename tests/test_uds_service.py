"""Tests for DiagnosticService request/response handling."""

import json
from pathlib import Path

import pytest

from vehicle_diag.transport import Transport
from vehicle_diag.uds.log import UdsLogger
from vehicle_diag.uds.service import DiagnosticService


class FakeTransport(Transport):
    def __init__(self, *responses: str) -> None:
        self.sent: list[bytes] = []
        self.timeouts: list[float] = []
        self._responses = [bytes.fromhex(r) for r in responses]

    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def send(self, payload: bytes) -> None:
        self.sent.append(payload)

    def receive(self, timeout: float) -> bytes:
        self.timeouts.append(timeout)
        if not self._responses:
            raise TimeoutError("no response")
        return self._responses.pop(0)


def test_waits_through_response_pending() -> None:
    t = FakeTransport("7F2278", "7F2278", "62F19041")
    r = DiagnosticService(t, timeout=1.0, pending_timeout=5.0).read_data(0xF190)
    assert r.data == b"A"
    assert t.timeouts[0] <= 1.0
    assert all(1.0 < timeout <= 5.0 for timeout in t.timeouts[1:])


def test_negative_after_pending() -> None:
    t = FakeTransport("7F2278", "7F2231")
    assert DiagnosticService(t).read_data(0xF190).nrc == 0x31


def test_skips_responses_to_other_services() -> None:
    t = FakeTransport("7E00", "7F3E12", "", "62F19041")
    assert DiagnosticService(t).read_data(0xF190).data == b"A"


def test_times_out_when_only_unrelated_responses_arrive() -> None:
    class Busy(FakeTransport):
        def receive(self, timeout: float) -> bytes:
            return b"\x7e\x00"

    with pytest.raises(TimeoutError, match="0x22"):
        DiagnosticService(Busy(), timeout=0.02).read_data(0xF190)


def test_suppressed_tester_present_does_not_wait() -> None:
    t = FakeTransport()
    assert DiagnosticService(t).tester_present(suppress_response=True).success
    assert t.sent == [b"\x3e\x80"]
    assert t.timeouts == []


def test_log(tmp_path: Path) -> None:
    path = tmp_path / "uds.jsonl"
    logger = UdsLogger(path)
    service = DiagnosticService(FakeTransport("7F2278", "62F19041"), logger=logger)
    service.read_data(0xF190)
    logger.close()
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [e["direction"] for e in entries] == ["TX", "RX", "RX"]
    assert entries[0]["raw_hex"] == "22 F1 90"
    assert entries[1]["nrc"] == "0x78"
    assert entries[1]["nrc_message"] == "requestCorrectlyReceivedResponsePending"
    assert "nrc" not in entries[2]
    assert all(e["sid"] == "0x22" and e["timestamp"] for e in entries)
