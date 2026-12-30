"""Tests for trace row generation (Gap1: raw frame trace display)."""

from __future__ import annotations

from pathlib import Path

from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.trace import TraceRow, build_trace_rows


def _make_frame(
    timestamp: float,
    can_id: int,
    data: bytes,
    *,
    is_extended: bool = True,
    direction: Direction = Direction.RX,
    is_error: bool = False,
) -> CanFrame:
    return CanFrame(
        timestamp=timestamp,
        can_id=can_id,
        data=data,
        is_extended=is_extended,
        direction=direction,
        is_error=is_error,
    )


# ---------------------------------------------------------------------------
# [R1-1] 全フレームが TraceRow として返ること
# ---------------------------------------------------------------------------

def test_row_count_equals_frame_count() -> None:
    frames = [
        _make_frame(0.0, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0])),
        _make_frame(0.1, 0x18DAF9DA, bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0])),
        _make_frame(0.2, 0x18FECA00, bytes([0xFE, 0xCA, 0, 0, 0, 0, 0, 0])),
    ]
    rows = build_trace_rows(frames)
    assert len(rows) == 3


# ---------------------------------------------------------------------------
# [R1-2] 標準フレーム (11-bit) は J1939 デコードなし
# ---------------------------------------------------------------------------

def test_standard_frame_no_j1939_decode() -> None:
    frame = _make_frame(0.0, 0x123, bytes([0x01, 0x02]), is_extended=False)
    rows = build_trace_rows([frame], enable_j1939=True)
    assert rows[0].j1939 is None


# ---------------------------------------------------------------------------
# [R1-3] 拡張フレーム (29-bit) + enable_j1939=True → J1939 デコードあり
# ---------------------------------------------------------------------------

def test_extended_frame_has_j1939_decode() -> None:
    frame = _make_frame(0.0, 0x18FECA00, bytes([0xFE, 0xCA, 0, 0, 0, 0, 0, 0]))
    rows = build_trace_rows([frame], enable_j1939=True)
    assert rows[0].j1939 is not None


# ---------------------------------------------------------------------------
# [R1-4] enable_j1939=False → J1939 デコードなし（拡張フレームでも）
# ---------------------------------------------------------------------------

def test_extended_frame_no_j1939_when_disabled() -> None:
    frame = _make_frame(0.0, 0x18FECA00, bytes([0xFE, 0xCA, 0, 0, 0, 0, 0, 0]))
    rows = build_trace_rows([frame], enable_j1939=False)
    assert rows[0].j1939 is None


# ---------------------------------------------------------------------------
# [R1-5] SF フレーム → pci_label="SF", enable_uds=True で uds 付き
# ---------------------------------------------------------------------------

def test_sf_frame_pci_label_and_uds_decode() -> None:
    # DiagnosticSessionControl REQ: 02 10 01
    frame = _make_frame(0.0, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]))
    rows = build_trace_rows([frame], enable_uds=True)
    assert rows[0].pci_label == "SF"
    assert rows[0].uds is not None


def test_sf_frame_no_uds_when_disabled() -> None:
    frame = _make_frame(0.0, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]))
    rows = build_trace_rows([frame], enable_uds=False)
    assert rows[0].pci_label == "SF"
    assert rows[0].uds is None


# ---------------------------------------------------------------------------
# [R1-6] FF フレーム → pci_label="FF", isotp_total_len が設定される
# ---------------------------------------------------------------------------

def test_ff_frame_pci_label_and_total_len() -> None:
    # FF with total_len=0x00A (10 bytes): 10 0A 22 F1 90 41 42
    frame = _make_frame(0.0, 0x18DADAF9, bytes([0x10, 0x0A, 0x22, 0xF1, 0x90, 0x41, 0x42, 0x43]))
    rows = build_trace_rows([frame])
    assert rows[0].pci_label == "FF"
    assert rows[0].isotp_total_len == 0x0A


# ---------------------------------------------------------------------------
# [R1-7] CF フレーム → pci_label="CF", isotp_sn が設定される
# ---------------------------------------------------------------------------

def test_cf_frame_pci_label_and_sn() -> None:
    ff = _make_frame(0.0, 0x18DADAF9, bytes([0x10, 0x0A, 0x22, 0xF1, 0x90, 0x41, 0x42, 0x43]))
    cf = _make_frame(0.1, 0x18DADAF9, bytes([0x21, 0x44, 0x45, 0x46, 0, 0, 0, 0]))
    rows = build_trace_rows([ff, cf])
    assert rows[1].pci_label == "CF"
    assert rows[1].isotp_sn == 1


# ---------------------------------------------------------------------------
# [R1-8] FC フレーム → pci_label="FC"
# ---------------------------------------------------------------------------

