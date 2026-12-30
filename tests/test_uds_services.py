"""Tests for UDS request building and response parsing."""

from collections.abc import Callable

import pytest

from vehicle_diag.uds import services as s


def h(text: str) -> bytes:
    return bytes.fromhex(text)


def test_requests() -> None:
    assert s.session_request(0x03) == h("1003")
    assert s.reset_request(0x01) == h("1101")
    assert s.tester_present_request() == h("3E00")
    assert s.tester_present_request(suppress_response=True) == h("3E80")
    assert s.read_data_request(0xF190) == h("22F190")
    assert s.write_data_request(0xF190, b"AB") == h("2EF1904142")
    assert s.clear_dtc_request() == h("14FFFFFF")
    assert s.clear_dtc_request(0x012345) == h("14012345")
    assert s.read_dtc_request(0x02, 0x08) == h("190208")
    assert s.read_dtc_request(0x0A) == h("190A")
    assert s.routine_request(0x01, 0x0201, b"\xaa") == h("31010201AA")


def test_invalid_arguments() -> None:
    calls: list[Callable[[], bytes]] = [
        lambda: s.session_request(0x00),
        lambda: s.session_request(0x80),
        lambda: s.reset_request(0x04),
        lambda: s.read_data_request(0x10000),
        lambda: s.write_data_request(0xF190, b""),
        lambda: s.clear_dtc_request(0x1000000),
        lambda: s.read_dtc_request(0x01),
        lambda: s.read_dtc_request(0x02, 0x100),
        lambda: s.routine_request(0x04, 0x0201),
        lambda: s.routine_request(0x01, 0x10000),
    ]
    for call in calls:
        with pytest.raises(ValueError):
            call()


def test_session_p2_star_is_10ms_units() -> None:
    """P2*Server_max は 10ms 単位: 0x01F4 = 500 → 5000ms。"""
    r = s.parse_session(h("5003001901F4"), 0x03)
    assert r.success
    assert (r.session_type, r.p2_ms, r.p2_star_ms) == (0x03, 25, 5000)


def test_session_without_timing() -> None:
    r = s.parse_session(h("5003"), 0x03)
    assert r.success
    assert r.p2_ms is None


def test_negative_responses() -> None:
    assert s.parse_session(h("7F1012"), 0x03).nrc == 0x12
    assert s.parse_read_dtc(h("7F1931"), 0x02).nrc == 0x31
    r = s.parse_read_data(h("7F2231"), 0xF190)
    assert not r.success
    assert r.nrc_name == "requestOutOfRange"
    assert s.parse_simple(h("7F22AA")).nrc_name == "unknown"


def test_positive_responses() -> None:
    assert s.parse_simple(h("54")).success
    assert s.parse_simple(h("54")).nrc_name == ""
    assert s.parse_read_data(h("62F1904142"), 0xF190).data == b"AB"
    assert s.parse_routine(h("7103020100"), 0x03, 0x0201).status_record == b"\x00"
    dtcs = s.parse_read_dtc(h("5902FF0123450800ABCD09"), 0x02)
    assert dtcs.records == (s.DtcRecord(0x012345, 0x08), s.DtcRecord(0x00ABCD, 0x09))


def test_malformed_responses() -> None:
    with pytest.raises(ValueError, match="一致しません"):
        s.parse_read_data(h("62F18C41"), 0xF190)
    with pytest.raises(ValueError, match="不正な UDS 応答"):
        s.parse_simple(b"")
    for raw in ("5902", "5902FF012345"):
        with pytest.raises(ValueError, match="長さ"):
            s.parse_read_dtc(h(raw), 0x02)
