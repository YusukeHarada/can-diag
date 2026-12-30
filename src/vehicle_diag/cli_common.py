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
    """設定ファイルを読み、オプションの値で上書きする。"""
    cfg = read_config(config_path)
    override_bus_config(cfg, interface, channel, bitrate)
    return cfg


def read_config(config_path: Path | None) -> VehicleDiagConfig:
    try:
        return load_config(config_path) if config_path else VehicleDiagConfig()
    except ValueError as exc:
        raise click.ClickException(f"{config_path}: {exc}") from exc


def override_bus_config(
    cfg: VehicleDiagConfig, interface: str | None, channel: str | None, bitrate: int | None
) -> None:
    """CAN を使う直前に呼ぶ。仮想バスのままなら注意を表示する。"""
    if interface is not None:
        cfg.bus.interface = interface
    elif cfg.bus.interface == "virtual":
        click.echo(
            "注意: 仮想バス (virtual) を使うため、実際の CAN とは送受信しません。"
            "接続先は --interface で指定してください。",
            err=True,
        )
    if channel is not None:
        cfg.bus.channel = channel
    if bitrate is not None:
        cfg.bus.bitrate = bitrate
