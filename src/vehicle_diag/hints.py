"""通信エラーの説明: 元のメッセージに、確認することを日本語で添える。"""

from __future__ import annotations

import errno
import re

_DRIVER = (
    "使う機器のドライバと、対応する Python パッケージ"
    '（pip install ".[pcan]" など）が必要です'
)

# 上から順に調べ、最初に当てはまったものを使う
_BY_TEXT = [
    (r"[Aa]ctivation [Rr]equest failed",
     "ECU が接続を拒否しました。テスターの論理アドレス（--source-address）を確認してください"),
    (r"negative acknowledge code: 2\b",
     "テスターの論理アドレス（--source-address）が ECU の設定と違います"),
    (r"negative acknowledge code: [36]\b",
     "ECU の論理アドレス（--target-address）が違うか、その ECU が動いていません"),
    (r"does not appear to be an IPv4", "IP アドレスを 192.168.0.10 のような数字で指定してください"),
    (r"Unknown interface type",
     "interface の名前を確認してください"
     "（pcan / kvaser / vector / socketcan / udp_multicast など）"),
    (r"is not assigned to any interface",
     "Vector Hardware Config で、アプリケーションのチャンネルに機器を割り当ててください。"
     "シリアル番号（--serial）を指定すれば、割り当ては不要です"),
    (r"with serial \d+|XL_ERR_HW_NOT_PRESENT",
     "Vector の機器が見つかりません。USB の接続、シリアル番号、"
     "channel（CAN 1 は 0、CAN 2 は 1）を、vehicle-diag devices で確認してください"),
    (r"Vector interface is only supported on Windows", "Vector の機器は Windows でだけ使えます"),
    (r"Vector API has not been loaded",
     "Vector のドライバと XL Driver Library をインストールしてください"),
    (r"msgpack", 'pip install ".[multicast]" を実行してください'),
    (r"library not found|canGetNumberOfChannels|not installed|Please install|Cannot import",
     _DRIVER),
    (r"getaddrinfo",
     "udp_multicast の channel には 239.74.163.2 のようなアドレスを指定してください"),
    (r"waiting for routing activation",
     "IP アドレスには届いていますが、DoIP の応答がありません。"
     "ポートと ECU の状態を確認してください"),
    (r"diagnostic response|respond in time",
     "ECU の電源と論理アドレスを確認してください。"
     "応答が遅い ECU では --timeout を延ばしてください"),
    (r"^CAN: 応答がない|タイムアウト",
     "--interface・通信速度・CAN ID・ECU の電源を確認してください。"
     "live でフレームが見えるかを先に確かめると、原因を絞れます"),
]

_UNREACHABLE = "ECU に届きません。IP アドレス、配線、PC 側の IP アドレスの設定を確認してください"
_BY_ERRNO = {
    errno.ECONNREFUSED:
        "IP アドレスとポートを確認してください。"
        "シミュレータの場合は起動しているか確認してください",
    errno.EHOSTUNREACH: _UNREACHABLE,
    errno.ENETUNREACH: _UNREACHABLE,
    errno.ETIMEDOUT: _UNREACHABLE,
    errno.EADDRINUSE:
        "別のシミュレータなどが同じポートを使っています。"
        "止めるか、--port で別の番号にしてください",
    errno.ENODEV:
        "channel の名前（vehicle-diag devices で表示）と、"
        "その CAN インターフェースが有効になっているかを確認してください",
}


def explain(exc: BaseException) -> str:
    """エラーメッセージを返す。原因の見当がつく場合は、次の行に確認することを添える。"""
    hint = _find_hint(exc)
    return f"{exc}\n  確認: {hint}" if hint else str(exc)


def _find_hint(exc: BaseException | None) -> str | None:
    while exc is not None:
        for pattern, hint in _BY_TEXT:
            if re.search(pattern, str(exc)):
                return hint
        if isinstance(exc, ConnectionRefusedError):
            return _BY_ERRNO[errno.ECONNREFUSED]
        if isinstance(exc, OSError) and exc.errno in _BY_ERRNO:
            return _BY_ERRNO[exc.errno]
        if isinstance(exc, TimeoutError) and str(exc) == "timed out":  # TCP 接続の待ち時間切れ
            return _UNREACHABLE
        exc = exc.__cause__
    return None
