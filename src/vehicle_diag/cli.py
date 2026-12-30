"""CLI entry point for vehicle-diag."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import cast

import click

from vehicle_diag import __version__
from vehicle_diag.addressing import response_filter
from vehicle_diag.bus import open_bus
from vehicle_diag.cli_diag import diag, simulate
from vehicle_diag.config import VehicleDiagConfig, load_config
from vehicle_diag.filter import FrameFilter
from vehicle_diag.live import can_msg_to_frame, receive_loop
from vehicle_diag.log_writer import SUPPORTED_SUFFIXES, open_log_writer
from vehicle_diag.model import CanFrame, Direction
from vehicle_diag.pipeline import run
from vehicle_diag.replay import compute_delays, replay_frames
from vehicle_diag.report import csv_writer
from vehicle_diag.report import html as html_report
from vehicle_diag.send_list import run_send_list
from vehicle_diag.sender import build_j1939_can_id, recv_isotp_response, send_isotp, send_raw_frame
from vehicle_diag.stats import AnalysisResult
from vehicle_diag.trace import TraceRow, build_payload_row, build_trace_rows


@click.group()
@click.version_option(__version__)
def main() -> None:
    """車載通信の解析・診断ツール (CAN / J1939 / UDS / DoIP)。"""


main.add_command(diag)
main.add_command(simulate)


# ---------------------------------------------------------------------------
# analyze command
# ---------------------------------------------------------------------------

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
        f"vehicle-diag {__version__}  |  Input: {input_file.name}"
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
# live command
# ---------------------------------------------------------------------------

@main.command()
@click.option(
    "--config", "config_path",
    type=click.Path(exists=True, path_type=Path),
    default=None, help="設定ファイル (YAML)",
)
@click.option("--interface", default=None, help="CANインターフェース (virtual/pcan/kvaser)")
@click.option("--channel", default=None, help="チャンネル (例: 0, PCAN_USBBUS1)")
@click.option("--bitrate", type=int, default=None, help="ビットレート [bps]")
@click.option("--uds/--no-uds", "uds_flag", default=None, help="UDSデコードを有効にする")
@click.option("--j1939/--no-j1939", "j1939_flag", default=None, help="J1939デコードを有効にする")
@click.option("--filter-id", "filter_ids", multiple=True, help="CAN IDフィルタ (hex)")
@click.option(
    "--filter-direction", "filter_dir",
    type=click.Choice(["RX", "TX"], case_sensitive=False),
    default=None, help="方向フィルタ (RX / TX)",
)
@click.option(
    "--log-file", "log_file",
    type=click.Path(path_type=Path),
    default=None,
    help=f"受信ログの保存先ファイル (対応拡張子: {', '.join(SUPPORTED_SUFFIXES)})",
)
def live(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    uds_flag: bool | None,
    j1939_flag: bool | None,
    filter_ids: tuple[str, ...],
    filter_dir: str | None,
    log_file: Path | None,
) -> None:
    """リアルタイムでCANフレームを受信してデコード表示する。"""
    cfg = load_config(config_path) if config_path else VehicleDiagConfig()

    # CLI オプションで設定を上書き
    if interface is not None:
        cfg.bus.interface = interface
    if channel is not None:
        cfg.bus.channel = channel
    if bitrate is not None:
        cfg.bus.bitrate = bitrate
    if uds_flag is not None:
        cfg.decode.uds = uds_flag
    if j1939_flag is not None:
        cfg.decode.j1939 = j1939_flag

    # フィルタ: CLI オプション優先、なければ設定ファイルの値を使用
    merged_ids = filter_ids if filter_ids else tuple(cfg.filters.ids)
    merged_dir = filter_dir or cfg.filters.direction
    filt = _build_filter(merged_ids, (), merged_dir, None, None)

    click.echo(
        f"vehicle-diag {__version__}  |  interface={cfg.bus.interface}"
        f"  channel={cfg.bus.channel}  bitrate={cfg.bus.bitrate}",
        err=True,
    )
    if log_file is not None:
        click.echo(f"ログ保存先: {log_file}", err=True)
    click.echo("Ctrl+C で停止", err=True)
    _print_trace_header()

    stop_event = threading.Event()

    try:
        log_writer = open_log_writer(log_file, interface=cfg.bus.interface) if log_file else None
    except ValueError as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)

    def on_frame(frame: CanFrame) -> None:
        if filt is not None and not filt.match(frame):
            return
        if log_writer is not None:
            log_writer.write(frame)
        rows = build_trace_rows([frame], enable_uds=cfg.decode.uds, enable_j1939=cfg.decode.j1939)
        for row in rows:
            _print_trace_row(row)

    try:
        with open_bus(cfg.bus.interface, cfg.bus.channel, cfg.bus.bitrate) as bus:
            receive_loop(bus, on_frame, stop_event)
    except KeyboardInterrupt:
        stop_event.set()
        click.echo("\n停止しました", err=True)
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)
    finally:
        if log_writer is not None:
            log_writer.close()


# ---------------------------------------------------------------------------
# replay command
# ---------------------------------------------------------------------------

@main.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--config", "config_path",
    type=click.Path(exists=True, path_type=Path),
    default=None, help="設定ファイル (YAML)",
)
@click.option("--interface", default=None, help="CANインターフェース")
@click.option("--channel", default=None, help="チャンネル")
@click.option("--bitrate", type=int, default=None, help="ビットレート [bps]")
@click.option("--speed", type=float, default=1.0, show_default=True,
              help="再生速度倍率 (例: 2.0 = 2倍速)")
@click.option("--filter-id", "filter_ids", multiple=True, help="送信する CAN ID フィルタ (hex)")
@click.option("--uds/--no-uds", "uds_flag", default=True, help="UDSデコード表示")
@click.option("--j1939/--no-j1939", "j1939_flag", default=True, help="J1939デコード表示")
def replay(
    input_file: Path,
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    speed: float,
    filter_ids: tuple[str, ...],
    uds_flag: bool,
    j1939_flag: bool,
) -> None:
    """CANログファイルをタイムスタンプ順に再生して送信する。"""
    cfg = load_config(config_path) if config_path else VehicleDiagConfig()
    if interface is not None:
        cfg.bus.interface = interface
    if channel is not None:
        cfg.bus.channel = channel
    if bitrate is not None:
        cfg.bus.bitrate = bitrate

    filt = _build_filter(filter_ids, (), None, None, None)

    try:
        _, _, frames = run(input_file, filt, enable_uds=False, enable_j1939=False)
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)

    if not frames:
        click.echo("送信するフレームがありません", err=True)
        return

    delays = compute_delays(frames)
    click.echo(
        f"vehicle-diag {__version__}  |  Replay: {input_file.name}"
        f"  |  Frames: {len(frames)}  |  Speed: {speed}x",
        err=True,
    )
    click.echo("Ctrl+C で停止", err=True)
    _print_trace_header()

    stop_event = threading.Event()

    def on_send(frame: CanFrame) -> None:
        rows = build_trace_rows(
            [frame], enable_uds=uds_flag, enable_j1939=j1939_flag,
        )
        for row in rows:
            _print_trace_row(row)

    try:
        with open_bus(cfg.bus.interface, cfg.bus.channel, cfg.bus.bitrate) as bus:
            replay_frames(bus, frames, delays, speed=speed, on_send=on_send,
                          stop_event=stop_event)
    except KeyboardInterrupt:
        stop_event.set()
        click.echo("\n停止しました", err=True)
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)

    click.echo(f"\n再生完了: {len(frames)} フレーム送信", err=True)


# ---------------------------------------------------------------------------
# send command group
# ---------------------------------------------------------------------------

@main.group()
def send() -> None:
    """CANフレームを送信する (raw / uds / j1939)。"""


def _send_bus_options(f: click.decorators.FC) -> click.decorators.FC:
    """send サブコマンド共通のバス接続オプションを付与するデコレータ。"""
    f = click.option(
        "--config", "config_path",
        type=click.Path(exists=True, path_type=Path),
        default=None, help="設定ファイル (YAML)",
    )(f)
    f = click.option("--interface", default=None, help="CANインターフェース")(f)
    f = click.option("--channel", default=None, help="チャンネル")(f)
    f = click.option("--bitrate", type=int, default=None, help="ビットレート [bps]")(f)
    return f


def _resolve_bus_cfg(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
) -> VehicleDiagConfig:
    cfg = load_config(config_path) if config_path else VehicleDiagConfig()
    if interface is not None:
        cfg.bus.interface = interface
    if channel is not None:
        cfg.bus.channel = channel
    if bitrate is not None:
        cfg.bus.bitrate = bitrate
    return cfg


@send.command(name="raw")
@_send_bus_options
@click.option("--id", "can_id_hex", required=True, help="CAN ID (hex, 例: 18FF0001)")
@click.option("--standard", is_flag=True, default=False, help="11-bit 標準フレームとして送信")
@click.argument("data_hex", nargs=-1, required=True)
def send_raw(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    can_id_hex: str,
    standard: bool,
    data_hex: tuple[str, ...],
) -> None:
    """生の CAN フレームを送信する。DATA: 送信バイト列 (hex, 例: 01 02 03)"""
    cfg = _resolve_bus_cfg(config_path, interface, channel, bitrate)
    can_id = int(can_id_hex, 16)
    data = bytes(int(b, 16) for b in data_hex)
    try:
        with open_bus(cfg.bus.interface, cfg.bus.channel, cfg.bus.bitrate) as bus:
            send_raw_frame(bus, can_id, data, is_extended=not standard)
        hex_str = " ".join(f"{b:02X}" for b in data)
        click.echo(f"送信: {can_id:08X}  {hex_str}")
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)


@send.command(name="uds")
@_send_bus_options
@click.option("--id", "can_id_hex", required=True, help="送信先 CAN ID (hex)")
@click.option("--response-id", "response_id_hex", default=None,
              help="応答の CAN ID (hex)。省略時は --id が 18DA/18DB 形式なら自動で決定")
@click.option("--timeout", "timeout_s", type=float, default=2.0, show_default=True,
              help="応答待ちタイムアウト [s]")
@click.argument("data_hex", nargs=-1, required=True)
def send_uds(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    can_id_hex: str,
    response_id_hex: str | None,
    timeout_s: float,
    data_hex: tuple[str, ...],
) -> None:
    """UDS リクエストを ISO-TP で送信し、応答を受信してデコード表示する。

    DATA: UDS ペイロードバイト列 (hex, 例: 22 F1 90)
    """
    cfg = _resolve_bus_cfg(config_path, interface, channel, bitrate)
    can_id = int(can_id_hex, 16)
    response_id = int(response_id_hex, 16) if response_id_hex is not None else None
    if response_filter(can_id, response_id) is None:
        click.echo(
            "警告: 応答の CAN ID を決定できないため、すべてのフレームを応答候補とします。"
            "--response-id で指定してください。",
            err=True,
        )
    data = bytes(int(b, 16) for b in data_hex)
    hex_str = " ".join(f"{b:02X}" for b in data)
    try:
        with open_bus(cfg.bus.interface, cfg.bus.channel, cfg.bus.bitrate) as bus:
            send_isotp(bus, can_id, data, response_id=response_id)
            click.echo(f"送信: {can_id:08X}  {hex_str}")
            msg = recv_isotp_response(
                bus, fc_can_id=can_id, timeout=timeout_s, response_id=response_id
            )
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)

    if msg is None:
        click.echo(f"タイムアウト ({timeout_s}s): 応答なし", err=True)
        return

    row = build_payload_row(
        can_msg_to_frame(msg), enable_uds=cfg.decode.uds, enable_j1939=cfg.decode.j1939
    )
    _print_trace([row])


@send.command(name="j1939")
@_send_bus_options
@click.option("--pgn", "pgn_hex", required=True, help="PGN (hex, 例: F004)")
@click.option("--sa", "sa_hex", required=True, help="Source Address (hex, 例: F9)")
@click.option("--da", "da_hex", required=True, help="Destination Address (hex, 例: DA)")
@click.option("--priority", type=int, default=6, show_default=True, help="優先度 (0-7)")
@click.argument("data_hex", nargs=-1, required=True)
def send_j1939(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    pgn_hex: str,
    sa_hex: str,
    da_hex: str,
    priority: int,
    data_hex: tuple[str, ...],
) -> None:
    """J1939 フレームを送信する (PGN/SA/DA から CAN ID を自動計算)。DATA: 送信バイト列 (hex)"""
    cfg = _resolve_bus_cfg(config_path, interface, channel, bitrate)
    pgn = int(pgn_hex, 16)
    sa = int(sa_hex, 16)
    da = int(da_hex, 16)
    data = bytes(int(b, 16) for b in data_hex)

    # J1939 PDU1 (DA 指定): PGN の PS バイトを DA で置き換える
    pf = (pgn >> 8) & 0xFF
    if pf < 0xF0:
        pgn = (pgn & 0x3FF00) | da

    can_id = build_j1939_can_id(priority, pgn, sa)
    hex_str = " ".join(f"{b:02X}" for b in data)
    try:
        with open_bus(cfg.bus.interface, cfg.bus.channel, cfg.bus.bitrate) as bus:
            send_raw_frame(bus, can_id, data)
        click.echo(f"送信: {can_id:08X}  {hex_str}  (PGN={pgn:04X} SA={sa:02X} DA={da:02X})")
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)


@send.command(name="list")
@_send_bus_options
@click.option("--uds/--no-uds", "uds_flag", default=True, help="UDS デコード表示")
@click.option("--j1939/--no-j1939", "j1939_flag", default=True, help="J1939 デコード表示")
def send_list(
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    uds_flag: bool,
    j1939_flag: bool,
) -> None:
    """設定ファイルのメッセージ一覧から選択して送信する対話モード。"""
    cfg = _resolve_bus_cfg(config_path, interface, channel, bitrate)

    if not cfg.messages:
        click.echo("メッセージが設定されていません。--config でYAMLファイルを指定してください。",
                   err=True)
        sys.exit(1)

    click.echo(
        f"vehicle-diag {__version__}  |  Send List"
        f"  |  interface={cfg.bus.interface}"
        f"  channel={cfg.bus.channel}  bitrate={cfg.bus.bitrate}",
        err=True,
    )
    click.echo("受信ログ表示中... Ctrl+C で停止", err=True)

    stop_event = threading.Event()

    def on_frame(frame: CanFrame) -> None:
        rows = build_trace_rows([frame], enable_uds=uds_flag, enable_j1939=j1939_flag)
        for row in rows:
            _print_trace_row(row)

    try:
        with open_bus(cfg.bus.interface, cfg.bus.channel, cfg.bus.bitrate) as bus:
            recv_thread = threading.Thread(
                target=receive_loop, args=(bus, on_frame, stop_event), daemon=True
            )
            recv_thread.start()
            run_send_list(bus, cfg.messages, on_print=click.echo, stop_event=stop_event)
    except KeyboardInterrupt:
        stop_event.set()
        click.echo("\n停止しました", err=True)
    except Exception as exc:
        click.echo(f"エラー: {exc}", err=True)
        sys.exit(1)
    finally:
        stop_event.set()

    click.echo("終了しました", err=True)


# ---------------------------------------------------------------------------
# shared helpers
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


def _print_trace_header() -> None:
    click.echo(_SEP)
    click.echo(f"{'TIMESTAMP':>12}  {'DIR':3}  {'CAN-ID':10}  {'DECODE'}")
    click.echo(_SEP)


def _print_trace(rows: list[TraceRow]) -> None:
    _print_trace_header()
    for row in rows:
        _print_trace_row(row)
    click.echo(_SEP)


def _print_trace_row(row: TraceRow) -> None:
    ts_str = f"{row.timestamp:12.6f}"
    dir_str = row.direction.value
    id_str = f"{row.can_id:08X}"

    if row.is_error:
        click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  ERROR  エラーフレーム")
        return

    j_decode = row.j1939.summary() if row.j1939 else ""
    isotp_ann = _isotp_annotation(row)
    if isotp_ann:
        j_decode = f"{j_decode}  {isotp_ann}" if j_decode else isotp_ann

    type_label = "J1939" if row.is_extended else "RAW  "
    hex_str = " ".join(f"{b:02X}" for b in row.raw_data)
    if j_decode:
        click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  {type_label}  {j_decode}  {hex_str}")
    else:
        click.echo(f"{ts_str}  {dir_str:3}  {id_str:10}  {type_label}  {hex_str}")

    if row.uds is not None:
        click.echo(f"{_INDENT}UDS    {row.uds.summary()}")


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


# ---------------------------------------------------------------------------
# gui command
# ---------------------------------------------------------------------------

@main.command()
def gui() -> None:  # pragma: no cover
    """PySide6 GUI を起動する。リポジトリ内で pip install ".[gui]" が必要。"""
    try:
        from vehicle_diag.gui.app import run_gui
    except ImportError:
        click.echo(
            'エラー: GUI には PySide6 が必要です。'
            '  リポジトリ内で pip install ".[gui]" を実行してください。',
            err=True,
        )
        sys.exit(1)
    run_gui()
