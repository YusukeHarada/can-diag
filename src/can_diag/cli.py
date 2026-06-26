"""CLI entry point for can-diag."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import cast

import click

from can_diag import __version__
from can_diag.filter import FrameFilter
from can_diag.model import Direction
from can_diag.pipeline import run
from can_diag.report import csv_writer
from can_diag.report import html as html_report
from can_diag.stats import AnalysisResult
from can_diag.trace import TraceRow, build_trace_rows


@click.group()
@click.version_option(__version__)
def main() -> None:
    """CAN bus log analyzer with UDS/J1939 decoding."""


@main.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option("--uds/--no-uds", default=True, show_default=True, help="UDSデコードを有効にする")
@click.option(
    "--j1939/--no-j1939", "j1939_flag", default=True, show_default=True,
    help="J1939デコードを有効にする",
)
@click.option("--filter-id", "filter_ids", multiple=True, help="CAN IDフィルタ (hex)")
@click.option("--filter-pgn", "filter_pgns", multiple=True, help="J1939 PGNフィルタ (hex)")
@click.option(
    "--filter-direction", "filter_dir",
    type=click.Choice(["RX", "TX"], case_sensitive=False),
    default=None, help="方向フィルタ (RX / TX)",
)
@click.option("--ts-start", type=float, default=None, help="開始タイムスタンプ [s]")
@click.option("--ts-end", type=float, default=None, help="終了タイムスタンプ [s]")
@click.option(
    "--output-html", "html_path", type=click.Path(path_type=Path), default=None,
    help="HTML統計レポートの出力先",
)
@click.option(
    "--output-csv", "csv_path", type=click.Path(path_type=Path), default=None,
    help="デコード済みCSVの出力先",
)
@click.option("--stats/--no-stats", default=True, show_default=True, help="統計サマリーを表示する")
def analyze(
    input_file: Path,
    uds: bool,
    j1939_flag: bool,
    filter_ids: tuple[str, ...],
    filter_pgns: tuple[str, ...],
    filter_dir: str | None,
    ts_start: float | None,
    ts_end: float | None,
    html_path: Path | None,
    csv_path: Path | None,
    stats: bool,
) -> None:
    """CANログファイルを解析してUDS/J1939デコードと統計を出力する。

    INPUT_FILE: candump (.log) / Vector ASC (.asc) / BLF (.blf) / CSV (.csv)
    """
    filt = _build_filter(filter_ids, filter_pgns, filter_dir, ts_start, ts_end)

    try:
        result, messages, frames = run(input_file, filt, enable_uds=uds, enable_j1939=j1939_flag)
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)

    click.echo(
        f"can-diag {__version__}  |  Input: {input_file.name}"
        f"  |  Frames: {result.total_frames}  |  Duration: {result.duration_s:.3f}s",
        err=True,
    )

    rows = build_trace_rows(frames, enable_uds=uds, enable_j1939=j1939_flag)
    _print_trace(rows)

    if stats:
        _print_stats(result)

    if html_path is not None:
        html_report.render(result, source_file=str(input_file), output_path=html_path)
        click.echo(f"\nHTMLレポート出力: {html_path}", err=True)

    if csv_path is not None:
        csv_writer.write_decoded(messages, csv_path)
        click.echo(f"CSV出力: {csv_path}", err=True)


# ---------------------------------------------------------------------------

def _build_filter(
    filter_ids: tuple[str, ...],
    filter_pgns: tuple[str, ...],
    filter_dir: str | None,
    ts_start: float | None,
    ts_end: float | None,
) -> FrameFilter | None:
    can_ids = frozenset(int(v, 16) for v in filter_ids) if filter_ids else None
    pgns = frozenset(int(v, 16) for v in filter_pgns) if filter_pgns else None
    direction = Direction(filter_dir.upper()) if filter_dir else None
    no_filter = can_ids is None and pgns is None and direction is None
    no_filter = no_filter and ts_start is None and ts_end is None
    if no_filter:
        return None
    return FrameFilter(
        can_ids=can_ids, pgns=pgns, ts_start=ts_start, ts_end=ts_end, direction=direction
    )


_SEP = "─" * 78
_INDENT = f"{'':12}  {'':3}  {'':10}  "


def _print_trace(rows: list[TraceRow]) -> None:
    click.echo(_SEP)
    click.echo(f"{'TIMESTAMP':>12}  {'DIR':3}  {'CAN-ID':10}  {'DECODE'}")
    click.echo(_SEP)

    for row in rows:
        ts_str = f"{row.timestamp:12.6f}"
        dir_str = row.direction.value
        id_str = f"{row.can_id:08X}"

        if row.is_error:
            click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  ERROR  エラーフレーム")
            continue

        # J1939 decode line
        j_decode = row.j1939.summary() if row.j1939 else ""

        # ISO-TP annotation appended to J1939 line
        isotp_ann = _isotp_annotation(row)
        if isotp_ann:
            j_decode = f"{j_decode}  {isotp_ann}" if j_decode else isotp_ann

        # Determine type label
        type_label = "J1939" if row.is_extended else "RAW  "

        hex_str = " ".join(f"{b:02X}" for b in row.raw_data)
        if j_decode:
            click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  {type_label}  {j_decode}  {hex_str}")
        else:
            click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  {type_label}  {hex_str}")

        # UDS decode line (below J1939 line)
        if row.uds is not None:
            click.echo(f"{_INDENT}UDS    {row.uds.summary()}")

    click.echo(_SEP)


def _isotp_annotation(row: TraceRow) -> str:
    if row.pci_label == "SF":
        return "[ISO-TP SF]"
    if row.pci_label == "FF":
        return f"[ISO-TP FF] total_len={row.isotp_total_len}"
    if row.pci_label == "CF":
        return f"[ISO-TP CF] SN={row.isotp_sn}"
    if row.pci_label == "FC":
        return "[ISO-TP FC]"
    return ""


def _print_stats(result: AnalysisResult) -> None:
    load_vals = [s[1] for s in result.busload_samples]
    avg_load = sum(load_vals) / len(load_vals) if load_vals else 0.0
    max_load = max(load_vals) if load_vals else 0.0
    click.echo(
        f"[STATS] Busload: {avg_load:.1f}% avg  |  Max: {max_load:.1f}%  "
        f"|  Errors: {result.error_frames}  |  Frames: {result.total_frames}"
    )
    uds_req = sum(cast(int, r.get("req_count", 0)) for r in result.uds_summary)
    nrc = sum(cast(int, r.get("neg_count", 0)) for r in result.uds_summary)
    if result.uds_summary:
        click.echo(f"[UDS]   リクエスト: {uds_req}  |  NRC検出: {nrc}")
