"""Send tab: raw / UDS / J1939 frame transmission."""

from __future__ import annotations

from collections.abc import Callable

import can
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from vehicle_diag.addressing import is_extended_id
from vehicle_diag.gui.remember import Field
from vehicle_diag.gui.worker import TaskRunner
from vehicle_diag.hints import explain
from vehicle_diag.live import can_msg_to_frame
from vehicle_diag.sender import build_j1939_can_id, recv_uds_responses, send_isotp, send_raw_frame
from vehicle_diag.shared_bus import SharedBus
from vehicle_diag.trace import build_payload_row


class SendTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._shared: SharedBus | None = None
        self._runner = TaskRunner(self)
        self._runner.progress.connect(self._log)
        self._setup_ui()
        self._runner.busy_changed.connect(self._send_btn.setDisabled)

    def remembered_fields(self) -> dict[str, Field]:
        """次の起動時に戻す入力欄。"""
        return {
            "send/type": self._type_combo,
            "send/raw_id": self._raw_id,
            "send/uds_id": self._uds_id,
            "send/uds_response_id": self._uds_response_id,
            "send/uds_timeout": self._uds_timeout,
        }

    def set_bus(self, shared: SharedBus | None) -> None:
        self._shared = shared

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # --- 送信種別選択 ---
        type_row = QHBoxLayout()
        type_row.addWidget(QLabel("送信種別:"))
        self._type_combo = QComboBox()
        self._type_combo.addItems(["Raw（生フレーム）", "UDS（ISO-TP）", "J1939"])
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        type_row.addWidget(self._type_combo)
        type_row.addStretch()
        layout.addLayout(type_row)

        # --- スタック（種別ごとのフォーム）---
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_raw_form())
        self._stack.addWidget(self._build_uds_form())
        self._stack.addWidget(self._build_j1939_form())
        layout.addWidget(self._stack)

        # --- 送信ボタン ---
        self._send_btn = QPushButton("送信")
        self._send_btn.clicked.connect(self._on_send)
        layout.addWidget(self._send_btn)

        # --- 応答ログ ---
        resp_group = QGroupBox("応答 / ログ")
        rl = QVBoxLayout(resp_group)
        self._resp_log = QTextEdit()
        self._resp_log.setReadOnly(True)
        self._resp_log.setMaximumHeight(200)
        rl.addWidget(self._resp_log)
        clr_btn = QPushButton("クリア")
        clr_btn.clicked.connect(self._resp_log.clear)
        rl.addWidget(clr_btn)
        layout.addWidget(resp_group)

        layout.addStretch()

    # --- form builders ---

    def _build_raw_form(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self._raw_id = QLineEdit("18FF0001")
        self._raw_data = QLineEdit("01 02 03")
        self._raw_standard = QCheckBox("11-bit 標準フレームとして送信")
        f.addRow("CAN ID (hex):", self._raw_id)
        f.addRow("", self._raw_standard)
        f.addRow("データ (hex):", self._raw_data)
        return w

    def _build_uds_form(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self._uds_id = QLineEdit("18DADAF9")
        self._uds_data = QLineEdit("22 F1 90")
        self._uds_timeout = QSpinBox()
        self._uds_timeout.setRange(1, 30)
        self._uds_timeout.setValue(2)
        self._uds_timeout.setSuffix(" 秒")
        f.addRow("送信先 CAN ID (hex):", self._uds_id)
        self._uds_response_id = QLineEdit()
        self._uds_response_id.setPlaceholderText("空欄なら自動")
        f.addRow("応答 CAN ID (hex):", self._uds_response_id)
        f.addRow("UDS ペイロード (hex):", self._uds_data)
        f.addRow("タイムアウト:", self._uds_timeout)
        return w

    def _build_j1939_form(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self._j1939_pgn = QLineEdit("DA00")
        self._j1939_sa = QLineEdit("F9")
        self._j1939_da = QLineEdit("DA")
        self._j1939_priority = QSpinBox()
        self._j1939_priority.setRange(0, 7)
        self._j1939_priority.setValue(6)
        self._j1939_data = QLineEdit("02 3E 00")
        f.addRow("PGN (hex):", self._j1939_pgn)
        f.addRow("SA (hex):", self._j1939_sa)
        f.addRow("DA (hex):", self._j1939_da)
        f.addRow("優先度 (0-7):", self._j1939_priority)
        f.addRow("データ (hex):", self._j1939_data)
        return w

    # --- slots ---

    def _on_type_changed(self, index: int) -> None:
        self._stack.setCurrentIndex(index)

    def _on_send(self) -> None:
        if self._shared is None:
            QMessageBox.warning(self, "未接続", "CAN バスに接続してから送信してください。")
            return
        builders = [self._raw_task, self._uds_task, self._j1939_task]
        try:
            task = builders[self._type_combo.currentIndex()]()
        except ValueError as exc:
            self._log(f"エラー: 入力値が不正です: {exc}")
            return
        shared = self._shared

        def run() -> None:
            with shared.tap() as bus:
                task(bus)

        self._runner.run(
            run, lambda _result: None, lambda exc: self._log(f"エラー: {explain(exc)}")
        )

    # 入力値を読み取り、別スレッドで実行する処理を返す

    def _raw_task(self) -> Callable[[can.BusABC], None]:
        can_id = int(self._raw_id.text(), 16)
        data = bytes.fromhex(self._raw_data.text())
        extended = not self._raw_standard.isChecked()

        def task(bus: can.BusABC) -> None:
            send_raw_frame(bus, can_id, data, is_extended=extended)
            self._runner.progress.emit(f">> Raw 送信: {can_id:08X}  {data.hex(' ').upper()}")

        return task

    def _uds_task(self) -> Callable[[can.BusABC], None]:
        can_id = int(self._uds_id.text(), 16)
        response_text = self._uds_response_id.text().strip()
        response_id = int(response_text, 16) if response_text else None
        data = bytes.fromhex(self._uds_data.text())
        timeout = float(self._uds_timeout.value())
        extended = is_extended_id(can_id)

        def task(bus: can.BusABC) -> None:
            send_isotp(bus, can_id, data, response_id=response_id, is_extended=extended)
            self._runner.progress.emit(f">> UDS 送信: {can_id:08X}  {data.hex(' ').upper()}")
            for msg in recv_uds_responses(bus, can_id, timeout, extended, response_id):
                row = build_payload_row(can_msg_to_frame(msg), enable_uds=True, enable_j1939=False)
                decoded = row.uds.summary() if row.uds is not None else ""
                self._runner.progress.emit(
                    f"<< 応答: {msg.arbitration_id:08X}  {bytes(msg.data).hex(' ').upper()}"
                    f"  {decoded}"
                )

        return task

    def _j1939_task(self) -> Callable[[can.BusABC], None]:
        pgn = int(self._j1939_pgn.text(), 16)
        sa = int(self._j1939_sa.text(), 16)
        da = int(self._j1939_da.text(), 16)
        data = bytes.fromhex(self._j1939_data.text())
        # DA が PDU1 (PF < 0xF0) の場合は PGN の PS バイトに DA を埋め込む
        pf = (pgn >> 8) & 0xFF
        effective_pgn = pgn if pf >= 0xF0 else (pgn & 0x3FF00) | (da & 0xFF)
        can_id = build_j1939_can_id(self._j1939_priority.value(), effective_pgn, sa)

        def task(bus: can.BusABC) -> None:
            send_raw_frame(bus, can_id, data)
            self._runner.progress.emit(
                f">> J1939 送信: CAN ID={can_id:08X}  PGN={pgn:04X}  SA={sa:02X}  DA={da:02X}"
                f"  {data.hex(' ').upper()}"
            )

        return task

    def _log(self, text: str) -> None:
        self._resp_log.append(text)
