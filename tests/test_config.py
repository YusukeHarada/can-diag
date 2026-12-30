"""Tests for config.py (YAML config loading)."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pytest

from vehicle_diag.config import (
    BusConfig,
    DecodeConfig,
    DiagConfig,
    FilterConfig,
    MessageDef,
    VehicleDiagConfig,
    load_config,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------------------
# load_config: サンプルフィクスチャ
# ---------------------------------------------------------------------------

def test_load_sample_config_bus() -> None:
    cfg = load_config(FIXTURES / "sample-config.yaml")
    assert cfg.bus.interface == "virtual"
    assert cfg.bus.channel == 0
    assert cfg.bus.bitrate == 500000


def test_load_sample_config_decode() -> None:
    cfg = load_config(FIXTURES / "sample-config.yaml")
    assert cfg.decode.uds is True
    assert cfg.decode.j1939 is True


def test_load_sample_config_filters() -> None:
    cfg = load_config(FIXTURES / "sample-config.yaml")
    assert cfg.filters.direction is None
    assert cfg.filters.ids == []
    assert cfg.filters.pgns == []


def test_load_sample_config_messages() -> None:
    cfg = load_config(FIXTURES / "sample-config.yaml")
    assert len(cfg.messages) == 3
    assert cfg.messages[0].name == "TesterPresent"
    assert cfg.messages[0].can_id == 0x18DADAF9
    assert cfg.messages[0].data == [0x3E, 0x00]
    assert cfg.messages[0].interval_ms is None
    assert cfg.messages[2].interval_ms == 100


# ---------------------------------------------------------------------------
# load_config: 最小構成（全項目省略時のデフォルト値）
# ---------------------------------------------------------------------------

def test_load_empty_yaml_returns_defaults() -> None:
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
        f.write("")
        path = Path(f.name)
    try:
        cfg = load_config(path)
        assert cfg.bus.interface == "virtual"
        assert cfg.decode.uds is True
        assert cfg.filters.ids == []
        assert cfg.messages == []
    finally:
        path.unlink()


# ---------------------------------------------------------------------------
# load_config: 各フィールドの上書き
# ---------------------------------------------------------------------------

def test_load_config_overrides_interface() -> None:
    yaml_content = "interface: pcan\nchannel: PCAN_USBBUS1\nbitrate: 250000\n"
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
        f.write(yaml_content)
        path = Path(f.name)
    try:
        cfg = load_config(path)
        assert cfg.bus.interface == "pcan"
        assert cfg.bus.channel == "PCAN_USBBUS1"
        assert cfg.bus.bitrate == 250000
    finally:
        path.unlink()


def test_load_config_decode_false() -> None:
    yaml_content = "decode:\n  uds: false\n  j1939: false\n"
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
        f.write(yaml_content)
        path = Path(f.name)
    try:
        cfg = load_config(path)
        assert cfg.decode.uds is False
        assert cfg.decode.j1939 is False
    finally:
        path.unlink()


def test_load_config_filters_with_direction() -> None:
    yaml_content = "filters:\n  direction: RX\n  ids: [18DADAF9]\n  pgns: [FECA]\n"
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
        f.write(yaml_content)
        path = Path(f.name)
    try:
        cfg = load_config(path)
        assert cfg.filters.direction == "RX"
        assert cfg.filters.ids == ["18DADAF9"]
        assert cfg.filters.pgns == ["FECA"]
    finally:
        path.unlink()


def test_load_config_channel_as_string() -> None:
    yaml_content = "channel: 'PCAN_USBBUS1'\n"
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
        f.write(yaml_content)
        path = Path(f.name)
    try:
        cfg = load_config(path)
        assert cfg.bus.channel == "PCAN_USBBUS1"
    finally:
        path.unlink()


# ---------------------------------------------------------------------------
# データクラスのデフォルト値
# ---------------------------------------------------------------------------

def test_vehicle_diag_config_defaults() -> None:
    cfg = VehicleDiagConfig()
    assert isinstance(cfg.bus, BusConfig)
    assert isinstance(cfg.decode, DecodeConfig)
    assert isinstance(cfg.filters, FilterConfig)
    assert cfg.messages == []


def test_message_def_no_interval() -> None:
    msg = MessageDef(name="Test", can_id=0x123, data=[0x01, 0x02])
    assert msg.interval_ms is None


@pytest.mark.parametrize(("content", "message"), [
    ("bitrat: 250000", "知らない項目です: bitrat"),
    ("decode:\n  usd: true", "知らない項目です: decode.usd"),
    ("filters:\n  id: [123]", "知らない項目です: filters.id"),
    ("- a", "設定ファイル は"),
    ("a: [", "YAML の書式"),
    ("diag:\n  adress: 1", "知らない項目です: diag.adress"),
    ("diag:\n  ip: 10.0.0.1\n  id: 0x7E0", "どちらか一方"),
    ("diag:\n  target_address: 1000", "0x を付けた 16 進数で書いてください（例: 0x1000）"),
    ("diag:\n  id: 7E0", "例: 0x7E0"),
    ("diag:\n  timeout: long", "diag.timeout は秒数"),
    ("bitrate: fast", "bitrate は数値"),
    ("bitrate: true", "bitrate は数値"),
    ("filters:\n  direction: up", "filters.direction"),
    ("filters:\n  ids: 123", "filters.ids は"),
    ("messages:\n  - text", "messages の 1 件目 は"),
    ("messages:\n  - {name: A, can_id: 1}", "messages の 1 件目: data がありません"),
    ("messages:\n  - {name: A, can_id: 1, data: [0x100]}", "0x00〜0xFF"),
    ("messages:\n  - {name: A, can_id: 18DA, data: [1]}", "can_id は数値"),
])
def test_mistakes_are_reported(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(message)):
        load_config(path)


def test_shipped_sample_config_is_valid() -> None:
    assert len(load_config(Path("examples/vehicle-diag.yaml")).messages) == 3


def test_diag_target(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(
        "diag: {ip: 10.0.0.1, port: 1, source_address: 0x0E80, target_address: 0x1001, timeout: 5}",
        encoding="utf-8",
    )
    assert load_config(path).diag == DiagConfig("10.0.0.1", 1, 0x0E80, 0x1001, timeout=5.0)


def test_filter_ids_accept_0x(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text("filters: {ids: [0x123, 456, 18DADAF9]}", encoding="utf-8")
    assert load_config(path).filters.ids == ["0x123", "456", "18DADAF9"]


def test_yaml_anchor_can_be_used(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(
        "messages:\n"
        "  - &base {name: A, can_id: 1, data: [1]}\n"
        "  - {<<: *base, name: B}\n",
        encoding="utf-8",
    )
    assert [m.name for m in load_config(path).messages] == ["A", "B"]
