"""Tests for analysis pipeline."""

from pathlib import Path

from can_diag.pipeline import run

FIXTURES = Path(__file__).parent / "fixtures"


def test_run_candump_log() -> None:
    result, messages, _ = run(FIXTURES / "sample.log")
    assert result.total_frames == 8
    assert result.duration_s > 0


def test_run_csv() -> None:
    result, messages, _ = run(FIXTURES / "sample.csv")
    assert result.total_frames == 3


def test_run_with_uds_decoding() -> None:
    result, messages, _ = run(FIXTURES / "sample.log", enable_uds=True)
    # DiagnosticSessionControl SF (10 01) and TesterPresent-ish frames should decode
    # At least one ISO-TP message should be found
    assert len(messages) >= 1


def test_run_no_uds() -> None:
    result, messages, _ = run(FIXTURES / "sample.log", enable_uds=False)
    assert result.uds_summary == []


def test_run_no_j1939() -> None:
    result, messages, _ = run(FIXTURES / "sample.log", enable_j1939=False)
    assert result.j1939_pgn_summary == []


def test_run_uds_response_time_calculated() -> None:
    """Positive response matching a prior request records response time."""
    result, _, _ = run(FIXTURES / "sample.log", enable_uds=True)
    services_with_time = [r for r in result.uds_summary if r["max_response_ms"] is not None]
    assert len(services_with_time) >= 1


def test_run_uds_neg_response() -> None:
    """Negative response message increments neg_count."""
    import os
    import tempfile
    content = (
        "(0.1) vcan0 18DADAF9#032200F190\n"  # RDBI REQ (SF len=3)
        "(0.2) vcan0 18DAF9DA#037F2231\n"    # NRC 0x31 (SF len=3)
    )
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        result, _, _ = run(Path(name), enable_uds=True)
        nrc_rows = [r for r in result.uds_summary if r.get("neg_count", 0) > 0]  # type: ignore[call-overload]
        assert len(nrc_rows) >= 1
    finally:
        os.unlink(name)


def test_j1939_summary_interval_calculated() -> None:
    """J1939 summary includes period_mean_ms when same PGN appears multiple times."""
    result, _, _ = run(FIXTURES / "sample.log", enable_j1939=True)
    rows_with_period = [
        r for r in result.j1939_pgn_summary
        if r.get("period_mean_ms") is not None
    ]
    assert len(rows_with_period) >= 1


def test_run_uds_non_decodable_payload_skipped() -> None:
    """Messages whose payload doesn't decode to UDS are silently skipped."""
    import os
    import tempfile
    # SF with payload=7F 22 (incomplete NRC → decode returns None)
    content = "(0.1) vcan0 18DADAF9#027F22000000000000\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        result, messages, _ = run(Path(name), enable_uds=True)
        assert len(messages) == 1
        assert result.uds_summary == []
    finally:
        os.unlink(name)


def test_run_uds_positive_response_without_prior_request() -> None:
    """Positive response with no matching pending request: req_ts is None."""
    import os
    import tempfile
    # Only a positive DSC response, no prior request → req_ts will be None
    content = "(0.1) vcan0 18DAF9DA#025001000000000000\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        result, _, _ = run(Path(name), enable_uds=True)
        dsc = [r for r in result.uds_summary if r["sid"] == 0x10]
        assert dsc[0]["max_response_ms"] is None
    finally:
        os.unlink(name)


def test_j1939_summary_skips_standard_frame() -> None:
    """Non-extended frames are skipped in J1939 summary."""
    import os
    import tempfile
    content = (
        "(0.1) vcan0 123#1001\n"      # 11-bit standard frame
        "(0.1) vcan0 18FECA00#FECA000000000000\n"  # 29-bit extended
    )
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        result, _, _ = run(Path(name), enable_j1939=True)
        # Only the extended frame should appear in J1939 summary
        assert len(result.j1939_pgn_summary) == 1
    finally:
        os.unlink(name)
