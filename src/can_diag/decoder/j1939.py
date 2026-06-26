"""J1939 CAN ID decoder."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class J1939Decoded:
    priority: int
    pgn: int
    sa: int   # Source Address
    da: int   # Destination Address (0xFF = broadcast/global)
    is_broadcast: bool

    def pgn_str(self) -> str:
        return f"0x{self.pgn:04X}"

    def summary(self) -> str:
        da_str = "FF (broadcast)" if self.is_broadcast else f"0x{self.da:02X}"
        return f"PGN={self.pgn_str()}  SA=0x{self.sa:02X}  DA={da_str}  Priority={self.priority}"


def decode_can_id(can_id: int) -> J1939Decoded:
    """Decode a 29-bit J1939 CAN ID into its components."""
    priority = (can_id >> 26) & 0x7
    pgn_raw = (can_id >> 8) & 0x3FFFF
    sa = can_id & 0xFF
    pf = (pgn_raw >> 8) & 0xFF

    if pf < 0xF0:
        # PDU1 (peer-to-peer): PS byte is DA
        da = pgn_raw & 0xFF
        pgn = pgn_raw & 0x3FF00   # zero out PS/DA
        is_broadcast = False
    else:
        # PDU2 (broadcast): PS is Group Extension, part of PGN
        da = 0xFF
        pgn = pgn_raw
        is_broadcast = True

    return J1939Decoded(priority=priority, pgn=pgn, sa=sa, da=da, is_broadcast=is_broadcast)


def build_can_id(pgn: int, sa: int, da: int = 0xFF, priority: int = 6) -> int:
    """Build a 29-bit J1939 CAN ID from components.

    For PDU1 (pf < 0xF0), DA is embedded in the PS byte.
    For PDU2 (pf >= 0xF0), DA is ignored (broadcast).
    """
    pf = (pgn >> 8) & 0xFF
    pgn_with_da = (pgn & 0x3FF00) | (da & 0xFF) if pf < 0xF0 else pgn & 0x3FFFF
    return (priority << 26) | (pgn_with_da << 8) | (sa & 0xFF)
