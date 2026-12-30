"""Send-list: interactive periodic send from message definitions."""

from __future__ import annotations

import threading
from collections.abc import Callable

import can

from vehicle_diag.config import MessageDef
from vehicle_diag.sender import send_raw_frame


def format_message_table(messages: list[MessageDef]) -> str:
    """メッセージ一覧を表形式の文字列で返す。"""
    header = f"  {'No.':>3}  {'名前':<18} {'CAN-ID':10}  {'データ':<14}  周期"
    sep = "  " + "-" * 60
    rows = [header, sep]
    for i, msg in enumerate(messages, 1):
        data_str = " ".join(f"{b:02X}" for b in msg.data)
        period = f"{msg.interval_ms}ms" if msg.interval_ms is not None else "-"
        rows.append(
            f"  {i:3}  {msg.name:<18} {msg.can_id:08X}  {data_str:<14}  {period}"
        )
    return "\n".join(rows)


def parse_input(line: str) -> str:
    """ユーザー入力を正規化する。s/q は小文字で、それ以外はそのまま返す。"""
    stripped = line.strip()
    if stripped.lower() in ("s", "q"):
        return stripped.lower()
    return stripped


class PeriodicSender:
    """指定間隔で CAN フレームを繰り返し送信するタイマー管理クラス。"""

    def __init__(
        self,
        bus: can.BusABC,
        msg: MessageDef,
        on_send: Callable[[MessageDef], None],
    ) -> None:
        self._bus = bus
        self._msg = msg
        self._on_send = on_send
        self._timer: threading.Timer | None = None
        self._active = False

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._msg.interval_ms is None:
            return
        self._active = True
        self._schedule()

    def stop(self) -> None:
        self._active = False
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule(self) -> None:
        if not self._active or self._msg.interval_ms is None:
            return
        self._timer = threading.Timer(self._msg.interval_ms / 1000.0, self._fire)
        self._timer.daemon = True
        self._timer.start()

    def _fire(self) -> None:
        if not self._active:
            return
        send_raw_frame(self._bus, self._msg.can_id, bytes(self._msg.data))
        self._on_send(self._msg)
        self._schedule()


def run_send_list(
    bus: can.BusABC,
    messages: list[MessageDef],
    on_print: Callable[[str], None],
    stop_event: threading.Event,
    input_fn: Callable[[], str] = input,
) -> None:
    """メッセージ一覧を表示してユーザー入力を受け付けるインタラクティブループ。

    input_fn をモックすることでテスト可能。
    """
    periodic_senders: dict[int, PeriodicSender] = {}

    on_print(format_message_table(messages))
    on_print("操作: 番号で送信 / s で一覧再表示 / q で終了")

    while not stop_event.is_set():
        try:
            raw = input_fn()
        except EOFError:
            break

        cmd = parse_input(raw)

        if cmd == "q":
            stop_event.set()
            break
        elif cmd == "s":
            on_print(format_message_table(messages))
        elif cmd.isdigit():
            idx = int(cmd) - 1
            if 0 <= idx < len(messages):
                msg = messages[idx]
                send_raw_frame(bus, msg.can_id, bytes(msg.data))
                data_str = " ".join(f"{b:02X}" for b in msg.data)
                on_print(f"送信: {msg.can_id:08X}  {data_str}")

                if msg.interval_ms is not None:
                    if idx in periodic_senders:
                        periodic_senders[idx].stop()
                        del periodic_senders[idx]
                        on_print(f"周期送信停止: {msg.name}")
                    else:
                        def _make_on_send(m: MessageDef) -> Callable[[MessageDef], None]:
                            def _cb(_: MessageDef) -> None:
                                d = " ".join(f"{b:02X}" for b in m.data)
                                on_print(f"周期送信: {m.can_id:08X}  {d}")
                            return _cb

                        sender = PeriodicSender(bus, msg, _make_on_send(msg))
                        sender.start()
                        periodic_senders[idx] = sender
                        on_print(f"周期送信開始: {msg.name} ({msg.interval_ms}ms)")
            else:
                on_print(f"無効な番号: {cmd} (1〜{len(messages)} で入力)")
        elif cmd:
            on_print(f"不明な入力: {cmd!r}  (番号 / s / q を入力)")

    for sender in periodic_senders.values():
        sender.stop()
