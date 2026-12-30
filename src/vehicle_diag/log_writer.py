"""Real-time CAN log writers (candump / ASC / JSON Lines)."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

from vehicle_diag.model import CanFrame, Direction


class LogWriter(ABC):
    """Base class for real-time CAN log writers."""

    @abstractmethod
    def write(self, frame: CanFrame) -> None:
        """Write a single frame to the log."""

    @abstractmethod
    def close(self) -> None:
        """Flush and close the underlying file."""

    def __enter__(self) -> LogWriter:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


# ---------------------------------------------------------------------------
# candump .log
# ---------------------------------------------------------------------------

class CandumpWriter(LogWriter):
    """Write frames in candump log format: (timestamp) iface ID#DATA"""

    def __init__(self, fp: IO[str], interface: str = "vcan0") -> None:
        self._fp = fp
        self._interface = interface

    def write(self, frame: CanFrame) -> None:
        data_hex = frame.data.hex().upper()
        # candump では桁数で区別する（8 桁 = 29-bit、3 桁 = 11-bit）
        can_id = f"{frame.can_id:08X}" if frame.is_extended else f"{frame.can_id:03X}"
        self._fp.write(f"({frame.timestamp:.6f}) {self._interface} {can_id}#{data_hex}\n")
        self._fp.flush()

    def close(self) -> None:
        self._fp.close()


# ---------------------------------------------------------------------------
# Vector ASC .asc
# ---------------------------------------------------------------------------

class AscWriter(LogWriter):
    """Write frames in Vector ASC format."""

    def __init__(self, fp: IO[str]) -> None:
        self._fp = fp
        dt = datetime.now(tz=UTC)
        now = dt.strftime("%a %b %d %H:%M:%S.%f")[:-3] + " " + str(dt.year)
        fp.write(f"date {now}\n")
        fp.write("base hex  timestamps absolute\n")
        fp.write("no internal events logged\n")

    def write(self, frame: CanFrame) -> None:
        ext = "x" if frame.is_extended else ""
        can_id = f"{frame.can_id:08X}{ext}" if frame.is_extended else f"{frame.can_id:03X}{ext}"
        direction = "Rx" if frame.direction == Direction.RX else "Tx"
        dlc = len(frame.data)
        data_str = " ".join(f"{b:02X}" for b in frame.data)
        self._fp.write(
            f"   {frame.timestamp:.6f} 1  {can_id:<16} {direction}   d {dlc} {data_str}\n"
        )
        self._fp.flush()

    def close(self) -> None:
        self._fp.write("end of measurement\n")
        self._fp.close()


# ---------------------------------------------------------------------------
# JSON Lines .jsonl
# ---------------------------------------------------------------------------

class JsonlWriter(LogWriter):
    """Write frames as JSON Lines (one JSON object per line)."""

    def __init__(self, fp: IO[str]) -> None:
        self._fp = fp

    def write(self, frame: CanFrame) -> None:
        record = {
            "timestamp": frame.timestamp,
            "can_id": f"{frame.can_id:08X}",
            "data": frame.data.hex().upper(),
            "direction": str(frame.direction),
            "is_extended": frame.is_extended,
            "is_error": frame.is_error,
        }
        self._fp.write(json.dumps(record) + "\n")
        self._fp.flush()

    def close(self) -> None:
        self._fp.close()


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_SUFFIX_MAP: dict[str, type[LogWriter]] = {
    ".log": CandumpWriter,
    ".asc": AscWriter,
    ".jsonl": JsonlWriter,
}

SUPPORTED_SUFFIXES = list(_SUFFIX_MAP.keys())


def open_log_writer(path: Path, interface: str = "vcan0") -> LogWriter:
    """Open a LogWriter appropriate for *path*'s extension.

    Raises ValueError for unsupported extensions.
    """
    suffix = path.suffix.lower()
    if suffix not in _SUFFIX_MAP:
        raise ValueError(
            f"サポートされていない拡張子: {suffix!r}  (対応: {', '.join(SUPPORTED_SUFFIXES)})"
        )
    fp: IO[str] = path.open("w", encoding="utf-8")
    if suffix == ".log":
        return CandumpWriter(fp, interface=interface)
    if suffix == ".asc":
        return AscWriter(fp)
    return JsonlWriter(fp)
