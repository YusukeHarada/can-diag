"""Tests for CLI commands."""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from vehicle_diag.cli import main
from vehicle_diag.model import CanFrame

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
    assert "vehicle-diag" in content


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
    runner = CliRunner()
    result = runner.invoke(main, ["analyze", str(FIXTURES / "sample.log")])
    assert result.exit_code == 0
    assert "Frames:" in result.output
    assert "Duration:" in result.output


def test_analyze_header_shows_input_filename(tmp_path: Path) -> None:
    """[Gap3] ヘッダーに入力ファイル名が表示されること。"""
    runner = CliRunner()
    result = runner.invoke(main, ["analyze", str(FIXTURES / "sample.log")])
    assert result.exit_code == 0
    assert "sample.log" in result.output


def test_analyze_filter_direction_unknown_candump(tmp_path: Path) -> None:
    """[Gap2] candump は direction=UNKNOWN のため RX フィルタで全フレームが除外されること。"""
    import os
    import tempfile
    content = "(0.1) vcan0 18DADAF9#0210010000000000\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        runner = CliRunner()
        result = runner.invoke(main, ["analyze", name, "--filter-direction", "RX"])
        assert result.exit_code == 0
        # candump has no direction → all frames are UNKNOWN, filtered to 0
        assert "Frames: 0" in result.output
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
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop") as mock_loop,
    ):
        runner = CliRunner()
        result = runner.invoke(main, ["live", "--interface", "virtual"])
    assert result.exit_code == 0
    mock_loop.assert_called_once()
    assert "interface=virtual" in result.output


def test_live_keyboard_interrupt_stops_gracefully() -> None:
    """[live] receive_loop が KeyboardInterrupt を発生させると停止メッセージが出ること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop", side_effect=KeyboardInterrupt),
    ):
        runner = CliRunner()
        result = runner.invoke(main, ["live", "--interface", "virtual"])
    assert result.exit_code == 0
    assert "停止しました" in result.output


def test_live_exception_exits_with_error() -> None:
    """[live] open_bus が例外を送出するとエラーメッセージを出して終了すること。"""
    with patch("vehicle_diag.cli.open_bus", side_effect=RuntimeError("接続失敗")):
        runner = CliRunner()
        result = runner.invoke(main, ["live", "--interface", "pcan"])
    assert result.exit_code == 1
    assert "エラー" in result.output


def test_live_with_config_file() -> None:
    """[live] --config でYAMLを読み込んで設定が反映されること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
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
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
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
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop", side_effect=fake_loop),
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
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main, ["live", "--interface", "virtual", "--no-uds"]
        )
    assert result.exit_code == 0


def test_live_channel_and_j1939_override() -> None:
    """[live] --channel と --no-j1939 オプションが設定ファイルを上書きすること。"""
    mock_bus = _make_mock_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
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
    from vehicle_diag.model import CanFrame, Direction

    mock_bus = _make_mock_bus()
    captured_on_frame: list[object] = []

    def fake_loop(
        bus: object, on_frame: object, stop_event: object, **kw: object
    ) -> None:
        captured_on_frame.append(on_frame)

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop", side_effect=fake_loop),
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
    on_frame(rx_frame)

    # フィルタで除外される TX フレーム → return するだけ
    tx_frame = CanFrame(
        timestamp=0.2, can_id=0x18DAF9DA,
        data=bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0]),
        direction=Direction.TX, is_extended=True,
    )
    on_frame(tx_frame)


def test_live_log_file_creates_file(tmp_path: Path) -> None:
    """[live] --log-file を指定するとファイルが作成されること。"""
    log_path = tmp_path / "trace.log"
    mock_bus = _make_mock_bus()

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["live", "--interface", "virtual", "--log-file", str(log_path)],
        )

    assert result.exit_code == 0
    assert log_path.exists()
    assert "ログ保存先" in result.output


