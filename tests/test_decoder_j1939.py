"""Tests for J1939 decoder."""

from vehicle_diag.decoder.j1939 import build_can_id, decode_can_id


class TestDecodeCanId:
    def test_pdu1_peer_to_peer(self) -> None:
        # 0x18DADAF9: priority=6, PF=0xDA(<0xF0), DA=0xDA, SA=0xF9
        j = decode_can_id(0x18DADAF9)
        assert j.priority == 6
        assert j.pgn == 0xDA00
        assert j.sa == 0xF9
        assert j.da == 0xDA
        assert j.is_broadcast is False

    def test_pdu2_broadcast(self) -> None:
        # 0x18FECA00: priority=6, PF=0xFE(>=0xF0), PGN=0xFECA, SA=0x00
        j = decode_can_id(0x18FECA00)
        assert j.priority == 6
        assert j.pgn == 0xFECA
        assert j.sa == 0x00
        assert j.da == 0xFF
        assert j.is_broadcast is True

    def test_summary_broadcast(self) -> None:
        j = decode_can_id(0x18FECA00)
        assert "broadcast" in j.summary()

    def test_summary_peer(self) -> None:
        j = decode_can_id(0x18DADAF9)
        assert "0xDA" in j.summary()

    def test_pgn_str(self) -> None:
        j = decode_can_id(0x18FECA00)
        assert j.pgn_str() == "0xFECA"


class TestBuildCanId:
    def test_pdu2_broadcast_roundtrip(self) -> None:
        original = 0x18FECA00
        j = decode_can_id(original)
        rebuilt = build_can_id(pgn=j.pgn, sa=j.sa, priority=j.priority)
        assert rebuilt == original

    def test_pdu1_peer_roundtrip(self) -> None:
        original = 0x18DADAF9
        j = decode_can_id(original)
        rebuilt = build_can_id(pgn=j.pgn, sa=j.sa, da=j.da, priority=j.priority)
        assert rebuilt == original

    def test_default_priority(self) -> None:
        can_id = build_can_id(pgn=0xFECA, sa=0x00)
        j = decode_can_id(can_id)
        assert j.priority == 6
