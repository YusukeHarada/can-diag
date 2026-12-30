"""UDS サービスごとのリクエスト生成と応答の解釈。

バイト列の組み立てと応答の基本構造の検証は udsoncan に任せる。
不正な引数・不正な応答はどちらも ValueError とする。
"""

from __future__ import annotations

from dataclasses import dataclass

import udsoncan
from udsoncan import services as _svc

from vehicle_diag.uds.definitions import (
    DID_SIDS,
    MIN_REQUEST_LENGTH,
    NRC_NAMES,
    SERVICE_NAMES,
    SUBFUNCTION_VALUES,
    SUPPRESS_RESPONSE_BIT,
    SUPPRESSIBLE_SIDS,
)

ALL_DTC_GROUPS = 0xFFFFFF
SESSION_TYPES = {"default": 0x01, "programming": 0x02, "extended": 0x03}
ROUTINE_TYPES = {"start": 0x01, "stop": 0x02, "result": 0x03}
RESET_TYPES = {"hard": 0x01, "key-off-on": 0x02, "soft": 0x03}
DTC_BY_STATUS_MASK = 0x02
SUPPORTED_DTC = 0x0A
_ROUTINE_SUBFUNCTIONS = range(0x01, 0x04)
_P2_STAR_RESOLUTION_MS = 10  # ISO 14229-1: P2*Server_max は 10ms 単位


@dataclass(frozen=True)
class ServiceResult:
    raw: bytes
    nrc: int | None = None

    @property
    def success(self) -> bool:
        return self.nrc is None

    @property
    def nrc_name(self) -> str:
        return "" if self.nrc is None else NRC_NAMES.get(self.nrc, "unknown")

    def describe(self) -> str:
        """画面に表示する結果の内容。表示するものがなければ空文字列。"""
        if self.nrc is not None:
            return f"NRC=0x{self.nrc:02X} ({self.nrc_name})"
        return self._detail() if self.raw else "(応答抑制)"

    def _detail(self) -> str:
        return ""


@dataclass(frozen=True)
class SessionResult(ServiceResult):
    session_type: int | None = None
    p2_ms: int | None = None
    p2_star_ms: int | None = None

    def _detail(self) -> str:
        return "" if self.p2_ms is None else f"P2={self.p2_ms}ms  P2*={self.p2_star_ms}ms"


@dataclass(frozen=True)
class ReadDataResult(ServiceResult):
    data: bytes = b""
    text: str = ""  # 文字列や換算した値。DiagnosticService が入れる

    def _detail(self) -> str:
        return f"Data={self.data.hex(' ').upper()}  {self.text}".rstrip()


@dataclass(frozen=True)
class DtcRecord:
    dtc: int
    status: int


@dataclass(frozen=True)
class ReadDtcResult(ServiceResult):
    records: tuple[DtcRecord, ...] = ()

    def _detail(self) -> str:
        lines = [f"      DTC=0x{r.dtc:06X}  status=0x{r.status:02X}" for r in self.records]
        return "\n".join([f"件数={len(self.records)}", *lines])


@dataclass(frozen=True)
class RoutineResult(ServiceResult):
    status_record: bytes = b""

    def _detail(self) -> str:
        return f"Status={self.status_record.hex(' ').upper() or '-'}"


# --- リクエスト生成 ---------------------------------------------------------


def _check(name: str, value: int, low: int, high: int) -> None:
    if not low <= value <= high:
        raise ValueError(f"{name} は 0x{low:X}〜0x{high:X} で指定してください: 0x{value:X}")


def _payload(
    service: type[udsoncan.BaseService], subfunction: int | None = None, data: bytes = b""
) -> bytes:
    request = udsoncan.Request(service, subfunction=subfunction, data=data or None)
    return bytes(request.get_payload())


def session_request(session_type: int) -> bytes:
    _check("session_type", session_type, 0x01, 0x7F)
    return _payload(_svc.DiagnosticSessionControl, session_type)


def reset_request(reset_type: int) -> bytes:
    _check("reset_type", reset_type, 0x01, 0x03)
    return _payload(_svc.ECUReset, reset_type)


def tester_present_request(*, suppress_response: bool = False) -> bytes:
    return _payload(_svc.TesterPresent, SUPPRESS_RESPONSE_BIT if suppress_response else 0x00)


def read_data_request(did: int) -> bytes:
    _check("DID", did, 0x0000, 0xFFFF)
    return _payload(_svc.ReadDataByIdentifier, data=did.to_bytes(2, "big"))


def write_data_request(did: int, data: bytes) -> bytes:
    _check("DID", did, 0x0000, 0xFFFF)
    if not data:
        raise ValueError("書き込みデータが空です")
    return _payload(_svc.WriteDataByIdentifier, data=did.to_bytes(2, "big") + data)


def clear_dtc_request(group: int = ALL_DTC_GROUPS) -> bytes:
    _check("groupOfDTC", group, 0x000000, 0xFFFFFF)
    return _payload(_svc.ClearDiagnosticInformation, data=group.to_bytes(3, "big"))


