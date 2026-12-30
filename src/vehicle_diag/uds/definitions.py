"""UDS (ISO 14229-1) の SID / NRC 定義。

SID・NRC に関する定義はすべてこのモジュールに置き、他のモジュールで重複定義しない。
"""

from __future__ import annotations

# UDS service names (request SIDs)
SERVICE_NAMES: dict[int, str] = {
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
NRC_NAMES: dict[int, str] = {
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

# SIDs followed by a 2-byte data identifier
DID_SIDS = frozenset({0x22, 0x24, 0x2E, 0x2F})

# SIDs whose first request byte is a sub-function (or equivalent parameter)
SUBFUNCTION_SIDS = frozenset(
    {0x10, 0x11, 0x19, 0x27, 0x28, 0x2A, 0x2C, 0x31, 0x3E, 0x85, 0x86, 0x87}
)

NEGATIVE_RESPONSE_SID = 0x7F
RESPONSE_BIT = 0x40


RESPONSE_PENDING = 0x78


def is_response_pending(payload: bytes) -> bool:
    """NRC 0x78 (処理中。最終応答は後から届く) の否定応答かどうかを返す。"""
    return len(payload) >= 3 and payload[0] == NEGATIVE_RESPONSE_SID and (
        payload[2] == RESPONSE_PENDING
    )


def is_request_sid(sid: int) -> bool:
    """リクエスト SID なら True。

    応答 SID は「リクエスト SID + 0x40」でビット 6 が立つ。0x83〜0x87 のような
    0x80 以上のリクエストもあるため、大小比較では判定できない。
    """
    return not sid & RESPONSE_BIT


def request_sid_of(sid: int) -> int:
    """リクエスト / 肯定応答の SID から、対応するリクエスト SID を返す。"""
    return sid & ~RESPONSE_BIT
