"""diag / simulate コマンド: DoIP / CAN での ECU 診断とシミュレータ。"""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import can
import click

from vehicle_diag.bus import open_bus
from vehicle_diag.cli_common import (
    BusOptions,
    bus_options,
    override_bus_config,
    read_config,
    resolve_bus_config,
)
from vehicle_diag.hints import explain
from vehicle_diag.simulator import CanSimulator, DoIPSimulator
from vehicle_diag.transport import Transport
from vehicle_diag.transport.can import CanTransport
from vehicle_diag.transport.doip import (
    DEFAULT_PORT,
    DEFAULT_SOURCE_ADDRESS,
    DEFAULT_TARGET_ADDRESS,
    DoIPTransport,
)
from vehicle_diag.uds.batch import (
    Status,
    check_output,
    read_requests,
    result_writer,
    run_batch,
    summarize,
)
from vehicle_diag.uds.did import DidTable, load_did_file
from vehicle_diag.uds.log import UdsLogger
from vehicle_diag.uds.service import DEFAULT_TIMEOUT, DiagnosticService
from vehicle_diag.uds.services import RESET_TYPES, ROUTINE_TYPES, SESSION_TYPES, ServiceResult

EXIT_ERROR = 1  # 接続エラー・タイムアウト・値の誤り
EXIT_NEGATIVE_RESPONSE = 2  # ECU が否定応答を返した


class _BadValue(click.BadParameter):
    """値の誤り。click 既定の終了コード 2 は否定応答と区別できないため 1 にする。"""

    exit_code = EXIT_ERROR


def hex_int(value: str) -> int:
    try:
        return int(value, 16)
    except ValueError:
        raise _BadValue(f"16進数で指定してください: {value}") from None


def hex_bytes(value: str) -> bytes:
    try:
        return bytes.fromhex(value)
    except ValueError:
        raise _BadValue(f"16進数のバイト列で指定してください: {value}") from None


def _named_int(names: dict[str, int]) -> Callable[[str], int]:
    """名前か 16 進数で指定する値。"""

    def convert(value: str) -> int:
        if value.lower() in names:
            return names[value.lower()]
        try:
            return int(value, 16)
        except ValueError:
            raise _BadValue(f"{' / '.join(names)} か 16進数で指定してください: {value}") from None

    return convert


@dataclass
class _Connection:
    create_transport: Callable[[], Transport]
    timeout: float
    log_file: Path | None
    did_table: DidTable

    @contextmanager
    def connect(self, label: str) -> Iterator[DiagnosticService]:
        """接続する。with の中で起きたエラーは、表示して終了する。"""
        logger: UdsLogger | None = None
        try:
            logger = UdsLogger(self.log_file) if self.log_file is not None else None
            with self.create_transport() as transport:
                yield DiagnosticService(
                    transport, logger=logger, timeout=self.timeout, did_table=self.did_table
                )
        except (OSError, ValueError) as exc:
            click.echo(f"[ERROR] {label}: {explain(exc)}", err=True)
            sys.exit(EXIT_ERROR)
        finally:
            if logger is not None:
                logger.close()

    def run(self, label: str, call: Callable[[DiagnosticService], ServiceResult]) -> None:
        """接続して call を実行し、結果を表示する。"""
        with self.connect(label) as service:
            result = call(service)
        _echo_result(label, result)
        if not result.success:
            sys.exit(EXIT_NEGATIVE_RESPONSE)


def _echo_result(label: str, result: ServiceResult) -> None:
    mark = "[OK] " if result.success else "[NRC]"
    click.echo(f"{mark} {label}  {result.describe()}".rstrip())


