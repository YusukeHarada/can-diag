"""Replay: log file frame re-transmission with timestamp-based pacing."""

from __future__ import annotations

import threading
from collections.abc import Callable

import can

from vehicle_diag.model import CanFrame
from vehicle_diag.sender import send_raw_frame


def compute_delays(frames: list[CanFrame]) -> list[float]:
    """フレーム間の遅延時間リスト（秒）を返す。先頭は常に 0.0。"""
    if not frames:
        return []
    delays = [0.0]
    for i in range(1, len(frames)):
        delta = frames[i].timestamp - frames[i - 1].timestamp
        delays.append(max(0.0, delta))
    return delays


def replay_frames(
    bus: can.BusABC,
    frames: list[CanFrame],
    delays: list[float],
    speed: float,
    on_send: Callable[[CanFrame], None],
    stop_event: threading.Event,
) -> None:
    """フレームをタイムスタンプ間隔を保ちながら順次送信する。

    speed > 1.0 で高速再生、speed < 1.0 でスロー再生。
    stop_event がセットされると即座に停止する。
    """
    effective_speed = speed if speed > 0.0 else 1.0
    for frame, delay in zip(frames, delays, strict=False):
        if stop_event.is_set():
            break
        sleep_sec = delay / effective_speed
        if sleep_sec > 0.0:
            # stop_event を監視しながらスリープ
            stop_event.wait(timeout=sleep_sec)
            if stop_event.is_set():
                break
        send_raw_frame(bus, frame.can_id, frame.data, is_extended=frame.is_extended)
        on_send(frame)
