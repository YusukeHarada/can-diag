"""UDS 送受信ログ (JSON Lines)。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from vehicle_diag.uds.definitions import NEGATIVE_RESPONSE_SID, NRC_NAMES


class UdsLogger:
    """1 フレームを 1 行の JSON としてファイルに追記する。"""

    def __init__(self, path: Path) -> None:
        self._file = path.open("a", encoding="utf-8")

    def log_tx(self, sid: int, raw: bytes) -> None:
        self._write("TX", sid, raw)

    def log_rx(self, sid: int, raw: bytes) -> None:
        """sid には、この応答を待っているリクエストの SID を渡す。"""
        self._write("RX", sid, raw)

    def close(self) -> None:
        self._file.close()

    def _write(self, direction: str, sid: int, raw: bytes) -> None:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "event": f"uds_{direction.lower()}",
            "direction": direction,
            "sid": f"0x{sid:02x}",
            "raw_hex": raw.hex(" ").upper(),
        }
        if direction == "RX" and len(raw) >= 3 and raw[0] == NEGATIVE_RESPONSE_SID:
            entry["nrc"] = f"0x{raw[2]:02x}"
            entry["nrc_message"] = NRC_NAMES.get(raw[2], "unknown")
        self._file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._file.flush()
