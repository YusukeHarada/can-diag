"""診断サービス。CLI / GUI が共有し、通信方式には依存しない。"""

from __future__ import annotations

import time

from vehicle_diag.transport import Transport
from vehicle_diag.uds import services as s
from vehicle_diag.uds.definitions import NEGATIVE_RESPONSE_SID, RESPONSE_BIT
from vehicle_diag.uds.log import UdsLogger

_RESPONSE_PENDING = 0x78
DEFAULT_TIMEOUT = 2.0
DEFAULT_PENDING_TIMEOUT = 5.0  # ISO 14229-2 の P2*Client 既定値


class DiagnosticService:
    """
    Args:
        timeout:         最初の応答を待つ時間 [s]
        pending_timeout: NRC 0x78 (応答保留) を受けた後、次の応答を待つ時間 [s]。
                         0x78 を受けるたびに計り直す
    """

    def __init__(
        self,
        transport: Transport,
        *,
        logger: UdsLogger | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        pending_timeout: float = DEFAULT_PENDING_TIMEOUT,
    ) -> None:
        self._transport = transport
        self._logger = logger
        self._timeout = timeout
        self._pending_timeout = pending_timeout

    def change_session(self, session_type: int) -> s.SessionResult:
        raw = self._exchange(s.session_request(session_type))
        return s.parse_session(raw, session_type)

    def ecu_reset(self, reset_type: int) -> s.ServiceResult:
        raw = self._exchange(s.reset_request(reset_type))
        return s.parse_simple(raw, bytes([reset_type]))

    def tester_present(self, *, suppress_response: bool = False) -> s.ServiceResult:
        request = s.tester_present_request(suppress_response=suppress_response)
        if suppress_response:
            self._send(request)
            return s.ServiceResult(raw=b"")
        return s.parse_simple(self._exchange(request), b"\x00")

    def read_data(self, did: int) -> s.ReadDataResult:
        return s.parse_read_data(self._exchange(s.read_data_request(did)), did)

    def write_data(self, did: int, data: bytes) -> s.ServiceResult:
        raw = self._exchange(s.write_data_request(did, data))
        return s.parse_simple(raw, did.to_bytes(2, "big"))

    def clear_dtc(self, group: int = s.ALL_DTC_GROUPS) -> s.ServiceResult:
        return s.parse_simple(self._exchange(s.clear_dtc_request(group)))

    def read_dtc(self, subfunction: int, status_mask: int = 0xFF) -> s.ReadDtcResult:
        raw = self._exchange(s.read_dtc_request(subfunction, status_mask))
        return s.parse_read_dtc(raw, subfunction)

    def routine_control(
        self, subfunction: int, routine_id: int, option: bytes = b""
    ) -> s.RoutineResult:
        raw = self._exchange(s.routine_request(subfunction, routine_id, option))
        return s.parse_routine(raw, subfunction, routine_id)

    def _send(self, request: bytes) -> None:
        if self._logger is not None:
            self._logger.log_tx(request[0], request)
        self._transport.send(request)

    def _exchange(self, request: bytes) -> bytes:
        """送信して最終応答を返す。別サービス宛ての応答（遅延応答など）は読み飛ばす。"""
        sid = request[0]
        self._send(request)
        deadline = time.monotonic() + self._timeout
        while (remaining := deadline - time.monotonic()) > 0:
            raw = self._transport.receive(remaining)
            if self._logger is not None:
                self._logger.log_rx(sid, raw)
            if raw[:1] == bytes([sid | RESPONSE_BIT]):
                return raw
            if raw[:2] == bytes([NEGATIVE_RESPONSE_SID, sid]):
                if raw[2:3] != bytes([_RESPONSE_PENDING]):
                    return raw
                deadline = time.monotonic() + self._pending_timeout
        raise TimeoutError(f"SID 0x{sid:02X} の応答がタイムアウトしました")