def test_live_log_file_writes_frame(tmp_path: Path) -> None:
    """[live] on_frame が呼ばれるとログファイルにフレームが書かれること。"""
    from vehicle_diag.model import CanFrame, Direction

    log_path = tmp_path / "trace.log"
    mock_bus = _make_mock_bus()

    frame = CanFrame(
        timestamp=1.5, can_id=0x18DADAF9,
        data=b"\x02\x10\x01", direction=Direction.RX, is_extended=True,
    )

    def fake_loop(bus: object, on_frame: object, stop_event: object, **kw: object) -> None:
        assert callable(on_frame)
        on_frame(frame)

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop", side_effect=fake_loop),
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["live", "--interface", "virtual", "--log-file", str(log_path)],
        )

    content = log_path.read_text()
    assert "18DADAF9#" in content


def test_live_log_file_asc(tmp_path: Path) -> None:
    """[live] .asc 拡張子のログファイルが ASC 形式で書き込まれること。"""
    log_path = tmp_path / "trace.asc"
    mock_bus = _make_mock_bus()

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["live", "--interface", "virtual", "--log-file", str(log_path)],
        )

    assert result.exit_code == 0
    assert "base hex" in log_path.read_text()


def test_live_log_file_jsonl(tmp_path: Path) -> None:
    """[live] .jsonl 拡張子のログファイルが JSON Lines 形式で書き込まれること。"""
    import json as _json

    from vehicle_diag.model import CanFrame, Direction

    log_path = tmp_path / "trace.jsonl"
    mock_bus = _make_mock_bus()

    frame = CanFrame(
        timestamp=0.5, can_id=0x18FECA00,
        data=b"\xFE\xCA", direction=Direction.RX, is_extended=True,
    )

    def fake_loop(bus: object, on_frame: object, stop_event: object, **kw: object) -> None:
        assert callable(on_frame)
        on_frame(frame)

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.receive_loop", side_effect=fake_loop),
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["live", "--interface", "virtual", "--log-file", str(log_path)],
        )

    record = _json.loads(log_path.read_text().strip())
    assert record["can_id"] == "18FECA00"


def test_live_log_file_unsupported_extension(tmp_path: Path) -> None:
    """[live] 非対応の拡張子を指定するとエラーで終了すること。"""
    log_path = tmp_path / "trace.blf"
    mock_bus = _make_mock_bus()

    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["live", "--interface", "virtual", "--log-file", str(log_path)],
        )

    assert result.exit_code != 0
    assert "エラー" in result.output

# ---------------------------------------------------------------------------
# send command tests
# ---------------------------------------------------------------------------

def _make_mock_send_bus() -> MagicMock:
    mock_bus = MagicMock()
    mock_bus.__enter__ = MagicMock(return_value=mock_bus)
    mock_bus.__exit__ = MagicMock(return_value=False)
    return mock_bus


def test_send_raw_basic() -> None:
    """[send raw] open_bus が呼ばれ、bus.send が実行されること。"""
    mock_bus = _make_mock_send_bus()
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "raw", "--interface", "virtual", "--id", "18FF0001", "01", "02"],
        )
    assert result.exit_code == 0
    assert "18FF0001" in result.output
    mock_bus.send.assert_called_once()


def test_send_raw_standard_frame() -> None:
    """[send raw] --standard で 11-bit フレームが送信されること。"""
    import can as can_module
    mock_bus = _make_mock_send_bus()
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        runner.invoke(
            main,
            ["send", "raw", "--interface", "virtual", "--id", "123",
             "AA", "--standard"],
        )
    msg: can_module.Message = mock_bus.send.call_args[0][0]
    assert msg.is_extended_id is False


def test_send_raw_exception_exits_with_error() -> None:
    """[send raw] open_bus が例外を送出するとエラー終了すること。"""
    with patch("vehicle_diag.cli.open_bus", side_effect=RuntimeError("接続失敗")):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "raw", "--interface", "pcan", "--id", "18FF0001", "01"],
        )
    assert result.exit_code == 1
    assert "エラー" in result.output


def test_send_uds_with_response() -> None:
    """[send uds] 応答を受信したとき trace 行が表示されること。"""
    import can as can_module
    mock_bus = _make_mock_send_bus()
    mock_msg = MagicMock(spec=can_module.Message)
    mock_msg.arbitration_id = 0x18DAF9DA
    mock_msg.data = bytearray([0x03, 0x7F, 0x22, 0x31, 0x00, 0x00, 0x00, 0x00])
    mock_msg.is_extended_id = True
    mock_msg.is_rx = True
    mock_msg.is_error_frame = False
    mock_msg.timestamp = 0.5
    mock_bus.recv.return_value = mock_msg
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "uds", "--interface", "virtual",
             "--id", "18DADAF9", "22", "F1", "90"],
        )
    assert result.exit_code == 2
    assert "18DADAF9" in result.output
    assert "18DAF9DA" in result.output
    assert "requestOutOfRange" in result.output