@click.group()
@click.option("--ip", default=None, help="[DoIP] ECU の IP アドレス")
@click.option("--port", type=int, default=None, help=f"[DoIP] ポート  [default: {DEFAULT_PORT}]")
@click.option(
    "--source-address", type=hex_int, default=None,
    help=f"[DoIP] テスターの論理アドレス (hex)  [default: {DEFAULT_SOURCE_ADDRESS:04X}]",
)
@click.option(
    "--target-address", type=hex_int, default=None,
    help=f"[DoIP] ECU の論理アドレス (hex)  [default: {DEFAULT_TARGET_ADDRESS:04X}]",
)
@click.option("--id", "request_id", type=hex_int, default=None,
              help="[CAN] リクエストの CAN ID (hex)。7FF 以下なら 11-bit で送信")
@click.option("--response-id", type=hex_int, default=None,
              help="[CAN] 応答の CAN ID (hex)。--id が 18DA/18DB 形式か 7E0〜7E7 / 7DF なら省略可")
@bus_options
@click.option("--timeout", type=float, default=None,
              help=f"応答待ちタイムアウト [s]  [default: {DEFAULT_TIMEOUT}]")
@click.option("--log-file", type=click.Path(dir_okay=False, path_type=Path), default=None,
              help="送受信ログの追記先 (JSON Lines)")
@click.option("--did-file", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              default=None, help="DID 定義ファイル (YAML)。読み出した値を換算して表示する")
@click.pass_context
def diag(
    ctx: click.Context,
    ip: str | None,
    port: int | None,
    source_address: int | None,
    target_address: int | None,
    request_id: int | None,
    response_id: int | None,
    bus_opts: BusOptions,
    timeout: float | None,
    log_file: Path | None,
    did_file: Path | None,
) -> None:
    """ECU を診断する。--ip なら Ethernet (DoIP)、--id なら CAN で接続する。

    \b
    例: diag --ip 192.168.0.10 rdbi F190
        diag --interface pcan --channel PCAN_USBBUS1 --id 18DADAF9 rdbi F190
        diag --config vehicle-diag.yaml rdbi F190  （接続先は設定ファイルの diag）
    """
    cfg = read_config(bus_opts.config_path)
    target = cfg.diag
    if ip is not None or request_id is not None:  # 接続方式の指定は、設定ファイルより優先する
        target.ip, target.id, target.response_id = ip, request_id, None
    if response_id is not None:
        target.response_id = response_id
    if port is not None:
        target.port = port
    if source_address is not None:
        target.source_address = source_address
    if target_address is not None:
        target.target_address = target_address
    if timeout is not None:
        target.timeout = timeout

    if did_file is not None:
        target.did_file = did_file
    try:
        did_table = load_did_file(target.did_file) if target.did_file is not None else {}
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

    def create_transport() -> Transport:
        if (target.ip is None) == (target.id is None):
            raise _BadValue("--ip (DoIP) と --id (CAN) のどちらか一方を指定してください")
        if target.ip is not None:
            return DoIPTransport(
                target.ip, target.port, target.source_address, target.target_address
            )
        assert target.id is not None
        override_bus_config(cfg, bus_opts)
        bus = cfg.bus
        return CanTransport(
            lambda: open_bus(
                bus.interface, bus.channel, bus.bitrate, **bus.vector_options()
            ),
            target.id,
            target.response_id,
        )

    ctx.obj = _Connection(create_transport, target.timeout, log_file, did_table)


@diag.command()
@click.argument("session_type", type=_named_int(SESSION_TYPES))
@click.pass_obj
def session(conn: _Connection, session_type: int) -> None:
    """0x10 セッション切り替え。例: session extended（または session 03）

    名前: default=01 programming=02 extended=03
    """
    label = f"DiagnosticSessionControl 0x{session_type:02X}"
    conn.run(label, lambda svc: svc.change_session(session_type))


@diag.command()
@click.argument("reset_type", type=click.Choice(list(RESET_TYPES)))
@click.pass_obj
def reset(conn: _Connection, reset_type: str) -> None:
    """0x11 ECU リセット。例: reset hard"""
    label = f"ECUReset {reset_type}"
    conn.run(label, lambda svc: svc.ecu_reset(RESET_TYPES[reset_type]))


