"""UDS ペイロードを ECU と送受信する通信層。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from types import TracebackType


class Transport(ABC):
    """通信方式 (DoIP / CAN など) の違いを隠すインターフェース。

    失敗は OSError 系の例外で通知する（TimeoutError も OSError の一種）。
    """

    @abstractmethod
    def connect(self) -> None:
        """ECU へ接続する。"""

    @abstractmethod
    def disconnect(self) -> None:
        """切断する。未接続なら何もしない。"""

    @abstractmethod
    def send(self, payload: bytes) -> None:
        """UDS ペイロードを送信する。"""

    @abstractmethod
    def receive(self, timeout: float) -> bytes:
        """UDS ペイロードを 1 つ受信する。timeout 秒以内に届かなければ TimeoutError。"""

    def __enter__(self) -> Transport:
        self.connect()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.disconnect()
