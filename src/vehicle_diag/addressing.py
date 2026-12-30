"""診断用 CAN ID の変換。

29-bit (ISO 15765-2 normal fixed addressing):
    物理アドレス 0x18DA<TA><SA> / 機能アドレス 0x18DB<TA><SA>
11-bit (ISO 15765-4):
    物理アドレス 0x7E0〜0x7E7（応答は +8） / 機能アドレス 0x7DF（応答は 0x7E8〜0x7EF）
"""

from __future__ import annotations

from dataclasses import dataclass

_PHYSICAL = 0x0DA
_FUNCTIONAL = 0x0DB
CAN_ID_MAX = 0x1FFFFFFF
_STANDARD_ID_MAX = 0x7FF
_OBD_FUNCTIONAL = 0x7DF
_OBD_PHYSICAL = range(0x7E0, 0x7E8)
_OBD_RESPONSE = 0x7E8
_OBD_RESPONSE_OFFSET = 8
_PRIORITY_MASK = 0x1C000000


@dataclass(frozen=True)
class IdFilter:
    """can_id のうち mask で指定したビットだけを比較するフィルタ。"""

    can_id: int
    mask: int = CAN_ID_MAX

    def match(self, can_id: int) -> bool:
        return (can_id & self.mask) == (self.can_id & self.mask)


def is_extended_id(can_id: int) -> bool:
    """29-bit ID として扱うかを返す。診断用の ID は 0x7FF 以下なら 11-bit とみなす。"""
    return can_id > _STANDARD_ID_MAX


def response_filter(request_id: int, response_id: int | None = None) -> IdFilter | None:
    """リクエスト CAN ID に対する応答 ID のフィルタを返す。

    response_id を指定した場合はそれに完全一致させる。省略時は request_id から導出し、
    導出できない ID では None を返す。
    """
    if response_id is not None:
        return IdFilter(response_id)
    if request_id in _OBD_PHYSICAL:
        return IdFilter(request_id + _OBD_RESPONSE_OFFSET)
    if request_id == _OBD_FUNCTIONAL:
        return IdFilter(_OBD_RESPONSE, CAN_ID_MAX & ~0x07)
    fmt = (request_id >> 16) & 0x3FF
    target = (request_id >> 8) & 0xFF
    tester = request_id & 0xFF
    base = (_PHYSICAL << 16) | (tester << 8)
    # 優先度は送受信で異なる場合があるため比較しない
    mask = CAN_ID_MAX & ~_PRIORITY_MASK
    if fmt == _PHYSICAL:
        return IdFilter(base | target, mask)
    if fmt == _FUNCTIONAL:
        # 機能アドレスにはどの ECU が応答してもよい
        return IdFilter(base, mask & ~0xFF)
    return None


def flow_control_id(request_id: int, responder_id: int) -> int:
    """応答した ECU へ Flow Control を送る CAN ID を返す。

    機能アドレスで要求した場合も、FC は応答した ECU の物理アドレスへ送る。
    """
    if request_id == _OBD_FUNCTIONAL:
        return responder_id - _OBD_RESPONSE_OFFSET
    if (request_id >> 16) & 0x3FF != _FUNCTIONAL:
        return request_id
    return (
        (request_id & _PRIORITY_MASK)
        | (_PHYSICAL << 16)
        | ((responder_id & 0xFF) << 8)
        | (request_id & 0xFF)
    )