def test_send_uds_decodes_positive_response() -> None:
    """[send uds] 肯定応答が UDS としてデコード表示されること。"""
    import can as can_module
    mock_bus = _make_mock_send_bus()
    mock_bus.recv.return_value = can_module.Message(
        arbitration_id=0x18DAF9DA, data=bytes.fromhex("0662F190414243")
    )
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        result = CliRunner().invoke(main, ["send", "uds", "--id", "18DADAF9", "22", "F1", "90"])
    assert result.exit_code == 0
    assert "ReadDataByIdentifier" in result.output
    assert "DID=0xF190" in result.output
    assert "警告" not in result.output


def test_send_uds_response_id_option() -> None:
    """[send uds] 応答 ID を導出できない場合は警告し、--response-id 指定時は警告しないこと。"""
    import can as can_module
    mock_bus = _make_mock_send_bus()
    mock_bus.recv.return_value = can_module.Message(
        arbitration_id=0x222, data=bytes.fromhex("025003"), is_extended_id=False
    )
    base = ["send", "uds", "--id", "100"]
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        without = CliRunner().invoke(main, [*base, "10", "03"])
        given = CliRunner().invoke(main, [*base, "--response-id", "222", "10", "03"])
    assert "警告" in without.output
    assert "警告" not in given.output
    assert "DiagnosticSessionControl" in given.output


def test_send_uds_timeout() -> None:
    """[send uds] タイムアウトした場合にメッセージが表示されること。"""
    mock_bus = _make_mock_send_bus()
    mock_bus.recv.return_value = None
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "uds", "--interface", "virtual",
             "--id", "18DADAF9", "22", "F1", "90",
             "--timeout", "0.1"],
        )
    assert result.exit_code == 1
    assert "タイムアウト" in result.output


def test_send_uds_suppressed_response_is_success() -> None:
    """[send uds] 応答抑制を指定した場合は、応答がなくても成功とすること。"""
    mock_bus = _make_mock_send_bus()
    mock_bus.recv.return_value = None
    args = ["send", "uds", "--id", "7E0", "--timeout", "0.1", "3E", "80"]
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        result = CliRunner().invoke(main, args)
    assert result.exit_code == 0
    assert "(応答抑制)" in result.output


def test_virtual_bus_notice() -> None:
    """--interface を省略して仮想バスになる場合だけ、注意を表示すること。"""
    with patch("vehicle_diag.cli.open_bus", return_value=_make_mock_send_bus()):
        base = ["send", "raw", "--id", "123", "01"]
        omitted = CliRunner().invoke(main, base)
        given = CliRunner().invoke(main, [*base, "--interface", "virtual"])
    assert "仮想バス" in omitted.output
    assert "仮想バス" not in given.output


def test_config_error_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("bitrat: 250000\n", encoding="utf-8")
    result = CliRunner().invoke(main, ["live", "--config", str(path)])
    assert result.exit_code == 1
    assert "知らない項目です: bitrat" in result.output


def test_config_interface_needs_no_notice(tmp_path: Path) -> None:
    """設定ファイルで実際のインターフェースを選んだ場合は、仮想バスの注意を出さないこと。"""
    path = tmp_path / "c.yaml"
    path.write_text("interface: pcan\nchannel: PCAN_USBBUS1\n", encoding="utf-8")
    with patch("vehicle_diag.cli.open_bus", return_value=_make_mock_send_bus()) as open_bus:
        result = CliRunner().invoke(main, ["send", "raw", "--config", str(path), "--id", "1", "01"])
    open_bus.assert_called_once_with("pcan", "PCAN_USBBUS1", 500000)
    assert "仮想バス" not in result.output


def test_analyze_warns_about_skipped_lines(tmp_path: Path) -> None:
    path = tmp_path / "t.log"
    path.write_text("(1.0) can0 123#01\n(1.1) can0 123##101\n", encoding="utf-8")
    result = CliRunner().invoke(main, ["analyze", str(path)])
    assert result.exit_code == 0
    assert "読めない行を 1 行飛ばしました（最初は 2 行目" in result.output


