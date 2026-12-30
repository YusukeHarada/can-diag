"""Log analysis tab: offline file analysis."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from vehicle_diag.pipeline import run
from vehicle_diag.trace import build_trace_rows


class _AnalyzeWorker(QThread):
    finished = Signal(object, object, object)  # result, frames, warnings
    error = Signal(str)

    def __init__(self, path: Path, uds: bool, j1939: bool) -> None:
        super().__init__()
        self._path = path
        self._uds = uds
        self._j1939 = j1939

    def run(self) -> None:
        try:
            warnings: list[str] = []
            result, _messages, frames = run(
                self._path, filt=None,
                enable_uds=self._uds, enable_j1939=self._j1939,
                on_warning=warnings.append,
            )
            self.finished.emit(result, frames, warnings)
        except Exception as exc:
            self.error.emit(str(exc))


class AnalyzeTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker: _AnalyzeWorker | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # --- ファイル選択 ---
        file_row = QHBoxLayout()
        file_row.addWidget(QLabel("ログファイル:"))
        self._path_edit = QLineEdit()
        self._path_edit.setPlaceholderText("candump(.log) / ASC(.asc) / BLF(.blf) / CSV(.csv)")
        file_row.addWidget(self._path_edit)
        browse_btn = QPushButton("参照...")
        browse_btn.clicked.connect(self._browse)
        file_row.addWidget(browse_btn)
        layout.addLayout(file_row)

        # --- 解析ボタン ---
        btn_row = QHBoxLayout()
        self._analyze_btn = QPushButton("解析開始")
        self._analyze_btn.clicked.connect(self._run_analyze)
        btn_row.addWidget(self._analyze_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # --- 統計サマリー ---
        stats_group = QGroupBox("統計サマリー")
        sl = QVBoxLayout(stats_group)
        self._stats_text = QTextEdit()
        self._stats_text.setReadOnly(True)
        self._stats_text.setMaximumHeight(120)
        sl.addWidget(self._stats_text)
        layout.addWidget(stats_group)

        # --- Trace 表示 ---
        trace_group = QGroupBox("デコード結果")
        tl = QVBoxLayout(trace_group)
        self._trace_table = QTableWidget(0, 4)
        self._trace_table.setHorizontalHeaderLabels(
            ["タイムスタンプ", "方向", "CAN-ID", "デコード"]
        )
        hdr = self._trace_table.horizontalHeader()
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._trace_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._trace_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._trace_table.verticalHeader().setVisible(False)
        tl.addWidget(self._trace_table)
        layout.addWidget(trace_group)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "ログファイルを選択",
            filter="CAN Log Files (*.log *.asc *.blf *.csv);;All Files (*)",
        )
        if path:
            self._path_edit.setText(path)

    def _run_analyze(self) -> None:
        path_str = self._path_edit.text().strip()
        if not path_str:
            QMessageBox.warning(self, "ファイル未選択", "ログファイルを指定してください。")
            return
        path = Path(path_str)
        if not path.exists():
            QMessageBox.warning(self, "ファイル不在", f"{path} が見つかりません。")
            return

        self._analyze_btn.setEnabled(False)
        self._analyze_btn.setText("解析中...")
        self._trace_table.setRowCount(0)
        self._stats_text.clear()

        self._worker = _AnalyzeWorker(path, uds=True, j1939=True)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_finished(self, result: object, frames: object, warnings: list[str]) -> None:
        from vehicle_diag.stats import AnalysisResult
        assert isinstance(result, AnalysisResult)

        load_vals = [s[1] for s in result.busload_samples]
        avg_load = sum(load_vals) / len(load_vals) if load_vals else 0.0
        self._stats_text.setPlainText(
            f"フレーム数: {result.total_frames}  |  "
            f"時間: {result.duration_s:.3f}s  |  "
            f"エラーフレーム: {result.error_frames}  |  "
            f"バスロード平均: {avg_load:.1f}%"
        )
        for warning in warnings:
            self._stats_text.append(f"警告: {warning}")

        rows = build_trace_rows(frames, enable_uds=True, enable_j1939=True)  # type: ignore[arg-type]
        for row in rows:
            ridx = self._trace_table.rowCount()
            self._trace_table.insertRow(ridx)
            decode_text = ""
            if row.j1939 is not None:
                decode_text = str(row.j1939)
            if row.uds is not None:
                uds_str = row.uds.summary()
                decode_text = f"{decode_text}  {uds_str}".strip() if decode_text else uds_str
            self._trace_table.setItem(ridx, 0, QTableWidgetItem(f"{row.timestamp:.6f}"))
            self._trace_table.setItem(ridx, 1, QTableWidgetItem(str(row.direction)))
            self._trace_table.setItem(ridx, 2, QTableWidgetItem(f"{row.can_id:08X}"))
            self._trace_table.setItem(ridx, 3, QTableWidgetItem(decode_text))

        self._analyze_btn.setEnabled(True)
        self._analyze_btn.setText("解析開始")

    def _on_error(self, msg: str) -> None:
        QMessageBox.critical(self, "解析エラー", msg)
        self._analyze_btn.setEnabled(True)
        self._analyze_btn.setText("解析開始")
