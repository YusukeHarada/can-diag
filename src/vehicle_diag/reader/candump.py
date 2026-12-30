"""candump log format reader.

Supported formats:
  (timestamp) iface CANID#DATA
  (timestamp) iface CANID#DATA  -- with direction marker ignored
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from vehicle_diag.model import CanFrame, Direction

# (1234567890.123456) vcan0 18DADAF9#22F190
_LINE_RE = re.compile(
    r"\((\d+\.\d+)\)\s+\S+\s+([0-9A-Fa-f]+)X?#([0-9A-Fa-f]*)"  # X は旧版の live が付けていた
)


def read(path: Path) -> Iterator[CanFrame]:
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = _LINE_RE.match(line)
            if not m:
                continue
            timestamp = float(m.group(1))
            can_id_str = m.group(2)
            data_str = m.group(3)
            can_id = int(can_id_str, 16)
            is_extended = len(can_id_str) > 3
            data = bytes.fromhex(data_str) if data_str else b""
            yield CanFrame(
                timestamp=timestamp,
                can_id=can_id,
                data=data,
                direction=Direction.UNKNOWN,
                is_extended=is_extended,
            )
