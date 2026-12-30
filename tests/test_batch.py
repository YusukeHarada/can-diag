"""CSV 一括実行のテスト。"""

import csv
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from vehicle_diag.cli import main
from vehicle_diag.simulator import DoIPSimulator
from vehicle_diag.transport import Transport
from vehicle_diag.uds.batch import BatchRequest, read_requests, run_batch
from vehicle_diag.uds.definitions import MIN_REQUEST_LENGTH, SERVICE_NAMES
from vehicle_diag.uds.service import DiagnosticService
from vehicle_diag.uds.services import check_request, expected_echo

HEADER = "service_id,did,payload_hex\n"
SAMPLE = Path(__file__).parent.parent / "examples" / "uds_requests.csv"


@pytest.fixture
def write_csv(tmp_path: Path) -> Iterator[Path]:
    yield tmp_path / "in.csv"


@pytest.fixture
def port() -> Iterator[int]:
    sim = DoIPSimulator(port=0)
    thread = threading.Thread(target=sim.serve_forever)
    thread.start()
    yield sim.port
    sim.stop()
    thread.join()


class ScriptedTransport(Transport):
    """1 回の受信ごとに、応答または例外を 1 つ返す。尽きたら TimeoutError。"""

    def __init__(self, *script: str | Exception) -> None:
        self._script = list(script)
        self.sent: list[bytes] = []

    def connect(self) -> None: ...

    def disconnect(self) -> None: ...

    def send(self, payload: bytes) -> None:
        self.sent.append(payload)

    def receive(self, timeout: float) -> bytes:
        item = self._script.pop(0) if self._script else TimeoutError("timeout")
        if isinstance(item, Exception):
            raise item
        return bytes.fromhex(item)


def requests(*payloads: str) -> list[BatchRequest]:
    return [BatchRequest(i + 2, bytes.fromhex(p)) for i, p in enumerate(payloads)]


# --- CSV の読み込み ---


