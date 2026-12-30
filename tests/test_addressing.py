"""Tests for ISO 15765-2 normal fixed addressing helpers."""

from vehicle_diag.addressing import flow_control_id, response_filter


def test_physical_request_swaps_addresses() -> None:
    f = response_filter(0x18DADAF9)
    assert f is not None
    assert f.match(0x18DAF9DA)
    assert f.match(0x1CDAF9DA)  # 優先度違いは許容
    assert not f.match(0x18DAF9DB)
    assert not f.match(0x18DADAF9)


def test_functional_request_accepts_any_ecu() -> None:
    f = response_filter(0x18DB33F1)
    assert f is not None
    assert f.match(0x18DAF110)
    assert f.match(0x18DAF120)
    assert not f.match(0x18DAF210)


def test_unknown_format_needs_explicit_response_id() -> None:
    assert response_filter(0x700) is None
    f = response_filter(0x700, 0x708)
    assert f is not None
    assert f.match(0x708)
    assert not f.match(0x709)


def test_11bit_obd_ids() -> None:
    physical = response_filter(0x7E0)
    assert physical is not None
    assert physical.match(0x7E8)
    assert not physical.match(0x7E9)
    functional = response_filter(0x7DF)
    assert functional is not None
    assert functional.match(0x7E8)
    assert functional.match(0x7EF)
    assert not functional.match(0x7E7)
    assert flow_control_id(0x7DF, 0x7E9) == 0x7E1
    assert flow_control_id(0x7E0, 0x7E8) == 0x7E0


def test_flow_control_id() -> None:
    assert flow_control_id(0x18DADAF9, 0x18DAF9DA) == 0x18DADAF9
    assert flow_control_id(0x18DB33F1, 0x18DAF110) == 0x18DA10F1
