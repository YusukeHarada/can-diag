"""UDS (ISO 14229) decoder."""

from __future__ import annotations

from dataclasses import dataclass

from vehicle_diag.uds.definitions import (
    DID_SIDS,
    NEGATIVE_RESPONSE_SID,
    NRC_NAMES,
    SERVICE_NAMES,
    SUBFUNCTION_SIDS,
    is_request_sid,
    request_sid_of,
)
from vehicle_diag.uds.did import printable_text


@dataclass(frozen=True)
class UdsDecoded:
    sid: int
    service_name: str
    is_request: bool          # True=REQ, False=RSP (positive or negative)
    is_positive: bool         # True=POS RSP or REQ, False=NEG RSP
    did: int | None
    sub_function: int | None
    nrc: int | None
    nrc_name: str | None
    payload: bytes            # remainder after SID/DID/subfunc

    def direction_label(self) -> str:
        if self.is_request:
            return "REQ"
        if self.is_positive:
            return "RSP [POS]"
        return f"RSP [NEG] NRC=0x{self.nrc:02X} ({self.nrc_name})" if self.nrc else "RSP [NEG]"

    def summary(self) -> str:
        parts = [f"{'>> ' if self.is_request else '<< '}{self.service_name}"]
        parts.append(self.direction_label() if not self.is_request else "REQ")
        if self.did is not None:
            parts.append(f"DID=0x{self.did:04X}")
        if self.sub_function is not None and self.is_request:
            parts.append(f"subFn=0x{self.sub_function:02X}")
        if self.payload:
            hex_str = " ".join(f"{b:02X}" for b in self.payload)
            parts.append(f"data={hex_str}")
            if self.did is not None and (text := printable_text(self.payload)):
                parts.append(text)
        return "  ".join(parts)


def decode(payload: bytes) -> UdsDecoded | None:
    """Decode a UDS payload. Returns None if the payload cannot be decoded."""
    if not payload:
        return None
    sid = payload[0]

    # Negative Response (0x7F)
    if sid == NEGATIVE_RESPONSE_SID:
        if len(payload) < 3:
            return None
        req_sid = payload[1]
        nrc = payload[2]
        svc_name = SERVICE_NAMES.get(req_sid, f"SID=0x{req_sid:02X}") + " [NRC]"
        return UdsDecoded(
            sid=req_sid,
            service_name=svc_name,
            is_request=False,
            is_positive=False,
            did=None,
            sub_function=None,
            nrc=nrc,
            nrc_name=NRC_NAMES.get(nrc),
            payload=payload[3:],
        )

    is_request = is_request_sid(sid)
    req_sid = request_sid_of(sid)
    service_name = SERVICE_NAMES.get(req_sid, f"0x{req_sid:02X}")

    # DID extraction
    has_did = req_sid in DID_SIDS
    did: int | None = None
    rest = payload[1:]
    if has_did and len(rest) >= 2:
        did = int.from_bytes(rest[:2], "big")
        rest = rest[2:]

    # Sub-function extraction (request only, no DID services)
    sub_function: int | None = None
    if is_request and req_sid in SUBFUNCTION_SIDS and rest:
        sub_function = rest[0]
        rest = rest[1:]

    return UdsDecoded(
        sid=req_sid,
        service_name=service_name,
        is_request=is_request,
        is_positive=True,
        did=did,
        sub_function=sub_function,
        nrc=None,
        nrc_name=None,
        payload=rest,
    )
