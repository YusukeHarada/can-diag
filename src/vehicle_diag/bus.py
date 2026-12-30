"""python-can Bus factory."""

from __future__ import annotations

import can

# これらの interface は channel に整数を期待する
_INT_CHANNEL_INTERFACES = {"kvaser", "virtual", "usb2can", "seeedstudio", "canalystii", "neovi"}


def _normalize_channel(interface: str, channel: str | int) -> str | int:
    """interface に合わせて channel を適切な型に変換する。

    - kvaser / virtual 等: 整数を期待するため int に変換を試みる
    - pcan / socketcan 等: 文字列のまま渡す
    """
    if interface.lower() in _INT_CHANNEL_INTERFACES:
        try:
            return int(channel)
        except (ValueError, TypeError):
            return channel
    return str(channel) if not isinstance(channel, str) else channel


def open_bus(interface: str, channel: str | int, bitrate: int) -> can.BusABC:
    """Open a CAN bus connection.

    Use interface="virtual" for hardware-free development and testing.

    Raises:
        ConnectionError: 接続できない場合。ドライバがないときに python-can が出す例外は
            種類がまちまち（NameError など）なので、ここでそろえる。
    """
    normalized = _normalize_channel(interface, channel)
    try:
        return can.Bus(interface=interface, channel=normalized, bitrate=bitrate)
    except Exception as exc:
        raise ConnectionError(f"{interface} (channel={channel}) に接続できません: {exc}") from exc
