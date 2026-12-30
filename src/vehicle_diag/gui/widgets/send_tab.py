"""Send tab: raw / UDS / J1939 frame transmission."""

from __future__ import annotations

from PySide6.QtWidgets import (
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

from vehicle_diag.sender import build_j1939_can_id, recv_isotp_response, send_isotp, send_raw_frame


class SendTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._bus: object = None
        self._setup_ui()

    def set_bus(self, bus: object) -> None:
        self._bus = bus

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
        f.addRow("CAN ID (hex):", self._raw_id)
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
        f.addRow("UDS ペイロード (hex):", self._uds_data)
        f.addRow("タイムアウト:", self._uds_timeout)
        return w

    def _build_j1939_form(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self._j1939_pgn = QLineEdit("F004")
        self._j1939_sa = QLineEdit("F9")
        self._j1939_da = QLineEdit("DA")
        self._j1939_priority = QSpinBox()
        self._j1939_priority.setRange(0, 7)
        self._j1939_priority.setValue(6)
        self._j1939_data = QLineEdit("22 F1 90")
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
        if self._bus is None:
            QMessageBox.warning(self, "未接続", "CAN バスに接続してから送信してください。")
            return
        idx = self._type_combo.currentIndex()
        try:
            if idx == 0:
                self._send_raw()
            elif idx == 1:
                self._send_uds()
            else:
                self._send_j1939()
        except Exception as exc:
            self._log(f"エラー: {exc}")

    def _parse_hex_bytes(self, text: str) -> bytes:
        tokens = text.strip().split()
        return bytes(int(t, 16) for t in tokens)

    def _send_raw(self) -> None:
        can_id = int(self._raw_id.text().strip(), 16)
        data = self._parse_hex_bytes(self._raw_data.text())
        send_raw_frame(self._bus, can_id, data)  # type: ignore[arg-type]
        self._log(f">> Raw 送信: {can_id:08X}  {data.hex(' ').upper()}")

    def _send_uds(self) -> None:
        can_id = int(self._uds_id.text().strip(), 16)
        data = self._parse_hex_bytes(self._uds_data.text())
        send_isotp(self._bus, can_id, data)  # type: ignore[arg-type]
        self._log(f">> UDS 送信: {can_id:08X}  {data.hex(' ').upper()}")
        timeout = float(self._uds_timeout.value())
        resp = recv_isotp_response(self._bus, fc_can_id=can_id, timeout=timeout)  # type: ignore[arg-type]
        if resp is not None:
            self._log(f"<< 応答: {resp.arbitration_id:08X}  {bytes(resp.data).hex(' ').upper()}")
        else:
            self._log("<< 応答タイムアウト")

    def _send_j1939(self) -> None:
        pgn = int(self._j1939_pgn.text().strip(), 16)
        sa = int(self._j1939_sa.text().strip(), 16)
        da = int(self._j1939_da.text().strip(), 16)
        priority = self._j1939_priority.value()
        data = self._parse_hex_bytes(self._j1939_data.text())
        # DA が PDU1 (PF < 0xF0) の場合は PGN の PS バイトに DA を埋め込む
        pf = (pgn >> 8) & 0xFF
        effective_pgn = pgn if pf >= 0xF0 else (pgn & 0x3FF00) | (da & 0xFF)
        can_id = build_j1939_can_id(priority, effective_pgn, sa)
        send_raw_frame(self._bus, can_id, data)  # type: ignore[arg-type]
        self._log(
            f">> J1939 送信: CAN ID={can_id:08X}  PGN={pgn:04X}  SA={sa:02X}  DA={da:02X}"
            f"  {data.hex(' ').upper()}"
        )

    def _log(self, text: str) -> None:
        self._resp_log.append(text)
