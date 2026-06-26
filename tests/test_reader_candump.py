"""Tests for candump reader."""

from pathlib import Path

import pytest

from can_diag.model import Direction
from can_diag.reader import candump


FIXTURES = Path(__file__).parent / "fixtures"


def test_read_sample_log() -> None:
    frames = list(candump.read(FIXTURES / "sample.log"))
    assert len(frames) == 8
    # first frame
    assert abs(frames[0].timestamp - 0.0001) < 1e-6
    assert frames[0].can_id == 0x18DADAF9
    assert frames[0].data == bytes.fromhex("021001000000000000")
    assert frames[0].direction == Direction.UNKNOWN
    assert frames[0].is_extended is True


def test_read_ignores_comments() -> None:
    import tempfile, os
    content = "# comment\n(1.0) vcan0 18DADAF9#1001\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        frames = list(candump.read(Path(name)))
        assert len(frames) == 1
    finally:
        os.unlink(name)


def test_read_empty_data() -> None:
    import tempfile, os
    content = "(1.0) vcan0 18DADAF9#\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        frames = list(candump.read(Path(name)))
        assert frames[0].data == b""
    finally:
        os.unlink(name)


def test_standard_id_not_extended() -> None:
    import tempfile, os
    content = "(1.0) vcan0 123#AABB\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        frames = list(candump.read(Path(name)))
        assert frames[0].is_extended is False
    finally:
        os.unlink(name)


def test_read_skips_malformed_lines() -> None:
    import tempfile, os
    content = "this is not a valid candump line\n(1.0) vcan0 123#AABB\n"
    with tempfile.NamedTemporaryFile(suffix=".log", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        frames = list(candump.read(Path(name)))
        assert len(frames) == 1
    finally:
        os.unlink(name)
