"""diag / simulate コマンドのテスト。実際に TCP でシミュレータと通信する。"""

import threading
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner, Result

from vehicle_diag.cli import main
from vehicle_diag.simulator import DoIPSimulator
from vehicle_diag.transport.doip import DoIPTransport


@pytest.fixture(params=[0, 2], ids=["direct", "pending"])
def sim(request: pytest.FixtureRequest) -> Iterator[DoIPSimulator]:
    simulator = DoIPSimulator(port=0, pending=request.param)
    thread = threading.Thread(target=simulator.serve_forever)
    thread.start()
    yield simulator
    simulator.stop()
    thread.join()


def diag(port: int, *args: str) -> Result:
    return CliRunner().invoke(main, ["diag", "--ip", "127.0.0.1", "--port", str(port), *args])


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ("session 03", "P2=25ms  P2*=5000ms"),
        ("session extended", "[OK]  DiagnosticSessionControl 0x03"),
        ("routine Start 0201", "RoutineControl subFn=0x01"),
        ("rdbi F190 F18C", 'DID=0xF18C  Data=53 4E 2D 45 43 55 2D 30 30 34 32  "SN-ECU-0042"'),
        ("reset hard", "[OK]  ECUReset hard"),
        ("reset key-off-on", "[OK]"),
        ("clear-dtc", "group=0xFFFFFF"),
        ("read-dtc", "件数=2"),
        ("read-dtc --mask 01", "件数=1"),
        ("read-dtc --subfn 0a", "DTC=0x012345  status=0x08"),
        ("rdbi F190", "Data=53 49 4D 56 49 4E"),
        ("rdbi F190", '31  "SIMVIN00000000001"'),
        ("--did-file examples/dids.yaml rdbi F405", "Data=5A  冷却水温=50 ℃"),
        ("wdbi F190 --data 4E4557", "[OK]"),
        ("routine 01 0201", "Status=-"),
        ("routine 03 0201 --option AA", "Status=00"),
        ("tester-present", "[OK]  TesterPresent"),
        ("tester-present --suppress", "応答抑制"),
    ],
)
def test_success(sim: DoIPSimulator, args: str, expected: str) -> None:
    result = diag(sim.port, *args.split())
    assert result.exit_code == 0, result.output
    assert expected in result.output


def test_session_without_timing(sim: DoIPSimulator) -> None:
    with patch.object(sim.ecu, "handle", return_value=b"\x50\x03"):
        result = diag(sim.port, "session", "03")
    assert result.exit_code == 0
    assert "P2" not in result.output


def test_negative_response_exits_2(sim: DoIPSimulator, tmp_path: Path) -> None:
    log = tmp_path / "uds.jsonl"
    result = diag(sim.port, "--log-file", str(log), "rdbi", "9999")
    assert result.exit_code == 2
    assert "NRC=0x31 (requestOutOfRange)" in result.output
    assert '"nrc": "0x31"' in log.read_text(encoding="utf-8")


def test_unknown_target_address_exits_1(sim: DoIPSimulator) -> None:
    result = diag(sim.port, "--target-address", "2000", "rdbi", "F190")
    assert result.exit_code == 1
    assert "[ERROR]" in result.output


def test_connection_refused_exits_1() -> None:
    sim = DoIPSimulator(port=0)
    sim.stop()
    sim.serve_forever()
    result = diag(sim.port, "rdbi", "F190")
    assert result.exit_code == 1
    assert "[ERROR]" in result.output


@pytest.mark.parametrize(
    "args", ["rdbi ZZ", "wdbi F190 --data XYZ", "session 00", "routine 09 0201"]
)
def test_bad_values_exit_1(sim: DoIPSimulator, args: str) -> None:
    assert diag(sim.port, *args.split()).exit_code == 1


def test_missing_ip_exits_1_but_help_works() -> None:
    result = CliRunner().invoke(main, ["diag", "rdbi", "F190"])
    assert result.exit_code == 1
    assert "--ip" in result.output
    assert CliRunner().invoke(main, ["diag", "rdbi", "--help"]).exit_code == 0


def test_transport_requires_connection() -> None:
    transport = DoIPTransport("127.0.0.1")
    transport.disconnect()  # 未接続でもエラーにならない
    with pytest.raises(ConnectionError):
        transport.send(b"\x3e\x00")