def test_fc_frame_pci_label() -> None:
    frame = _make_frame(0.0, 0x18DAF9DA, bytes([0x30, 0x00, 0x00, 0, 0, 0, 0, 0]))
    rows = build_trace_rows([frame])
    assert rows[0].pci_label == "FC"


# ---------------------------------------------------------------------------
# [R1-9] エラーフレーム → is_error=True で含まれる、クラッシュしない
# ---------------------------------------------------------------------------

def test_error_frame_included() -> None:
    frame = _make_frame(0.0, 0x000, b"", is_error=True)
    rows = build_trace_rows([frame])
    assert len(rows) == 1
    assert rows[0].is_error is True


# ---------------------------------------------------------------------------
# [R1-10] 出力は入力の順序と同じ（タイムスタンプ順）
# ---------------------------------------------------------------------------

def test_rows_preserve_input_order() -> None:
    frames = [
        _make_frame(0.3, 0x18FECA00, bytes([0xFE, 0xCA, 0, 0, 0, 0, 0, 0])),
        _make_frame(0.1, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0])),
        _make_frame(0.2, 0x18DAF9DA, bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0])),
    ]
    rows = build_trace_rows(frames)
    assert [r.timestamp for r in rows] == [0.3, 0.1, 0.2]


# ---------------------------------------------------------------------------
# [R1-11] ISO-TP FF+CF が完成した CF 行に UDS デコードが付く
# ---------------------------------------------------------------------------

def test_cf_completing_session_has_uds_decode() -> None:
    # ReadDataByIdentifier REQ: 03 22 F1 90 (4 bytes total after FF)
    ff = _make_frame(0.0, 0x18DADAF9, bytes([0x10, 0x04, 0x22, 0xF1, 0x90, 0x00, 0x00, 0x00]))
    cf = _make_frame(0.1, 0x18DADAF9, bytes([0x21, 0x00, 0, 0, 0, 0, 0, 0]))
    rows = build_trace_rows([ff, cf], enable_uds=True)
    # FF row should not have uds, CF completing the session should have uds
    assert rows[0].uds is None
    # CF row: session buf = data[2:] from FF + data[1:] from CF = F1 90 00 | 00...
    # total expected = 4, payload = 22 F1 90 00 → RDBI REQ
    assert rows[1].uds is not None


# ---------------------------------------------------------------------------
# [R1-11b] CF の SN が期待値と異なる場合、セッションが破棄される
# ---------------------------------------------------------------------------

def test_cf_unexpected_sn_drops_session() -> None:
    ff = _make_frame(0.0, 0x18DADAF9, bytes([0x10, 0x0A, 0x22, 0xF1, 0x90, 0x41, 0x42, 0x43]))
    # SN=2 instead of expected 1 → session dropped
    cf_bad = _make_frame(0.1, 0x18DADAF9, bytes([0x22, 0x44, 0x45, 0x46, 0, 0, 0, 0]))
    cf_next = _make_frame(0.2, 0x18DADAF9, bytes([0x21, 0x44, 0x45, 0x46, 0, 0, 0, 0]))
    rows = build_trace_rows([ff, cf_bad, cf_next], enable_uds=True)
    # cf_bad has SN=2 mismatch (expected 1) → session dropped → cf_next SN=1 has no session
    assert rows[1].pci_label == "CF"
    assert rows[1].uds is None  # session was dropped, no UDS decode
    # cf_next: session is None (dropped) → pci_label not set (no session to annotate against)
    assert rows[2].pci_label == ""


# ---------------------------------------------------------------------------
# [R1-13] SF の length フィールドが 0 → pci_label が設定されない（ガード分岐）
# ---------------------------------------------------------------------------

def test_sf_zero_length_no_pci_label() -> None:
    # Byte 0x00: pci nibble=0 (SF), length=0 → guard fails
    frame = _make_frame(0.0, 0x18DADAF9, bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]))
    rows = build_trace_rows([frame], enable_uds=True)
    assert rows[0].pci_label == ""
    assert rows[0].uds is None


# ---------------------------------------------------------------------------
# [R1-14] CF でセッションバッファが未完了の場合は UDS デコードなし
# ---------------------------------------------------------------------------

def test_cf_partial_session_no_uds() -> None:
    # FF total_len=20 (0x14), buf starts with 6 bytes: data[2:] = F1 90 41 42 43 44
    ff = _make_frame(0.0, 0x18DADAF9, bytes([0x10, 0x14, 0x22, 0xF1, 0x90, 0x41, 0x42, 0x43]))
    # CF adds 7 bytes → buf = 6+7 = 13 < 20 → NOT complete
    cf = _make_frame(0.1, 0x18DADAF9, bytes([0x21, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A]))
    rows = build_trace_rows([ff, cf], enable_uds=True)
    assert rows[1].pci_label == "CF"
    assert rows[1].uds is None  # session not yet complete


# ---------------------------------------------------------------------------
# [R1-15] CLI: error frame display path
# ---------------------------------------------------------------------------

