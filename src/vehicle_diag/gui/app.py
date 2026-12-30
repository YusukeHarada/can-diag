"""Main window for vehicle-diag GUI."""

from __future__ import annotations

import sys

from PySide6.QtCore import QSettings, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStatusBar,
    QTabWidget,
    QToolBar,
)

from vehicle_diag import __version__
from vehicle_diag.bus import VectorOptions
from vehicle_diag.devices import Device, find_devices
from vehicle_diag.gui import remember
from vehicle_diag.gui.widgets.analyze_tab import AnalyzeTab
from vehicle_diag.gui.widgets.diag_tab import DiagTab
from vehicle_diag.gui.widgets.send_tab import SendTab
from vehicle_diag.gui.widgets.stats_tab import StatsTab
from vehicle_diag.gui.widgets.trace_tab import TraceTab
from vehicle_diag.gui.worker import BusWorker, TaskRunner
from vehicle_diag.model import CanFrame
from vehicle_diag.shared_bus import SharedBus

_INTERFACES = ["virtual", "pcan", "kvaser", "vector", "socketcan", "serial", "udp_multicast"]
_BITRATES = [125_000, 250_000, 500_000, 1_000_000]


class MainWindow(QMainWindow):
    def __init__(self, settings: QSettings | None = None) -> None:
        """settings: 前回の入力の保存先。省略時は OS ごとの標準の場所。"""
        super().__init__()
        self._worker: BusWorker | None = None
        self._device_search = TaskRunner(self)
        self.setWindowTitle(f"vehicle-diag  v{__version__}")
        self.resize(1100, 700)
        self._setup_toolbar()
        self._setup_tabs()
        self._setup_statusbar()
        self._settings = settings or QSettings("vehicle-diag", "vehicle-diag")
        self._remembered: dict[str, remember.Field] = {
            "can/interface": self._iface_combo,
            "can/channel": self._channel_edit,
            "can/bitrate": self._bitrate_spin,
            "can/vector_serial": self._serial_edit,
            **self._send_tab.remembered_fields(),
            **self._diag_tab.remembered_fields(),
        }
        remember.restore(self._settings, self._remembered)

    # ------------------------------------------------------------------
    # UI setup
    # ------------------------------------------------------------------

    def _setup_toolbar(self) -> None:
        tb = QToolBar("接続設定")
        tb.setMovable(False)
        self.addToolBar(tb)

        tb.addWidget(QLabel("interface:"))
        self._iface_combo = QComboBox()
        self._iface_combo.addItems(_INTERFACES)
        self._iface_combo.setEditable(True)
        tb.addWidget(self._iface_combo)

        tb.addSeparator()
        tb.addWidget(QLabel("channel:"))
        self._channel_edit = QLineEdit("0")
        self._channel_edit.setMaximumWidth(120)
        tb.addWidget(self._channel_edit)
        self._device_btn = QPushButton("機器を選ぶ")
        self._device_btn.setToolTip("つながっている CAN 機器を探し、選んだ機器の値を入力します")
        self._device_btn.clicked.connect(self._on_find_devices)
        self._device_menu = QMenu(self)
        tb.addWidget(self._device_btn)

        tb.addSeparator()
        tb.addWidget(QLabel("bitrate:"))
        self._bitrate_spin = QSpinBox()
        self._bitrate_spin.setRange(10_000, 1_000_000)
        self._bitrate_spin.setSingleStep(125_000)
        self._bitrate_spin.setValue(500_000)
        self._bitrate_spin.setSuffix(" bps")
        tb.addWidget(self._bitrate_spin)

        tb.addSeparator()
        self._serial_edit = QLineEdit()
        self._serial_edit.setPlaceholderText("シリアル番号（空欄可）")
        self._serial_edit.setToolTip(
            "空欄の場合は、Vector Hardware Config で CANalyzer に割り当てた機器を使います"
        )
        self._serial_edit.setMaximumWidth(150)
        serial_action = tb.addWidget(self._serial_edit)
        serial_action.setVisible(False)
        self._iface_combo.currentTextChanged.connect(
            lambda text: serial_action.setVisible(text.strip() == "vector")
        )
        self._start_btn = QPushButton("▶ 開始")
        self._start_btn.setStyleSheet("QPushButton { color: #00cc00; font-weight: bold; }")
        self._start_btn.clicked.connect(self._on_start)
        tb.addWidget(self._start_btn)

        self._stop_btn = QPushButton("■ 停止")
        self._stop_btn.setStyleSheet("QPushButton { color: #cc0000; font-weight: bold; }")
        self._stop_btn.setEnabled(False)
        self._stop_btn.clicked.connect(self._on_stop)
        tb.addWidget(self._stop_btn)

    def _setup_tabs(self) -> None:
        self._tabs = QTabWidget()

        self._trace_tab = TraceTab()
        self._stats_tab = StatsTab()
        self._send_tab = SendTab()
        self._diag_tab = DiagTab()
        self._analyze_tab = AnalyzeTab()

        self._tabs.addTab(self._trace_tab, "Trace")
        self._tabs.addTab(self._stats_tab, "統計")
        self._tabs.addTab(self._send_tab, "送信")
        self._tabs.addTab(self._diag_tab, "診断")
        self._tabs.addTab(self._analyze_tab, "ログ解析")

        self.setCentralWidget(self._tabs)

    def _setup_statusbar(self) -> None:
        self._statusbar = QStatusBar()
        self.setStatusBar(self._statusbar)
        self._status_label = QLabel("未接続")
        self._statusbar.addWidget(self._status_label)

    # ------------------------------------------------------------------
    # Connection control
    # ------------------------------------------------------------------

    def _on_find_devices(self) -> None:
        self._device_btn.setEnabled(False)
        self._device_btn.setText("検索中...")
        self._device_search.run(
            find_devices, self._on_devices_found, self._on_device_search_error
        )

    def _finish_device_search(self) -> None:
        self._device_btn.setText("機器を選ぶ")
        self._device_btn.setEnabled(self._worker is None)

    def _on_device_search_error(self, exc: Exception) -> None:
        self._finish_device_search()
        QMessageBox.warning(self, "機器の検索", str(exc))

    def _on_devices_found(self, result: object) -> None:
        assert isinstance(result, tuple)
        devices, warnings = result
        self._finish_device_search()
        if self._worker is not None:  # 検索中に接続した
            return
        if warnings:
            QMessageBox.warning(self, "機器の検索", "\n".join(warnings))
        self._device_menu.clear()
        for device in devices:
            self._device_menu.addAction(
                device.describe(), lambda device=device: self._use_device(device)
            )
        self._device_menu.popup(self._device_btn.mapToGlobal(self._device_btn.rect().bottomLeft()))

    def _use_device(self, device: Device) -> None:
        self._iface_combo.setCurrentText(device.interface)
        self._channel_edit.setText(device.channel)
        if device.interface == "vector":
            self._serial_edit.setText("" if device.serial is None else str(device.serial))

    def _on_start(self) -> None:
        interface = self._iface_combo.currentText().strip()
        channel_text = self._channel_edit.text().strip()
        # channel は数値なら int に変換（virtual/socketcan は文字列も可）
        try:
            channel: str | int = int(channel_text)
        except ValueError:
            channel = channel_text
        bitrate = self._bitrate_spin.value()

        self._connection_text = f"{interface}  ch={channel_text}  {bitrate} bps"
        vector: VectorOptions = {}
        serial_text = self._serial_edit.text().strip()
        if interface == "vector" and serial_text:
            try:
                vector["serial"] = int(serial_text)
            except ValueError:
                QMessageBox.warning(
                    self, "入力エラー", f"シリアル番号は数字で入力してください: {serial_text}"
                )
                return
        self._worker = BusWorker(interface, channel, bitrate, **vector)
        self._worker.connected.connect(self._on_bus_connected)
        self._worker.frame_received.connect(self._on_frame_received)
        self._worker.error_occurred.connect(self._on_bus_error)
        self._worker.stopped.connect(self._on_bus_stopped)
        self._worker.start()

        self._stats_tab.set_bitrate(bitrate)
        self._stats_tab.reset()
        self._trace_tab.clear()

        self._start_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)
        self._device_btn.setEnabled(False)
        self._iface_combo.setEnabled(False)
        self._channel_edit.setEnabled(False)
        self._bitrate_spin.setEnabled(False)
        self._serial_edit.setEnabled(False)
        self._status_label.setText(f"接続しています: {self._connection_text}")

    def _on_stop(self) -> None:
        if self._worker is not None:
            self._worker.stop()

    @Slot(object)
    def _on_bus_connected(self, shared: SharedBus) -> None:
        self._send_tab.set_bus(shared)
        self._diag_tab.set_bus(shared)
        note = ""
        if self._iface_combo.currentText().strip() == "virtual":
            note = "  （仮想バス: 実際の CAN とは送受信しません）"
        self._status_label.setText(f"接続中: {self._connection_text}{note}")

    @Slot()
    def _on_bus_stopped(self) -> None:
        self._worker = None
        self._send_tab.set_bus(None)
        self._diag_tab.set_bus(None)
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        self._iface_combo.setEnabled(True)
        self._device_btn.setEnabled(not self._device_search.busy)
        self._channel_edit.setEnabled(True)
        self._bitrate_spin.setEnabled(True)
        self._serial_edit.setEnabled(True)
        self._status_label.setText("切断")

    @Slot(str)
    def _on_bus_error(self, msg: str) -> None:
        # 切断後の表示は、続けて届く stopped で行う
        QMessageBox.critical(self, "バスエラー", msg)

    # ------------------------------------------------------------------
    # Frame handling
    # ------------------------------------------------------------------

    @Slot(object)
    def _on_frame_received(self, frame: CanFrame) -> None:
        self._trace_tab.add_frame(frame)
        self._stats_tab.add_frame(frame)

    # ------------------------------------------------------------------
    # Close
    # ------------------------------------------------------------------

    def closeEvent(self, event: object) -> None:
        remember.save(self._settings, self._remembered)
        if self._worker is not None:
            self._worker.stop()
            self._worker.wait(1.0)
        self._diag_tab.close_connection()
        super().closeEvent(event)


def run_gui() -> None:
    """Entry point for vehicle-diag gui command."""
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