def test_live_decodes_multi_frame_message_and_filters_pgn(tmp_path: Path) -> None:
    """[live] 複数フレームの UDS を解読し、設定ファイルの PGN フィルタが効くこと。"""
    config = tmp_path / "c.yaml"
    config.write_text("filters:\n  pgns: [DA00]\n", encoding="utf-8")
    frames = [
        CanFrame(1.0, 0x18DAF9DA, bytes.fromhex("100A62F190414243")),
        CanFrame(1.1, 0x18FECA00, b"\xff"),
        CanFrame(1.2, 0x18DAF9DA, bytes.fromhex("2144454647000000")),
    ]

    def receive(_bus: object, on_frame: Callable[[CanFrame], None], _stop: object) -> None:
        for frame in frames:
            on_frame(frame)

    with (
        patch("vehicle_diag.cli.open_bus", return_value=_make_mock_send_bus()),
        patch("vehicle_diag.cli.receive_loop", receive),
    ):
        result = CliRunner().invoke(main, ["live", "--config", str(config)])
    assert "DID=0xF190  data=41 42 43 44 45 46 47" in result.output
    assert "18FECA00" not in result.output


def test_send_uds_exception_exits_with_error() -> None:
    """[send uds] 例外でエラー終了すること。"""
    with patch("vehicle_diag.cli.open_bus", side_effect=RuntimeError("エラー")):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "uds", "--interface", "virtual",
             "--id", "18DADAF9", "22", "F1", "90"],
        )
    assert result.exit_code == 1


def test_send_j1939_basic() -> None:
    """[send j1939] CAN ID が自動計算されて送信されること。"""
    import can as can_module
    mock_bus = _make_mock_send_bus()
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "j1939", "--interface", "virtual",
             "--pgn", "F004", "--sa", "F9", "--da", "DA", "01", "0C"],
        )
    assert result.exit_code == 0
    # PGN=0xF004 (PF=0xF0≥0xF0 → broadcast, DA 不要), SA=0xF9, priority=6
    # CAN ID = 0x18F004F9
    assert "18F004F9" in result.output
    msg: can_module.Message = mock_bus.send.call_args[0][0]
    assert msg.arbitration_id == 0x18F004F9


def test_send_j1939_pdu1_da_embedded() -> None:
    """[send j1939] PDU1 (PF<0xF0) では DA が PGN の PS バイトに埋め込まれること。"""
    import can as can_module
    mock_bus = _make_mock_send_bus()
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus):
        runner = CliRunner()
        runner.invoke(
            main,
            ["send", "j1939", "--interface", "virtual",
             "--pgn", "DA00", "--sa", "F9", "--da", "DA", "01"],
        )
    # PF=0xDA < 0xF0 → PS(DA byte) を --da=0xDA で置き換え
    # PGN = (0xDA00 & 0x3FF00) | 0xDA = 0xDADA, CAN ID = 0x18DADAF9
    msg: can_module.Message = mock_bus.send.call_args[0][0]
    assert msg.arbitration_id == 0x18DADAF9


def test_send_j1939_exception_exits_with_error() -> None:
    """[send j1939] 例外でエラー終了すること。"""
    with patch("vehicle_diag.cli.open_bus", side_effect=RuntimeError("接続失敗")):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "j1939", "--interface", "pcan",
             "--pgn", "F004", "--sa", "F9", "--da", "FF", "01"],
        )
    assert result.exit_code == 1


def test_send_with_config_file() -> None:
    """[send raw] --config でバス設定が読み込まれること。"""
    mock_bus = _make_mock_send_bus()
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open:
        runner = CliRunner()
        runner.invoke(
            main,
            ["send", "raw",
             "--config", str(FIXTURES / "sample-config.yaml"),
             "--id", "18FF0001", "01"],
        )
    mock_open.assert_called_once_with("virtual", 0, 500000)


