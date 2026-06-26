"""CLI entry point for can-diag."""

from __future__ import annotations

import sys
from pathlib import Path

import click

from can_diag import __version__
from can_diag.decoder import j1939 as j1939_dec
from can_diag.decoder import uds as uds_dec
from can_diag.filter import FrameFilter
from can_diag.model import IsoTpMessage
from can_diag.pipeline import run
from can_diag.report import csv_writer
from can_diag.report import html as html_report
from can_diag.stats import AnalysisResult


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
    ts_start: float | None,
    ts_end: float | None,
    html_path: Path | None,
    csv_path: Path | None,
    stats: bool,
) -> None:
    """CANログファイルを解析してUDS/J1939デコードと統計を出力する。

    INPUT_FILE: candump (.log) / Vector ASC (.asc) / BLF (.blf) / CSV (.csv)
    """
    filt = _build_filter(filter_ids, filter_pgns, ts_start, ts_end)

    click.echo(
        f"can-diag {__version__}  |  Input: {input_file.name}",
        err=True,
    )

    try:
        result, messages = run(input_file, filt, enable_uds=uds, enable_j1939=j1939_flag)
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)

    _print_trace(messages, uds=uds, j1939=j1939_flag)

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
    ts_start: float | None,
    ts_end: float | None,
) -> FrameFilter | None:
    can_ids = frozenset(int(v, 16) for v in filter_ids) if filter_ids else None
    pgns = frozenset(int(v, 16) for v in filter_pgns) if filter_pgns else None
    if can_ids is None and pgns is None and ts_start is None and ts_end is None:
        return None
    return FrameFilter(can_ids=can_ids, pgns=pgns, ts_start=ts_start, ts_end=ts_end)


_SEP = "─" * 78


def _print_trace(messages: list[IsoTpMessage], *, uds: bool, j1939: bool) -> None:
    click.echo(_SEP)
    click.echo(f"{'TIMESTAMP':>12}  {'DIR':3}  {'SRC-ID':10}  {'DECODE'}")
    click.echo(_SEP)
    for msg in messages:
        ts_str = f"{msg.timestamp:12.6f}"
        dir_str = msg.direction.value
        id_str = f"{msg.src_id:08X}"

        j_line = ""
        if j1939:
            j = j1939_dec.decode_can_id(msg.src_id)
            j_line = j.summary()

        u_line = ""
        if uds:
            decoded = uds_dec.decode(msg.payload)
            if decoded is not None:
                u_line = decoded.summary()

        if j_line:
            click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  J1939  {j_line}")
        if u_line:
            click.echo(f"{'':12}  {'':3}  {'':10}  UDS    {u_line}")
        if not j_line and not u_line:
            hex_str = " ".join(f"{b:02X}" for b in msg.payload)
            click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  RAW    {hex_str}")
    click.echo(_SEP)


def _print_stats(result: AnalysisResult) -> None:
    load_vals = [s[1] for s in result.busload_samples]
    avg_load = sum(load_vals) / len(load_vals) if load_vals else 0.0
    max_load = max(load_vals) if load_vals else 0.0
    click.echo(
        f"[STATS] Busload: {avg_load:.1f}% avg  |  Max: {max_load:.1f}%  "
        f"|  Errors: {result.error_frames}  |  Frames: {result.total_frames}"
    )
    from typing import cast as _cast
    uds_req = sum(_cast(int, r.get("req_count", 0)) for r in result.uds_summary)
    nrc = sum(_cast(int, r.get("neg_count", 0)) for r in result.uds_summary)
    if result.uds_summary:
        click.echo(f"[UDS]   リクエスト: {uds_req}  |  NRC検出: {nrc}")
