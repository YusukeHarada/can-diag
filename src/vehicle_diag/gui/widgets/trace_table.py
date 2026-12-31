"""フレームの一覧。Trace タブとログ解析タブで共用する。"""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from vehicle_diag.trace import TraceRow

_HEADERS = ["タイムスタンプ", "方向", "CAN-ID", "データ", "デコード"]
_COL_DATA = 3
_COL_DECODE = 4


class TraceTable(QTableWidget):
    def __init__(self) -> None:
        super().__init__(0, len(_HEADERS))
        self.setHorizontalHeaderLabels(_HEADERS)
        hdr = self.horizontalHeader()
        for col in range(_COL_DATA):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(_COL_DECODE, QHeaderView.ResizeMode.Stretch)
        # CAN FD の長いデータで幅が広がらないように、8 バイト分にしておく
        self.setColumnWidth(_COL_DATA, self.fontMetrics().horizontalAdvance("DD " * 8) + 12)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.verticalHeader().setVisible(False)

    def add_row(self, row: TraceRow, background: QColor | None = None) -> None:
        index = self.rowCount()
        self.insertRow(index)
        texts = [
            f"{row.timestamp:.6f}",
            str(row.direction),
            f"{row.can_id:08X}",
            row.raw_data.hex(" ").upper(),
            row.describe(),
        ]
        for col, text in enumerate(texts):
            item = QTableWidgetItem(text)
            if col in (_COL_DATA, _COL_DECODE):
                item.setToolTip(text)  # 列に収まらない内容も読めるようにする
            if background is not None:
                item.setBackground(background)
                item.setForeground(QColor("white"))
            self.setItem(index, col, item)