@diag.command("clear-dtc")
@click.option("--group", type=hex_int, default="FFFFFF", show_default=True,
              help="groupOfDTC (hex)。FFFFFF で全消去")
@click.pass_obj
def clear_dtc(conn: _Connection, group: int) -> None:
    """0x14 DTC 消去。"""
    label = f"ClearDiagnosticInformation group=0x{group:06X}"
    conn.run(label, lambda svc: svc.clear_dtc(group))


@diag.command("read-dtc")
@click.option("--subfn", type=click.Choice(["02", "0A"], case_sensitive=False), default="02",
              show_default=True, help="02=ステータスマスク指定  0A=対応 DTC 一覧")
@click.option("--mask", type=hex_int, default="FF", show_default=True,
              help="ステータスマスク (hex)。--subfn 02 でのみ使用")
@click.pass_obj
def read_dtc(conn: _Connection, subfn: str, mask: int) -> None:
    """0x19 DTC 読み出し。"""
    label = f"ReadDTCInformation subFn=0x{subfn}"
    conn.run(label, lambda svc: svc.read_dtc(int(subfn, 16), mask))


@diag.command()
@click.argument("dids", type=hex_int, nargs=-1, required=True)
@click.pass_obj
def rdbi(conn: _Connection, dids: tuple[int, ...]) -> None:
    """0x22 DID 読み出し。例: rdbi F190 F18C

    複数の DID は 1 つずつ順に読む。否定応答や応答なしがあっても、残りを読む。
    """
    negative = failed = False
    with conn.connect("ReadDataByIdentifier " + " ".join(f"{d:04X}" for d in dids)) as service:
        for did in dids:
            label = f"ReadDataByIdentifier DID=0x{did:04X}"
            try:
                result = service.read_data(did)
            except (TimeoutError, ValueError) as exc:
                click.echo(f"[ERROR] {label}: {explain(exc)}", err=True)
                failed = True
                continue
            _echo_result(label, result)
            negative |= not result.success
    if failed:
        sys.exit(EXIT_ERROR)
    if negative:
        sys.exit(EXIT_NEGATIVE_RESPONSE)


@diag.command()
@click.argument("did", type=hex_int)
@click.option("--data", type=hex_bytes, required=True, help="書き込みデータ (hex, 例: 4E4557)")
@click.pass_obj
def wdbi(conn: _Connection, did: int, data: bytes) -> None:
    """0x2E DID 書き込み。例: wdbi F190 --data 4E4557"""
    label = f"WriteDataByIdentifier DID=0x{did:04X}"
    conn.run(label, lambda svc: svc.write_data(did, data))


@diag.command()
@click.argument("subfn", type=_named_int(ROUTINE_TYPES))
@click.argument("routine_id", type=hex_int)
@click.option("--option", "option_record", type=hex_bytes, default="",
              help="routineControlOptionRecord (hex)")
@click.pass_obj
def routine(conn: _Connection, subfn: int, routine_id: int, option_record: bytes) -> None:
    """0x31 ルーチン制御。例: routine start 0201（または routine 01 0201）

    SUBFN: start=01 開始  stop=02 停止  result=03 結果取得
    """
    label = f"RoutineControl subFn=0x{subfn:02X} ID=0x{routine_id:04X}"
    conn.run(label, lambda svc: svc.routine_control(subfn, routine_id, option_record))


@diag.command("tester-present")
@click.option("--suppress", is_flag=True, help="応答を要求しない")
@click.pass_obj
def tester_present(conn: _Connection, suppress: bool) -> None:
    """0x3E TesterPresent。"""
    conn.run("TesterPresent", lambda svc: svc.tester_present(suppress_response=suppress))


@diag.command()
@click.argument("input_csv", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), default=None,
              help="結果の出力先 (CSV)。既存のファイルは上書きする")