def read_dtc_request(subfunction: int, status_mask: int = 0xFF) -> bytes:
    if subfunction == SUPPORTED_DTC:
        return _payload(_svc.ReadDTCInformation, subfunction)
    if subfunction != DTC_BY_STATUS_MASK:
        raise ValueError(f"未対応のサブファンクションです: 0x{subfunction:02X}")
    _check("status_mask", status_mask, 0x00, 0xFF)
    return _payload(_svc.ReadDTCInformation, subfunction, bytes([status_mask]))


def routine_request(subfunction: int, routine_id: int, option: bytes = b"") -> bytes:
    if subfunction not in _ROUTINE_SUBFUNCTIONS:
        raise ValueError(f"未対応のサブファンクションです: 0x{subfunction:02X}")
    _check("routine_id", routine_id, 0x0000, 0xFFFF)
    return _payload(_svc.RoutineControl, subfunction, routine_id.to_bytes(2, "big") + option)


# --- 任意のリクエスト ---------------------------------------------------------


def check_request(request: bytes) -> None:
    """ISO 14229-1 にないサービス・短すぎる要求・未定義のサブファンクションなら ValueError。"""
    sid = request[0]
    if sid not in SERVICE_NAMES:
        raise ValueError(f"未対応の SID です: 0x{sid:02X}")
    name = f"0x{sid:02X} {SERVICE_NAMES[sid]}"
    minimum = MIN_REQUEST_LENGTH.get(sid, 1)
    if len(request) < minimum:
        raise ValueError(
            f"{name} は SID を含めて {minimum} バイト以上必要です: {request.hex(' ').upper()}"
        )
    if sid in SUBFUNCTION_VALUES:
        value = request[3 if sid in DID_SIDS else 1]
        if sid in SUPPRESSIBLE_SIDS:
            value &= ~SUPPRESS_RESPONSE_BIT
        if value not in SUBFUNCTION_VALUES[sid]:
            raise ValueError(f"{name} にないサブファンクションです: 0x{value:02X}")


def is_response_suppressed(request: bytes) -> bool:
    return (
        request[0] in SUPPRESSIBLE_SIDS
        and len(request) > 1
        and bool(request[1] & SUPPRESS_RESPONSE_BIT)
    )


def expected_echo(request: bytes) -> bytes:
    """肯定応答の SID に続いて返ってくるはずの、リクエストと同じバイト列。"""
    sid = request[0]
    if sid in DID_SIDS:
        return request[1:3]
    if sid == 0x36:  # blockSequenceCounter
        return request[1:2]
    if sid not in SUPPRESSIBLE_SIDS or len(request) < 2:
        return b""
    echo = bytes([request[1] & ~SUPPRESS_RESPONSE_BIT])
    return echo + request[2:4] if sid == 0x31 else echo


# --- 応答の解釈 -------------------------------------------------------------


def _parse(raw: bytes, echo: bytes = b"") -> tuple[int | None, bytes]:
    """(NRC, echo より後ろのデータ) を返す。肯定応答なら NRC は None。"""
    response = udsoncan.Response.from_payload(raw)
    if not response.valid:
        raise ValueError(f"不正な UDS 応答です: {raw.hex(' ').upper()} ({response.invalid_reason})")
    if not response.positive:
        return response.code, b""
    data = bytes(response.data or b"")
    if not data.startswith(echo):
        raise ValueError(
            f"応答が要求と一致しません: 期待={echo.hex(' ').upper()} 応答={raw.hex(' ').upper()}"
        )
    return None, data[len(echo) :]


def parse_simple(raw: bytes, echo: bytes = b"") -> ServiceResult:
    nrc, _ = _parse(raw, echo)
    return ServiceResult(raw, nrc)


def parse_session(raw: bytes, session_type: int) -> SessionResult:
    nrc, data = _parse(raw, bytes([session_type]))
    if nrc is not None:
        return SessionResult(raw, nrc)
    if len(data) < 4:  # 2006 年版以前の ECU はタイミング情報を返さないことがある
        return SessionResult(raw, session_type=session_type)
    return SessionResult(
        raw,
        session_type=session_type,
        p2_ms=int.from_bytes(data[0:2], "big"),
        p2_star_ms=int.from_bytes(data[2:4], "big") * _P2_STAR_RESOLUTION_MS,
    )


def parse_read_data(raw: bytes, did: int) -> ReadDataResult:
    nrc, data = _parse(raw, did.to_bytes(2, "big"))
    return ReadDataResult(raw, nrc, data=data)


def parse_read_dtc(raw: bytes, subfunction: int) -> ReadDtcResult:
    nrc, data = _parse(raw, bytes([subfunction]))
    if nrc is not None:
        return ReadDtcResult(raw, nrc)
    # data[0] = DTCStatusAvailabilityMask、以降は DTC (3 バイト) + status (1 バイト)
    body = data[1:]
    if not data or len(body) % 4:
        raise ValueError(f"DTC 応答の長さが不正です: {raw.hex(' ').upper()}")
    return ReadDtcResult(
        raw,
        records=tuple(
            DtcRecord(int.from_bytes(body[i : i + 3], "big"), body[i + 3])
            for i in range(0, len(body), 4)
        ),
    )


def parse_routine(raw: bytes, subfunction: int, routine_id: int) -> RoutineResult:
    nrc, data = _parse(raw, bytes([subfunction]) + routine_id.to_bytes(2, "big"))
    return RoutineResult(raw, nrc, status_record=data)
