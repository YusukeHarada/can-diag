"""CSV に書いた UDS リクエストの一括実行。"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vehicle_diag.uds.definitions import DID_SIDS
from vehicle_diag.uds.service import DiagnosticService
from vehicle_diag.uds.services import ReadDataResult, check_request

INPUT_FIELDS = ("service_id", "did", "payload_hex")
OUTPUT_FIELDS = ("line", "request_hex", "status", "response_hex", "nrc", "message")

Status = Literal["positive", "negative", "suppressed", "error"]


@dataclass(frozen=True)
class BatchRequest:
    line: int  # CSV の行番号（ヘッダが 1）
    payload: bytes


@dataclass(frozen=True)
class BatchResult:
    """status: positive=肯定応答 negative=否定応答 suppressed=応答抑制 error=通信エラー等"""

    request: BatchRequest
    status: Status
    response: bytes = b""
    nrc: int | None = None
    message: str = ""

    def to_row(self) -> dict[str, str]:
        return {
            "line": str(self.request.line),
            "request_hex": self.request.payload.hex(" ").upper(),
            "status": self.status,
            "response_hex": self.response.hex(" ").upper(),
            "nrc": "" if self.nrc is None else f"0x{self.nrc:02X}",
            "message": self.message,
        }


def read_requests(path: Path, *, check: bool = True) -> list[BatchRequest]:
    """CSV を読む。誤りがあれば、すべての行の誤りをまとめて ValueError で通知する。

    check=False なら、サービスごとの内容の確認 (check_request) を省く。
    """
    requests: list[BatchRequest] = []
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8-sig") as f:  # Excel は BOM を付ける
        reader = csv.DictReader(f)
        missing = [name for name in INPUT_FIELDS if name not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV に列がありません: {', '.join(missing)}")
        for row in reader:
            try:
                if None in row:
                    raise ValueError("列が多すぎます")
                payload = _payload(row)
                if check:
                    check_request(payload)
                requests.append(BatchRequest(reader.line_num, payload))
            except ValueError as exc:
                errors.append(f"{reader.line_num} 行目: {exc}")
    if errors:
        raise ValueError("CSV に誤りがあります\n  " + "\n  ".join(errors))
    if not requests:
        raise ValueError("CSV にリクエストがありません")
    return requests


def _payload(row: dict[str, str | None]) -> bytes:
    sid = _hex_int(row, "service_id", 0xFF)
    if sid is None:
        raise ValueError("service_id が空です")
    did = _hex_int(row, "did", 0xFFFF)
    if did is not None and sid not in DID_SIDS:
        raise ValueError(f"SID 0x{sid:02X} に did は指定できません。payload_hex に書いてください")
    text = (row["payload_hex"] or "").replace("_", "")
    try:
        data = bytes.fromhex(text)
    except ValueError:
        raise ValueError(f"payload_hex は 16 進数のバイト列で指定してください: {text}") from None
    return bytes([sid]) + (b"" if did is None else did.to_bytes(2, "big")) + data


def _hex_int(row: dict[str, str | None], field: str, maximum: int) -> int | None:
    text = (row[field] or "").strip()
    if not text:
        return None
    try:
        value = int(text, 16)
    except ValueError:
        raise ValueError(f"{field} は 16 進数で指定してください: {text}") from None
    if not 0 <= value <= maximum:
        raise ValueError(f"{field} が範囲外です: {text}")
    return value


def run_batch(
    service: DiagnosticService, requests: Iterable[BatchRequest], *, stop_on_error: bool = False
) -> Iterator[BatchResult]:
    """順に実行し、1 件ごとに結果を返す。

    否定応答とタイムアウトでは次へ進む（stop_on_error なら止める）。
    接続が切れた場合は、続けても成功しないため常に止める。
    """
    for request in requests:
        disconnected = False
        try:
            response = service.request(request.payload)
        except (TimeoutError, ValueError) as exc:
            result = BatchResult(request, "error", message=str(exc))
        except OSError as exc:
            disconnected = True
            result = BatchResult(request, "error", message=str(exc))
        else:
            if response.nrc is not None:
                result = BatchResult(
                    request, "negative", response.raw, response.nrc, response.nrc_name
                )
            else:
                result = BatchResult(
                    request,
                    "positive" if response.raw else "suppressed",
                    response.raw,
                    message=response.text if isinstance(response, ReadDataResult) else "",
                )
        yield result
        if disconnected or (stop_on_error and result.status in ("negative", "error")):
            return
