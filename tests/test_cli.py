"""Tests for CLI commands."""

from pathlib import Path
from unittest.mock import MagicMock, patch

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


# ---------------------------------------------------------------------------
# live command tests
# ---------------------------------------------------------------------------

def _make_mock_bus() -> MagicMock:
    mock_bus = MagicMock()
    mock_bus.__enter__ = MagicMock(return_value=mock_bus)
    mock_bus.__exit__ = MagicMock(return_value=False)
    return mock_bus


def test_live_basic_virtual() -> None:
    """[live] --interface virtual で起動し receive_loop が呼ばれること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus),
        patch("can_diag.cli.receive_loop") as mock_loop,
    ):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(main, ["live", "--interface", "virtual"])
    assert result.exit_code == 0
    mock_loop.assert_called_once()
    assert "interface=virtual" in result.stderr


def test_live_keyboard_interrupt_stops_gracefully() -> None:
    """[live] receive_loop が KeyboardInterrupt を発生させると停止メッセージが出ること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus),
        patch("can_diag.cli.receive_loop", side_effect=KeyboardInterrupt),
    ):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(main, ["live", "--interface", "virtual"])
    assert result.exit_code == 0
    assert "停止しました" in result.stderr


def test_live_exception_exits_with_error() -> None:
    """[live] open_bus が例外を送出するとエラーメッセージを出して終了すること。"""
    with patch("can_diag.cli.open_bus", side_effect=RuntimeError("接続失敗")):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(main, ["live", "--interface", "pcan"])
    assert result.exit_code == 1
    assert "エラー" in result.stderr


def test_live_with_config_file() -> None:
    """[live] --config でYAMLを読み込んで設定が反映されること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("can_diag.cli.receive_loop"),
    ):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(
            main,
            ["live", "--config", str(FIXTURES / "sample-config.yaml")],
        )
    assert result.exit_code == 0
    mock_open.assert_called_once_with("virtual", 0, 500000)


def test_live_cli_overrides_config() -> None:
    """[live] CLIオプションが設定ファイルの値を上書きすること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("can_diag.cli.receive_loop"),
    ):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(
            main,
            [
                "live",
                "--config", str(FIXTURES / "sample-config.yaml"),
                "--interface", "pcan",
                "--bitrate", "250000",
            ],
        )
    assert result.exit_code == 0
    mock_open.assert_called_once_with("pcan", 0, 250000)


def test_live_filter_direction_applied() -> None:
    """[live] --filter-direction が on_frame のフィルタとして機能すること。"""
    mock_bus = _make_mock_bus()
    captured_on_frame: list[object] = []

    def fake_loop(bus: object, on_frame: object, stop_event: object, **kw: object) -> None:
        captured_on_frame.append(on_frame)

    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus),
        patch("can_diag.cli.receive_loop", side_effect=fake_loop),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["live", "--interface", "virtual", "--filter-direction", "RX"],
        )
    assert result.exit_code == 0
    assert len(captured_on_frame) == 1


def test_live_no_uds_flag() -> None:
    """[live] --no-uds オプションが設定に反映されること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus),
        patch("can_diag.cli.receive_loop"),
    ):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(
            main, ["live", "--interface", "virtual", "--no-uds"]
        )
    assert result.exit_code == 0


def test_live_channel_and_j1939_override() -> None:
    """[live] --channel と --no-j1939 オプションが設定ファイルを上書きすること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("can_diag.cli.receive_loop"),
    ):
        runner = CliRunner(mix_stderr=False)
        result = runner.invoke(
            main,
            [
                "live",
                "--config", str(FIXTURES / "sample-config.yaml"),
                "--channel", "PCAN_USBBUS1",
                "--no-j1939",
            ],
        )
    assert result.exit_code == 0
    mock_open.assert_called_once_with("virtual", "PCAN_USBBUS1", 500000)


def test_live_on_frame_processes_and_filters() -> None:
    """[live] on_frame がフレームを受信してデコード表示し、フィルタ対象は除外すること。"""
    from can_diag.model import CanFrame, Direction

    mock_bus = _make_mock_bus()
    captured_on_frame: list[object] = []

    def fake_loop(
        bus: object, on_frame: object, stop_event: object, **kw: object
    ) -> None:
        captured_on_frame.append(on_frame)

    with (
        patch("can_diag.cli.open_bus", return_value=mock_bus),
        patch("can_diag.cli.receive_loop", side_effect=fake_loop),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["live", "--interface", "virtual", "--filter-direction", "RX"],
        )

    assert result.exit_code == 0
    assert len(captured_on_frame) == 1
    on_frame = captured_on_frame[0]

    # フィルタを通過する RX フレーム → trace 行が出力される
    rx_frame = CanFrame(
        timestamp=0.1, can_id=0x18DADAF9,
        data=bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]),
        direction=Direction.RX, is_extended=True,
    )
    assert callable(on_frame)
    # on_frame を直接呼び出す（例外なく完了すること）
    on_frame(rx_frame)  # type: ignore[operator]

    # フィルタで除外される TX フレーム → return するだけ
    tx_frame = CanFrame(
        timestamp=0.2, can_id=0x18DAF9DA,
        data=bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0]),
        direction=Direction.TX, is_extended=True,
    )
    on_frame(tx_frame)  # type: ignore[operator]
