"""candump log format reader.

Supported formats:
  (timestamp) iface CANID#DATA
  (timestamp) iface CANID#DATA R/T  -- 送受信の区別は読まない

CAN FD (##) とリモートフレーム (#R) には対応していない。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from pathlib import Path

from vehicle_diag.model import CanFrame, Direction

# (1234567890.123456) vcan0 18DADAF9#22F190  (ID の後の X は旧版の live が付けていた)
_LINE_RE = re.compile(
    r"\((\d+\.\d+)\)\s+\S+\s+([0-9A-Fa-f]+)X?#((?:[0-9A-Fa-f]{2})*)(?:\s.*)?$"
)


def read(
    path: Path, on_skip: Callable[[int, str], None] = lambda _number, _line: None
) -> Iterator[CanFrame]:
    """読めない行は飛ばし、行番号と内容を on_skip に渡す。"""
    with path.open(encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = _LINE_RE.match(line)
            if not m:
                on_skip(number, line)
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
