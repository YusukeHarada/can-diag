"""Background worker thread for CAN bus receive loop."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from vehicle_diag.bus import open_bus
from vehicle_diag.live import can_msg_to_frame
from vehicle_diag.model import CanFrame


class BusWorker(QObject):
    """Runs receive_loop in a background thread and emits frame_received signals."""

    frame_received = Signal(object)   # CanFrame
    error_occurred = Signal(str)
    stopped = Signal()

    def __init__(self, interface: str, channel: str | int, bitrate: int) -> None:
        super().__init__()
        self._interface = interface
        self._channel = channel
        self._bitrate = bitrate
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _run(self) -> None:
        try:
            with open_bus(self._interface, self._channel, self._bitrate) as bus:
                while not self._stop_event.is_set():
                    msg = bus.recv(timeout=0.5)
                    if msg is not None:
                        frame: CanFrame = can_msg_to_frame(msg)
                        self.frame_received.emit(frame)
        except Exception as exc:
            self.error_occurred.emit(str(exc))
        finally:
            self.stopped.emit()