def test_read_requests(write_csv: Path) -> None:
    write_csv.write_text(
        "\ufeff" + HEADER + "0x22,0xF190,\n2e,f187,12 34\n\n0x3E,,0_0\n0x37\n", encoding="utf-8"
    )
    assert read_requests(write_csv) == [
        BatchRequest(2, b"\x22\xf1\x90"),
        BatchRequest(3, b"\x2e\xf1\x87\x12\x34"),
        BatchRequest(5, b"\x3e\x00"),
        BatchRequest(6, b"\x37"),
    ]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (",0xF190,", "service_id が空"),
        ("0x100,,", "service_id が範囲外"),
        ("-1,,", "service_id が範囲外"),
        ("XX,,", "service_id は 16 進数"),
        ("0x22,0x10000,", "did が範囲外"),
        ("0x10,0xF190,03", "did は指定できません"),
        ("0x22,0xF190,ABC", "payload_hex"),
        ("0x22,0xF190,,x", "列が多すぎます"),
        ("0x22,,", "3 バイト以上"),
        ("0x14,,", "4 バイト以上"),
        ("0x3E,,01", "サブファンクション"),
        ("0x2F,0xF190,04", "サブファンクション"),
        ("0x01,,00", "未対応の SID"),
    ],
)
def test_invalid_rows(write_csv: Path, row: str, message: str) -> None:
    write_csv.write_text(f"{HEADER}0x3E,,00\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=message) as exc:
        read_requests(write_csv)
    assert "3 行目" in str(exc.value)


def test_all_errors_are_reported_together(write_csv: Path) -> None:
    write_csv.write_text(HEADER + "0x22,,\n0x3E,,00\nXX,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="(?s)2 行目.*4 行目"):
        read_requests(write_csv)


@pytest.mark.parametrize(
    ("text", "message"), [("", "service_id, did"), ("service_id\n", "did"), (HEADER, "ありません")]
)
def test_invalid_file(write_csv: Path, text: str, message: str) -> None:
    write_csv.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_requests(write_csv)


def test_check_request() -> None:
    check_request(b"\x3e\x80")  # 応答抑制ビットは値の確認から除く
    check_request(b"\x2f\xf1\x90\x03")
    with pytest.raises(ValueError, match="サブファンクション"):
        check_request(b"\x2a\x81")  # 0x2A には応答抑制ビットがない
    assert set(MIN_REQUEST_LENGTH) == set(SERVICE_NAMES) - {0x37}


@pytest.mark.parametrize(
    ("request_hex", "echo"),
    [
        ("22F190", "F190"),
        ("1083", "03"),
        ("31010201AA", "010201"),
        ("360122", "01"),
        ("2A01F2", ""),
        ("14FFFFFF", ""),
        ("10", ""),
    ],
)
def test_expected_echo(request_hex: str, echo: str) -> None:
    assert expected_echo(bytes.fromhex(request_hex)) == bytes.fromhex(echo)


# --- 実行 ---


def test_late_response_is_not_taken_as_next_answer() -> None:
    """1 行目がタイムアウトした後に届いた応答を、2 行目の応答とみなさない。"""
    transport = ScriptedTransport(TimeoutError("timeout"), "62F19041", "62F18C42")
    results = list(run_batch(DiagnosticService(transport), requests("22F190", "22F18C")))
    assert [r.status for r in results] == ["error", "positive"]
    assert results[1].response == bytes.fromhex("62F18C42")


def test_suppressed_requests() -> None:
    transport = ScriptedTransport("7F1012", TimeoutError("timeout"), "7F1078")
    results = list(run_batch(DiagnosticService(transport), requests("1083", "3E80", "1083")))
    assert [r.status for r in results] == ["negative", "suppressed", "error"]
    assert "最終応答" in results[2].message


def test_connection_loss_stops_the_batch() -> None:
    transport = ScriptedTransport(ConnectionResetError("reset"), "7E00")
    results = list(run_batch(DiagnosticService(transport), requests("3E00", "3E00")))
    assert [r.status for r in results] == ["error"]
    assert len(transport.sent) == 1


def test_stop_on_error() -> None:
    transport = ScriptedTransport("7E00", "7F2231", "7E00")
    results = run_batch(
        DiagnosticService(transport), requests("3E00", "229999", "3E00"), stop_on_error=True
    )
    assert [r.status for r in results] == ["positive", "negative"]


# --- コマンド ---


def batch(port: int, *args: str) -> Result:
    return CliRunner().invoke(
        main, ["diag", "--ip", "127.0.0.1", "--port", str(port), "batch", *args]
    )


def test_batch_sample(port: int, tmp_path: Path) -> None:
    output = tmp_path / "out.csv"
    result = batch(port, str(SAMPLE), "--output", str(output))
    assert result.exit_code == 0, result.output
    assert "成功=8  否定応答=0  エラー=0  未実行=0" in result.output
    with output.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 8
    assert rows[3]["response_hex"] == "62 F1 90 4E 45 57 56 49 4E"
    assert rows[6]["status"] == "suppressed"


def test_batch_exit_codes(port: int, write_csv: Path) -> None:
    write_csv.write_text(HEADER + "0x22,0x9999,\n0x3E,,00\n", encoding="utf-8")
    result = batch(port, str(write_csv))
    assert result.exit_code == 2
    assert "NRC=0x31 (requestOutOfRange)" in result.output
    assert "成功=1" in result.output
    result = batch(port, str(write_csv), "--stop-on-error")
    assert result.exit_code == 2
    assert "未実行=1" in result.output
    result = CliRunner().invoke(
        main, ["diag", "--id", "7E0", "--timeout", "0.05", "batch", str(write_csv)]
    )
    assert result.exit_code == 1
    assert "エラー=2" in result.output


def test_batch_skip_check(port: int, write_csv: Path) -> None:
    write_csv.write_text(HEADER + "0x3E,,01\n", encoding="utf-8")
    assert batch(port, str(write_csv)).exit_code == 1
    assert batch(port, str(write_csv), "--skip-check").exit_code == 2


def test_batch_dry_run_needs_no_target() -> None:
    result = CliRunner().invoke(main, ["diag", "batch", str(SAMPLE), "--dry-run"])
    assert result.exit_code == 0
    assert "22 F1 90" in result.output
    assert "送信していません" in result.output


def test_batch_refuses_to_overwrite_input(write_csv: Path) -> None:
    text = HEADER + "0x3E,,00\n"
    write_csv.write_text(text, encoding="utf-8")
    assert batch(1, str(write_csv), "--output", str(write_csv)).exit_code == 1
    assert write_csv.read_text(encoding="utf-8") == text
