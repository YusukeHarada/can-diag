"""CAN を使うコマンドに共通のオプション。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any

import click

from vehicle_diag.config import VehicleDiagConfig, load_config


@dataclass(frozen=True)
class BusOptions:
    """コマンドラインで指定された接続設定。None は指定なし。"""

    config_path: Path | None
    interface: str | None
    channel: str | None
    bitrate: int | None
    app_name: str | None
    serial: int | None


def bus_options(f: Callable[..., None]) -> Callable[..., None]:
    """バス接続オプションを付与し、まとめて引数 bus_opts に渡すデコレータ。"""

    @wraps(f)
    def wrapper(*args: Any, **kwargs: Any) -> None:
        opts = BusOptions(**{name: kwargs.pop(name) for name in BusOptions.__dataclass_fields__})
        f(*args, bus_opts=opts, **kwargs)

    options = [
        click.option(
            "--config", "config_path", type=click.Path(exists=True, path_type=Path),
            default=None, help="設定ファイル (YAML)",
        ),
        click.option("--interface", default=None,
                     help="CANインターフェース (pcan / kvaser / vector / socketcan など)"),
        click.option("--channel", default=None, help="チャンネル (例: 0, PCAN_USBBUS1)"),
        click.option("--bitrate", type=int, default=None, help="ビットレート [bps]"),
        click.option("--app-name", default=None,
                     help="[vector] Vector Hardware Config のアプリケーション名"
                          "  [default: CANalyzer]"),
        click.option("--serial", type=int, default=None,
                     help="[vector] 機器のシリアル番号。指定すると --app-name の割り当ては不要"),
    ]
    decorated: Callable[..., None] = wrapper
    for option in reversed(options):
        decorated = option(decorated)
    return decorated


def resolve_bus_config(opts: BusOptions) -> VehicleDiagConfig:
    """設定ファイルを読み、オプションの値で上書きする。"""
    cfg = read_config(opts.config_path)
    override_bus_config(cfg, opts)
    return cfg


def read_config(config_path: Path | None) -> VehicleDiagConfig:
    try:
        return load_config(config_path) if config_path else VehicleDiagConfig()
    except ValueError as exc:
        raise click.ClickException(f"{config_path}: {exc}") from exc


def override_bus_config(cfg: VehicleDiagConfig, opts: BusOptions) -> None:
    """CAN を使う直前に呼ぶ。仮想バスのままなら注意を表示する。"""
    for name in ("interface", "channel", "bitrate", "app_name", "serial"):
        value = getattr(opts, name)
        if value is not None:
            setattr(cfg.bus, name, value)
    if opts.interface is None and cfg.bus.interface == "virtual":
        click.echo(
            "注意: 仮想バス (virtual) を使うため、実際の CAN とは送受信しません。"
            "接続先は --interface で指定してください。",
            err=True,
        )
