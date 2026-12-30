"""DID の値の表示と DID 定義ファイルのテスト。"""

import re
from pathlib import Path

import pytest

from vehicle_diag.uds.did import DidTable, describe_data, load_did_file, printable_text

EXAMPLE = Path("examples/dids.yaml")


def load(tmp_path: Path, content: str) -> DidTable:
    path = tmp_path / "dids.yaml"
    path.write_text(content, encoding="utf-8")
    return load_did_file(path)


@pytest.mark.parametrize(("data", "expected"), [
    (b"ABC123", '"ABC123"'),
    (b"ABC\x00\x00", '"ABC"'),
    (b"AB", ""),
    (b"\x00\x00\x00", ""),
    (b"ABC\x01", ""),
    (b"\xe3\x81\x82", ""),
])
def test_printable_text(data: bytes, expected: str) -> None:
    assert printable_text(data) == expected


@pytest.mark.parametrize(("did", "data", "expected"), [
    (0xF190, "53494D56494E30303030303030303031 31", 'VIN="SIMVIN00000000011"'),
    (0xF405, "5A", "冷却水温=50 ℃"),
    (0xF405, "00", "冷却水温=-40 ℃"),
    (0xF40C, "0C81", "エンジン回転数=800.25 rpm"),
    (0xF186, "03", "セッション=3 (extended)"),
    (0xF186, "7F", "セッション=127 (定義なし)"),
    (0x0100, "04D2 FFF6 01", "電圧=12.34 V  電流=-1.0 A  リレー=1 (ON)"),
    (0x0100, "04D2", "(定義と長さが違うため換算できません: 定義=5 実際=2 バイト)"),
    (0xF405, "5A00", "(定義と長さが違うため換算できません: 定義=1 実際=2 バイト)"),
    (0xF18C, "01 02", "ECU シリアル番号=(文字ではない値) 01 02"),
    (0x1234, "41424344", '"ABCD"'),
])
def test_example_definitions(did: int, data: str, expected: str) -> None:
    assert describe_data(did, bytes.fromhex(data), load_did_file(EXAMPLE)) == expected


def test_little_endian_and_hex(tmp_path: Path) -> None:
    table = load(tmp_path, "0x1: [{name: A, type: int16le}, {name: B, type: hex}]")
    assert describe_data(1, b"\xfe\xff\x0a\x0b", table) == "A=-2  B=0A 0B"
    assert describe_data(1, b"\xfe\xff", table) == "A=-2  B="


@pytest.mark.parametrize(("content", "message"), [
    ("", "DID が 1 つも書かれていません"),
    ("1000: {name: A, type: uint8}", "例: 0x1000"),
    ("F190: {name: A, type: uint8}", "例: 0xF190"),
    ("0x10000: {name: A, type: uint8}", "0xFFFF 以下"),
    ("0x1: []", "DID 0x0001: 項目がありません"),
    ("0x1: {type: uint8}", "name がありません"),
    ("0x1: {name: A, type: uint7}", "type は uint8"),
    ("0x1: {name: A, type: uint8, unti: V}", "知らない項目です: DID 0x0001: unti"),
    ("0x1: {name: A, type: uint8, length: 1}", "uint8 に length は指定できません"),
    ("0x1: {name: A, type: ascii, length: 0}", "1 以上"),
    ("0x1: {name: A, type: ascii, unit: V}", "ascii に unit は指定できません"),
    ("0x1: [{name: A, type: hex}, {name: B, type: uint8}]", "最後の項目だけ"),
    ("0x1: {name: A, type: uint8, scale: x}", "scale は数値"),
    ("0x1: {name: A, type: uint8, values: {0: OFF}}", "引用符"),
    ("0x1: {name: A, type: uint8, scale: 2, values: {0: a}}", "同時に指定できません"),
    ("0x1: {name: A, type: uint8}\n0x0001: {name: B, type: uint8}",
     "2 行目: 0x0001 が 2 回書かれています"),
])
def test_mistakes_are_reported(tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)) as info:
        load(tmp_path, content)
    assert "dids.yaml" in str(info.value)
