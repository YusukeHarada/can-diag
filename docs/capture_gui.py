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

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

import can
from PySide6.QtCore import QPoint, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from vehicle_diag.bus import open_bus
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


def save(window: MainWindow, name: str, *marks: QWidget) -> None:
    """画面を保存する。marks のウィジェットには 1 から順に番号を付ける。"""
    QApplication.processEvents()
    image = window.grab()
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = painter.font()
    font.setBold(True)
    painter.setFont(font)
    for number, widget in enumerate(marks, 1):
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


if __name__ == "__main__":
    main()
