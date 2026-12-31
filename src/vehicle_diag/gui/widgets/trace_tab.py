"""Trace tab: real-time frame list with UDS/J1939 decode."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from vehicle_diag.gui.widgets.trace_table import TraceTable
from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.trace import TraceBuilder

_COLOR_RX = QColor("#1a3a1a")
_COLOR_TX = QColor("#1a1a3a")
_COLOR_ERR = QColor("#3a1a1a")

_MAX_ROWS = 5000  # 高負荷時のメモリ増大を防ぐ上限


class TraceTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._builder = TraceBuilder()
        self._filter_id: int | None = None
        self._auto_scroll = True
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # --- toolbar ---
        toolbar = QHBoxLayout()

        toolbar.addWidget(QLabel("CAN-IDフィルタ:"))
        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText("例: 7E8")
        self._filter_edit.setMaximumWidth(140)
        self._filter_edit.textChanged.connect(self._on_filter_changed)
        toolbar.addWidget(self._filter_edit)
        self._filter_warning = QLabel("16 進数で入力してください（絞り込みなし）")
        self._filter_warning.setStyleSheet("color: #d32f2f")
        self._filter_warning.hide()
        toolbar.addWidget(self._filter_warning)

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
        self._table = TraceTable()
        layout.addWidget(self._table)

    def add_frame(self, frame: CanFrame) -> None:
        row = self._builder.add(frame)  # 表示しないフレームも、組み立てのために渡す
        if self._filter_id is not None and frame.can_id != self._filter_id:
            return

        # 上限超過時は先頭行を削除してメモリを一定に保つ
        while self._table.rowCount() >= _MAX_ROWS:
            self._table.removeRow(0)

        if frame.is_error:
            bg = _COLOR_ERR
        elif frame.direction == Direction.RX:
            bg = _COLOR_RX
        else:
            bg = _COLOR_TX

        self._table.add_row(row, bg)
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
        try:
            self._filter_id = int(text, 16) if text.strip() else None
        except ValueError:
            self._filter_id = None
            self._filter_warning.show()
        else:
            self._filter_warning.hide()

    def _on_uds_toggled(self, checked: bool) -> None:
        self._builder.enable_uds = checked

    def _on_j1939_toggled(self, checked: bool) -> None:
        self._builder.enable_j1939 = checked
