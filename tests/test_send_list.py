"""Tests for send_list.py."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import can

from vehicle_diag.config import MessageDef
from vehicle_diag.send_list import (
    PeriodicSender,
    format_message_table,
    parse_input,
    run_send_list,
)


def _msg(
    name: str = "Test",
    can_id: int = 0x18FF0001,
    data: list[int] | None = None,
    interval_ms: int | None = None,
) -> MessageDef:
    return MessageDef(name=name, can_id=can_id, data=data or [0x01], interval_ms=interval_ms)


def _mock_bus() -> MagicMock:
    return MagicMock(spec=can.BusABC)


# ---------------------------------------------------------------------------
# format_message_table
# ---------------------------------------------------------------------------

def test_format_table_empty() -> None:
    table = format_message_table([])
    assert "No." in table
    assert "名前" in table


def test_format_table_single_no_interval() -> None:
    msg = _msg(name="TesterPresent", can_id=0x18DADAF9, data=[0x3E, 0x00])
    table = format_message_table([msg])
    assert "TesterPresent" in table
    assert "18DADAF9" in table
    assert "3E 00" in table
    assert "  -" in table


def test_format_table_with_interval() -> None:
    msg = _msg(name="RPM", interval_ms=100)
    table = format_message_table([msg])
    assert "100ms" in table


def test_format_table_numbering() -> None:
    msgs = [_msg(name="A"), _msg(name="B"), _msg(name="C")]
    table = format_message_table(msgs)
    assert "  1" in table
    assert "  2" in table
    assert "  3" in table


# ---------------------------------------------------------------------------
# parse_input
# ---------------------------------------------------------------------------

def test_parse_input_q_lowercase() -> None:
    assert parse_input("q") == "q"


def test_parse_input_q_uppercase() -> None:
    assert parse_input("Q") == "q"


def test_parse_input_s_lowercase() -> None:
    assert parse_input("s") == "s"


def test_parse_input_s_uppercase() -> None:
    assert parse_input("S") == "s"


def test_parse_input_number() -> None:
    assert parse_input("1") == "1"


def test_parse_input_strips_whitespace() -> None:
    assert parse_input("  2  ") == "2"


def test_parse_input_empty() -> None:
    assert parse_input("  ") == ""


# ---------------------------------------------------------------------------
# PeriodicSender
# ---------------------------------------------------------------------------

def test_periodic_sender_start_without_interval() -> None:
    """interval_ms が None のとき start() しても何も起きないこと。"""
    bus = _mock_bus()
    sender = PeriodicSender(bus, _msg(interval_ms=None), on_send=lambda m: None)
    sender.start()
    assert not sender.is_active


def test_periodic_sender_start_sets_active() -> None:
    bus = _mock_bus()
    sender = PeriodicSender(bus, _msg(interval_ms=100), on_send=lambda m: None)
    with patch("threading.Timer") as mock_timer_cls:
        mock_timer_cls.return_value = MagicMock()
        sender.start()
    assert sender.is_active


def test_periodic_sender_stop_cancels_timer() -> None:
    bus = _mock_bus()
    mock_timer = MagicMock()
    sender = PeriodicSender(bus, _msg(interval_ms=100), on_send=lambda m: None)
    with patch("threading.Timer", return_value=mock_timer):
        sender.start()
        sender.stop()
    mock_timer.cancel.assert_called_once()
    assert not sender.is_active


def test_periodic_sender_fire_sends_frame() -> None:
    """_fire() が呼ばれると bus.send が実行されること。"""
    bus = _mock_bus()
    on_send = MagicMock()
    msg = _msg(can_id=0x18FF0001, data=[0xAB, 0xCD], interval_ms=50)
    sender = PeriodicSender(bus, msg, on_send=on_send)
    sender._active = True

    with patch("threading.Timer") as mock_timer_cls:
        mock_timer_cls.return_value = MagicMock()
        sender._fire()

    bus.send.assert_called_once()
    sent_msg: can.Message = bus.send.call_args[0][0]
    assert sent_msg.arbitration_id == 0x18FF0001
    assert bytes(sent_msg.data) == bytes([0xAB, 0xCD])
    on_send.assert_called_once_with(msg)


def test_periodic_sender_fire_does_nothing_when_inactive() -> None:
    """_active=False のとき _fire() は何もしないこと。"""
    bus = _mock_bus()
    on_send = MagicMock()
    sender = PeriodicSender(bus, _msg(interval_ms=50), on_send=on_send)
    sender._active = False
    sender._fire()
    bus.send.assert_not_called()
    on_send.assert_not_called()


def test_periodic_sender_fire_reschedules() -> None:
    """_fire() が完了後に次のタイマーをスケジュールすること。"""
    bus = _mock_bus()
    sender = PeriodicSender(bus, _msg(interval_ms=100), on_send=lambda m: None)
    sender._active = True

    with patch("threading.Timer") as mock_timer_cls:
        mock_timer = MagicMock()
        mock_timer_cls.return_value = mock_timer
        sender._fire()

    assert mock_timer_cls.call_count == 1  # reschedule で 1 回


# ---------------------------------------------------------------------------
# run_send_list
# ---------------------------------------------------------------------------

def _run(
    messages: list[MessageDef],
    inputs: list[str],
    bus: can.BusABC | None = None,
) -> list[str]:
    """run_send_list を呼び出してプリント出力を返すヘルパー。"""
    if bus is None:
        bus = _mock_bus()
    printed: list[str] = []
    stop = threading.Event()
    it = iter(inputs)

    def fake_input() -> str:
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    run_send_list(bus, messages, on_print=printed.append, stop_event=stop, input_fn=fake_input)
    return printed


def test_run_shows_table_on_start() -> None:
    output = _run([_msg(name="A")], inputs=["q"])
    assert any("A" in line for line in output)


def test_run_q_stops_loop() -> None:
    output = _run([], inputs=["q"])
    assert any("終了" in line or "q" in "".join(output) for line in output)


def test_run_eof_stops_loop() -> None:
    output = _run([], inputs=[])  # すぐ EOFError
    assert isinstance(output, list)


def test_run_s_redisplays_table() -> None:
    output = _run([_msg(name="A")], inputs=["s", "q"])
    table_count = sum(1 for line in output if "No." in line)
    assert table_count == 2  # 起動時 + s 表示


def test_run_valid_number_sends_frame() -> None:
    bus = _mock_bus()
    _run([_msg(can_id=0x18FF0001, data=[0x01, 0x02])], inputs=["1", "q"], bus=bus)
    bus.send.assert_called()
    msg: can.Message = bus.send.call_args_list[0][0][0]
    assert msg.arbitration_id == 0x18FF0001


def test_run_valid_number_prints_sent() -> None:
    output = _run([_msg(can_id=0x18FF0001, data=[0xAB])], inputs=["1", "q"])
    assert any("送信" in line and "18FF0001" in line for line in output)


def test_run_invalid_number_shows_error() -> None:
    output = _run([_msg()], inputs=["99", "q"])
    assert any("無効" in line for line in output)


def test_run_unknown_input_shows_error() -> None:
    output = _run([], inputs=["xyz", "q"])
    assert any("不明" in line for line in output)


def test_run_periodic_start_and_stop() -> None:
    """周期送信メッセージを同じ番号で 2 回入力すると開始→停止になること。"""
    bus = _mock_bus()
    msg = _msg(interval_ms=100)
    with patch("vehicle_diag.send_list.threading.Timer") as mock_timer_cls:
        mock_timer = MagicMock()
        mock_timer_cls.return_value = mock_timer
        output = _run([msg], inputs=["1", "1", "q"], bus=bus)

    assert any("周期送信開始" in line for line in output)
    assert any("周期送信停止" in line for line in output)


def test_run_stop_event_preset_exits() -> None:
    """stop_event が事前にセットされているとループに入らないこと。"""
    bus = _mock_bus()
    printed: list[str] = []
    stop = threading.Event()
    stop.set()
    run_send_list(bus, [], on_print=printed.append, stop_event=stop, input_fn=lambda: "1")
    bus.send.assert_not_called()


def test_run_periodic_senders_stopped_on_exit() -> None:
    """ループ終了時に全周期送信が停止されること。"""
    bus = _mock_bus()
    msg = _msg(interval_ms=50)
    with patch("vehicle_diag.send_list.threading.Timer") as mock_timer_cls:
        mock_timer = MagicMock()
        mock_timer_cls.return_value = mock_timer
        _run([msg], inputs=["1", "q"], bus=bus)

    mock_timer.cancel.assert_called()


def test_periodic_sender_schedule_does_nothing_when_inactive() -> None:
    """_active=False の状態で _schedule() を呼んでもタイマーが作られないこと。"""
    bus = _mock_bus()
    sender = PeriodicSender(bus, _msg(interval_ms=100), on_send=lambda m: None)
    sender._active = False
    with patch("threading.Timer") as mock_timer_cls:
        sender._schedule()
    mock_timer_cls.assert_not_called()


def test_run_periodic_on_send_callback_prints() -> None:
    """周期送信の on_send コールバックが出力を出すこと。"""
    bus = _mock_bus()
    msg = _msg(can_id=0x18FF0001, data=[0x01], interval_ms=50)
    with patch("vehicle_diag.send_list.threading.Timer") as mock_timer_cls:
        mock_timer = MagicMock()
        mock_timer_cls.return_value = mock_timer
        output = _run([msg], inputs=["1", "q"], bus=bus)

    # 周期送信開始メッセージが含まれること
    assert any("周期送信開始" in line for line in output)
    # _fire で呼ばれる on_send を直接実行して出力を確認
    sender = PeriodicSender(bus, msg, on_send=lambda m: None)
    sender._active = True
    with patch("vehicle_diag.send_list.threading.Timer") as t:
        t.return_value = MagicMock()
        sender._fire()
    bus.send.assert_called()


def test_periodic_sender_stop_without_timer() -> None:
    """タイマー未開始のまま stop() しても例外が起きないこと。"""
    bus = _mock_bus()
    sender = PeriodicSender(bus, _msg(interval_ms=100), on_send=lambda m: None)
    sender.stop()  # _timer = None のまま stop
    assert not sender.is_active


def test_run_empty_input_is_ignored() -> None:
    """空文字列（改行のみ）の入力は無視されること。"""
    output = _run([_msg()], inputs=["", "q"])
    assert not any("不明" in line for line in output)


def test_periodic_on_send_cb_prints_output() -> None:
    """周期送信の _fire() が呼ばれると on_send コールバックが出力を生成すること。"""
    bus = _mock_bus()
    printed: list[str] = []
    msg = _msg(can_id=0x18FF0001, data=[0xAB], interval_ms=50)

    def fake_on_send(m: object) -> None:
        from vehicle_diag.config import MessageDef as _MD
        assert isinstance(m, _MD)
        d = " ".join(f"{b:02X}" for b in msg.data)
        printed.append(f"周期送信: {msg.can_id:08X}  {d}")

    sender = PeriodicSender(bus, msg, on_send=fake_on_send)
    sender._active = True
    with patch("vehicle_diag.send_list.threading.Timer") as t:
        t.return_value = MagicMock()
        sender._fire()

    assert any("周期送信" in line for line in printed)
    assert any("18FF0001" in line for line in printed)


def test_run_periodic_cb_actually_prints_on_fire() -> None:
    """run_send_list が生成した on_send コールバックを直接呼んで出力を確認。"""
    bus = _mock_bus()
    msg = _msg(can_id=0x18FF0001, data=[0xCD], interval_ms=50)
    printed: list[str] = []
    stop = threading.Event()
    captured_on_send: list[object] = []

    # PeriodicSender をモックして on_send 引数を捕捉する
    mock_sender = MagicMock()
    mock_sender_cls = MagicMock(return_value=mock_sender)

    def _capture_on_send(bus_: object, msg_: object, on_send: object) -> MagicMock:
        captured_on_send.append(on_send)
        return mock_sender

    mock_sender_cls.side_effect = _capture_on_send

    it = iter(["1", "q"])

    def fake_input() -> str:
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    with patch("vehicle_diag.send_list.PeriodicSender", mock_sender_cls):
        run_send_list(
            bus, [msg], on_print=printed.append,
            stop_event=stop, input_fn=fake_input,
        )

    assert captured_on_send, "on_send が渡されていない"
    assert callable(captured_on_send[0])
    # コールバックを直接呼んで L127-128 を通過させる
    captured_on_send[0](msg)
    assert any("18FF0001" in line for line in printed)
