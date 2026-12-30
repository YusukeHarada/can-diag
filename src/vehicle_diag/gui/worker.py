"""GUI を止めずに CAN 受信や診断を行うためのバックグラウンド処理。"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Unpack

import can
from PySide6.QtCore import QObject, Signal

from vehicle_diag.bus import VectorOptions, open_bus
from vehicle_diag.hints import explain
from vehicle_diag.live import can_msg_to_frame
from vehicle_diag.shared_bus import SharedBus


class BusWorker(QObject):
    """CAN に接続し、受信ループを別スレッドで動かす。"""

    connected = Signal(object)        # SharedBus
    frame_received = Signal(object)   # CanFrame（送信したフレームも含む）
    error_occurred = Signal(str)
    stopped = Signal()

    def __init__(
        self, interface: str, channel: str | int, bitrate: int, **vector: Unpack[VectorOptions]
    ) -> None:
        super().__init__()
        self._interface = interface
        self._channel = channel
        self._bitrate = bitrate
        self._vector = vector
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def wait(self, timeout: float) -> None:
        self._thread.join(timeout)

    def _on_message(self, msg: can.Message) -> None:
        self.frame_received.emit(can_msg_to_frame(msg))

    def _run(self) -> None:
        try:
            with open_bus(self._interface, self._channel, self._bitrate, **self._vector) as bus:
                shared = SharedBus(bus, self._on_message)
                try:
                    self.connected.emit(shared)
                    while not self._stop_event.is_set():
                        shared.pump(timeout=0.2)
                finally:
                    shared.close()
        except Exception as exc:
            self.error_occurred.emit(explain(exc))
        finally:
            self.stopped.emit()


class TaskRunner(QObject):
    """時間のかかる処理を 1 つずつ別スレッドで実行し、結果を GUI スレッドで受け取る。"""

    progress = Signal(str)  # 処理の途中で emit してよい
    busy_changed = Signal(bool)
    _finished = Signal(object, object)  # 結果, 例外

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._on_success: Callable[[object], None] | None = None
        self._on_error: Callable[[Exception], None] | None = None
        self._finished.connect(self._handle_finished)

    @property
    def busy(self) -> bool:
        return self._on_success is not None

    def run(
        self,
        task: Callable[[], object],
        on_success: Callable[[object], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        """前の処理が終わってから呼ぶこと。"""
        assert not self.busy
        self._on_success, self._on_error = on_success, on_error
        self.busy_changed.emit(True)
        threading.Thread(target=self._run, args=(task,), daemon=True).start()

    def _run(self, task: Callable[[], object]) -> None:
        try:
            result = task()
        except Exception as exc:
            self._finished.emit(None, exc)
        else:
            self._finished.emit(result, None)

    def _handle_finished(self, result: object, error: Exception | None) -> None:
        on_success, on_error = self._on_success, self._on_error
        self._on_success = self._on_error = None
        self.busy_changed.emit(False)
        if error is not None:
            on_error(error)  # type: ignore[misc]
        else:
            on_success(result)  # type: ignore[misc]
