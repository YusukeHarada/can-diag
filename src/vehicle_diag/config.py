"""Configuration file loading for vehicle-diag (YAML format)."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import cast

import yaml

from vehicle_diag.bus import VectorOptions
from vehicle_diag.transport.doip import (
    DEFAULT_PORT,
    DEFAULT_SOURCE_ADDRESS,
    DEFAULT_TARGET_ADDRESS,
)
from vehicle_diag.uds.service import DEFAULT_TIMEOUT


@dataclass
class BusConfig:
    interface: str = "virtual"
    channel: str | int = 0
    bitrate: int = 500000
    app_name: str | None = None
    serial: int | None = None

    def vector_options(self) -> VectorOptions:
        """指定された Vector 用の設定。open_bus にそのまま渡す。"""
        options: VectorOptions = {}
        if self.app_name is not None:
            options["app_name"] = self.app_name
        if self.serial is not None:
            options["serial"] = self.serial
        return options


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
class DiagConfig:
    """diag コマンドの接続先。ip (DoIP) と id (CAN) はどちらか一方。"""

    ip: str | None = None
    port: int = DEFAULT_PORT
    source_address: int = DEFAULT_SOURCE_ADDRESS
    target_address: int = DEFAULT_TARGET_ADDRESS
    id: int | None = None
    response_id: int | None = None
    timeout: float = DEFAULT_TIMEOUT


@dataclass
class VehicleDiagConfig:
    bus: BusConfig = field(default_factory=BusConfig)
    decode: DecodeConfig = field(default_factory=DecodeConfig)
    filters: FilterConfig = field(default_factory=FilterConfig)
    messages: list[MessageDef] = field(default_factory=list)
    diag: DiagConfig = field(default_factory=DiagConfig)


class _Number(int):
    """YAML に書かれたとおりの文字列も持つ整数。0x の有無を調べるために使う。"""

    text: str


class _Loader(yaml.SafeLoader):
    pass


def _construct_int(loader: _Loader, node: yaml.ScalarNode) -> _Number:
    number = _Number(loader.construct_yaml_int(node))
    number.text = str(node.value)
    return number


_Loader.add_constructor("tag:yaml.org,2002:int", _construct_int)


def load_config(path: Path) -> VehicleDiagConfig:
    """Load a vehicle-diag YAML config file and return a VehicleDiagConfig.

    Raises:
        ValueError: 書式の誤り、知らない項目名、項目の型の誤り
    """
    with path.open(encoding="utf-8") as f:
        try:
            raw = yaml.load(f, Loader=_Loader)  # SafeLoader の派生なので安全
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML の書式が誤っています: {exc}") from exc
    return _parse(_as_dict(raw, "設定ファイル"))


def _parse(data: dict[str, object]) -> VehicleDiagConfig:
    _check_keys(data, "", {
        "interface", "channel", "bitrate", "decode", "filters", "messages", "diag",
        "app_name", "serial",
    })
    bus = _parse_bus(data)
    decode = _parse_decode(_as_dict(data.get("decode"), "decode"))
    filters = _parse_filters(_as_dict(data.get("filters"), "filters"))
    messages = _parse_messages(_as_list(data.get("messages"), "messages"))
    diag = _parse_diag(_as_dict(data.get("diag"), "diag"))
    return VehicleDiagConfig(
        bus=bus, decode=decode, filters=filters, messages=messages, diag=diag
    )


def _parse_diag(data: dict[str, object]) -> DiagConfig:
    _check_keys(data, "diag.", {f.name for f in fields(DiagConfig)})
    given = {key: value for key, value in data.items() if value is not None}
    if "ip" in given and "id" in given:
        raise ValueError("diag.ip (DoIP) と diag.id (CAN) は、どちらか一方だけを書いてください")
    result = DiagConfig()
    if "ip" in given:
        result.ip = str(given["ip"])
    if "port" in given:
        result.port = _as_int(given["port"], "diag.port")
    if "timeout" in given:
        timeout = given["timeout"]
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            raise ValueError(f"diag.timeout は秒数で書いてください: {timeout}")
        result.timeout = float(timeout)
    for key in ("source_address", "target_address", "id", "response_id"):
        if key in given:
            setattr(result, key, _as_hex(given[key], f"diag.{key}"))
    return result


def _parse_bus(data: dict[str, object]) -> BusConfig:
    interface = str(data.get("interface", "virtual"))
    channel_raw = data.get("channel", 0)
    channel: str | int = channel_raw if isinstance(channel_raw, (str, int)) else 0
    bitrate = _as_int(data.get("bitrate", 500000), "bitrate")
    app_name, serial = data.get("app_name"), data.get("serial")
    return BusConfig(
        interface=interface,
        channel=channel,
        bitrate=bitrate,
        app_name=str(app_name) if app_name is not None else None,
        serial=_as_int(serial, "serial") if serial is not None else None,
    )


def _parse_decode(data: dict[str, object]) -> DecodeConfig:
    _check_keys(data, "decode.", {"uds", "j1939"})
    uds = data.get("uds", True)
    j1939 = data.get("j1939", True)
    return DecodeConfig(uds=bool(uds), j1939=bool(j1939))


def _parse_filters(data: dict[str, object]) -> FilterConfig:
    _check_keys(data, "filters.", {"direction", "ids", "pgns"})
    direction = data.get("direction")
    direction_str = str(direction).upper() if direction is not None else None
    if direction_str not in (None, "RX", "TX"):
        raise ValueError(f"filters.direction は RX か TX で指定してください: {direction}")
    ids = [_text(v) for v in _as_list(data.get("ids"), "filters.ids")]
    pgns = [_text(v) for v in _as_list(data.get("pgns"), "filters.pgns")]
    return FilterConfig(direction=direction_str, ids=ids, pgns=pgns)


def _parse_messages(items: list[object]) -> list[MessageDef]:
    result: list[MessageDef] = []
    for number, item in enumerate(items, 1):
        where = f"messages の {number} 件目"
        m = _as_dict(item, where)
        _check_keys(m, f"{where}: ", {"name", "can_id", "data", "interval_ms"})
        missing = [key for key in ("name", "can_id", "data") if m.get(key) is None]
        if missing:
            raise ValueError(f"{where}: {', '.join(missing)} がありません")
        interval = m.get("interval_ms")
        if interval is not None:
            interval = _as_int(interval, f"{where}: interval_ms")
        data = [_as_int(b, f"{where}: data") for b in _as_list(m["data"], f"{where}: data")]
        if any(not 0 <= b <= 0xFF for b in data):
            raise ValueError(f"{where}: data は 0x00〜0xFF で指定してください")
        result.append(MessageDef(
            name=str(m["name"]),
            can_id=_as_int(m["can_id"], f"{where}: can_id"),
            data=data,
            interval_ms=interval,
        ))
    return result


def _check_keys(data: dict[str, object], where: str, known: set[str]) -> None:
    for key in data:
        if key not in known:
            raise ValueError(
                f"知らない項目です: {where}{key}（使えるのは {', '.join(sorted(known))}）"
            )


def _as_dict(v: object, name: str) -> dict[str, object]:
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ValueError(f"{name} は「項目名: 値」の形で書いてください: {v}")
    return cast(dict[str, object], v)


def _as_list(v: object, name: str) -> list[object]:
    if v is None:
        return []
    if not isinstance(v, list):
        raise ValueError(f"{name} は [ ] か「- 」の一覧で書いてください: {v}")
    return cast(list[object], v)


def _as_int(v: object, name: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool):
        raise ValueError(f"{name} は数値で書いてください（16 進数は 0x を付ける）: {v}")
    return v


def _as_hex(v: object, name: str) -> int:
    """0x のない数字は、10 進数か 16 進数か見分けられないため受け付けない。"""
    if not isinstance(v, _Number) or not v.text.lower().startswith("0x"):
        raise ValueError(f"{name} は 0x を付けた 16 進数で書いてください（例: 0x{_text(v)}）")
    return int(v)


def _text(v: object) -> str:
    return v.text if isinstance(v, _Number) else str(v)
