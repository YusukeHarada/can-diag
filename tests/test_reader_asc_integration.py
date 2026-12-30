"""Integration tests for ASC reader using a real .asc fixture file."""

from pathlib import Path

from vehicle_diag.model import Direction
from vehicle_diag.pipeline import run
from vehicle_diag.reader import asc

FIXTURES = Path(__file__).parent / "fixtures"


def test_read_asc_frame_count() -> None:
    frames = list(asc.read(FIXTURES / "sample.asc"))
    assert len(frames) == 8


def test_read_asc_first_frame() -> None:
    frames = list(asc.read(FIXTURES / "sample.asc"))
    f = frames[0]
    assert abs(f.timestamp - 0.0001) < 1e-6
    assert f.can_id == 0x18DADAF9
    assert f.data == bytes.fromhex("0210010000000000")
    assert f.is_extended is True
    assert f.direction == Direction.RX
    assert f.is_error is False


def test_read_asc_direction_tx() -> None:
    frames = list(asc.read(FIXTURES / "sample.asc"))
    # frames[1] は 18DAF9DA Tx
    assert frames[1].can_id == 0x18DAF9DA
    assert frames[1].direction == Direction.TX


def test_read_asc_j1939_broadcast_frame() -> None:
    frames = list(asc.read(FIXTURES / "sample.asc"))
    # frames[6], [7] は J1939 ブロードキャスト
    assert frames[6].can_id == 0x18FECA00
    assert frames[6].data == bytes.fromhex("FECA000000000000")


def test_pipeline_with_asc_file() -> None:
    result, messages, _ = run(FIXTURES / "sample.asc", enable_uds=True, enable_j1939=True)
    assert result.total_frames == 8
    assert result.duration_s > 0
    assert len(messages) >= 1


def test_pipeline_asc_uds_decoding() -> None:
    result, messages, _ = run(FIXTURES / "sample.asc", enable_uds=True)
    # DSC req/rsp と RDBI req/rsp が含まれること
    assert any(r["service_name"] == "DiagnosticSessionControl" for r in result.uds_summary)
    assert any(r["service_name"] == "ReadDataByIdentifier" for r in result.uds_summary)


def test_pipeline_asc_j1939_summary() -> None:
    result, _, _ = run(FIXTURES / "sample.asc", enable_j1939=True)
    pgn_strs = [r["pgn_str"] for r in result.j1939_pgn_summary]
    # 0xFECA (J1939 ブロードキャスト) が含まれること
    assert any("FECA" in s for s in pgn_strs)  # type: ignore[operator]


def test_cli_analyze_asc(tmp_path: Path) -> None:
    from click.testing import CliRunner

    from vehicle_diag.cli import main

    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.asc"), "--uds", "--j1939", "--stats"],
    )
    assert result.exit_code == 0
    assert "DiagnosticSessionControl" in result.output or "UDS" in result.output
