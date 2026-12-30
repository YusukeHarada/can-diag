"""ローカル確認用の ECU シミュレータ (DoIP / CAN)。実 ECU の代わりには使えない。"""

from __future__ import annotations

import socket
import struct
import threading
from collections.abc import Callable

import can

from vehicle_diag.addressing import is_extended_id, response_filter
from vehicle_diag.sender import recv_isotp_response, send_isotp
from vehicle_diag.transport.doip import DEFAULT_PORT, DEFAULT_TARGET_ADDRESS

_VERSION = 0x02
_ROUTING_REQUEST = 0x0005
_ROUTING_RESPONSE = 0x0006
_DIAG_MESSAGE = 0x8001
_DIAG_ACK = 0x8002
_DIAG_NACK = 0x8003
_ROUTING_SUCCESS = 0x10
_NACK_UNKNOWN_TARGET = 0x03

_PRIORITY_MASK = 0x1C000000
_SUPPRESS_BIT = 0x80
_SESSIONS = frozenset({0x01, 0x02, 0x03})
_RESETS = frozenset({0x01, 0x02, 0x03})
_ROUTINES = frozenset({0x0201, 0xFF00})
_DID_VIN = 0xF190
_DID_ACTIVE_SESSION = 0xF186
_WRITABLE_DIDS = frozenset({_DID_VIN})

_NRC_SERVICE_NOT_SUPPORTED = 0x11
_NRC_SUBFUNCTION_NOT_SUPPORTED = 0x12
_NRC_INCORRECT_LENGTH = 0x13
_NRC_OUT_OF_RANGE = 0x31
_NRC_PENDING = 0x78


class _Negative(Exception):
    def __init__(self, nrc: int) -> None:
        self.nrc = nrc


class SimulatedEcu:
    """UDS リクエストに応答する疑似 ECU。通信方式には依存しない。"""

    def __init__(self) -> None:
        self.dids: dict[int, bytes] = {
            _DID_VIN: b"SIMVIN00000000001",
            0xF18C: b"SN-ECU-0042",
            0xF405: b"\x5a",      # 冷却水温 50 ℃（OBD と同じ換算）
            0xF40C: b"\x0c\x80",  # エンジン回転数 800 rpm
            _DID_ACTIVE_SESSION: b"\x01",
        }
        self.dtcs: list[tuple[int, int]] = [(0x012345, 0x08), (0x00ABCD, 0x09)]
        self._services: dict[int, Callable[[bytes], bytes]] = {
            0x10: self._session,
            0x11: self._reset,
            0x14: self._clear_dtc,
            0x19: self._read_dtc,
            0x22: self._read_data,
            0x2E: self._write_data,
            0x31: self._routine,
            0x3E: self._tester_present,
        }

    def handle(self, request: bytes) -> bytes | None:
        """応答を返す。応答抑制ビットにより返さない場合は None。"""
        sid, body = request[0], request[1:]
        service = self._services.get(sid)
        try:
            if service is None:
                raise _Negative(_NRC_SERVICE_NOT_SUPPORTED)
            has_subfunction = sid in {0x10, 0x11, 0x19, 0x31, 0x3E}
            if has_subfunction and not body:
                raise _Negative(_NRC_INCORRECT_LENGTH)
            suppress = has_subfunction and bool(body[0] & _SUPPRESS_BIT)
            if has_subfunction:
                body = bytes([body[0] & ~_SUPPRESS_BIT]) + body[1:]
            data = service(body)
        except _Negative as exc:
            return bytes([0x7F, sid, exc.nrc])
        return None if suppress else bytes([sid + 0x40]) + data

    def respond(self, request: bytes, pending: int = 0) -> list[bytes]:
        """送信すべき応答をすべて返す。pending 回の応答保留 (NRC 0x78) を先頭に付ける。"""
        response = self.handle(request)
        if response is None:
            return []
        return [bytes([0x7F, request[0], _NRC_PENDING])] * pending + [response]

    def _session(self, body: bytes) -> bytes:
        if body[0] not in _SESSIONS:
            raise _Negative(_NRC_SUBFUNCTION_NOT_SUPPORTED)
        self.dids[_DID_ACTIVE_SESSION] = body[:1]
        return body[:1] + struct.pack(">HH", 25, 500)  # P2=25ms, P2*=5000ms

    def _reset(self, body: bytes) -> bytes:
        if body[0] not in _RESETS:
            raise _Negative(_NRC_SUBFUNCTION_NOT_SUPPORTED)
        self.dids[_DID_ACTIVE_SESSION] = b"\x01"
        return body[:1]

    def _clear_dtc(self, body: bytes) -> bytes:
        if len(body) != 3:
            raise _Negative(_NRC_INCORRECT_LENGTH)
        group = int.from_bytes(body, "big")
        self.dtcs = [d for d in self.dtcs if group not in (0xFFFFFF, d[0])]
        return b""

    def _read_dtc(self, body: bytes) -> bytes:
        if body[0] == 0x02:
            if len(body) != 2:
                raise _Negative(_NRC_INCORRECT_LENGTH)
            records = [d for d in self.dtcs if d[1] & body[1]]
        elif body[0] == 0x0A:
            records = self.dtcs
        else:
            raise _Negative(_NRC_SUBFUNCTION_NOT_SUPPORTED)
        return bytes([body[0], 0xFF]) + b"".join(
            dtc.to_bytes(3, "big") + bytes([status]) for dtc, status in records
        )

    def _read_data(self, body: bytes) -> bytes:
        if len(body) != 2:
            raise _Negative(_NRC_INCORRECT_LENGTH)
        did = int.from_bytes(body, "big")
        if did not in self.dids:
            raise _Negative(_NRC_OUT_OF_RANGE)
        return body + self.dids[did]

    def _write_data(self, body: bytes) -> bytes:
        if len(body) < 3:
            raise _Negative(_NRC_INCORRECT_LENGTH)
        did = int.from_bytes(body[:2], "big")
        if did not in _WRITABLE_DIDS:
            raise _Negative(_NRC_OUT_OF_RANGE)
        self.dids[did] = body[2:]
        return body[:2]

    def _routine(self, body: bytes) -> bytes:
        if body[0] not in {0x01, 0x02, 0x03}:
            raise _Negative(_NRC_SUBFUNCTION_NOT_SUPPORTED)
        if len(body) < 3:
            raise _Negative(_NRC_INCORRECT_LENGTH)
        if int.from_bytes(body[1:3], "big") not in _ROUTINES:
            raise _Negative(_NRC_OUT_OF_RANGE)
        return body[:3] + (b"\x00" if body[0] == 0x03 else b"")

    def _tester_present(self, body: bytes) -> bytes:
        if body[0] != 0x00:
            raise _Negative(_NRC_SUBFUNCTION_NOT_SUPPORTED)
        return b"\x00"


