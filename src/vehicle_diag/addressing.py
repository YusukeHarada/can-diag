"""ISO 15765-2 normal fixed addressing (29-bit) の CAN ID 変換。

物理アドレス: 0x18DA<TA><SA> / 機能アドレス: 0x18DB<TA><SA>
"""

from __future__ import annotations

from dataclasses import dataclass

_PHYSICAL = 0x0DA
_FUNCTIONAL = 0x0DB
_CAN_ID_MASK = 0x1FFFFFFF
_PRIORITY_MASK = 0x1C000000


@dataclass(frozen=True)
class IdFilter:
    """can_id のうち mask で指定したビットだけを比較するフィルタ。"""

    can_id: int
    mask: int = _CAN_ID_MASK

    def match(self, can_id: int) -> bool:
        return (can_id & self.mask) == (self.can_id & self.mask)


def response_filter(request_id: int, response_id: int | None = None) -> IdFilter | None:
    """リクエスト CAN ID に対する応答 ID のフィルタを返す。

    response_id を指定した場合はそれに完全一致させる。省略時は 0x18DA / 0x18DB 形式
    なら TA と SA を入れ替えて導出し、導出できない ID では None を返す。
    """
    if response_id is not None:
        return IdFilter(response_id)
    fmt = (request_id >> 16) & 0x3FF
    target = (request_id >> 8) & 0xFF
    tester = request_id & 0xFF
    base = (_PHYSICAL << 16) | (tester << 8)
    # 優先度は送受信で異なる場合があるため比較しない
    mask = _CAN_ID_MASK & ~_PRIORITY_MASK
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
    if (request_id >> 16) & 0x3FF != _FUNCTIONAL:
        return request_id
    return (
        (request_id & _PRIORITY_MASK)
        | (_PHYSICAL << 16)
        | ((responder_id & 0xFF) << 8)
        | (request_id & 0xFF)
    )
