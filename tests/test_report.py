"""Tests for report generators."""

from pathlib import Path

from vehicle_diag.report.html import _busload_chart_b64, _frame_period_rows, render
from vehicle_diag.stats import FrameStats, compute


def test_busload_chart_empty() -> None:
    result = _busload_chart_b64([])
    assert result == ""


def test_busload_chart_with_data() -> None:
    samples = [(0.0, 5.0), (0.1, 10.0), (0.2, 7.0)]
    result = _busload_chart_b64(samples)
    assert len(result) > 0  # base64 encoded SVG


def test_frame_period_rows_single_frame() -> None:
    s = FrameStats(can_id=0x100)
    s.timestamps = [1.0]
    s.count = 1  # count < 2 → skipped
    rows = _frame_period_rows({0x100: s})
    assert rows == []


def test_frame_period_rows_multiple_frames() -> None:
    s = FrameStats(can_id=0x100)
    s.timestamps = [0.0, 0.1, 0.2]
    s.count = 3
    rows = _frame_period_rows({0x100: s})
    assert len(rows) == 1
    assert rows[0]["can_id_str"] == "0x00000100"


def test_write_decoded_non_uds_payload(tmp_path: Path) -> None:
    """Message with non-UDS payload (u is None) writes row with empty UDS fields."""
    from vehicle_diag.model import Direction, IsoTpMessage
    from vehicle_diag.report.csv_writer import write_decoded

    msg = IsoTpMessage(
        timestamp=1.0,
        src_id=0x18FECA00,
        dst_id=0,
        payload=b"\x7F\x22",  # incomplete NRC → decode returns None
        direction=Direction.UNKNOWN,
    )
    out = tmp_path / "out.csv"
    write_decoded([msg], out)
    content = out.read_text()
    assert "0x18FECA00" in content
    assert "sid" in content  # header present


def test_render_creates_html(tmp_path: Path) -> None:
    frames: list[tuple[float, int, bytes, bool]] = [
        (0.0, 0x18DADAF9, b"\x02\x10\x01", False),
        (0.1, 0x18DADAF9, b"\x02\x10\x01", False),
    ]
    result = compute(frames)
    out = tmp_path / "report.html"
    render(result, source_file="test.log", output_path=out)
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "vehicle-diag" in content
