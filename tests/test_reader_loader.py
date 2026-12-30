"""Tests for loader dispatch."""

from pathlib import Path

import pytest

from vehicle_diag.reader.loader import load


def test_unsupported_format_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported file format"):
        list(load(Path("trace.xyz")))


def test_supported_extensions() -> None:
    fixtures = Path(__file__).parent / "fixtures"
    frames = list(load(fixtures / "sample.log"))
    assert len(frames) > 0

    frames_csv = list(load(fixtures / "sample.csv"))
    assert len(frames_csv) > 0