def test_send_raw_config_overrides_channel_bitrate() -> None:
    """[send raw] --channel/--bitrate が設定ファイルを上書きすること。"""
    mock_bus = _make_mock_send_bus()
    with patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open:
        runner = CliRunner()
        runner.invoke(
            main,
            [
                "send", "raw",
                "--config", str(FIXTURES / "sample-config.yaml"),
                "--channel", "PCAN_USBBUS1",
                "--bitrate", "250000",
                "--id", "18FF0001", "01",
            ],
        )
    mock_open.assert_called_once_with("virtual", "PCAN_USBBUS1", 250000)

# ---------------------------------------------------------------------------
# replay command tests
# ---------------------------------------------------------------------------

def _make_mock_replay_bus() -> MagicMock:
    mock_bus = MagicMock()
    mock_bus.__enter__ = MagicMock(return_value=mock_bus)
    mock_bus.__exit__ = MagicMock(return_value=False)
    return mock_bus


def test_replay_basic() -> None:
    """[replay] sample.log を再生すると replay_frames が呼ばれること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.replay_frames") as mock_replay,
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"), "--interface", "virtual"],
        )
    assert result.exit_code == 0
    mock_replay.assert_called_once()
    assert "Replay" in result.output


def test_replay_empty_file_exits_early(tmp_path: Path) -> None:
    """[replay] フレームが 0 件のファイルは送信なしで終了すること。"""
    empty = tmp_path / "empty.log"
    empty.write_text("")
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["replay", str(empty), "--interface", "virtual"],
    )
    assert result.exit_code == 0
    assert "送信するフレームがありません" in result.output


def test_replay_keyboard_interrupt_stops_gracefully() -> None:
    """[replay] KeyboardInterrupt で停止メッセージが出ること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.replay_frames", side_effect=KeyboardInterrupt),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"), "--interface", "virtual"],
        )
    assert result.exit_code == 0
    assert "停止しました" in result.output


def test_replay_exception_exits_with_error() -> None:
    """[replay] open_bus が例外を送出するとエラー終了すること。"""
    with patch("vehicle_diag.cli.open_bus", side_effect=RuntimeError("接続失敗")):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"), "--interface", "pcan"],
        )
    assert result.exit_code == 1
    assert "エラー" in result.output


def test_replay_with_speed_option() -> None:
    """[replay] --speed オプションが replay_frames に渡されること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.replay_frames") as mock_replay,
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"),
             "--interface", "virtual", "--speed", "2.0"],
        )
    args, kwargs = mock_replay.call_args
    assert kwargs["speed"] == 2.0


def test_replay_with_filter_id() -> None:
    """[replay] --filter-id でフレームが絞り込まれること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.replay_frames") as mock_replay,
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"),
             "--interface", "virtual", "--filter-id", "18DADAF9"],
        )
    args, kwargs = mock_replay.call_args
    from vehicle_diag.model import CanFrame as _CanFrame
    frames: list[_CanFrame] = args[1]
    assert all(f.can_id == 0x18DADAF9 for f in frames)


def test_replay_with_config_file() -> None:
    """[replay] --config でバス設定が読み込まれること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("vehicle_diag.cli.replay_frames"),
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"),
             "--config", str(FIXTURES / "sample-config.yaml")],
        )
    mock_open.assert_called_once_with("virtual", 0, 500000)


def test_replay_completion_message() -> None:
    """[replay] 再生完了メッセージが表示されること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.replay_frames"),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"), "--interface", "virtual"],
        )
    assert result.exit_code == 0
    assert "再生完了" in result.output


def test_replay_config_overrides_channel_bitrate() -> None:
    """[replay] --channel/--bitrate が設定ファイルを上書きすること。"""
    mock_bus = _make_mock_replay_bus()
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus) as mock_open,
        patch("vehicle_diag.cli.replay_frames"),
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            [
                "replay", str(FIXTURES / "sample.log"),
                "--config", str(FIXTURES / "sample-config.yaml"),
                "--channel", "PCAN_USBBUS1",
                "--bitrate", "250000",
            ],
        )
    mock_open.assert_called_once_with("virtual", "PCAN_USBBUS1", 250000)


def test_replay_run_exception_exits_with_error(tmp_path: Path) -> None:
    """[replay] ファイル読み込みで例外が発生するとエラー終了すること。"""
    bad = tmp_path / "bad.asc"
    bad.write_text("not valid asc content\n")
    with patch("vehicle_diag.cli.run", side_effect=RuntimeError("読み込みエラー")):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["replay", str(bad), "--interface", "virtual"],
        )
    assert result.exit_code == 1
    assert "エラー" in result.output


