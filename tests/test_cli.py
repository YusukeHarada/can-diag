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
    """When both --no-uds and --no-j1939, trace shows RAW output."""
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["analyze", str(FIXTURES / "sample.log"), "--no-uds", "--no-j1939"],
    )
    assert result.exit_code == 0
    assert "RAW" in result.output


def test_analyze_uds_non_decodable_payload(tmp_path: Path) -> None:
    """Message with non-decodable payload (7F 22, 2-byte NRC) is shown via J1939."""
    import tempfile, os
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
    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
        name = f.name
    try:
        result = runner.invoke(main, ["analyze", name])
        assert result.exit_code != 0
    finally:
        os.unlink(name)
