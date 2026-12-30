"""Tests for CSV reader."""

import os
import tempfile
from pathlib import Path

import pytest

from vehicle_diag.model import Direction
from vehicle_diag.reader import csv_reader

FIXTURES = Path(__file__).parent / "fixtures"


def test_read_sample_csv() -> None:
    frames = list(csv_reader.read(FIXTURES / "sample.csv"))
    assert len(frames) == 3
    assert frames[0].can_id == 0x18DADAF9
    assert frames[0].data == bytes.fromhex("1001")
    assert frames[0].direction == Direction.TX
    assert frames[1].direction == Direction.RX


def test_missing_columns_raises() -> None:
    content = "timestamp,can_id\n1.0,18DADAF9\n"
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        with pytest.raises(ValueError, match="missing required columns"):
            list(csv_reader.read(Path(name)))
    finally:
        os.unlink(name)


def test_unknown_direction_defaults() -> None:
    content = "timestamp,can_id,data,direction\n1.0,18DADAF9,1001,NONE\n"
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        frames = list(csv_reader.read(Path(name)))
        assert frames[0].direction == Direction.UNKNOWN
    finally:
        os.unlink(name)


def test_empty_csv_returns_nothing() -> None:
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        f.write("")
        name = f.name
    try:
        frames = list(csv_reader.read(Path(name)))
        assert frames == []
    finally:
        os.unlink(name)


def test_no_direction_column() -> None:
    content = "timestamp,can_id,data\n1.0,18DADAF9,1001\n"
    with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
        f.write(content)
        name = f.name
    try:
        frames = list(csv_reader.read(Path(name)))
        assert frames[0].direction == Direction.UNKNOWN
    finally:
        os.unlink(name)
