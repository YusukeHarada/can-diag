"""Statistics tab: live frame count and bus load."""

from __future__ import annotations

import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from vehicle_diag.model import CanFrame

_UPDATE_INTERVAL_MS = 1000
_BUSLOAD_WINDOW_S = 1.0
_MAX_BITS_PER_SEC = 500_000  # assume 500kbps; updated when bitrate is set


class StatsTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._total_frames = 0
        self._rx_frames = 0
        self._tx_frames = 0
        self._error_frames = 0
        self._recent_bits: list[tuple[float, int]] = []  # (timestamp, bits)
        self._bitrate = _MAX_BITS_PER_SEC
        self._setup_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update)
        self._timer.start(_UPDATE_INTERVAL_MS)

    def _setup_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)

        # --- フレーム数 ---
        frame_group = QGroupBox("フレーム数")
        fg = QHBoxLayout(frame_group)

        self._total_label = self._make_stat_block(fg, "合計", "0")
        self._rx_label = self._make_stat_block(fg, "RX", "0")
        self._tx_label = self._make_stat_block(fg, "TX", "0")
        self._err_label = self._make_stat_block(fg, "エラー", "0")
        outer.addWidget(frame_group)

        # --- バスロード ---
        load_group = QGroupBox("バスロード（直近 1 秒）")
        lg = QVBoxLayout(load_group)

        self._busload_bar = QProgressBar()
        self._busload_bar.setRange(0, 100)
        self._busload_bar.setValue(0)
        self._busload_bar.setFormat("%p%")
        lg.addWidget(self._busload_bar)

        self._busload_label = QLabel("0.0 %")
        lg.addWidget(self._busload_label)
        outer.addWidget(load_group)

        outer.addStretch()

    @staticmethod
    def _make_stat_block(layout: QHBoxLayout, title: str, value: str) -> QLabel:
        box = QVBoxLayout()
        title_l = QLabel(title)
        value_l = QLabel(value)
        value_l.setStyleSheet("font-size: 24px; font-weight: bold;")
        box.addWidget(title_l)
        box.addWidget(value_l)
        layout.addLayout(box)
        return value_l

    def set_bitrate(self, bitrate: int) -> None:
        self._bitrate = bitrate if bitrate > 0 else _MAX_BITS_PER_SEC

    def add_frame(self, frame: CanFrame) -> None:
        self._total_frames += 1
        if frame.is_error:
            self._error_frames += 1
        elif frame.direction.value == "RX":
            self._rx_frames += 1
        else:
            self._tx_frames += 1

        # CAN フレームのビット数概算: (8 + 8*dlc + 18 + 3) bits（スタフビット除く）
        bits = 47 + len(frame.data) * 8
        self._recent_bits.append((time.monotonic(), bits))

    def reset(self) -> None:
        self._total_frames = 0
        self._rx_frames = 0
        self._tx_frames = 0
        self._error_frames = 0
        self._recent_bits.clear()
        self._update()

    def _update(self) -> None:
        self._total_label.setText(str(self._total_frames))
        self._rx_label.setText(str(self._rx_frames))
        self._tx_label.setText(str(self._tx_frames))
        self._err_label.setText(str(self._error_frames))

        now = time.monotonic()
        cutoff = now - _BUSLOAD_WINDOW_S
        self._recent_bits = [(t, b) for t, b in self._recent_bits if t >= cutoff]
        total_bits = sum(b for _, b in self._recent_bits)
        busload = min(100.0, total_bits / self._bitrate * 100.0)
        self._busload_bar.setValue(int(busload))
        self._busload_label.setText(f"{busload:.1f} %")
