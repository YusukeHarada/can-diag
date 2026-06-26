"""UDS (ISO 14229) decoder."""

from __future__ import annotations

from dataclasses import dataclass

# UDS service names (request SIDs)
_SERVICE_NAMES: dict[int, str] = {
    0x10: "DiagnosticSessionControl",
    0x11: "ECUReset",
    0x14: "ClearDiagnosticInformation",
    0x19: "ReadDTCInformation",
    0x22: "ReadDataByIdentifier",
    0x23: "ReadMemoryByAddress",
    0x24: "ReadScalingDataByIdentifier",
    0x27: "SecurityAccess",
    0x28: "CommunicationControl",
    0x2A: "ReadDataByPeriodicIdentifier",
    0x2C: "DynamicallyDefineDataIdentifier",
    0x2E: "WriteDataByIdentifier",
    0x2F: "InputOutputControlByIdentifier",
    0x31: "RoutineControl",
    0x34: "RequestDownload",
    0x35: "RequestUpload",
    0x36: "TransferData",
    0x37: "RequestTransferExit",
    0x38: "RequestFileTransfer",
    0x3D: "WriteMemoryByAddress",
    0x3E: "TesterPresent",
    0x83: "AccessTimingParameter",
    0x84: "SecuredDataTransmission",
    0x85: "ControlDTCSetting",
    0x86: "ResponseOnEvent",
    0x87: "LinkControl",
}

# Negative Response Codes
_NRC_NAMES: dict[int, str] = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported",
    0x13: "incorrectMessageLengthOrInvalidFormat",
    0x14: "responseTooLong",
    0x21: "busyRepeatRequest",
    0x22: "conditionsNotCorrect",
    0x24: "requestSequenceError",
    0x25: "noResponseFromSubnetComponent",
    0x26: "failurePreventsExecutionOfRequestedAction",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x35: "invalidKey",
    0x36: "exceededNumberOfAttempts",
    0x37: "requiredTimeDelayNotExpired",
    0x70: "uploadDownloadNotAccepted",
    0x71: "transferDataSuspended",
    0x72: "generalProgrammingFailure",
    0x73: "wrongBlockSequenceCounter",
    0x78: "requestCorrectlyReceivedResponsePending",
    0x7E: "subFunctionNotSupportedInActiveSession",
    0x7F: "serviceNotSupportedInActiveSession",
}

_DID_SIDS = frozenset({0x22, 0x24, 0x2E, 0x2F})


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
        return "  ".join(parts)


def decode(payload: bytes) -> UdsDecoded | None:
    """Decode a UDS payload. Returns None if the payload cannot be decoded."""
    if not payload:
        return None
    sid = payload[0]

    # Negative Response (0x7F)
    if sid == 0x7F:
        if len(payload) < 3:
            return None
        req_sid = payload[1]
        nrc = payload[2]
        svc_name = _SERVICE_NAMES.get(req_sid, f"SID=0x{req_sid:02X}") + " [NRC]"
        return UdsDecoded(
            sid=req_sid,
            service_name=svc_name,
            is_request=False,
            is_positive=False,
            did=None,
            sub_function=None,
            nrc=nrc,
            nrc_name=_NRC_NAMES.get(nrc),
            payload=payload[3:],
        )

    # Positive Response (SID >= 0x40 means SID - 0x40 is request)
    is_request = sid < 0x40
    req_sid = sid if is_request else sid - 0x40
    service_name = _SERVICE_NAMES.get(req_sid, f"0x{req_sid:02X}")

    # DID extraction
    has_did = req_sid in _DID_SIDS
    did: int | None = None
    rest = payload[1:]
    if has_did and len(rest) >= 2:
        did = int.from_bytes(rest[:2], "big")
        rest = rest[2:]

    # Sub-function extraction (request only, no DID services)
    sub_function: int | None = None
    _SUBFUNC_SIDS = frozenset(
        {0x10, 0x11, 0x19, 0x27, 0x28, 0x2A, 0x2C, 0x2F, 0x31, 0x3E, 0x85, 0x86, 0x87}
    )
    if is_request and req_sid in _SUBFUNC_SIDS and not has_did and rest:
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
