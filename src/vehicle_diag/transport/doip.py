"""DoIP (ISO 13400-2) トランスポート。doipclient ライブラリのラッパー。"""

from __future__ import annotations

from doipclient import DoIPClient

from vehicle_diag.transport import Transport

DEFAULT_PORT = 13400
DEFAULT_SOURCE_ADDRESS = 0x0E00  # テスター側の論理アドレス
DEFAULT_TARGET_ADDRESS = 0x1000  # ECU 側の論理アドレス


class DoIPTransport(Transport):
    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        source_address: int = DEFAULT_SOURCE_ADDRESS,
        target_address: int = DEFAULT_TARGET_ADDRESS,
    ) -> None:
        self._host = host
        self._port = port
        self._source = source_address
        self._target = target_address
        self._client: DoIPClient | None = None

    def connect(self) -> None:
        """TCP 接続と Routing Activation を行う（どちらも DoIPClient の生成時に実行される）。"""
        self._client = DoIPClient(
            self._host,
            self._target,
            tcp_port=self._port,
            client_logical_address=self._source,
        )

    def disconnect(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def send(self, payload: bytes) -> None:
        self._connected().send_diagnostic(payload)

    def receive(self, timeout: float) -> bytes:
        # doipclient のソケット待ちは最長 2 秒単位なので、timeout をその分超えることがある
        return bytes(self._connected().receive_diagnostic(timeout=timeout))

    def _connected(self) -> DoIPClient:
        if self._client is None:
            raise ConnectionError("DoIP: 接続されていません")
        return self._client
