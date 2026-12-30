"""PC につながっている CAN 機器を探す。CAN への送受信はしない。"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import Any

import can

_INTERFACES = ("vector", "pcan", "kvaser", "socketcan")

_NOT_FOUND = (
    "CAN 機器が見つかりません。\n"
    "  確認: USB の接続、機器のドライバ、対応する Python パッケージ"
    '（pip install ".[pcan]" など）を確認してください'
)


@dataclass(frozen=True)
class Device:
    """機器の 1 チャンネル。interface / channel / serial は接続にそのまま使える値。"""

    interface: str
    channel: str
    serial: int | None = None
    name: str = ""

    def options(self) -> str:
        """この機器につなぐためのコマンドのオプション。"""
        serial = ""
        if self.interface == "vector" and self.serial is not None:
            serial = f"--serial {self.serial} "
        return f"--interface {self.interface} {serial}--channel {self.channel}"

    def describe(self) -> str:
        parts = [self.interface, self.channel, self.name]
        if self.serial is not None:
            parts.append(f"シリアル番号 {self.serial}")
        return "  ".join(part for part in parts if part)


class NoDeviceError(Exception):
    """機器が 1 つも見つからない。メッセージはそのまま表示できる。"""


def find_devices() -> tuple[list[Device], list[str]]:
    """つながっている機器をチャンネルごとに返す。2 つ目は、検索に失敗した interface の説明。

    Raises:
        NoDeviceError: 1 つも見つからない場合。ドライバがない場合もこれになる
    """
    found: list[Device] = []
    warnings: list[str] = []
    logger = logging.getLogger("can")
    logs = _LogCollector(logging.WARNING)
    logger.addHandler(logs)  # 画面に直接出さず、見つからない場合の説明に使う
    try:
        for interface in _INTERFACES:
            if interface == "socketcan" and not sys.platform.startswith("linux"):
                continue
            try:
                configs = can.detect_available_configs(interface)
            except Exception as exc:  # ドライバの不具合で出る例外は種類がまちまち
                warnings.append(f"{interface} の機器を調べられません: {exc}")
                continue
            found += [_to_device(interface, dict(config)) for config in configs]
    finally:
        logger.removeHandler(logs)
    if not found:
        raise NoDeviceError("\n  詳細: ".join([_NOT_FOUND, *warnings, *logs.messages]))
    return found, warnings


class _LogCollector(logging.Handler):
    def __init__(self, level: int) -> None:
        super().__init__(level)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def _to_device(interface: str, config: dict[str, Any]) -> Device:
    vector_config = config.get("vector_channel_config")
    name = config.get("device_name") if vector_config is None else vector_config.name
    return Device(interface, str(config["channel"]), config.get("serial"), str(name or ""))
