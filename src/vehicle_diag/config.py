"""Configuration file loading for vehicle-diag (YAML format)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import yaml


@dataclass
class BusConfig:
    interface: str = "virtual"
    channel: str | int = 0
    bitrate: int = 500000


@dataclass
class DecodeConfig:
    uds: bool = True
    j1939: bool = True


@dataclass
class FilterConfig:
    direction: str | None = None
    ids: list[str] = field(default_factory=list)
    pgns: list[str] = field(default_factory=list)


@dataclass
class MessageDef:
    name: str
    can_id: int
    data: list[int]
    interval_ms: int | None = None


@dataclass
class VehicleDiagConfig:
    bus: BusConfig = field(default_factory=BusConfig)
    decode: DecodeConfig = field(default_factory=DecodeConfig)
    filters: FilterConfig = field(default_factory=FilterConfig)
    messages: list[MessageDef] = field(default_factory=list)


def load_config(path: Path) -> VehicleDiagConfig:
    """Load a vehicle-diag YAML config file and return a VehicleDiagConfig."""
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    data: dict[str, object] = raw if isinstance(raw, dict) else {}
    return _parse(data)


def _parse(data: dict[str, object]) -> VehicleDiagConfig:
    bus = _parse_bus(data)
    decode = _parse_decode(_as_dict(data.get("decode")))
    filters = _parse_filters(_as_dict(data.get("filters")))
    messages = _parse_messages(_as_list(data.get("messages")))
    return VehicleDiagConfig(bus=bus, decode=decode, filters=filters, messages=messages)


def _parse_bus(data: dict[str, object]) -> BusConfig:
    interface = str(data.get("interface", "virtual"))
    channel_raw = data.get("channel", 0)
    channel: str | int = channel_raw if isinstance(channel_raw, (str, int)) else 0
    bitrate = cast(int, data.get("bitrate", 500000))
    return BusConfig(interface=interface, channel=channel, bitrate=int(bitrate))


def _parse_decode(data: dict[str, object]) -> DecodeConfig:
    uds = data.get("uds", True)
    j1939 = data.get("j1939", True)
    return DecodeConfig(uds=bool(uds), j1939=bool(j1939))


def _parse_filters(data: dict[str, object]) -> FilterConfig:
    direction = data.get("direction")
    direction_str = str(direction) if direction is not None else None
    ids = [str(v) for v in _as_list(data.get("ids"))]
    pgns = [str(v) for v in _as_list(data.get("pgns"))]
    return FilterConfig(direction=direction_str, ids=ids, pgns=pgns)


def _parse_messages(items: list[object]) -> list[MessageDef]:
    result: list[MessageDef] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        m = cast(dict[str, object], item)
        interval_raw = m.get("interval_ms")
        result.append(MessageDef(
            name=str(m["name"]),
            can_id=int(cast(int, m["can_id"])),
            data=[int(cast(int, b)) for b in _as_list(m.get("data"))],
            interval_ms=int(cast(int, interval_raw)) if interval_raw is not None else None,
        ))
    return result


def _as_dict(v: object) -> dict[str, object]:
    return cast(dict[str, object], v) if isinstance(v, dict) else {}


def _as_list(v: object) -> list[object]:
    return cast(list[object], v) if isinstance(v, list) else []
