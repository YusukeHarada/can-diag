"""UDS サービスごとのリクエスト生成と応答の解釈。

バイト列の組み立てと応答の基本構造の検証は udsoncan に任せる。
不正な引数・不正な応答はどちらも ValueError とする。
"""

from __future__ import annotations

from dataclasses import dataclass

import udsoncan
from udsoncan import services as _svc

from vehicle_diag.uds.definitions import NRC_NAMES

SUPPRESS_RESPONSE_BIT = 0x80
ALL_DTC_GROUPS = 0xFFFFFF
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


@dataclass(frozen=True)
class SessionResult(ServiceResult):
    session_type: int | None = None
    p2_ms: int | None = None
    p2_star_ms: int | None = None


@dataclass(frozen=True)
class ReadDataResult(ServiceResult):
    data: bytes = b""


@dataclass(frozen=True)
class DtcRecord:
    dtc: int
    status: int


@dataclass(frozen=True)
class ReadDtcResult(ServiceResult):
    records: tuple[DtcRecord, ...] = ()


@dataclass(frozen=True)
class RoutineResult(ServiceResult):
    status_record: bytes = b""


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
