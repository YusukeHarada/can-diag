"""1 つの CAN 接続を、受信表示と診断・送信で同時に使うための仕組み。

CAN インターフェースは同じプロセスから二重に開けないことがあり、1 つの接続から複数箇所で
recv すると受信フレームを奪い合う。そこで受信は pump() だけが行い、tap() へ複製を配る。
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable

import can


class SharedBus:
    """
    Args:
        bus:        実際の CAN 接続。後始末は呼び出し側が行う
        on_message: 送受信したすべてのフレームの通知先。複数のスレッドから呼ばれる
    """

    def __init__(self, bus: can.BusABC, on_message: Callable[[can.Message], None]) -> None:
        self._bus = bus
        self._on_message = on_message
        self._lock = threading.Lock()  # _taps と _closed、および送信の直列化
        self._taps: list[_Tap] = []
        self._closed = False

    def pump(self, timeout: float) -> None:
        """フレームを 1 つ受信して配る。受信スレッドから繰り返し呼ぶ。"""
        msg = self._bus.recv(timeout=timeout)
        if msg is None:
            return
        with self._lock:
            for tap in self._taps:
                tap.received.put(msg)
        self._on_message(msg)

    def tap(self) -> can.BusABC:
        """この接続を共有する Bus を返す。shutdown() しても元の接続は切れない。"""
        tap = _Tap(self)
        with self._lock:
            if self._closed:
                tap.received.put(None)
            self._taps.append(tap)
        return tap

    def close(self) -> None:
        """以後の送受信をエラーにし、受信待ちも中断する。元の接続を閉じる前に呼ぶ。"""
        with self._lock:
            self._closed = True
            for tap in self._taps:
                tap.received.put(None)

    def _send(self, msg: can.Message, timeout: float | None) -> None:
        with self._lock:
            if self._closed:
                raise can.CanOperationError("CAN が切断されました")
            self._bus.send(msg, timeout=timeout)
        self._on_message(can.Message(
            timestamp=time.time(),
            arbitration_id=msg.arbitration_id,
            is_extended_id=msg.is_extended_id,
            data=msg.data,
            is_rx=False,
        ))

    def _remove(self, tap: _Tap) -> None:
        with self._lock:
            if tap in self._taps:
                self._taps.remove(tap)


class _Tap(can.BusABC):
    def __init__(self, shared: SharedBus) -> None:
        super().__init__(channel=0)
        self.channel_info = "shared"
        self.received: queue.Queue[can.Message | None] = queue.Queue()  # None = 切断
        self._shared = shared

    def send(self, msg: can.Message, timeout: float | None = None) -> None:
        self._shared._send(msg, timeout)

    def _recv_internal(self, timeout: float | None) -> tuple[can.Message | None, bool]:
        try:
            msg = self.received.get(timeout=timeout)
        except queue.Empty:
            return None, True
        if msg is None:
            self.received.put(None)  # 次の受信もエラーにする
            raise can.CanOperationError("CAN が切断されました")
        return msg, True

    def shutdown(self) -> None:
        self._shared._remove(self)
        super().shutdown()
