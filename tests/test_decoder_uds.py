"""Tests for UDS decoder."""

from vehicle_diag.decoder.uds import decode


class TestDecodeRequest:
    def test_diagnostic_session_control(self) -> None:
        u = decode(bytes([0x10, 0x01]))
        assert u is not None
        assert u.sid == 0x10
        assert u.service_name == "DiagnosticSessionControl"
        assert u.is_request is True
        assert u.sub_function == 0x01

    def test_read_data_by_identifier(self) -> None:
        u = decode(bytes([0x22, 0xF1, 0x90]))
        assert u is not None
        assert u.sid == 0x22
        assert u.did == 0xF190
        assert u.is_request is True
        assert u.payload == b""

    def test_tester_present(self) -> None:
        u = decode(bytes([0x3E, 0x00]))
        assert u is not None
        assert u.sid == 0x3E
        assert u.sub_function == 0x00

    def test_write_data_by_identifier(self) -> None:
        u = decode(bytes([0x2E, 0xF1, 0x87, 0x12, 0x34]))
        assert u is not None
        assert u.sid == 0x2E
        assert u.did == 0xF187
        assert u.payload == bytes([0x12, 0x34])


class TestDecodePositiveResponse:
    def test_positive_response_rdbi(self) -> None:
        # 0x62 = 0x22 + 0x40
        u = decode(bytes([0x62, 0xF1, 0x90, 0x41, 0x42]))
        assert u is not None
        assert u.sid == 0x22
        assert u.is_request is False
        assert u.is_positive is True
        assert u.did == 0xF190
        assert u.payload == bytes([0x41, 0x42])

    def test_positive_response_dsc(self) -> None:
        u = decode(bytes([0x50, 0x01]))
        assert u is not None
        assert u.sid == 0x10
        assert u.is_positive is True


class TestDecodeNegativeResponse:
    def test_negative_response(self) -> None:
        # 7F 22 31 = NRC for RDBI
        u = decode(bytes([0x7F, 0x22, 0x31]))
        assert u is not None
        assert u.sid == 0x22
        assert u.is_positive is False
        assert u.nrc == 0x31
        assert u.nrc_name == "requestOutOfRange"

    def test_negative_response_short_ignored(self) -> None:
        u = decode(bytes([0x7F, 0x22]))
        assert u is None

    def test_unknown_nrc(self) -> None:
        u = decode(bytes([0x7F, 0x22, 0xAA]))
        assert u is not None
        assert u.nrc == 0xAA
        assert u.nrc_name is None


class TestDecodeEdgeCases:
    def test_empty_payload(self) -> None:
        assert decode(b"") is None

    def test_direction_label_request(self) -> None:
        u = decode(bytes([0x3E, 0x00]))
        assert u is not None
        assert "REQ" in u.direction_label()

    def test_direction_label_positive(self) -> None:
        u = decode(bytes([0x7E, 0x00]))
        assert u is not None
        assert "POS" in u.direction_label()

    def test_direction_label_negative(self) -> None:
        u = decode(bytes([0x7F, 0x22, 0x31]))
        assert u is not None
        assert "NEG" in u.direction_label()
        assert "0x31" in u.direction_label()

    def test_summary_contains_service_name(self) -> None:
        u = decode(bytes([0x22, 0xF1, 0x90]))
        assert u is not None
        assert "ReadDataByIdentifier" in u.summary()


class TestServiceIdsAbove0x80:
    """0x80 以上のリクエスト SID を応答と取り違えないこと。"""

    def test_request(self) -> None:
        u = decode(bytes([0x85, 0x02]))
        assert u is not None
        assert u.sid == 0x85
        assert u.service_name == "ControlDTCSetting"
        assert u.is_request is True
        assert u.sub_function == 0x02

    def test_positive_response(self) -> None:
        u = decode(bytes([0xC5, 0x02]))
        assert u is not None
        assert u.sid == 0x85
        assert u.is_request is False
        assert u.is_positive is True
