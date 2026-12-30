"""CAN (ISO-TP, ISO 15765-2) トランスポート。"""

from __future__ import annotations

import can

from vehicle_diag.addressing import CAN_ID_MAX, is_extended_id, response_filter
from vehicle_diag.bus import open_bus
from vehicle_diag.config import BusConfig
from vehicle_diag.sender import recv_isotp_response, send_isotp
from vehicle_diag.transport import Transport


class CanTransport(Transport):
    """
    Args:
        bus_config:  CAN インターフェースの設定
        request_id:  リクエストの CAN ID。0x7FF 以下なら 11-bit で送信する
        response_id: 応答の CAN ID。省略時は request_id から導出する
    """

    def __init__(
        self, bus_config: BusConfig, request_id: int, response_id: int | None = None
    ) -> None:
        for can_id in (request_id, response_id or 0):
            if not 0 <= can_id <= CAN_ID_MAX:
                raise ValueError(f"CAN ID が範囲外です: 0x{can_id:X}")
        if response_filter(request_id, response_id) is None:
            raise ValueError(
                f"応答の CAN ID を 0x{request_id:X} から決定できません。明示的に指定してください"
            )
        self._config = bus_config
        self._request_id = request_id
        self._response_id = response_id
        self._bus: can.BusABC | None = None

    def connect(self) -> None:
        cfg = self._config
        try:
            self._bus = open_bus(cfg.interface, cfg.channel, cfg.bitrate)
        except (can.CanError, ImportError) as exc:  # ImportError: ドライバのパッケージが未導入
            raise ConnectionError(f"CAN: 接続できません: {exc}") from exc

    def disconnect(self) -> None:
        if self._bus is not None:
            self._bus.shutdown()
            self._bus = None

    def send(self, payload: bytes) -> None:
        try:
            send_isotp(
                self._connected(),
                self._request_id,
                payload,
                response_id=self._response_id,
                is_extended=is_extended_id(self._request_id),
            )
        except can.CanError as exc:
            raise ConnectionError(f"CAN: 送信に失敗しました: {exc}") from exc

    def receive(self, timeout: float) -> bytes:
        try:
            msg = recv_isotp_response(
                self._connected(),
                fc_can_id=self._request_id,
                timeout=timeout,
                response_id=self._response_id,
                is_extended=is_extended_id(self._request_id),
            )
        except can.CanError as exc:
            raise ConnectionError(f"CAN: 受信に失敗しました: {exc}") from exc
        if msg is None:
            raise TimeoutError("CAN: 応答がないか、途中で途切れました")
        return bytes(msg.data)

    def _connected(self) -> can.BusABC:
        if self._bus is None:
            raise ConnectionError("CAN: 接続されていません")
        return self._bus
