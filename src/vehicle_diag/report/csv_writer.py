"""CSV output for decoded frames."""

from __future__ import annotations

import csv
from pathlib import Path

from vehicle_diag.decoder import j1939 as j1939_decoder
from vehicle_diag.decoder import uds as uds_decoder
from vehicle_diag.model import IsoTpMessage


def write_decoded(messages: list[IsoTpMessage], output_path: Path) -> None:
    fieldnames = [
        "timestamp", "src_id", "direction",
        "pgn", "sa", "da",
        "sid", "service_name", "type",
        "did", "nrc", "payload_hex",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for msg in messages:
            j = j1939_decoder.decode_can_id(msg.src_id)
            u = uds_decoder.decode(msg.payload)
            row: dict[str, object] = {
                "timestamp": f"{msg.timestamp:.6f}",
                "src_id": f"0x{msg.src_id:08X}",
                "direction": msg.direction.value,
                "pgn": j.pgn_str(),
                "sa": f"0x{j.sa:02X}",
                "da": "FF" if j.is_broadcast else f"0x{j.da:02X}",
                "sid": "",
                "service_name": "",
                "type": "",
                "did": "",
                "nrc": "",
                "payload_hex": " ".join(f"{b:02X}" for b in msg.payload),
            }
            if u is not None:
                row["sid"] = f"0x{u.sid:02X}"
                row["service_name"] = u.service_name
                row["type"] = "REQ" if u.is_request else ("POS" if u.is_positive else "NEG")
                row["did"] = f"0x{u.did:04X}" if u.did is not None else ""
                row["nrc"] = f"0x{u.nrc:02X}" if u.nrc is not None else ""
                row["payload_hex"] = " ".join(f"{b:02X}" for b in u.payload)
            writer.writerow(row)
