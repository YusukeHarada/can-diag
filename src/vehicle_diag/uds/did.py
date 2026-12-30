"""DID の値を読める形にする: 文字列としての表示と、DID 定義ファイルによる換算。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from vehicle_diag.yaml_input import (
    as_dict,
    as_hex,
    as_int,
    as_text,
    check_keys,
    load_yaml,
)

_FIELD_KEYS = ("name", "type", "length", "scale", "offset", "unit", "values")
_INT_TYPE = re.compile(r"(u?)int(8|16|24|32)(le)?")
_MIN_TEXT_LENGTH = 3  # これより短いと、数値がたまたま文字に見えることが多い


@dataclass(frozen=True)
class DidField:
    """DID のデータの中の 1 項目。"""

    name: str
    type: str                  # uint8 / int16 / uint16le など、または ascii / hex
    length: int | None         # バイト数。None は残りすべて（ascii / hex だけ）
    scale: Decimal = Decimal(1)
    offset: Decimal = Decimal(0)
    unit: str = ""
    values: dict[int, str] = field(default_factory=dict)

    def format(self, data: bytes) -> str:
        return f"{self.name}={self._value(data)}"

    def _value(self, data: bytes) -> str:
        if self.type == "hex":
            return data.hex(" ").upper()
        if self.type == "ascii":
            return printable_text(data, min_length=0) or f"(文字ではない値) {data.hex(' ').upper()}"
        raw = int.from_bytes(
            data,
            "little" if self.type.endswith("le") else "big",
            signed=not self.type.startswith("u"),
        )
        if self.values:
            return f"{raw} ({self.values.get(raw, '定義なし')})"
        return f"{raw * self.scale + self.offset:f} {self.unit}".rstrip()


DidTable = dict[int, tuple[DidField, ...]]


def printable_text(data: bytes, min_length: int = _MIN_TEXT_LENGTH) -> str:
    """すべて ASCII の文字なら "..." の形で返す。末尾の 00 は除く。文字でなければ空文字列。"""
    body = data.rstrip(b"\x00")
    if len(body) < min_length or not all(0x20 <= b <= 0x7E for b in body):
        return ""
    return f'"{body.decode("ascii")}"'


def describe_data(did: int, data: bytes, table: DidTable) -> str:
    """値の説明。定義がなく、文字にも見えなければ空文字列。"""
    fields = table.get(did)
    if fields is None:
        return printable_text(data)
    fixed = sum(f.length for f in fields if f.length is not None)
    open_ended = fields[-1].length is None
    if len(data) < fixed or (len(data) > fixed and not open_ended):
        return f"(定義と長さが違うため換算できません: 定義={fixed} 実際={len(data)} バイト)"
    parts = []
    for f in fields:
        end = len(data) if f.length is None else f.length
        parts.append(f.format(data[:end]))
        data = data[end:]
    return "  ".join(parts)


def load_did_file(path: Path) -> DidTable:
    """DID 定義ファイル (YAML) を読む。

    Raises:
        ValueError: 書き間違いがある場合
    """
    try:
        raw = as_dict(load_yaml(path), "DID 定義ファイル")
        if not raw:
            raise ValueError("DID が 1 つも書かれていません")
        return dict(_parse_did(key, value) for key, value in raw.items())
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _parse_did(key: object, value: object) -> tuple[int, tuple[DidField, ...]]:
    did = as_hex(key, "DID")
    if did > 0xFFFF:
        raise ValueError(f"DID は 0xFFFF 以下で書いてください: {as_text(key)}")
    items = value if isinstance(value, list) else [value]
    where = f"DID 0x{did:04X}"
    fields = tuple(_parse_field(item, where) for item in items)
    if not fields:
        raise ValueError(f"{where}: 項目がありません")
    if any(f.length is None for f in fields[:-1]):
        raise ValueError(f"{where}: length を省略できるのは、最後の項目だけです")
    return did, fields


def _parse_field(value: object, where: str) -> DidField:
    data = as_dict(value, where)
    check_keys(data, f"{where}: ", _FIELD_KEYS)
    name = _label(data.get("name"), f"{where}: name")
    type_ = str(data.get("type"))
    length = data.get("length")
    number = _INT_TYPE.fullmatch(type_)
    if number is None:
        if type_ not in ("ascii", "hex"):
            raise ValueError(
                f"{where}: type は uint8 / uint16 / uint24 / uint32 / int8 / int16 / int24 / int32"
                f"（下位バイトが先なら uint16le など）/ ascii / hex から選んでください: {type_}"
            )
        extra = [key for key in ("scale", "offset", "unit", "values") if key in data]
        if extra:
            raise ValueError(f"{where}: {type_} に {', '.join(extra)} は指定できません")
        if length is not None and as_int(length, f"{where}: length") < 1:
            raise ValueError(f"{where}: length は 1 以上で書いてください")
        return DidField(name, type_, None if length is None else as_int(length, where))
    if length is not None:
        raise ValueError(f"{where}: {type_} に length は指定できません")
    values = {
        as_int(raw, f"{where}: values"): _label(text, f"{where}: values")
        for raw, text in as_dict(data.get("values"), f"{where}: values").items()
    }
    if values and any(key in data for key in ("scale", "offset", "unit")):
        raise ValueError(f"{where}: values と scale / offset / unit は同時に指定できません")
    return DidField(
        name,
        type_,
        int(number[2]) // 8,
        scale=_decimal(data.get("scale", 1), f"{where}: scale"),
        offset=_decimal(data.get("offset", 0), f"{where}: offset"),
        unit=_label(data.get("unit", ""), f"{where}: unit"),
        values=values,
    )


def _label(value: object, name: str) -> str:
    if value is None:
        raise ValueError(f"{name} がありません")
    if isinstance(value, bool):  # YAML では ON / OFF / Yes / No が真偽値になる
        raise ValueError(f'{name} の ON / OFF / Yes / No は "ON" のように引用符で囲んでください')
    return as_text(value)


def _decimal(value: object, name: str) -> Decimal:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{name} は数値で書いてください: {value}")
    return Decimal(repr(value) if isinstance(value, float) else int(value))
