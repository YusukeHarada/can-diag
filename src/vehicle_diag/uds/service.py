"""診断サービス。CLI / GUI が共有し、通信方式には依存しない。"""

from __future__ import annotations

import time
from dataclasses import replace

from vehicle_diag.transport import Transport
from vehicle_diag.uds import services as s
from vehicle_diag.uds.definitions import NEGATIVE_RESPONSE_SID, RESPONSE_BIT, is_response_pending
from vehicle_diag.uds.did import DidTable, describe_data
from vehicle_diag.uds.log import UdsLogger

DEFAULT_TIMEOUT = 2.0
DEFAULT_PENDING_TIMEOUT = 5.0  # ISO 14229-2 の P2*Client 既定値
_SUPPRESSED_WAIT = 0.2  # 応答抑制を指定した要求で、否定応答が来ないか待つ時間 [s]


class NoResponseError(TimeoutError):
    """時間内に応答がなかった。pending なら応答保留 (NRC 0x78) は受け取っている。"""

    def __init__(self, sid: int, *, pending: bool) -> None:
        detail = "応答保留の後、最終応答がありません" if pending else "応答がありません"
        super().__init__(f"SID 0x{sid:02X}: {detail}")
        self.pending = pending


class DiagnosticService:
    """
    Args:
        timeout:         最初の応答を待つ時間 [s]
        pending_timeout: NRC 0x78 (応答保留) を受けた後、次の応答を待つ時間 [s]。
                         0x78 を受けるたびに計り直す
        did_table:       DID の値の換算方法
    """

    def __init__(
        self,
        transport: Transport,
        *,
        logger: UdsLogger | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        pending_timeout: float = DEFAULT_PENDING_TIMEOUT,
        did_table: DidTable | None = None,
    ) -> None:
        self._transport = transport
        self._logger = logger
        self._timeout = timeout
        self._pending_timeout = pending_timeout
        self._did_table = did_table or {}

    def request(self, payload: bytes) -> s.ServiceResult:
        """任意のリクエストを送る。

        応答抑制を指定した要求でも否定応答は返るため、少しだけ待つ。
        何も返らなければ、raw が空の成功とする。
        """
        if payload[0] == 0x22 and len(payload) == 3:  # DID が 1 つなら、値を換算できる
            return self.read_data(int.from_bytes(payload[1:], "big"))
        if not s.is_response_suppressed(payload):
            return s.parse_simple(self._exchange(payload))
        try:
            return s.parse_simple(
                self._exchange(payload, timeout=min(self._timeout, _SUPPRESSED_WAIT))
            )
        except NoResponseError as exc:
            if exc.pending:
                raise
            return s.ServiceResult(raw=b"")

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
        result = s.parse_read_data(self._exchange(s.read_data_request(did)), did)
        if not result.success:
            return result
        return replace(result, text=describe_data(did, result.data, self._did_table))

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

    def _exchange(self, request: bytes, timeout: float | None = None) -> bytes:
        """送信して最終応答を返す。別の要求への応答（遅延応答など）は読み飛ばす。"""
        sid = request[0]
        positive = bytes([sid | RESPONSE_BIT]) + s.expected_echo(request)
        self._send(request)
        pending = False
        deadline = time.monotonic() + (self._timeout if timeout is None else timeout)
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                raw = self._transport.receive(remaining)
            except TimeoutError:
                break
            if self._logger is not None:
                self._logger.log_rx(sid, raw)
            if raw.startswith(positive):
                return raw
            if raw[:2] == bytes([NEGATIVE_RESPONSE_SID, sid]):
                if not is_response_pending(raw):
                    return raw
                pending = True
                deadline = time.monotonic() + self._pending_timeout
        raise NoResponseError(sid, pending=pending)
