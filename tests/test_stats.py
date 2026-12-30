"""Tests for stats.py."""

from vehicle_diag.stats import FrameStats, compute


def test_compute_empty() -> None:
    result = compute([])
    assert result.total_frames == 0
    assert result.error_frames == 0
    assert result.duration_s == 0.0
    assert result.frame_stats == {}
    assert result.busload_samples == []


def test_compute_single_frame() -> None:
    frames = [(1.0, 0x18DADAF9, b"\x10\x01", False)]
    result = compute(frames)
    assert result.total_frames == 1
    assert result.error_frames == 0
    assert 0x18DADAF9 in result.frame_stats
    assert result.frame_stats[0x18DADAF9].count == 1


def test_compute_error_frame() -> None:
    frames = [
        (1.0, 0x18DADAF9, b"\x10\x01", False),
        (1.1, 0x18DADAF9, b"\x00", True),
    ]
    result = compute(frames)
    assert result.error_frames == 1
    assert result.frame_stats[0x18DADAF9].error_count == 1


def test_compute_busload_samples_exist() -> None:
    frames = [
        (0.0, 0x18DADAF9, b"\x10\x01", False),
        (0.5, 0x18DADAF9, b"\x10\x01", False),
        (1.0, 0x18DADAF9, b"\x10\x01", False),
    ]
    result = compute(frames)
    assert len(result.busload_samples) > 0
    # all busloads should be 0..100
    for _ts, load in result.busload_samples:
        assert 0.0 <= load <= 100.0


def test_frame_stats_period() -> None:
    s = FrameStats(can_id=0x100)
    s.timestamps = [0.0, 0.1, 0.2, 0.3]
    assert s.period_mean_ms() is not None
    assert abs(s.period_mean_ms() - 100.0) < 0.01  # type: ignore[operator]
    assert s.period_stdev_ms() is not None

    s2 = FrameStats(can_id=0x100)
    s2.timestamps = [0.0]
    assert s2.period_mean_ms() is None
    assert s2.period_stdev_ms() is None
    assert s2.period_max_ms() is None
    assert s2.period_min_ms() is None