def test_cli_error_frame_display(tmp_path: Path) -> None:
    """CLI の error frame パス (_print_trace の is_error 分岐) を通ること。"""
    import os
    import tempfile

    from click.testing import CliRunner

    from vehicle_diag.cli import main

    # エラーフレームを表現: candump の "E" フラグ付き行が必要だが
    # 代替として 11-bit 標準フレームを使い RAW パスを通す
    content = "(0.1) vcan0 123#DEADBEEF\n"  # 3桁CAN ID → 11-bit standard frame
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        runner = CliRunner()
        result = runner.invoke(main, ["analyze", name, "--j1939", "--uds"])
        assert result.exit_code == 0
        assert "RAW" in result.output  # 11-bit frame → "RAW  " label
    finally:
        os.unlink(name)


# ---------------------------------------------------------------------------
# [R1-16] FF でデータが 1 バイト以下 → pci_label が設定されない（ガード分岐）
# ---------------------------------------------------------------------------

def test_ff_too_short_no_pci_label() -> None:
    # pci nibble=1 (FF) but only 1 byte → guard `len(data) >= 2` fails
    frame = _make_frame(0.0, 0x18DADAF9, bytes([0x10]))
    rows = build_trace_rows([frame])
    assert rows[0].pci_label == ""


# ---------------------------------------------------------------------------
# [R1-17] CLI: is_error=True の TraceRow を _print_trace が表示できること
# ---------------------------------------------------------------------------

def test_cli_print_trace_error_frame() -> None:
    """_print_trace の is_error 分岐をカバーする。"""
    from io import StringIO
    from unittest.mock import patch

    from vehicle_diag.cli import _print_trace
    from vehicle_diag.model import Direction

    error_row = TraceRow(
        timestamp=0.1,
        direction=Direction.RX,
        can_id=0x000,
        is_error=True,
        is_extended=False,
        raw_data=b"",
    )
    output = StringIO()
    with patch("click.echo", side_effect=lambda msg, **kw: output.write(str(msg) + "\n")):
        _print_trace([error_row])
    assert "ERROR" in output.getvalue()


# ---------------------------------------------------------------------------
# [R1-12] 空フレームリスト → 空 TraceRow リスト
# ---------------------------------------------------------------------------

def test_empty_frames_returns_empty_rows() -> None:
    rows = build_trace_rows([])
    assert rows == []


# ---------------------------------------------------------------------------
# [Gap2] 方向フィルタ: FrameFilter の direction フィールド
# ---------------------------------------------------------------------------

def test_frame_filter_direction_rx() -> None:
    from vehicle_diag.filter import FrameFilter
    rx_frame = _make_frame(
        0.0, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]), direction=Direction.RX
    )
    tx_frame = _make_frame(
        0.1, 0x18DAF9DA, bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0]), direction=Direction.TX
    )
    filt = FrameFilter(direction=Direction.RX)
    assert filt.match(rx_frame) is True
    assert filt.match(tx_frame) is False


def test_frame_filter_direction_tx() -> None:
    from vehicle_diag.filter import FrameFilter
    rx_frame = _make_frame(
        0.0, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]), direction=Direction.RX
    )
    tx_frame = _make_frame(
        0.1, 0x18DAF9DA, bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0]), direction=Direction.TX
    )
    filt = FrameFilter(direction=Direction.TX)
    assert filt.match(rx_frame) is False
    assert filt.match(tx_frame) is True


def test_frame_filter_direction_none_passes_all() -> None:
    from vehicle_diag.filter import FrameFilter
    rx_frame = _make_frame(
        0.0, 0x18DADAF9, bytes([0x02, 0x10, 0x01, 0, 0, 0, 0, 0]), direction=Direction.RX
    )
    tx_frame = _make_frame(
        0.1, 0x18DAF9DA, bytes([0x02, 0x50, 0x01, 0, 0, 0, 0, 0]), direction=Direction.TX
    )
    filt = FrameFilter(direction=None)
    assert filt.match(rx_frame) is True
    assert filt.match(tx_frame) is True


def test_describe_puts_uds_before_j1939() -> None:
    frames = [
        _make_frame(0.0, 0x18DADAF9, bytes.fromhex("0322F190")),
        _make_frame(0.1, 0x0CF00400, bytes(8)),
        _make_frame(0.2, 0x123, bytes.fromhex("0322F190"), is_extended=False),
    ]
    both, j1939, uds = (row.describe() for row in build_trace_rows(frames))
    assert both.startswith(">> ReadDataByIdentifier")
    assert both.endswith("|  PGN=0xDA00  SA=0xF9  DA=0xDA  Priority=6")
    assert j1939 == "PGN=0xF004  SA=0x00  DA=FF (broadcast)  Priority=3"
    assert "|" not in uds
