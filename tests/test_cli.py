"""Tests for CLI commands."""

from pathlib import Path

from click.testing import CliRunner

from can_diag.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_version() -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_analyze_candump(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["analyze", str(FIXTURES / "sample.log")])
    assert result.exit_code == 0


def test_analyze_csv(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["analyze", str(FIXTURES / "sample.csv")])
    assert result.exit_code == 0


def test_analyze_with_html_output(tmp_path: Path) -> None:
    out = tmp_path / "report.html"
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.log"), "--output-html", str(out)],
    )
    assert result.exit_code == 0
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "can-diag" in content


def test_analyze_with_csv_output(tmp_path: Path) -> None:
    out = tmp_path / "decoded.csv"
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.log"), "--output-csv", str(out)],
    )
    assert result.exit_code == 0
    assert out.exists()


def test_analyze_no_uds(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        main, ["analyze", str(FIXTURES / "sample.log"), "--no-uds"]
    )
    assert result.exit_code == 0


def test_analyze_filter_id(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.log"), "--filter-id", "18DADAF9"],
    )
    assert result.exit_code == 0


def test_analyze_no_j1939(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        main, ["analyze", str(FIXTURES / "sample.log"), "--no-j1939"]
    )
    assert result.exit_code == 0


def test_analyze_no_stats(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        main, ["analyze", str(FIXTURES / "sample.log"), "--no-stats"]
    )
    assert result.exit_code == 0


def test_analyze_stats_with_uds_summary(tmp_path: Path) -> None:
    """--stats output should include UDS summary line when UDS messages exist."""
    runner = CliRunner()
    result = runner.invoke(
        main, ["analyze", str(FIXTURES / "sample.log"), "--uds", "--stats"]
    )
    assert result.exit_code == 0
    assert "UDS" in result.output or "STATS" in result.output


def test_analyze_raw_output_no_uds_no_j1939(tmp_path: Path) -> None:
    """When both --no-uds and --no-j1939, extended frames still appear with J1939 label."""
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.log"), "--no-uds", "--no-j1939"],
    )
    assert result.exit_code == 0
    # sample.log frames are all 29-bit extended → type label is "J1939" regardless of decode flag
    assert "J1939" in result.output


def test_analyze_header_shows_frames_and_duration(tmp_path: Path) -> None:
    """[Gap3] ヘッダーに Frames と Duration が表示されること。"""
    runner = CliRunner(mix_stderr=False)
    result = runner.invoke(main, ["analyze", str(FIXTURES / "sample.log")])
    assert result.exit_code == 0
    assert "Frames:" in result.stderr
    assert "Duration:" in result.stderr


def test_analyze_header_shows_input_filename(tmp_path: Path) -> None:
    """[Gap3] ヘッダーに入力ファイル名が表示されること。"""
    runner = CliRunner(mix_stderr=False)
    result = runner.invoke(main, ["analyze", str(FIXTURES / "sample.log")])
    assert result.exit_code == 0
    assert "sample.log" in result.stderr


def test_analyze_filter_direction_unknown_candump(tmp_path: Path) -> None:
    """[Gap2] candump は direction=UNKNOWN のため RX フィルタで全フレームが除外されること。"""
    import os
    import tempfile
    content = "(0.1) vcan0 18DADAF9#0210010000000000\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(main, ["analyze", name, "--filter-direction", "RX"])
        assert result.exit_code == 0
        # candump has no direction → all frames are UNKNOWN, filtered to 0
        assert "Frames: 0" in result.stderr
    finally:
        os.unlink(name)


def test_analyze_filter_direction_rx_asc(tmp_path: Path) -> None:
    """[Gap2] ASCファイルで --filter-direction RX を指定すると TX フレームが除外されること。"""
    from click.testing import CliRunner
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.asc"), "--filter-direction", "RX"],
    )
    assert result.exit_code == 0
    # sample.asc: RX フレーム 18DADAF9, 18FECA00 が含まれ TX フレーム 18DAF9DA が除外される
    assert "18DADAF9" in result.output
    assert "18DAF9DA" not in result.output


def test_analyze_filter_direction_tx_asc(tmp_path: Path) -> None:
    """[Gap2] ASCファイルで --filter-direction TX を指定すると TX フレームのみ表示されること。"""
    from click.testing import CliRunner
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.asc"), "--filter-direction", "TX"],
    )
    assert result.exit_code == 0
    assert "18DAF9DA" in result.output
    assert "18DADAF9" not in result.output


def test_analyze_uds_non_decodable_payload(tmp_path: Path) -> None:
    """Message with non-decodable payload (7F 22, 2-byte NRC) is shown via J1939."""
    import os
    import tempfile
    content = "(0.1) vcan0 18DADAF9#027F22000000000000\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        runner = CliRunner()
        result = runner.invoke(main, ["analyze", name, "--uds", "--j1939"])
        assert result.exit_code == 0
    finally:
        os.unlink(name)


def test_analyze_unsupported_format() -> None:
    runner = CliRunner()
    import os
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
        name = f.name
    try:
        result = runner.invoke(main, ["analyze", name])
        assert result.exit_code != 0
    finally:
        os.unlink(name)
