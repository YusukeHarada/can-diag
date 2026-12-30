"""CAN を使うコマンドに共通のオプション。"""

from __future__ import annotations

from pathlib import Path

import click

from vehicle_diag.config import VehicleDiagConfig, load_config


def bus_options(f: click.decorators.FC) -> click.decorators.FC:
    """バス接続オプションを付与するデコレータ。"""
    f = click.option(
        "--config", "config_path",
        type=click.Path(exists=True, path_type=Path),
        default=None, help="設定ファイル (YAML)",
    )(f)
    f = click.option("--interface", default=None, help="CANインターフェース")(f)
    f = click.option("--channel", default=None, help="チャンネル")(f)
    f = click.option("--bitrate", type=int, default=None, help="ビットレート [bps]")(f)
    return f


def resolve_bus_config(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
) -> VehicleDiagConfig:
    cfg = load_config(config_path) if config_path else VehicleDiagConfig()
    if interface is not None:
        cfg.bus.interface = interface
    if channel is not None:
        cfg.bus.channel = channel
    if bitrate is not None:
        cfg.bus.bitrate = bitrate
    return cfg
