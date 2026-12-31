"""GUI のテスト。画面を出さずに、実際の操作の流れでシミュレータと通信する。"""

import os
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from vehicle_diag.bus import open_bus
from vehicle_diag.devices import Device, NoDeviceError
from vehicle_diag.gui.app import MainWindow
from vehicle_diag.gui.widgets.trace_table import TraceTable
from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.simulator import CanSimulator, DoIPSimulator

CHANNEL = "78"


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


def ini(folder: Path) -> QSettings:
    return QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat)


@pytest.fixture
def window(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[MainWindow]:
    dialogs: list[str] = []
    for name in ("warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda _p, _t, text: dialogs.append(text))
    w = MainWindow(ini(tmp_path))
    w.dialogs = dialogs
    w._channel_edit.setText(CHANNEL)
    w.show()
    yield w
    w.close()


@pytest.fixture
def can_ecu() -> Iterator[CanSimulator]:
    with open_bus("virtual", CHANNEL, 500000) as bus:
        sim = CanSimulator(bus, 0x18DADAF9, pending=1)
        thread = threading.Thread(target=sim.serve_forever)
        thread.start()
        yield sim
        sim.stop()
        thread.join()


@pytest.fixture
def doip_ecu() -> Iterator[DoIPSimulator]:
    sim = DoIPSimulator(port=0)
    thread = threading.Thread(target=sim.serve_forever)
    thread.start()
    yield sim
    sim.stop()
    thread.join()


def wait_for(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "待っていた状態になりません"
        QApplication.processEvents()
        time.sleep(0.005)


def start_can(w: MainWindow) -> None:
    w._start_btn.click()
    wait_for(lambda: w._status_label.text().startswith("接続中"))


def trace_text(w: MainWindow) -> str:
    return table_text(w._trace_tab._table)


def table_text(table: TraceTable) -> str:
    return "\n".join(
        " ".join(table.item(r, c).text() for c in range(table.columnCount()))
        for r in range(table.rowCount())
    )


def run_service(w: MainWindow, prefix: str) -> str:
    tab = w._diag_tab
    combo = tab._service_combo
    names = [combo.itemText(i) for i in range(combo.count())]
    combo.setCurrentIndex(next(i for i, name in enumerate(names) if name.startswith(prefix)))
    wait_for(tab._run_btn.isEnabled)
    tab._log_view.clear()
    tab._run_btn.click()
    wait_for(lambda: not tab._runner.busy)
    return tab._log_view.toPlainText()


def test_send_tab_needs_connection(window: MainWindow) -> None:
    window._send_tab._send_btn.click()
    assert "接続してから" in window.dialogs[0]


def test_send_tab_uds(window: MainWindow, can_ecu: CanSimulator) -> None:
    start_can(window)
    tab = window._send_tab
    tab._type_combo.setCurrentIndex(1)
    tab._send_btn.click()
    assert not tab._send_btn.isEnabled()
    wait_for(tab._send_btn.isEnabled)
    log = tab._resp_log.toPlainText()
    assert "requestCorrectlyReceivedResponsePending" in log
    assert "DID=0xF190" in log
    wait_for(lambda: "18DAF9DA" in trace_text(window))
    assert "TX 18DADAF9" in trace_text(window)
    assert "data=53 49 4D" in trace_text(window)  # 複数フレームの応答も解読される
    assert "仮想バス" in window._status_label.text()


def test_trace_shows_data(window: MainWindow) -> None:
    """解読できないフレームや CAN FD の長いデータも、中身を読める。"""
    tab = window._trace_tab
    tab.add_frame(CanFrame(1.0, 0x280, bytes([0, 0x2C, 0xFF]), Direction.RX, is_extended=False))
    assert "00000280 00 2C FF" in trace_text(window)
    tab.add_frame(CanFrame(2.0, 0x281, bytes(range(64)), Direction.RX, is_extended=False))
    item = tab._table.item(1, 3)
    assert item.toolTip() == item.text() == bytes(range(64)).hex(" ").upper()


@pytest.mark.parametrize(
    ("text", "ids", "warned"),
    [
        ("7E8", ["000007E8"], False),
        (" 0x7e8 ", ["000007E8"], False),
        ("000007E8", ["000007E8"], False),
        ("18DAF9DA", ["18DAF9DA"], False),
        ("", ["000007E8", "18DAF9DA"], False),
        ("7E8,", ["000007E8", "18DAF9DA"], True),
    ],
)
def test_trace_filter(window: MainWindow, text: str, ids: list[str], warned: bool) -> None:
    tab = window._trace_tab
    tab._filter_edit.setText(text)
    for can_id in (0x7E8, 0x18DAF9DA):
        tab.add_frame(CanFrame(1.0, can_id, b"\x00", Direction.RX, is_extended=can_id > 0x7FF))
    assert [tab._table.item(r, 2).text() for r in range(tab._table.rowCount())] == ids
    assert tab._filter_warning.isHidden() != warned


def test_analyze_tab_shows_data(window: MainWindow) -> None:
    tab = window._analyze_tab
    tab._path_edit.setText(str(Path(__file__).parent.parent / "examples" / "sample.asc"))
    tab._analyze_btn.click()
    wait_for(tab._analyze_btn.isEnabled)
    assert "18DADAF9 02 10 01 00" in table_text(tab._trace_table)


def test_send_tab_raw_and_j1939(window: MainWindow) -> None:
    with open_bus("virtual", CHANNEL, 500000) as peer:
        start_can(window)
        tab = window._send_tab
        tab._raw_id.setText("123")
        tab._raw_standard.setChecked(True)
        tab._send_btn.click()
        wait_for(tab._send_btn.isEnabled)
        tab._type_combo.setCurrentIndex(2)
        tab._send_btn.click()
        wait_for(tab._send_btn.isEnabled)
        raw, j1939 = peer.recv(1), peer.recv(1)
    assert (raw.arbitration_id, raw.is_extended_id) == (0x123, False)
    assert j1939.arbitration_id == 0x18DADAF9
    tab._j1939_pgn.setText("ZZ")
    tab._send_btn.click()
    assert "入力値が不正" in tab._resp_log.toPlainText()


def test_diag_on_can(window: MainWindow, can_ecu: CanSimulator) -> None:
    tab = window._diag_tab
    tab._connect_btn.click()
    assert "ツールバー" in tab._log_view.toPlainText()
    start_can(window)
    tab._connect_btn.click()
    assert "Data=53 49 4D" in run_service(window, "0x22")
    window._stop_btn.click()
    wait_for(lambda: tab._status.text() == "未接続")
    assert not tab._run_btn.isEnabled()
    wait_for(window._start_btn.isEnabled)


def test_diag_all_services_on_doip(
    window: MainWindow, doip_ecu: DoIPSimulator, tmp_path: Path
) -> None:
    tab = window._diag_tab
    log_file = tmp_path / "uds.jsonl"
    tab._kind.setCurrentIndex(1)
    tab._port.setValue(doip_ecu.port)
    tab._log_path.setText(str(log_file))
    tab._did_file.setText("none.yaml")
    tab._connect_btn.click()
    assert "none.yaml" in tab._log_view.toPlainText()
    tab._did_file.setText("examples/dids.yaml")
    tab._connect_btn.click()

    tab._session_type.setCurrentIndex(2)
    assert "P2*=5000ms" in run_service(window, "0x10")
    assert doip_ecu.ecu.dids[0xF186] == b"\x03"
    assert "DTC=0x012345" in run_service(window, "0x19")
    tab._write_data_edit.setText("4E 45 57")
    assert "[OK]" in run_service(window, "0x2E")
    assert "Data=4E 45 57" in run_service(window, "0x22")
    assert "[OK]" in run_service(window, "0x31")
    assert "[OK]" in run_service(window, "0x3E")
    assert "[OK]" in run_service(window, "0x14")
    assert "[OK]" in run_service(window, "0x11")
    tab._read_did.setText("F405")
    assert "冷却水温=50 ℃" in run_service(window, "0x22")
    tab._read_did.setText("9999")
    assert "[NRC]" in run_service(window, "0x22")
    tab._read_did.setText("XX")
    assert "16 進数" in run_service(window, "0x22")

    tab._keep_alive.setChecked(True)
    tab._keep_alive_timer.setInterval(10)
    wait_for(lambda: '"3E 80"' in log_file.read_text(encoding="utf-8"))
    tab._keep_alive.setChecked(False)
    wait_for(tab._disconnect_btn.isEnabled)
    tab._disconnect_btn.click()
    assert tab._status.text() == "未接続"


def test_diag_connection_error(window: MainWindow) -> None:
    sim = DoIPSimulator(port=0)
    sim.stop()
    sim.serve_forever()
    tab = window._diag_tab
    tab._kind.setCurrentIndex(1)
    tab._port.setValue(sim.port)
    tab._connect_btn.click()
    wait_for(tab._connect_btn.isEnabled)
    assert "接続できません" in tab._log_view.toPlainText()
    assert "確認: IP アドレスとポート" in tab._log_view.toPlainText()


def test_bus_error_returns_to_disconnected(window: MainWindow) -> None:
    window._iface_combo.setCurrentText("no_such_interface")
    window._start_btn.click()
    wait_for(window._start_btn.isEnabled)
    assert "確認: interface の名前" in window.dialogs[0]
    assert window._status_label.text() == "切断"


def test_inputs_are_restored(window: MainWindow, tmp_path: Path) -> None:
    window._iface_combo.setCurrentText("my_driver")
    window._bitrate_spin.setValue(250_000)
    tab = window._diag_tab
    tab._kind.setCurrentIndex(1)
    tab._ip.setText("192.168.0.10")
    tab._timeout.setValue(3.5)
    tab._write_data_edit.setText("01")
    window.close()
    settings = ini(tmp_path)
    settings.setValue("diag/port", "broken")

    again = MainWindow(settings)
    assert again._iface_combo.currentText() == "my_driver"
    assert again._channel_edit.text() == CHANNEL
    assert again._bitrate_spin.value() == 250_000
    tab = again._diag_tab
    assert tab._kind.currentIndex() == 1
    assert (tab._ip.text(), tab._port.value(), tab._timeout.value()) == ("192.168.0.10", 13400, 3.5)
    assert tab._write_data_edit.text() == ""
    again.close()


def test_vector_serial(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_open(*_args: object, **vector: object) -> None:
        calls.append(vector)
        raise ConnectionError("no device")

    monkeypatch.setattr("vehicle_diag.gui.worker.open_bus", fake_open)
    assert not window._serial_edit.isVisible()
    window._iface_combo.setCurrentText("vector")
    wait_for(window._serial_edit.isVisible)
    window._serial_edit.setText("abc")
    window._start_btn.click()
    assert "数字で" in window.dialogs[0]
    window._serial_edit.setText("12345")
    window._start_btn.click()
    wait_for(window._start_btn.isEnabled)
    assert calls == [{"serial": 12345}]


def connect_doip(w: MainWindow, sim: DoIPSimulator) -> None:
    tab = w._diag_tab
    tab._kind.setCurrentIndex(1)
    tab._port.setValue(sim.port)
    tab._connect_btn.click()
    wait_for(tab._run_btn.isEnabled)


def test_batch(window: MainWindow, doip_ecu: DoIPSimulator, tmp_path: Path) -> None:
    connect_doip(window, doip_ecu)
    tab = window._diag_tab
    assert "CSV ファイルを指定" in run_service(window, "CSV")
    source, output = tmp_path / "in.csv", tmp_path / "out.csv"
    tab._batch_input.setText(str(source))
    assert "in.csv" in run_service(window, "CSV")

    source.write_text("service_id,did,payload_hex\n10,,00\n", encoding="utf-8")
    assert "2 行目" in run_service(window, "CSV")
    source.write_text(
        "service_id,did,payload_hex\n22,F190,\n22,9999,\n3E,,80\n", encoding="utf-8"
    )
    tab._batch_output.setText(str(source))
    assert "入力と同じファイル" in run_service(window, "CSV")

    tab._batch_output.setText(str(output))
    log = run_service(window, "CSV")
    assert "SIMVIN00000000001" in log
    assert "成功=2  否定応答=1  エラー=0  未実行=0" in log
    assert len(output.read_text(encoding="utf-8").splitlines()) == 4
    tab._batch_stop.setChecked(True)
    assert "成功=1  否定応答=1  エラー=0  未実行=1" in run_service(window, "CSV")
    assert not tab._cancel_btn.isEnabled()


def test_batch_cancel_and_disconnect(
    window: MainWindow, doip_ecu: DoIPSimulator, tmp_path: Path
) -> None:
    source = tmp_path / "in.csv"
    source.write_text("service_id,did,payload_hex\n" + "3E,,80\n" * 50, encoding="utf-8")
    connect_doip(window, doip_ecu)
    tab = window._diag_tab
    tab._batch_input.setText(str(source))
    tab._service_combo.setCurrentText("CSV 一括実行")
    tab._run_btn.click()
    assert tab._cancel_btn.isEnabled()
    assert not tab._run_btn.isEnabled()
    wait_for(lambda: "(応答抑制)" in tab._log_view.toPlainText())
    tab._cancel_btn.click()
    wait_for(tab._run_btn.isEnabled)
    log = tab._log_view.toPlainText()
    assert "未実行=" in log
    assert "未実行=0" not in log

    source.write_text("service_id,did,payload_hex\n22,F190,\n22,F190,\n", encoding="utf-8")
    with patch.object(tab._service, "request", side_effect=ConnectionError("切断")):
        tab._run_btn.click()
        wait_for(lambda: tab._status.text() == "未接続")
    assert "未実行=1" in tab._log_view.toPlainText()


def test_choose_device(window: MainWindow) -> None:
    found = [
        Device("pcan", "PCAN_USBBUS1", name="PCAN-USB"),
        Device("vector", "1", 12345, "VN1610 Channel 2"),
    ]
    with patch("vehicle_diag.gui.app.find_devices", return_value=(found, ["kvaser の警告"])):
        window._device_btn.click()
        assert not window._device_btn.isEnabled()
        wait_for(window._device_btn.isEnabled)
    pcan, vector = window._device_menu.actions()
    assert vector.text() == "vector  1  VN1610 Channel 2  シリアル番号 12345"
    vector.trigger()
    assert window._iface_combo.currentText() == "vector"
    assert window._channel_edit.text() == "1"
    assert window._serial_edit.text() == "12345"
    pcan.trigger()
    assert window._channel_edit.text() == "PCAN_USBBUS1"
    window._device_menu.hide()

    error = NoDeviceError("見つかりません")
    with patch("vehicle_diag.gui.app.find_devices", side_effect=error):
        window._device_btn.click()
        wait_for(window._device_btn.isEnabled)
    assert window.dialogs == ["kvaser の警告", "見つかりません"]


def test_device_button_while_connected(window: MainWindow) -> None:
    release = threading.Event()

    def find() -> tuple[list[Device], list[str]]:
        release.wait(5)
        return [Device("pcan", "PCAN_USBBUS1")], []

    with patch("vehicle_diag.gui.app.find_devices", find):
        window._device_btn.click()
        start_can(window)
        release.set()
        wait_for(lambda: not window._device_search.busy)
    assert not window._device_btn.isEnabled()
    assert not window._device_menu.actions()  # 接続中は選ばせない
    window._stop_btn.click()
    wait_for(window._device_btn.isEnabled)
