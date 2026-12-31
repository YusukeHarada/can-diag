"""README の GUI 画面 (docs/images/*.png) を撮り直す。

画面を変更したときに、リポジトリの最上位で実行する:
    python docs/capture_gui.py
日本語フォントが必要。疑似 ECU を使うため、CAN 機器は不要。
"""

import os
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

import can
from PySide6.QtCore import QPoint, QRect, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from vehicle_diag.bus import open_bus
from vehicle_diag.devices import Device
from vehicle_diag.gui.app import MainWindow
from vehicle_diag.simulator import CanSimulator, DoIPSimulator, SimulatedEcu

OUTPUT = Path("docs/images")


def wait_for(condition: Callable[[], object]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError("画面が想定した状態になりません")
        QApplication.processEvents()
        time.sleep(0.01)


def save(
    window: MainWindow, name: str, *marks: QWidget,
    menu: QMenu | None = None, first: int = 1, height: int | None = None,
) -> None:
    """画面を保存する。marks のウィジェットには first から順に番号を付ける。

    menu は「機器を選ぶ」の一覧。別のウィンドウなので、ボタンの下に重ねて描く。
    height を指定すると、画面の上からその高さまでを保存する。
    """
    QApplication.processEvents()
    image = window.grab(QRect(0, 0, window.width(), height or window.height()))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if menu is not None:
        button = window._device_btn
        painter.drawPixmap(button.mapTo(window, button.rect().bottomLeft()), menu.grab())
    font = painter.font()
    font.setBold(True)
    painter.setFont(font)
    for number, widget in enumerate(marks, first):
        corner = widget.mapTo(window, QPoint(0, 0))
        circle = QRectF(max(corner.x() - 17, 0), max(corner.y() - 11, 0), 20, 20)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#d32f2f"))
        painter.drawEllipse(circle)
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(circle, Qt.AlignmentFlag.AlignCenter, str(number))
    painter.end()
    image.save(str(OUTPUT / name))


def capture_can(window: MainWindow, bus: can.BusABC) -> None:
    window._start_btn.click()
    wait_for(lambda: window._diag_tab._shared)
    send = window._send_tab
    window._tabs.setCurrentWidget(send)
    send._type_combo.setCurrentIndex(1)
    send._send_btn.click()
    wait_for(send._send_btn.isEnabled)
    save(window, "gui-send.png", send._type_combo, send._uds_id, send._send_btn, send._resp_log)

    for value in (0x2F, 0x30, 0x31):
        bus.send(can.Message(
            arbitration_id=0x0CF00400, data=bytes([0, 0, 0, 0, value, 0, 0, 0])
        ))
    trace = window._trace_tab
    window._tabs.setCurrentWidget(trace)
    wait_for(lambda: trace._table.rowCount() >= 8)
    save(window, "gui-trace.png", window._device_btn, window._bitrate_spin,
         window._start_btn, window._stop_btn)
    window._stop_btn.click()
    wait_for(window._start_btn.isEnabled)


def capture_doip(window: MainWindow) -> None:
    diag = window._diag_tab
    window._tabs.setCurrentWidget(diag)
    diag._kind.setCurrentIndex(1)
    diag._did_file.setText("examples/dids.yaml")
    diag._connect_btn.click()
    wait_for(diag._run_btn.isEnabled)
    for did in ("F190", "9999", "F405"):
        diag._read_did.setText(did)
        diag._run_btn.click()
        wait_for(diag._run_btn.isEnabled)
    save(window, "gui-diag.png", diag._kind, diag._connect_btn, diag._service_combo,
         diag._run_btn, diag._log_view)

    diag._service_combo.setCurrentText("CSV 一括実行")
    diag._batch_input.setText("examples/uds_requests.csv")
    diag._batch_output.setText("result.csv")
    save_to = diag._batch_output.text()
    diag._batch_output.clear()  # 撮影では結果ファイルを作らない
    diag._log_view.clear()
    diag._run_btn.click()
    wait_for(diag._run_btn.isEnabled)
    diag._batch_output.setText(save_to)
    save(window, "gui-batch.png", diag._service_combo, diag._batch_input, diag._batch_output,
         diag._run_btn, diag._cancel_btn)


def capture_analyze(window: MainWindow) -> None:
    tab = window._analyze_tab
    window._tabs.setCurrentWidget(tab)
    tab._path_edit.setText("examples/sample.asc")
    tab._analyze_btn.click()
    wait_for(lambda: tab._trace_table.rowCount() and tab._analyze_btn.isEnabled())
    save(window, "gui-analyze.png", tab._path_edit, tab._analyze_btn)


def capture_other_devices(settings: QSettings) -> None:
    """Vector 以外の機器の一覧。見本の機器を使う。"""
    devices = [
        Device("pcan", "PCAN_USBBUS1", name="PCAN-USB"),
        Device("kvaser", "0", 67890, "Kvaser Leaf Light v2"),
        Device("socketcan", "can0"),
    ]
    window = MainWindow(settings)
    window.resize(960, 640)
    window.show()
    with patch("vehicle_diag.gui.app.find_devices", return_value=(devices, [])):
        window._device_btn.click()
        wait_for(window._device_btn.isEnabled)
    save(window, "gui-devices.png", menu=window._device_menu, height=130)
    window._device_menu.hide()
    window.close()


def capture_vn1610(settings: QSettings) -> None:
    """VN1610 の手順。実機の代わりに、見本の機器一覧と仮想バスの疑似 ECU を使う。"""
    devices = [Device("vector", str(i), 12345, f"VN1610 Channel {i + 1}") for i in range(2)]
    window = MainWindow(settings)
    window.resize(960, 640)
    window.show()
    with open_bus("virtual", "1", 500_000) as bus:
        ecu = CanSimulator(bus, 0x7E0)
        respond_slowly(ecu.ecu)
        thread = threading.Thread(target=ecu.serve_forever)
        thread.start()
        try:
            with (
                patch("vehicle_diag.gui.app.find_devices", return_value=(devices, [])),
                patch("vehicle_diag.gui.worker.open_bus",
                      lambda *_args, **_options: open_bus("virtual", "1", 500_000)),
            ):
                window._device_btn.click()
                wait_for(window._device_btn.isEnabled)
                menu = window._device_menu
                save(window, "gui-vn1610-select.png", window._device_btn, menu=menu)
                menu.actions()[0].trigger()
                menu.hide()
                window._start_btn.click()
                wait_for(lambda: window._diag_tab._shared)
            for value in range(0x2C, 0x32):
                bus.send(can.Message(
                    arbitration_id=0x280, data=bytes([0, 0, value, 0, 0, 0, 0, 0]),
                    is_extended_id=False,
                ))
            wait_for(lambda: window._trace_tab._table.rowCount() >= 6)
            save(window, "gui-vn1610-start.png", window._bitrate_spin, window._start_btn,
                 window._trace_tab._table, first=2)

            diag = window._diag_tab
            window._tabs.setCurrentWidget(diag)
            diag._request_id.setText("7E0")
            diag._connect_btn.click()
            wait_for(diag._run_btn.isEnabled)
            diag._read_did.setText("F190")
            diag._run_btn.click()
            wait_for(diag._run_btn.isEnabled)
            save(window, "gui-vn1610-diag.png", diag._request_id, diag._connect_btn,
                 diag._read_did, diag._run_btn, diag._log_view, first=5)
        finally:
            window.close()
            ecu.stop()
            thread.join()


def respond_slowly(ecu: SimulatedEcu) -> None:
    """実際の ECU のように少し待って応答させる。すぐ応答すると、一覧で要求と前後する。"""
    handle = ecu.handle

    def delayed(payload: bytes) -> bytes:
        time.sleep(0.02)
        return handle(payload)

    ecu.handle = delayed


def main() -> None:
    app = QApplication([])
    app.setStyle("Fusion")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, open_bus("virtual", "0", 500_000) as bus:
        window = MainWindow(QSettings(f"{tmp}/gui.ini", QSettings.Format.IniFormat))
        window.resize(960, 640)
        window.show()
        simulators = [CanSimulator(bus, 0x18DADAF9), DoIPSimulator()]
        respond_slowly(simulators[0].ecu)
        threads = [threading.Thread(target=s.serve_forever) for s in simulators]
        for thread in threads:
            thread.start()
        try:
            capture_can(window, bus)
            capture_doip(window)
            capture_analyze(window)
        finally:
            window.close()
            for simulator in simulators:
                simulator.stop()
            for thread in threads:
                thread.join()
        capture_other_devices(QSettings(f"{tmp}/devices.ini", QSettings.Format.IniFormat))
        capture_vn1610(QSettings(f"{tmp}/vn1610.ini", QSettings.Format.IniFormat))


if __name__ == "__main__":
    main()
