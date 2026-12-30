"""Trace row generation: annotates each CAN frame with J1939/ISO-TP/UDS info."""

from __future__ import annotations

from dataclasses import dataclass, field

from vehicle_diag.decoder import j1939 as j1939_dec
from vehicle_diag.decoder import uds as uds_dec
from vehicle_diag.decoder.j1939 import J1939Decoded
from vehicle_diag.decoder.uds import UdsDecoded
from vehicle_diag.model import CanFrame, Direction

_PCI_SF = 0
_PCI_FF = 1
_PCI_CF = 2
_PCI_FC = 3


def _pci_nibble(data: bytes) -> int | None:
    if not data:
        return None  # pragma: no cover
    return (data[0] >> 4) & 0x0F


@dataclass
class TraceRow:
    timestamp: float
    direction: Direction
    can_id: int
    is_error: bool
    is_extended: bool
    raw_data: bytes
    # ISO-TP annotations
    pci_label: str = ""           # "SF" / "FF" / "CF" / "FC" / ""
    isotp_total_len: int | None = None   # FF: expected total length
    isotp_sn: int | None = None          # CF: sequence number
    # Decoded results
    j1939: J1939Decoded | None = None
    uds: UdsDecoded | None = None        # set for SF or CF that completes sequence

    def describe(self) -> str:
        """解読した内容を 1 行で返す。GUI の一覧に表示する。"""
        return "  |  ".join(d.summary() for d in (self.uds, self.j1939) if d is not None)


@dataclass
class _Session:
    expected_length: int
    buf: bytearray = field(default_factory=bytearray)
    sn_expected: int = 1


class TraceBuilder:
    """フレームを 1 つずつ受け取り、解析結果を付けて返す。

    複数フレームに分かれたメッセージを組み立てるため、1 つの通信に 1 つを使い続ける。
    """

    def __init__(self, *, enable_uds: bool = True, enable_j1939: bool = True) -> None:
        self.enable_uds = enable_uds
        self.enable_j1939 = enable_j1939
        self._sessions: dict[int, _Session] = {}

    def add(self, frame: CanFrame) -> TraceRow:
        row = TraceRow(
            timestamp=frame.timestamp,
            direction=frame.direction,
            can_id=frame.can_id,
            is_error=frame.is_error,
            is_extended=frame.is_extended,
            raw_data=frame.data,
        )

        if self.enable_j1939 and frame.is_extended and not frame.is_error:
            row.j1939 = j1939_dec.decode_can_id(frame.can_id)

        if frame.is_error or not frame.data:
            return row

        pci = _pci_nibble(frame.data)

        if pci == _PCI_SF:
            length = frame.data[0] & 0x0F
            if length > 0 and length <= len(frame.data) - 1:
                payload = bytes(frame.data[1:1 + length])
                row.pci_label = "SF"
                self._sessions.pop(frame.can_id, None)
                if self.enable_uds:
                    row.uds = uds_dec.decode(payload)

        elif pci == _PCI_FF:
            if len(frame.data) >= 2:
                total = ((frame.data[0] & 0x0F) << 8) | frame.data[1]
                row.pci_label = "FF"
                row.isotp_total_len = total
                self._sessions[frame.can_id] = _Session(
                    expected_length=total,
                    buf=bytearray(frame.data[2:]),
                )

        elif pci == _PCI_CF:
            session = self._sessions.get(frame.can_id)
            if session is not None:
                sn = frame.data[0] & 0x0F
                row.pci_label = "CF"
                row.isotp_sn = sn
                if sn == session.sn_expected:
                    session.buf += frame.data[1:]
                    session.sn_expected = (session.sn_expected + 1) & 0x0F
                    if len(session.buf) >= session.expected_length:
                        payload = bytes(session.buf[:session.expected_length])
                        del self._sessions[frame.can_id]
                        if self.enable_uds:
                            row.uds = uds_dec.decode(payload)
                else:
                    del self._sessions[frame.can_id]

        elif pci == _PCI_FC:
            row.pci_label = "FC"

        return row


def build_trace_rows(
    frames: list[CanFrame],
    *,
    enable_uds: bool = True,
    enable_j1939: bool = True,
) -> list[TraceRow]:
    """Convert raw CAN frames into annotated TraceRow list in timestamp order."""
    builder = TraceBuilder(enable_uds=enable_uds, enable_j1939=enable_j1939)
    return [builder.add(frame) for frame in frames]


def build_payload_row(
    message: CanFrame,
    *,
    enable_uds: bool = True,
    enable_j1939: bool = True,
) -> TraceRow:
    """ISO-TP 再組立て済みのメッセージ（data = UDS ペイロード）を TraceRow に変換する。

    build_trace_rows は先頭バイトを PCI とみなすため、再組立て後のデータには使えない。
    """
    return TraceRow(
        timestamp=message.timestamp,
        direction=message.direction,
        can_id=message.can_id,
        is_error=message.is_error,
        is_extended=message.is_extended,
        raw_data=message.data,
        j1939=(
            j1939_dec.decode_can_id(message.can_id)
            if enable_j1939 and message.is_extended
            else None
        ),
        uds=uds_dec.decode(message.data) if enable_uds else None,
    )