@click.option("--stop-on-error", is_flag=True, help="否定応答やタイムアウトで中止する")
@click.option("--dry-run", is_flag=True, help="CSV の内容を確認するだけで、ECU には接続しない")
@click.option("--skip-check", is_flag=True,
              help="規格にない SID や値も送る（ECU の異常系を試す場合）")
@click.pass_obj
def batch(
    conn: _Connection,
    input_csv: Path,
    output: Path | None,
    stop_on_error: bool,
    dry_run: bool,
    skip_check: bool,
) -> None:
    """CSV に書いた UDS リクエストを順に実行する。

    \b
    CSV の列: service_id, did, payload_hex （すべて 16 進数）
    CSV の誤りは送信前にすべて報告し、1 件でもあれば何も送らない。
    """
    label = f"batch {input_csv.name}"
    try:
        requests = read_requests(input_csv, check=not skip_check)
        check_output(output, input_csv)
    except (OSError, ValueError) as exc:
        click.echo(f"[ERROR] {label}: {exc}", err=True)
        sys.exit(EXIT_ERROR)
    if dry_run:
        for request in requests:
            click.echo(f"{request.line:>4}  {request.payload.hex(' ').upper()}")
        click.echo(f"[OK]  {label}  件数={len(requests)}（送信していません）")
        return

    counts: Counter[Status] = Counter()
    with conn.connect(label) as service:
        results = run_batch(service, requests, stop_on_error=stop_on_error)
        with result_writer(output) as write:
            for result in results:
                click.echo(result.describe())
                counts[result.status] += 1
                write(result)

    click.echo(summarize(counts, len(requests)))
    if counts["error"]:
        sys.exit(EXIT_ERROR)
    if counts["negative"]:
        sys.exit(EXIT_NEGATIVE_RESPONSE)


@click.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="[DoIP] 待ち受けアドレス")
@click.option("--port", type=int, default=DEFAULT_PORT, show_default=True,
              help="[DoIP] 待ち受けポート")
@click.option("--id", "request_id", type=hex_int, default=None,
              help="[CAN] リクエストの CAN ID (hex)。指定すると CAN で動作する")
@click.option("--response-id", type=hex_int, default=None,
              help="[CAN] 応答の CAN ID (hex)。--id が 18DA 形式か 7E0〜7E7 なら省略可")
@bus_options
@click.option("--pending", type=click.IntRange(min=0), default=0, show_default=True,
              help="応答の前に NRC 0x78 (応答保留) を返す回数")
def simulate(
    host: str,
    port: int,
    request_id: int | None,
    response_id: int | None,
    bus_opts: BusOptions,
    pending: int,
) -> None:
    """ECU シミュレータを起動する（実 ECU なしでの確認用）。既定は DoIP、--id 指定時は CAN。"""
    try:
        if request_id is None:
            doip = DoIPSimulator(host, port, pending=pending, on_log=click.echo)
            click.echo(f"ECU シミュレータ: {host}:{doip.port}  (Ctrl+C で停止)")
            doip.serve_forever()
            return
        bus_cfg = resolve_bus_config(bus_opts).bus
        with open_bus(
            bus_cfg.interface, bus_cfg.channel, bus_cfg.bitrate, **bus_cfg.vector_options()
        ) as bus:
            sim = CanSimulator(bus, request_id, response_id, pending=pending, on_log=click.echo)
            click.echo(
                f"ECU シミュレータ: {bus_cfg.interface} {bus_cfg.channel}  "
                f"要求=0x{request_id:X} 応答=0x{sim.response_id:X}  (Ctrl+C で停止)"
            )
            sim.serve_forever()
    except KeyboardInterrupt:
        click.echo("停止しました")
    except (OSError, ValueError, ImportError, can.CanError) as exc:
        click.echo(f"[ERROR] シミュレータを実行できません: {explain(exc)}", err=True)
        sys.exit(EXIT_ERROR)
