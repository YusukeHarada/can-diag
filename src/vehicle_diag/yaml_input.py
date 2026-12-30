"""YAML ファイルの読み込みと、書き間違いの確認。誤りはすべて ValueError で通知する。"""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Any, cast

import yaml


class Number(int):
    """YAML に書かれたとおりの文字列も持つ整数。0x の有無を調べるために使う。"""

    text: str


class _Loader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        """同じ項目が 2 回書かれていたらエラーにする（PyYAML は後の方だけを使う）。"""
        seen = set()
        keys = [k for k, _ in node.value if isinstance(k, yaml.ScalarNode) and k.value != "<<"]
        for key_node in keys:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise ValueError(
                    f"{key_node.start_mark.line + 1} 行目: {key_node.value} が 2 回書かれています"
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def _construct_int(loader: _Loader, node: yaml.ScalarNode) -> Number:
    number = Number(loader.construct_yaml_int(node))
    number.text = str(node.value)
    return number


_Loader.add_constructor("tag:yaml.org,2002:int", _construct_int)


def load_yaml(path: Path) -> object:
    with path.open(encoding="utf-8") as f:
        try:
            return yaml.load(f, Loader=_Loader)  # SafeLoader の派生なので安全
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML の書式が誤っています: {exc}") from exc


def check_keys(data: dict[str, object], where: str, known: Collection[str]) -> None:
    for key in data:
        if key not in known:
            raise ValueError(
                f"知らない項目です: {where}{key}（使えるのは {', '.join(sorted(known))}）"
            )


def as_dict(v: object, name: str) -> dict[str, object]:
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ValueError(f"{name} は「項目名: 値」の形で書いてください: {v}")
    return cast(dict[str, object], v)


def as_list(v: object, name: str) -> list[object]:
    if v is None:
        return []
    if not isinstance(v, list):
        raise ValueError(f"{name} は [ ] か「- 」の一覧で書いてください: {v}")
    return cast(list[object], v)


def as_int(v: object, name: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool):
        raise ValueError(f"{name} は数値で書いてください（16 進数は 0x を付ける）: {v}")
    return v


def as_hex(v: object, name: str) -> int:
    """0x のない数字は、10 進数か 16 進数か見分けられないため受け付けない。"""
    if not isinstance(v, Number) or not v.text.lower().startswith("0x"):
        raise ValueError(f"{name} は 0x を付けた 16 進数で書いてください（例: 0x{as_text(v)}）")
    return int(v)


def as_text(v: object) -> str:
    return v.text if isinstance(v, Number) else str(v)
