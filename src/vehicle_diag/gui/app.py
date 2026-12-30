"""Main window for vehicle-diag GUI."""

from __future__ import annotations

import sys

from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStatusBar,
    QTabWidget,
    QToolBar,
)

from vehicle_diag import __version__
from vehicle_diag.gui.widgets.analyze_tab import AnalyzeTab
from vehicle_diag.gui.widgets.send_tab import SendTab
from vehicle_diag.gui.widgets.stats_tab import StatsTab
from vehicle_diag.gui.widgets.trace_tab import TraceTab
from vehicle_diag.gui.worker import BusWorker
from vehicle_diag.model import CanFrame

_INTERFACES = ["virtual", "pcan", "kvaser", "socketcan", "serial"]
_BITRATES = [125_000, 250_000, 500_000, 1_000_000]


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._worker: BusWorker | None = None
        self._connected = False
        self.setWindowTitle(f"vehicle-diag  v{__version__}")
        self.resize(1100, 700)
        self._setup_toolbar()
        self._setup_tabs()
        self._setup_statusbar()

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

        tb.addSeparator()
        tb.addWidget(QLabel("bitrate:"))
        self._bitrate_spin = QSpinBox()
        self._bitrate_spin.setRange(10_000, 1_000_000)
        self._bitrate_spin.setSingleStep(125_000)
        self._bitrate_spin.setValue(500_000)
        self._bitrate_spin.setSuffix(" bps")
        tb.addWidget(self._bitrate_spin)

        tb.addSeparator()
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
        self._analyze_tab = AnalyzeTab()

        self._tabs.addTab(self._trace_tab, "Trace")
        self._tabs.addTab(self._stats_tab, "統計")
        self._tabs.addTab(self._send_tab, "送信")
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

    def _on_start(self) -> None:
        interface = self._iface_combo.currentText().strip()
        channel_text = self._channel_edit.text().strip()
        # channel は数値なら int に変換（virtual/socketcan は文字列も可）
        try:
            channel: str | int = int(channel_text)
        except ValueError:
            channel = channel_text
        bitrate = self._bitrate_spin.value()

        self._worker = BusWorker(interface, channel, bitrate)
        self._worker.frame_received.connect(self._on_frame_received)
        self._worker.error_occurred.connect(self._on_bus_error)
        self._worker.stopped.connect(self._on_bus_stopped)
        self._worker.start()

        self._stats_tab.set_bitrate(bitrate)
        self._stats_tab.reset()
        self._trace_tab.clear()

        self._start_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)
        self._iface_combo.setEnabled(False)
        self._channel_edit.setEnabled(False)
        self._bitrate_spin.setEnabled(False)
        self._connected = True
        self._status_label.setText(f"接続中: {interface}  ch={channel_text}  {bitrate} bps")

    def _on_stop(self) -> None:
        if self._worker is not None:
            self._worker.stop()

    @Slot()
    def _on_bus_stopped(self) -> None:
        self._worker = None
        self._send_tab.set_bus(None)
        self._connected = False
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        self._iface_combo.setEnabled(True)
        self._channel_edit.setEnabled(True)
        self._bitrate_spin.setEnabled(True)
        self._status_label.setText("切断")

    @Slot(str)
    def _on_bus_error(self, msg: str) -> None:
        QMessageBox.critical(self, "バスエラー", msg)
        self._on_bus_stopped()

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
        if self._worker is not None:
            self._worker.stop()
        super().closeEvent(event)


def run_gui() -> None:
    """Entry point for vehicle-diag gui command."""
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