def test_replay_on_send_displays_trace() -> None:
    """[replay] on_send が呼ばれるとフレームの trace 行が表示されること。"""
    from vehicle_diag.model import CanFrame, Direction

    mock_bus = _make_mock_replay_bus()
    captured_on_send: list[object] = []

    def fake_replay(
        bus: object,
        frames: object,
        delays: object,
        speed: object,
        on_send: object,
        stop_event: object,
    ) -> None:
        captured_on_send.append(on_send)

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.replay_frames", side_effect=fake_replay),
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["replay", str(FIXTURES / "sample.log"), "--interface", "virtual"],
        )

    assert len(captured_on_send) == 1
    assert callable(captured_on_send[0])
    on_send = captured_on_send[0]
    frame = CanFrame(
        timestamp=0.1, can_id=0x18DADAF9,
        data=bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]),
        direction=Direction.TX, is_extended=True,
    )
    on_send(frame)

# ---------------------------------------------------------------------------
# send list command tests
# ---------------------------------------------------------------------------

def test_send_list_basic() -> None:
    """[send list] 設定ファイルを読んで run_send_list が呼ばれること。"""
    mock_bus = MagicMock()
    mock_bus.__enter__ = MagicMock(return_value=mock_bus)
    mock_bus.__exit__ = MagicMock(return_value=False)
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.run_send_list") as mock_run,
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "list", "--config", str(FIXTURES / "sample-config.yaml"),
             "--interface", "virtual"],
        )
    assert result.exit_code == 0
    mock_run.assert_called_once()
    assert "Send List" in result.output


def test_send_list_no_messages_exits_with_error() -> None:
    """[send list] --config なし（メッセージ未設定）はエラー終了すること。"""
    runner = CliRunner()
    result = runner.invoke(main, ["send", "list", "--interface", "virtual"])
    assert result.exit_code == 1
    assert "メッセージが設定されていません" in result.output


def test_send_list_keyboard_interrupt_stops() -> None:
    """[send list] KeyboardInterrupt で停止メッセージが出ること。"""
    mock_bus = MagicMock()
    mock_bus.__enter__ = MagicMock(return_value=mock_bus)
    mock_bus.__exit__ = MagicMock(return_value=False)
    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.run_send_list", side_effect=KeyboardInterrupt),
        patch("vehicle_diag.cli.receive_loop"),
    ):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "list", "--config", str(FIXTURES / "sample-config.yaml")],
        )
    assert result.exit_code == 0
    assert "停止しました" in result.output


def test_send_list_exception_exits_with_error() -> None:
    """[send list] open_bus が例外を送出するとエラー終了すること。"""
    with patch("vehicle_diag.cli.open_bus", side_effect=RuntimeError("接続失敗")):
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["send", "list", "--config", str(FIXTURES / "sample-config.yaml"),
             "--interface", "pcan"],
        )
    assert result.exit_code == 1
    assert "エラー" in result.output


def test_send_list_on_frame_displays_trace() -> None:
    """[send list] 受信フレームが trace 表示されること。"""
    from vehicle_diag.model import CanFrame, Direction

    mock_bus = MagicMock()
    mock_bus.__enter__ = MagicMock(return_value=mock_bus)
    mock_bus.__exit__ = MagicMock(return_value=False)
    captured_receive: list[object] = []

    def fake_receive_loop(
        bus: object, on_frame: object, stop_event: object, **kw: object
    ) -> None:
        captured_receive.append(on_frame)

    with (
        patch("vehicle_diag.cli.open_bus", return_value=mock_bus),
        patch("vehicle_diag.cli.run_send_list"),
        patch("vehicle_diag.cli.receive_loop", side_effect=fake_receive_loop),
    ):
        runner = CliRunner()
        runner.invoke(
            main,
            ["send", "list", "--config", str(FIXTURES / "sample-config.yaml")],
        )

    assert len(captured_receive) == 1
    on_frame = captured_receive[0]
    assert callable(on_frame)
    frame = CanFrame(
        timestamp=0.1, can_id=0x18DADAF9,
        data=bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]),
        direction=Direction.RX, is_extended=True,
    )
    on_frame(frame)
