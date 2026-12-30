"""Tests for config.py (YAML config loading)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from vehicle_diag.config import (
    BusConfig,
    DecodeConfig,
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


def test_load_config_messages_with_non_dict_entry() -> None:
    """messages リストに非dict要素が混在しても無視されること。"""
    yaml_content = (
        "messages:\n"
        "  - invalid_string\n"
        "  - name: TesterPresent\n"
        "    can_id: 0x18DADAF9\n"
        "    data: [0x3E, 0x00]\n"
    )
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
        f.write(yaml_content)
        path = Path(f.name)
    try:
        cfg = load_config(path)
        # 非dict要素は無視され、有効な1件のみ残る
        assert len(cfg.messages) == 1
        assert cfg.messages[0].name == "TesterPresent"
    finally:
        path.unlink()
