"""ISO 15765-2 (ISO-TP) frame reassembler.

Processes a stream of CanFrame and yields IsoTpMessage when a complete
UDS payload has been reassembled (SF or FF+CF sequence).
Non-ISO-TP frames are yielded as-is for downstream processing.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from vehicle_diag.model import CanFrame, Direction, IsoTpMessage

_PCI_SF = 0x0  # Single Frame
_PCI_FF = 0x1  # First Frame
_PCI_CF = 0x2  # Consecutive Frame
_PCI_FC = 0x3  # Flow Control


@dataclass
class _Session:
    timestamp: float
    src_id: int
    dst_id: int
    direction: Direction
    expected_length: int
    buf: bytes = b""
    sn_expected: int = 1
    frames: list[CanFrame] = field(default_factory=list)


def _pci_type(data: bytes) -> int:
    return (data[0] >> 4) & 0x0F


class IsoTpReassembler:
    """Stateful ISO-TP reassembler for a single CAN channel."""

    def __init__(self) -> None:
        # key: src_id
        self._sessions: dict[int, _Session] = {}

    def feed(self, frame: CanFrame) -> IsoTpMessage | None:
        """Feed a frame; returns IsoTpMessage when reassembly is complete."""
        if not frame.data:
            return None

        pci = _pci_type(frame.data)

        if pci == _PCI_SF:
            length = frame.data[0] & 0x0F
            if length == 0 or length > len(frame.data) - 1:
                return None
            payload = frame.data[1 : 1 + length]
            self._sessions.pop(frame.can_id, None)
            return IsoTpMessage(
                timestamp=frame.timestamp,
                src_id=frame.can_id,
                dst_id=0,
                payload=payload,
                direction=frame.direction,
                frames=[frame],
            )

        if pci == _PCI_FF:
            if len(frame.data) < 2:
                return None
            expected_length = ((frame.data[0] & 0x0F) << 8) | frame.data[1]
            session = _Session(
                timestamp=frame.timestamp,
                src_id=frame.can_id,
                dst_id=0,
                direction=frame.direction,
                expected_length=expected_length,
                buf=frame.data[2:],
                frames=[frame],
            )
            self._sessions[frame.can_id] = session
            return None

        if pci == _PCI_CF:
            session_or_none = self._sessions.get(frame.can_id)
            if session_or_none is None:
                return None
            session = session_or_none
            sn = frame.data[0] & 0x0F
            if sn != session.sn_expected:
                # sequence error — discard session
                del self._sessions[frame.can_id]
                return None
            session.buf += frame.data[1:]
            session.sn_expected = (session.sn_expected + 1) & 0x0F
            session.frames.append(frame)
            if len(session.buf) >= session.expected_length:
                del self._sessions[frame.can_id]
                return IsoTpMessage(
                    timestamp=session.timestamp,
                    src_id=session.src_id,
                    dst_id=session.dst_id,
                    payload=session.buf[: session.expected_length],
                    direction=session.direction,
                    frames=session.frames,
                )
            return None

        # FC or unknown — skip
        return None


def reassemble(frames: Iterator[CanFrame]) -> Iterator[IsoTpMessage]:
    """Reassemble all ISO-TP messages from a frame stream."""
    asm = IsoTpReassembler()
    for frame in frames:
        msg = asm.feed(frame)
        if msg is not None:
            yield msg
