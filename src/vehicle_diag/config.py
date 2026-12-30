"""Configuration file loading for vehicle-diag (YAML format)."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path

from vehicle_diag.bus import VectorOptions
from vehicle_diag.transport.doip import (
    DEFAULT_PORT,
    DEFAULT_SOURCE_ADDRESS,
    DEFAULT_TARGET_ADDRESS,
)
from vehicle_diag.uds.service import DEFAULT_TIMEOUT
from vehicle_diag.yaml_input import (
    as_dict,
    as_hex,
    as_int,
    as_list,
    as_text,
    check_keys,
    load_yaml,
)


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
    did_file: Path | None = None  # 設定ファイルのある場所からの相対パスで書ける


@dataclass
class VehicleDiagConfig:
    bus: BusConfig = field(default_factory=BusConfig)
    decode: DecodeConfig = field(default_factory=DecodeConfig)
    filters: FilterConfig = field(default_factory=FilterConfig)
    messages: list[MessageDef] = field(default_factory=list)
    diag: DiagConfig = field(default_factory=DiagConfig)


def load_config(path: Path) -> VehicleDiagConfig:
    """Load a vehicle-diag YAML config file and return a VehicleDiagConfig.

    Raises:
        ValueError: 書式の誤り、知らない項目名、項目の型の誤り
    """
    cfg = _parse(as_dict(load_yaml(path), "設定ファイル"))
    if cfg.diag.did_file is not None:
        cfg.diag.did_file = path.parent / cfg.diag.did_file
    return cfg


def _parse(data: dict[str, object]) -> VehicleDiagConfig:
    check_keys(data, "", {
        "interface", "channel", "bitrate", "decode", "filters", "messages", "diag",
        "app_name", "serial",
    })
    bus = _parse_bus(data)
    decode = _parse_decode(as_dict(data.get("decode"), "decode"))
    filters = _parse_filters(as_dict(data.get("filters"), "filters"))
    messages = _parse_messages(as_list(data.get("messages"), "messages"))
    diag = _parse_diag(as_dict(data.get("diag"), "diag"))
    return VehicleDiagConfig(
        bus=bus, decode=decode, filters=filters, messages=messages, diag=diag
    )


def _parse_diag(data: dict[str, object]) -> DiagConfig:
    check_keys(data, "diag.", {f.name for f in fields(DiagConfig)})
    given = {key: value for key, value in data.items() if value is not None}
    if "ip" in given and "id" in given:
        raise ValueError("diag.ip (DoIP) と diag.id (CAN) は、どちらか一方だけを書いてください")
    result = DiagConfig()
    if "ip" in given:
        result.ip = str(given["ip"])
    if "port" in given:
        result.port = as_int(given["port"], "diag.port")
    if "timeout" in given:
        timeout = given["timeout"]
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            raise ValueError(f"diag.timeout は秒数で書いてください: {timeout}")
        result.timeout = float(timeout)
    if "did_file" in given:
        result.did_file = Path(str(given["did_file"]))
    for key in ("source_address", "target_address", "id", "response_id"):
        if key in given:
            setattr(result, key, as_hex(given[key], f"diag.{key}"))
    return result


def _parse_bus(data: dict[str, object]) -> BusConfig:
    interface = str(data.get("interface", "virtual"))
    channel_raw = data.get("channel", 0)
    channel: str | int = channel_raw if isinstance(channel_raw, (str, int)) else 0
    bitrate = as_int(data.get("bitrate", 500000), "bitrate")
    app_name, serial = data.get("app_name"), data.get("serial")
    return BusConfig(
        interface=interface,
        channel=channel,
        bitrate=bitrate,
        app_name=str(app_name) if app_name is not None else None,
        serial=as_int(serial, "serial") if serial is not None else None,
    )


def _parse_decode(data: dict[str, object]) -> DecodeConfig:
    check_keys(data, "decode.", {"uds", "j1939"})
    uds = data.get("uds", True)
    j1939 = data.get("j1939", True)
    return DecodeConfig(uds=bool(uds), j1939=bool(j1939))


def _parse_filters(data: dict[str, object]) -> FilterConfig:
    check_keys(data, "filters.", {"direction", "ids", "pgns"})
    direction = data.get("direction")
    direction_str = str(direction).upper() if direction is not None else None
    if direction_str not in (None, "RX", "TX"):
        raise ValueError(f"filters.direction は RX か TX で指定してください: {direction}")
    ids = [as_text(v) for v in as_list(data.get("ids"), "filters.ids")]
    pgns = [as_text(v) for v in as_list(data.get("pgns"), "filters.pgns")]
    return FilterConfig(direction=direction_str, ids=ids, pgns=pgns)


def _parse_messages(items: list[object]) -> list[MessageDef]:
    result: list[MessageDef] = []
    for number, item in enumerate(items, 1):
        where = f"messages の {number} 件目"
        m = as_dict(item, where)
        check_keys(m, f"{where}: ", {"name", "can_id", "data", "interval_ms"})
        missing = [key for key in ("name", "can_id", "data") if m.get(key) is None]
        if missing:
            raise ValueError(f"{where}: {', '.join(missing)} がありません")
        interval = m.get("interval_ms")
        if interval is not None:
            interval = as_int(interval, f"{where}: interval_ms")
        data = [as_int(b, f"{where}: data") for b in as_list(m["data"], f"{where}: data")]
        if any(not 0 <= b <= 0xFF for b in data):
            raise ValueError(f"{where}: data は 0x00〜0xFF で指定してください")
        result.append(MessageDef(
            name=str(m["name"]),
            can_id=as_int(m["can_id"], f"{where}: can_id"),
            data=data,
            interval_ms=interval,
        ))
    return result