class DoIPSimulator:
    """SimulatedEcu を DoIP (TCP) で公開するサーバ。port=0 なら空きポートを使う。"""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        *,
        address: int = DEFAULT_TARGET_ADDRESS,
        pending: int = 0,
        on_log: Callable[[str], None] = lambda _line: None,
    ) -> None:
        self.ecu = SimulatedEcu()
        self._address = address
        self._pending = pending
        self._log = on_log
        self._stop = threading.Event()
        self._server = socket.create_server((host, port))
        self._server.settimeout(0.2)
        self.port: int = self._server.getsockname()[1]

    def serve_forever(self) -> None:
        """stop() が呼ばれるまで接続を受け付ける。"""
        with self._server:
            while not self._stop.is_set():
                try:
                    conn, _ = self._server.accept()
                except TimeoutError:
                    continue
                threading.Thread(target=self._serve_client, args=(conn,), daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _serve_client(self, conn: socket.socket) -> None:
        self._log("接続")
        try:
            with conn, conn.makefile("rb") as stream:
                while len(header := stream.read(8)) == 8:
                    version, inverse, kind, length = struct.unpack(">BBHI", header)
                    if inverse != ~version & 0xFF:
                        break  # DoIP ではないデータ
                    self._handle_message(conn, kind, stream.read(length))
        except OSError:
            pass  # 相手側の切断
        self._log("切断")

    def _handle_message(self, conn: socket.socket, kind: int, body: bytes) -> None:
        if kind == _ROUTING_REQUEST:
            reply = body[:2] + struct.pack(">HBL", self._address, _ROUTING_SUCCESS, 0)
            self._send(conn, _ROUTING_RESPONSE, reply)
        elif kind == _DIAG_MESSAGE and len(body) > 4:
            tester, target, request = body[:2], body[2:4], body[4:]
            addresses = target + tester
            if int.from_bytes(target, "big") != self._address:
                self._send(conn, _DIAG_NACK, addresses + bytes([_NACK_UNKNOWN_TARGET]))
                return
            self._send(conn, _DIAG_ACK, addresses + b"\x00")
            self._log(f"RX {request.hex(' ').upper()}")
            responses = self.ecu.respond(request, self._pending)
            if not responses:
                self._log("TX (応答抑制)")
            for payload in responses:
                self._send(conn, _DIAG_MESSAGE, addresses + payload)
                self._log(f"TX {payload.hex(' ').upper()}")

    @staticmethod
    def _send(conn: socket.socket, kind: int, body: bytes) -> None:
        conn.sendall(struct.pack(">BBHI", _VERSION, ~_VERSION & 0xFF, kind, len(body)) + body)


class CanSimulator:
    """SimulatedEcu を CAN (ISO-TP) で公開する。bus の後始末は呼び出し側が行う。"""

    def __init__(
        self,
        bus: can.BusABC,
        request_id: int,
        response_id: int | None = None,
        *,
        pending: int = 0,
        on_log: Callable[[str], None] = lambda _line: None,
    ) -> None:
        if response_id is None:
            derived = response_filter(request_id)
            if derived is None or derived.mask & 0xFF != 0xFF:  # 機能アドレスは応答元が不定
                raise ValueError("応答の CAN ID を決定できません。--response-id で指定してください")
            response_id = derived.can_id | (request_id & _PRIORITY_MASK)
        self.ecu = SimulatedEcu()
        self.response_id = response_id
        self._request_id = request_id
        self._bus = bus
        self._pending = pending
        self._log = on_log
        self._stop = threading.Event()

    def serve_forever(self) -> None:
        """stop() が呼ばれるまでリクエストに応答する。"""
        extended = is_extended_id(self._request_id)
        while not self._stop.is_set():
            msg = recv_isotp_response(
                self._bus, self.response_id, timeout=0.2,
                response_id=self._request_id, is_extended=extended,
            )
            if msg is None or not msg.data:
                continue
            request = bytes(msg.data)
            self._log(f"RX {request.hex(' ').upper()}")
            responses = self.ecu.respond(request, self._pending)
            if not responses:
                self._log("TX (応答抑制)")
            for payload in responses:
                try:
                    send_isotp(
                        self._bus, self.response_id, payload,
                        response_id=self._request_id, is_extended=extended,
                    )
                except (TimeoutError, ValueError) as exc:  # 相手が途中で受信をやめた
                    self._log(f"送信を中断: {exc}")
                    break
                self._log(f"TX {payload.hex(' ').upper()}")

    def stop(self) -> None:
        self._stop.set()
