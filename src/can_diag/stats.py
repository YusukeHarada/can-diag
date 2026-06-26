"""Statistics calculation for CAN frame streams."""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class FrameStats:
    """Per-CAN-ID statistics."""
    can_id: int
    count: int = 0
    error_count: int = 0
    timestamps: list[float] = field(default_factory=list)

    def intervals(self) -> list[float]:
        ts = sorted(self.timestamps)
        return [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]

    def period_mean_ms(self) -> float | None:
        ivs = self.intervals()
        return statistics.mean(ivs) * 1000 if ivs else None

    def period_max_ms(self) -> float | None:
        ivs = self.intervals()
        return max(ivs) * 1000 if ivs else None

    def period_min_ms(self) -> float | None:
        ivs = self.intervals()
        return min(ivs) * 1000 if ivs else None

    def period_stdev_ms(self) -> float | None:
        ivs = self.intervals()
        return statistics.stdev(ivs) * 1000 if len(ivs) >= 2 else None


@dataclass
class AnalysisResult:
    duration_s: float
    total_frames: int
    error_frames: int
    frame_stats: dict[int, FrameStats]       # can_id -> stats
    busload_samples: list[tuple[float, float]]  # (timestamp, busload%)
    uds_summary: list[dict[str, object]]
    j1939_pgn_summary: list[dict[str, object]]


_CAN_BIT_RATE = 500_000           # default 500 Kbps
_BITS_PER_FRAME_OVERHEAD = 47    # standard CAN frame overhead (worst case)
_BITS_PER_DATA_BYTE = 8
_BUSLOAD_WINDOW_S = 0.1           # 100ms window


def compute(
    frames: list[tuple[float, int, bytes, bool]],   # (timestamp, can_id, data, is_error)
    *,
    bit_rate: int = _CAN_BIT_RATE,
) -> AnalysisResult:
    """Compute statistics from a list of (timestamp, can_id, data, is_error) tuples."""
    if not frames:
        return AnalysisResult(
            duration_s=0.0,
            total_frames=0,
            error_frames=0,
            frame_stats={},
            busload_samples=[],
            uds_summary=[],
            j1939_pgn_summary=[],
        )

    frames_sorted = sorted(frames, key=lambda x: x[0])
    t_start = frames_sorted[0][0]
    t_end = frames_sorted[-1][0]
    duration_s = max(t_end - t_start, 1e-9)

    per_id: dict[int, FrameStats] = defaultdict(lambda: FrameStats(can_id=0))
    error_count = 0

    for ts, can_id, _data, is_error in frames_sorted:
        if can_id not in per_id:
            per_id[can_id] = FrameStats(can_id=can_id)
        s = per_id[can_id]
        s.count += 1
        s.timestamps.append(ts)
        if is_error:
            s.error_count += 1
            error_count += 1

    # Busload: sliding window
    busload_samples: list[tuple[float, float]] = []
    window = _BUSLOAD_WINDOW_S
    timestamps_all = [f[0] for f in frames_sorted]
    data_lengths = [len(f[2]) for f in frames_sorted]
    n = len(frames_sorted)

    # sample every 100ms
    t = t_start
    while t <= t_end + window:
        bits_in_window = 0
        for i in range(n):
            ts = timestamps_all[i]
            if t <= ts < t + window:
                bits_in_window += _BITS_PER_FRAME_OVERHEAD + data_lengths[i] * _BITS_PER_DATA_BYTE
        load = bits_in_window / (bit_rate * window) * 100.0
        busload_samples.append((t - t_start, min(load, 100.0)))
        t += window

    return AnalysisResult(
        duration_s=duration_s,
        total_frames=n,
        error_frames=error_count,
        frame_stats=per_id,
        busload_samples=busload_samples,
        uds_summary=[],    # filled by pipeline
        j1939_pgn_summary=[],  # filled by pipeline
    )
