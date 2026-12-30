"""CSV log format reader.

Expected columns (order-insensitive, header required):
  timestamp, can_id, data [, direction]

  timestamp : float (seconds)
  can_id    : hex string (e.g. "18DADAF9" or "0x18DADAF9")
  data      : hex string with optional spaces (e.g. "22 F1 90")
  direction : "RX" | "TX" | "?" (optional, default "?")
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path

from vehicle_diag.model import CanFrame, Direction

_REQUIRED_COLUMNS = {"timestamp", "can_id", "data"}


def read(path: Path) -> Iterator[CanFrame]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return
        columns = {c.strip().lower() for c in reader.fieldnames}
        missing = _REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError(f"CSV missing required columns: {missing}")

        for row in reader:
            timestamp = float(row["timestamp"].strip())
            can_id_str = row["can_id"].strip()
            can_id = int(can_id_str, 16)
            is_extended = len(can_id_str.lstrip("0x").lstrip("0X")) > 3
            data_str = row["data"].strip().replace(" ", "")
            data = bytes.fromhex(data_str) if data_str else b""
            dir_str = row.get("direction", "?").strip().upper()
            direction = Direction(dir_str) if dir_str in ("RX", "TX") else Direction.UNKNOWN
            yield CanFrame(
                timestamp=timestamp,
                can_id=can_id,
                data=data,
                direction=direction,
                is_extended=is_extended,
            )
