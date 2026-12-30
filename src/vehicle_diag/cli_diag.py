"""diag / simulate コマンド: DoIP / CAN での ECU 診断とシミュレータ。"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

import can
import click

from vehicle_diag.bus import open_bus
from vehicle_diag.cli_common import bus_options, resolve_bus_config
from vehicle_diag.simulator import CanSimulator, DoIPSimulator
from vehicle_diag.transport import Transport
from vehicle_diag.transport.can import CanTransport
from vehicle_diag.transport.doip import (
    DEFAULT_PORT,
    DEFAULT_SOURCE_ADDRESS,
    DEFAULT_TARGET_ADDRESS,
    DoIPTransport,
)
from vehicle_diag.uds.log import UdsLogger
from vehicle_diag.uds.service import DEFAULT_TIMEOUT, DiagnosticService
from vehicle_diag.uds.services import RESET_TYPES, ServiceResult

EXIT_ERROR = 1  # 接続エラー・タイムアウト・値の誤り
EXIT_NEGATIVE_RESPONSE = 2  # ECU が否定応答を返した

R = TypeVar("R", bound=ServiceResult)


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


@dataclass
class _Connection:
    create_transport: Callable[[], Transport]
    timeout: float
    log_file: Path | None

    def run(self, label: str, call: Callable[[DiagnosticService], R]) -> R:
        """接続して call を実行する。否定応答とエラーはここで表示して終了する。"""
        logger: UdsLogger | None = None
        try:
            logger = UdsLogger(self.log_file) if self.log_file is not None else None
            with self.create_transport() as transport:
                result = call(DiagnosticService(transport, logger=logger, timeout=self.timeout))
        except (OSError, ValueError) as exc:
            click.echo(f"[ERROR] {label}: {exc}", err=True)
            sys.exit(EXIT_ERROR)
        finally:
            if logger is not None:
                logger.close()
        if result.nrc is not None:
            click.echo(f"[NRC] {label}  NRC=0x{result.nrc:02X} ({result.nrc_name})")
            sys.exit(EXIT_NEGATIVE_RESPONSE)
        return result


@click.group()
@click.option("--ip", default=None, help="[DoIP] ECU の IP アドレス")
@click.option("--port", type=int, default=DEFAULT_PORT, show_default=True, help="[DoIP] ポート")
@click.option(
    "--source-address", type=hex_int, default=f"{DEFAULT_SOURCE_ADDRESS:04X}", show_default=True,
    help="[DoIP] テスターの論理アドレス (hex)",
)
@click.option(
    "--target-address", type=hex_int, default=f"{DEFAULT_TARGET_ADDRESS:04X}", show_default=True,
    help="[DoIP] ECU の論理アドレス (hex)",
)
@click.option("--id", "request_id", type=hex_int, default=None,
              help="[CAN] リクエストの CAN ID (hex)。7FF 以下なら 11-bit で送信")
@click.option("--response-id", type=hex_int, default=None,
              help="[CAN] 応答の CAN ID (hex)。--id が 18DA/18DB 形式か 7E0〜7E7 / 7DF なら省略可")
@bus_options
@click.option("--timeout", type=float, default=DEFAULT_TIMEOUT, show_default=True,
              help="応答待ちタイムアウト [s]")
@click.option("--log-file", type=click.Path(dir_okay=False, path_type=Path), default=None,
              help="送受信ログの追記先 (JSON Lines)")
@click.pass_context
def diag(
    ctx: click.Context,
    ip: str | None,
    port: int,
    source_address: int,
    target_address: int,
    request_id: int | None,
    response_id: int | None,
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    timeout: float,
    log_file: Path | None,
) -> None:
    """ECU を診断する。--ip なら Ethernet (DoIP)、--id なら CAN で接続する。

    \b
    例: diag --ip 192.168.0.10 rdbi F190
        diag --interface pcan --channel PCAN_USBBUS1 --id 18DADAF9 rdbi F190
    """

    def create_transport() -> Transport:
        if (ip is None) == (request_id is None):
            raise _BadValue("--ip (DoIP) と --id (CAN) のどちらか一方を指定してください")
        if ip is not None:
            return DoIPTransport(ip, port, source_address, target_address)
        assert request_id is not None
        bus = resolve_bus_config(config_path, interface, channel, bitrate).bus
        return CanTransport(bus, request_id, response_id)

    ctx.obj = _Connection(create_transport, timeout, log_file)


@diag.command()
@click.argument("session_type", type=hex_int)
@click.pass_obj
def session(conn: _Connection, session_type: int) -> None:
    """0x10 セッション切り替え。例: session 03"""
    label = f"DiagnosticSessionControl 0x{session_type:02X}"
    result = conn.run(label, lambda svc: svc.change_session(session_type))
    timing = f"  P2={result.p2_ms}ms  P2*={result.p2_star_ms}ms" if result.p2_ms is not None else ""
    click.echo(f"[OK]  {label}{timing}")


@diag.command()
@click.argument("reset_type", type=click.Choice(list(RESET_TYPES)))
@click.pass_obj
def reset(conn: _Connection, reset_type: str) -> None:
    """0x11 ECU リセット。例: reset hard"""
    label = f"ECUReset {reset_type}"
    conn.run(label, lambda svc: svc.ecu_reset(RESET_TYPES[reset_type]))
    click.echo(f"[OK]  {label}")


@diag.command("clear-dtc")
@click.option("--group", type=hex_int, default="FFFFFF", show_default=True,
              help="groupOfDTC (hex)。FFFFFF で全消去")
@click.pass_obj
def clear_dtc(conn: _Connection, group: int) -> None:
    """0x14 DTC 消去。"""
    label = f"ClearDiagnosticInformation group=0x{group:06X}"
    conn.run(label, lambda svc: svc.clear_dtc(group))
    click.echo(f"[OK]  {label}")


@diag.command("read-dtc")
@click.option("--subfn", type=click.Choice(["02", "0A"], case_sensitive=False), default="02",
              show_default=True, help="02=ステータスマスク指定  0A=対応 DTC 一覧")
@click.option("--mask", type=hex_int, default="FF", show_default=True,
              help="ステータスマスク (hex)。--subfn 02 でのみ使用")
@click.pass_obj
def read_dtc(conn: _Connection, subfn: str, mask: int) -> None:
    """0x19 DTC 読み出し。"""
    label = f"ReadDTCInformation subFn=0x{subfn}"
    result = conn.run(label, lambda svc: svc.read_dtc(int(subfn, 16), mask))
    click.echo(f"[OK]  {label}  件数={len(result.records)}")
    for record in result.records:
        click.echo(f"      DTC=0x{record.dtc:06X}  status=0x{record.status:02X}")


@diag.command()
@click.argument("did", type=hex_int)
@click.pass_obj
def rdbi(conn: _Connection, did: int) -> None:
    """0x22 DID 読み出し。例: rdbi F190"""
    label = f"ReadDataByIdentifier DID=0x{did:04X}"
    result = conn.run(label, lambda svc: svc.read_data(did))
    click.echo(f"[OK]  {label}  Data={result.data.hex(' ').upper()}")


@diag.command()
@click.argument("did", type=hex_int)
@click.option("--data", type=hex_bytes, required=True, help="書き込みデータ (hex, 例: 4E4557)")
@click.pass_obj
def wdbi(conn: _Connection, did: int, data: bytes) -> None:
    """0x2E DID 書き込み。例: wdbi F190 --data 4E4557"""
    label = f"WriteDataByIdentifier DID=0x{did:04X}"
    conn.run(label, lambda svc: svc.write_data(did, data))
    click.echo(f"[OK]  {label}")


@diag.command()
@click.argument("subfn", type=hex_int)
@click.argument("routine_id", type=hex_int)
@click.option("--option", "option_record", type=hex_bytes, default="",
              help="routineControlOptionRecord (hex)")
@click.pass_obj
def routine(conn: _Connection, subfn: int, routine_id: int, option_record: bytes) -> None:
    """0x31 ルーチン制御。SUBFN: 01=開始 02=停止 03=結果取得。例: routine 01 0201"""
    label = f"RoutineControl subFn=0x{subfn:02X} ID=0x{routine_id:04X}"
    result = conn.run(label, lambda svc: svc.routine_control(subfn, routine_id, option_record))
    status = result.status_record.hex(" ").upper() or "-"
    click.echo(f"[OK]  {label}  Status={status}")


@diag.command("tester-present")
@click.option("--suppress", is_flag=True, help="応答を要求しない")
@click.pass_obj
def tester_present(conn: _Connection, suppress: bool) -> None:
    """0x3E TesterPresent。"""
    conn.run("TesterPresent", lambda svc: svc.tester_present(suppress_response=suppress))
    click.echo(f"[OK]  TesterPresent{'  (応答抑制)' if suppress else ''}")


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
    config_path: Path | None,
    interface: str | None,
    channel: str | None,
    bitrate: int | None,
    pending: int,
) -> None:
    """ECU シミュレータを起動する（実 ECU なしでの確認用）。既定は DoIP、--id 指定時は CAN。"""
    try:
        if request_id is None:
            doip = DoIPSimulator(host, port, pending=pending, on_log=click.echo)
            click.echo(f"ECU シミュレータ: {host}:{doip.port}  (Ctrl+C で停止)")
            doip.serve_forever()
            return
        bus_cfg = resolve_bus_config(config_path, interface, channel, bitrate).bus
        with open_bus(bus_cfg.interface, bus_cfg.channel, bus_cfg.bitrate) as bus:
            sim = CanSimulator(bus, request_id, response_id, pending=pending, on_log=click.echo)
            click.echo(
                f"ECU シミュレータ: {bus_cfg.interface} {bus_cfg.channel}  "
                f"要求=0x{request_id:X} 応答=0x{sim.response_id:X}  (Ctrl+C で停止)"
            )
            sim.serve_forever()
    except KeyboardInterrupt:
        click.echo("停止しました")
    except (OSError, ValueError, ImportError, can.CanError) as exc:
        click.echo(f"[ERROR] シミュレータを実行できません: {exc}", err=True)
        sys.exit(EXIT_ERROR)
