"""Trace tab: real-time frame list with UDS/J1939 decode."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.trace import TraceBuilder

_COLOR_RX = QColor("#1a3a1a")
_COLOR_TX = QColor("#1a1a3a")
_COLOR_ERR = QColor("#3a1a1a")

_HEADERS = ["タイムスタンプ", "方向", "CAN-ID", "デコード"]
_MAX_ROWS = 5000  # 高負荷時のメモリ増大を防ぐ上限


class TraceTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._builder = TraceBuilder()
        self._filter_id = ""
        self._auto_scroll = True
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # --- toolbar ---
        toolbar = QHBoxLayout()

        toolbar.addWidget(QLabel("CAN-IDフィルタ:"))
        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText("例: 18DADAF9")
        self._filter_edit.setMaximumWidth(140)
        self._filter_edit.textChanged.connect(self._on_filter_changed)
        toolbar.addWidget(self._filter_edit)

        self._uds_cb = QCheckBox("UDS")
        self._uds_cb.setChecked(True)
        self._uds_cb.toggled.connect(self._on_uds_toggled)
        toolbar.addWidget(self._uds_cb)

        self._j1939_cb = QCheckBox("J1939")
        self._j1939_cb.setChecked(True)
        self._j1939_cb.toggled.connect(self._on_j1939_toggled)
        toolbar.addWidget(self._j1939_cb)

        self._auto_scroll_cb = QCheckBox("自動スクロール")
        self._auto_scroll_cb.setChecked(True)
        self._auto_scroll_cb.toggled.connect(lambda v: setattr(self, "_auto_scroll", v))
        toolbar.addWidget(self._auto_scroll_cb)

        clear_btn = QPushButton("クリア")
        clear_btn.clicked.connect(self.clear)
        toolbar.addWidget(clear_btn)

        toolbar.addStretch()
        self._count_label = QLabel("0 フレーム")
        toolbar.addWidget(self._count_label)

        layout.addLayout(toolbar)

        # --- table ---
        self._table = QTableWidget(0, len(_HEADERS))
        self._table.setHorizontalHeaderLabels(_HEADERS)
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.verticalHeader().setVisible(False)
        self._table.setAlternatingRowColors(False)
        layout.addWidget(self._table)

    def add_frame(self, frame: CanFrame) -> None:
        row = self._builder.add(frame)  # 表示しないフレームも、組み立てのために渡す
        if self._filter_id and f"{frame.can_id:08X}" != self._filter_id.upper():
            return

        # 上限超過時は先頭行を削除してメモリを一定に保つ
        while self._table.rowCount() >= _MAX_ROWS:
            self._table.removeRow(0)

        row_idx = self._table.rowCount()
        self._table.insertRow(row_idx)

        decode_text = ""
        if row.j1939 is not None:
            decode_text = str(row.j1939)
        if row.uds is not None:
            uds_str = row.uds.summary()
            decode_text = f"{decode_text}  {uds_str}".strip() if decode_text else uds_str
        items = [
            QTableWidgetItem(f"{row.timestamp:.6f}"),
            QTableWidgetItem(str(row.direction)),
            QTableWidgetItem(f"{row.can_id:08X}"),
            QTableWidgetItem(decode_text),
        ]

        if frame.is_error:
            bg = _COLOR_ERR
        elif frame.direction == Direction.RX:
            bg = _COLOR_RX
        else:
            bg = _COLOR_TX

        for item in items:
            item.setBackground(bg)
            item.setForeground(QColor("white"))
        for col, item in enumerate(items):
            self._table.setItem(row_idx, col, item)

        self._count_label.setText(f"{self._table.rowCount()} フレーム")

        if self._auto_scroll:
            self._table.scrollToBottom()

    def clear(self) -> None:
        self._table.setRowCount(0)
        self._builder = TraceBuilder(
            enable_uds=self._uds_cb.isChecked(), enable_j1939=self._j1939_cb.isChecked()
        )
        self._count_label.setText("0 フレーム")

    def _on_filter_changed(self, text: str) -> None:
        self._filter_id = text.strip()

    def _on_uds_toggled(self, checked: bool) -> None:
        self._builder.enable_uds = checked

    def _on_j1939_toggled(self, checked: bool) -> None:
        self._builder.enable_j1939 = checked
