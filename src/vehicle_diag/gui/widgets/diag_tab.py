"""診断タブ: CAN / DoIP で ECU に接続し、UDS サービスを実行する。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path
from threading import Event

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from vehicle_diag.gui.remember import Field
from vehicle_diag.gui.worker import TaskRunner
from vehicle_diag.hints import explain
from vehicle_diag.shared_bus import SharedBus
from vehicle_diag.transport import Transport
from vehicle_diag.transport.can import CanTransport
from vehicle_diag.transport.doip import (
    DEFAULT_PORT,
    DEFAULT_SOURCE_ADDRESS,
    DEFAULT_TARGET_ADDRESS,
    DoIPTransport,
)
from vehicle_diag.uds.batch import (
    Status,
    check_output,
    read_requests,
    result_writer,
    run_batch,
    summarize,
)
from vehicle_diag.uds.did import load_did_file
from vehicle_diag.uds.log import UdsLogger
from vehicle_diag.uds.service import DEFAULT_TIMEOUT, DiagnosticService
from vehicle_diag.uds.services import RESET_TYPES, ROUTINE_TYPES, SESSION_TYPES, ServiceResult

_KEEP_ALIVE_MS = 2000  # ECU のセッションは無通信 5 秒 (S3) で既定に戻る

Call = Callable[[DiagnosticService], ServiceResult]


def _hex(edit: QLineEdit, name: str) -> int:
    try:
        return int(edit.text().strip(), 16)
    except ValueError:
        raise ValueError(f"{name} は 16 進数で入力してください: {edit.text()}") from None


def _hex_bytes(edit: QLineEdit, name: str) -> bytes:
    try:
        return bytes.fromhex(edit.text())
    except ValueError:
        raise ValueError(f"{name} は 16 進数のバイト列で入力してください: {edit.text()}") from None


class DiagTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._shared: SharedBus | None = None
        self._transport: Transport | None = None
        self._service: DiagnosticService | None = None
        self._logger: UdsLogger | None = None
        self._runner = TaskRunner(self)
        self._runner.busy_changed.connect(lambda _busy: self._update_enabled())
        self._runner.progress.connect(self._log)
        self._batch_cancel: Event | None = None  # 一括実行中だけ Event が入る
        self._builders: list[Callable[[], tuple[str, Call]]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self._build_connection_group())
        layout.addWidget(self._build_service_group())
        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        layout.addWidget(self._log_view, stretch=1)
        clear_btn = QPushButton("ログをクリア")
        clear_btn.clicked.connect(self._log_view.clear)
        layout.addWidget(clear_btn)

        self._keep_alive_timer = QTimer(self)
        self._keep_alive_timer.setInterval(_KEEP_ALIVE_MS)
        self._keep_alive_timer.timeout.connect(self._send_keep_alive)
        self._keep_alive_timer.start()
        self._update_enabled()

    def remembered_fields(self) -> dict[str, Field]:
        """次の起動時に戻す入力欄。書き込むデータは、誤って送らないように含めない。"""
        return {
            "diag/kind": self._kind,
            "diag/request_id": self._request_id,
            "diag/response_id": self._response_id,
            "diag/ip": self._ip,
            "diag/port": self._port,
            "diag/source": self._source,
            "diag/target": self._target,
            "diag/timeout": self._timeout,
            "diag/log_path": self._log_path,
            "diag/did_file": self._did_file,
            "diag/batch_input": self._batch_input,
            "diag/read_did": self._read_did,
        }

    # --- UI ---

    def _build_connection_group(self) -> QWidget:
        box = QGroupBox("接続")
        outer = QVBoxLayout(box)

        self._settings = QWidget()
        form = QFormLayout(self._settings)
        form.setContentsMargins(0, 0, 0, 0)
        self._kind = QComboBox()
        self._kind.addItems(["CAN（上部のツールバーで開始した接続を使用）", "Ethernet (DoIP)"])
        form.addRow("接続方式:", self._kind)

        can_page = QWidget()
        row = QHBoxLayout(can_page)
        row.setContentsMargins(0, 0, 0, 0)
        self._request_id = self._field(row, "リクエスト CAN ID (hex):", "18DADAF9")
        self._response_id = self._field(row, "応答 CAN ID (hex):", "")
        self._response_id.setPlaceholderText("空欄なら自動")
        row.addStretch()

        doip_page = QWidget()
        row = QHBoxLayout(doip_page)
        row.setContentsMargins(0, 0, 0, 0)
        self._ip = self._field(row, "IP アドレス:", "127.0.0.1")
        row.addWidget(QLabel("ポート:"))
        self._port = QSpinBox()
        self._port.setRange(1, 65535)
        self._port.setValue(DEFAULT_PORT)
        row.addWidget(self._port)
        self._source = self._field(row, "送信元 (hex):", f"{DEFAULT_SOURCE_ADDRESS:04X}")
        self._target = self._field(row, "宛先 (hex):", f"{DEFAULT_TARGET_ADDRESS:04X}")
        row.addStretch()

        pages = QStackedWidget()
        pages.addWidget(can_page)
        pages.addWidget(doip_page)
        self._kind.currentIndexChanged.connect(pages.setCurrentIndex)
        form.addRow(pages)

        self._timeout = QDoubleSpinBox()
        self._timeout.setRange(0.1, 60.0)
        self._timeout.setValue(DEFAULT_TIMEOUT)
        self._timeout.setSuffix(" 秒")
        form.addRow("応答待ち:", self._timeout)
        self._log_path = QLineEdit()
        self._log_path.setPlaceholderText("空欄なら記録しない（JSON Lines 形式で追記）")
        form.addRow("ログファイル:", self._log_path)
        self._did_file = QLineEdit()
        self._did_file.setPlaceholderText(
            "空欄可。指定すると、読み出した値を換算して表示する (YAML)"
        )
        did_row = QHBoxLayout()
        did_row.addWidget(self._did_file)
        browse_btn = QPushButton("参照...")
        browse_btn.clicked.connect(self._browse_did_file)
        did_row.addWidget(browse_btn)
        form.addRow("DID 定義ファイル:", did_row)
        outer.addWidget(self._settings)

        buttons = QHBoxLayout()
        self._connect_btn = QPushButton("接続")
        self._connect_btn.clicked.connect(self._on_connect)
        buttons.addWidget(self._connect_btn)
        self._disconnect_btn = QPushButton("切断")
        self._disconnect_btn.clicked.connect(self._on_disconnect)
        buttons.addWidget(self._disconnect_btn)
        self._keep_alive = QCheckBox("セッションを維持（2 秒ごとに TesterPresent を送信）")
        buttons.addWidget(self._keep_alive)
        buttons.addStretch()
        self._status = QLabel()
        buttons.addWidget(self._status)
        outer.addLayout(buttons)
        return box

    def _browse_did_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "DID 定義ファイルを選択", filter="YAML (*.yaml *.yml);;All Files (*)"
        )
        if path:
            self._did_file.setText(path)

    @staticmethod
    def _field(row: QHBoxLayout, label: str, value: str) -> QLineEdit:
        row.addWidget(QLabel(label))
        edit = QLineEdit(value)
        edit.setMaximumWidth(130)
        row.addWidget(edit)
        return edit

    def _build_service_group(self) -> QWidget:
        box = QGroupBox("UDS サービス")
        layout = QVBoxLayout(box)
        self._service_combo = QComboBox()
        layout.addWidget(self._service_combo)
        self._pages = QStackedWidget()
        layout.addWidget(self._pages)
        self._service_combo.currentIndexChanged.connect(self._pages.setCurrentIndex)

        self._session_type = self._combo(
            *((f"{value:02X} {name}", value) for name, value in SESSION_TYPES.items())
        )
        self._add_service(
            "0x10 DiagnosticSessionControl", [("セッション:", self._session_type)], self._session
        )
        self._reset_type = self._combo(*RESET_TYPES.items())
        self._add_service("0x11 ECUReset", [("種別:", self._reset_type)], self._reset)
        self._dtc_group = QLineEdit("FFFFFF")
        self._add_service(
            "0x14 ClearDiagnosticInformation",
            [("対象 (hex, FFFFFF = 全消去):", self._dtc_group)],
            self._clear_dtc,
        )
        self._dtc_subfn = self._combo(("02 ステータスで検索", 0x02), ("0A 対応 DTC 一覧", 0x0A))
        self._dtc_mask = QLineEdit("FF")
        self._add_service(
            "0x19 ReadDTCInformation",
            [("サブファンクション:", self._dtc_subfn),
             ("ステータスマスク (hex, 02 のみ):", self._dtc_mask)],
            self._read_dtc,
        )
        self._read_did = QLineEdit("F190")
        self._add_service(
            "0x22 ReadDataByIdentifier", [("DID (hex):", self._read_did)], self._read_data
        )
        self._write_did = QLineEdit("F190")
        self._write_data_edit = QLineEdit()
        self._write_data_edit.setPlaceholderText("例: 53 49 4D 56 49 4E")
        self._add_service(
            "0x2E WriteDataByIdentifier",
            [("DID (hex):", self._write_did), ("データ (hex):", self._write_data_edit)],
            self._write_data,
        )
        self._routine_subfn = self._combo(
            ("01 開始", ROUTINE_TYPES["start"]), ("02 停止", ROUTINE_TYPES["stop"]),
            ("03 結果取得", ROUTINE_TYPES["result"]),
        )
        self._routine_id = QLineEdit("0201")
        self._routine_option = QLineEdit()
        self._add_service(
            "0x31 RoutineControl",
            [("サブファンクション:", self._routine_subfn), ("ルーチン ID (hex):", self._routine_id),
             ("オプション (hex):", self._routine_option)],
            self._routine,
        )
        self._suppress = QCheckBox("応答を要求しない")
        self._add_service("0x3E TesterPresent", [("", self._suppress)], self._tester_present)
        self._add_batch_page()
        self._service_combo.setCurrentText("0x22 ReadDataByIdentifier")

        self._run_btn = QPushButton("実行")
        self._run_btn.clicked.connect(self._on_run)
        self._cancel_btn = QPushButton("中止")
        self._cancel_btn.setToolTip("CSV 一括実行を、実行中のリクエストが終わったところで止めます")
        self._cancel_btn.clicked.connect(self._on_cancel_batch)
        row = QHBoxLayout()
        row.addWidget(self._run_btn, stretch=1)
        row.addWidget(self._cancel_btn)
        layout.addLayout(row)
        return box

    def _add_batch_page(self) -> None:
        self._batch_input = QLineEdit()
        self._batch_input.setPlaceholderText("列: service_id, did, payload_hex（16 進数）")
        self._batch_output = QLineEdit()
        self._batch_output.setPlaceholderText("空欄なら保存しない（既存のファイルは上書き）")
        self._batch_stop = QCheckBox("否定応答やタイムアウトで中止する")
        page = QWidget()
        form = QFormLayout(page)
        for label, edit, browse in (
            ("CSV ファイル:", self._batch_input, self._browse_batch_input),
            ("結果の保存先:", self._batch_output, self._browse_batch_output),
        ):
            button = QPushButton("参照...")
            button.clicked.connect(browse)
            row = QHBoxLayout()
            row.addWidget(edit)
            row.addWidget(button)
            form.addRow(label, row)
        form.addRow(self._batch_stop)
        self._pages.addWidget(page)
        self._service_combo.addItem("CSV 一括実行")
        # _builders には入れない。複数の結果を返すため、_run_batch で実行する

    def _browse_batch_input(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "リクエストの CSV を選択", filter="CSV (*.csv);;All Files (*)"
        )
        if path:
            self._batch_input.setText(path)

    def _browse_batch_output(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "結果の保存先", filter="CSV (*.csv)")
        if path:
            self._batch_output.setText(path)

    @staticmethod
    def _combo(*items: tuple[str, int]) -> QComboBox:
        combo = QComboBox()
        for text, value in items:
            combo.addItem(text, value)
        return combo

    def _add_service(
        self,
        name: str,
        rows: list[tuple[str, QWidget]],
        builder: Callable[[], tuple[str, Call]],
    ) -> None:
        page = QWidget()
        form = QFormLayout(page)
        for label, widget in rows:
            form.addRow(label, widget)
        self._pages.addWidget(page)
        self._service_combo.addItem(name)
        self._builders.append(builder)

    # --- 入力値からリクエストを作る（表示名, 呼び出し） ---

    def _session(self) -> tuple[str, Call]:
        value = self._session_type.currentData()
        return f"DiagnosticSessionControl 0x{value:02X}", lambda svc: svc.change_session(value)

    def _reset(self) -> tuple[str, Call]:
        value = self._reset_type.currentData()
        return f"ECUReset {self._reset_type.currentText()}", lambda svc: svc.ecu_reset(value)

    def _clear_dtc(self) -> tuple[str, Call]:
        group = _hex(self._dtc_group, "対象")
        return f"ClearDiagnosticInformation group=0x{group:06X}", lambda svc: svc.clear_dtc(group)

    def _read_dtc(self) -> tuple[str, Call]:
        subfn = self._dtc_subfn.currentData()
        mask = _hex(self._dtc_mask, "ステータスマスク")
        return f"ReadDTCInformation subFn=0x{subfn:02X}", lambda svc: svc.read_dtc(subfn, mask)

    def _read_data(self) -> tuple[str, Call]:
        did = _hex(self._read_did, "DID")
        return f"ReadDataByIdentifier DID=0x{did:04X}", lambda svc: svc.read_data(did)

    def _write_data(self) -> tuple[str, Call]:
        did = _hex(self._write_did, "DID")
        data = _hex_bytes(self._write_data_edit, "データ")
        return f"WriteDataByIdentifier DID=0x{did:04X}", lambda svc: svc.write_data(did, data)

    def _routine(self) -> tuple[str, Call]:
        subfn = self._routine_subfn.currentData()
        routine_id = _hex(self._routine_id, "ルーチン ID")
        option = _hex_bytes(self._routine_option, "オプション")
        return (
            f"RoutineControl subFn=0x{subfn:02X} ID=0x{routine_id:04X}",
            lambda svc: svc.routine_control(subfn, routine_id, option),
        )

    def _tester_present(self) -> tuple[str, Call]:
        suppress = self._suppress.isChecked()
        return "TesterPresent", lambda svc: svc.tester_present(suppress_response=suppress)

    # --- 接続 ---

    def set_bus(self, shared: SharedBus | None) -> None:
        """ツールバーの CAN 接続が開始・停止したときに呼ばれる。"""
        self._shared = shared
        if shared is None and isinstance(self._transport, CanTransport) and not self._runner.busy:
            self._disconnect("CAN が停止したため切断しました")
        # 実行中の場合は、その処理が接続エラーで終わったときに切断する

    def close_connection(self) -> None:
        """ウィンドウを閉じるときに呼ばれる。"""
        self._on_cancel_batch()
        if self._transport is not None:
            self._disconnect("切断しました")

    def _create_transport(self) -> Transport:
        if self._kind.currentIndex() == 1:
            return DoIPTransport(
                self._ip.text().strip(), self._port.value(),
                _hex(self._source, "送信元"), _hex(self._target, "宛先"),
            )
        if self._shared is None:
            raise ValueError("先に上部のツールバーの「開始」で CAN に接続してください")
        response_id = (
            _hex(self._response_id, "応答 CAN ID") if self._response_id.text().strip() else None
        )
        request_id = _hex(self._request_id, "リクエスト CAN ID")
        return CanTransport(self._shared.tap, request_id, response_id)

    def _on_connect(self) -> None:
        try:
            transport = self._create_transport()
            did_path = self._did_file.text().strip()
            did_table = load_did_file(Path(did_path)) if did_path else {}
        except (OSError, ValueError) as exc:
            self._log(f"[ERROR] {exc}")
            return
        log_path = self._log_path.text().strip()
        timeout = self._timeout.value()

        def connect() -> UdsLogger | None:
            logger = UdsLogger(Path(log_path)) if log_path else None
            try:
                transport.connect()
            except Exception:
                if logger is not None:
                    logger.close()
                raise
            return logger

        def connected(logger: object) -> None:
            assert logger is None or isinstance(logger, UdsLogger)
            self._logger = logger
            self._transport = transport
            self._service = DiagnosticService(
                transport, logger=logger, timeout=timeout, did_table=did_table
            )
            self._log("[INFO] 接続しました")
            if isinstance(transport, CanTransport) and self._shared is None:
                self._disconnect("CAN が停止したため切断しました")
            self._update_enabled()

        def failed(exc: Exception) -> None:
            self._log(f"[ERROR] 接続できません: {explain(exc)}")

        self._runner.run(connect, connected, failed)

    def _on_disconnect(self) -> None:
        self._disconnect("切断しました")

    def _disconnect(self, reason: str) -> None:
        if self._transport is not None:
            self._transport.disconnect()
        if self._logger is not None:
            self._logger.close()
        self._transport = self._service = self._logger = None
        self._log(f"[INFO] {reason}")
        self._update_enabled()

    # --- 実行 ---

    def _on_run(self) -> None:
        if self._service_combo.currentIndex() == len(self._builders):
            self._run_batch()
            return
        try:
            label, call = self._builders[self._service_combo.currentIndex()]()
        except ValueError as exc:
            self._log(f"[ERROR] {exc}")
            return
        self._execute(label, call)

    def _run_batch(self) -> None:
        service = self._service
        assert service is not None
        input_text = self._batch_input.text().strip()
        output_text = self._batch_output.text().strip()
        output = Path(output_text) if output_text else None
        try:
            if not input_text:
                raise ValueError("CSV ファイルを指定してください")
            requests = read_requests(Path(input_text))
            check_output(output, Path(input_text))
        except (OSError, ValueError) as exc:
            self._log(f"[ERROR] {exc}")
            return
        stop_on_error = self._batch_stop.isChecked()
        cancel = self._batch_cancel = Event()

        def task() -> tuple[str, bool]:
            counts: Counter[Status] = Counter()
            disconnected = False
            with result_writer(output) as write:
                for result in run_batch(service, requests, stop_on_error=stop_on_error):
                    self._runner.progress.emit(result.describe())
                    counts[result.status] += 1
                    write(result)
                    disconnected = result.disconnected
                    if cancel.is_set():
                        break
            return summarize(counts, len(requests)), disconnected

        def finish(message: str, *, disconnected: bool) -> None:
            self._batch_cancel = None
            self._log(message)
            if disconnected:
                self._disconnect("接続が切れました")
            self._update_enabled()

        def succeeded(value: object) -> None:
            assert isinstance(value, tuple)
            finish(f"[INFO] 一括実行の結果: {value[0]}", disconnected=value[1])

        self._log(f"[INFO] 一括実行を開始しました（{len(requests)} 件）")
        self._runner.run(
            task,
            succeeded,
            lambda exc: finish(f"[ERROR] 一括実行: {explain(exc)}", disconnected=False),
        )

    def _on_cancel_batch(self) -> None:
        if self._batch_cancel is not None:
            self._batch_cancel.set()
            self._cancel_btn.setEnabled(False)

    def _send_keep_alive(self) -> None:
        if self._service is not None and self._keep_alive.isChecked() and not self._runner.busy:
            self._execute(
                "TesterPresent", lambda svc: svc.tester_present(suppress_response=True), quiet=True
            )

    def _execute(self, label: str, call: Call, *, quiet: bool = False) -> None:
        service = self._service
        assert service is not None

        def succeeded(result: object) -> None:
            assert isinstance(result, ServiceResult)
            if not quiet:
                mark = "[OK] " if result.success else "[NRC]"
                self._log(f"{mark} {label}  {result.describe()}".rstrip())

        def failed(exc: Exception) -> None:
            self._log(f"[ERROR] {label}: {explain(exc)}")
            if isinstance(exc, OSError) and not isinstance(exc, TimeoutError):
                self._disconnect("接続が切れました")

        self._runner.run(lambda: call(service), succeeded, failed)

    def _update_enabled(self) -> None:
        connected = self._service is not None
        busy = self._runner.busy
        self._settings.setEnabled(not connected and not busy)
        self._connect_btn.setEnabled(not connected and not busy)
        self._disconnect_btn.setEnabled(connected and not busy)
        self._run_btn.setEnabled(connected and not busy)
        self._cancel_btn.setEnabled(busy and self._batch_cancel is not None)
        self._status.setText("接続中" if connected else "未接続")

    def _log(self, text: str) -> None:
        self._log_view.appendPlainText(text)