def test_simulate_command() -> None:
    with patch.object(DoIPSimulator, "serve_forever", side_effect=KeyboardInterrupt):
        result = CliRunner().invoke(main, ["simulate", "--port", "0"])
    assert result.exit_code == 0
    assert "停止しました" in result.output


def test_simulate_stops_normally() -> None:
    with patch.object(DoIPSimulator, "serve_forever"):
        assert CliRunner().invoke(main, ["simulate", "--port", "0"]).exit_code == 0


def test_simulate_port_in_use(sim: DoIPSimulator) -> None:
    result = CliRunner().invoke(main, ["simulate", "--port", str(sim.port)])
    assert result.exit_code == 1
    assert "[ERROR]" in result.output


def test_target_from_config(sim: DoIPSimulator, tmp_path: Path) -> None:
    config = tmp_path / "c.yaml"
    config.write_text(
        f"diag: {{ip: 127.0.0.1, port: {sim.port}, target_address: 0x2000}}", encoding="utf-8"
    )
    base = ["diag", "--config", str(config)]
    wrong = CliRunner().invoke(main, [*base, "rdbi", "F190"])
    assert wrong.exit_code == 1
    assert "確認: ECU の論理アドレス" in wrong.output
    options = ["--target-address", "1000", "--source-address", "0E00", "--timeout", "3"]
    result = CliRunner().invoke(main, [*base, *options, "rdbi", "F190"])
    assert result.exit_code == 0, result.output
    assert "仮想バス" not in result.output


def test_id_option_overrides_configured_target(tmp_path: Path) -> None:
    """設定ファイルが DoIP でも、--id を指定すれば CAN で接続すること。"""
    config = tmp_path / "c.yaml"
    config.write_text("interface: no_such\ndiag: {ip: 127.0.0.1}", encoding="utf-8")
    args = ["diag", "--config", str(config), "--id", "7E0", "--response-id", "7E8", "rdbi", "F190"]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 1
    assert "no_such (channel=0) に接続できません" in result.output


def test_did_file_from_config_is_relative_to_config(sim: DoIPSimulator, tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "0xF40C: {name: Ne, type: uint16, scale: 0.25, unit: rpm}", encoding="utf-8"
    )
    config = tmp_path / "c.yaml"
    config.write_text(
        f"diag: {{ip: 127.0.0.1, port: {sim.port}, did_file: d.yaml}}", encoding="utf-8"
    )
    requests, output = tmp_path / "in.csv", tmp_path / "out.csv"
    requests.write_text("service_id,did,payload_hex\n22,F40C,\n22,9999,\n", encoding="utf-8")
    result = CliRunner().invoke(
        main, ["diag", "--config", str(config), "batch", str(requests), "--output", str(output)]
    )
    assert "62 F4 0C 0C 80  Ne=800.00 rpm" in result.output
    assert "Ne=800.00 rpm" in output.read_text(encoding="utf-8")


def test_broken_did_file(tmp_path: Path) -> None:
    config = tmp_path / "c.yaml"
    config.write_text("diag: {ip: 127.0.0.1, did_file: none.yaml}", encoding="utf-8")
    result = CliRunner().invoke(main, ["diag", "--config", str(config), "rdbi", "F190"])
    assert result.exit_code == 1
    assert "none.yaml" in result.output


@pytest.mark.parametrize("args", [("session", "extend"), ("routine", "begin", "0201")])
def test_unknown_name_is_rejected(args: tuple[str, ...]) -> None:
    result = diag(1, *args)
    assert result.exit_code == 1
    assert "16進数で指定してください" in result.output


def test_rdbi_continues_after_failures(sim: DoIPSimulator) -> None:
    negative = diag(sim.port, "rdbi", "9999", "F405")
    assert negative.exit_code == 2
    assert "[NRC]" in negative.output
    assert "DID=0xF405  Data=5A" in negative.output

    answer = sim.ecu.handle
    with patch.object(sim.ecu, "handle", lambda p: b"" if p[2] == 0x90 else answer(p)):
        failed = diag(sim.port, "--timeout", "0.3", "rdbi", "F190", "9999", "F405")
    assert failed.exit_code == 1
    assert "[ERROR] ReadDataByIdentifier DID=0xF190" in failed.output
    assert "DID=0xF405  Data=5A" in failed.output


def test_negative_response_to_write(sim: DoIPSimulator) -> None:
    result = diag(sim.port, "wdbi", "9999", "--data", "00")
    assert result.exit_code == 2
    assert "[NRC]" in result.output
