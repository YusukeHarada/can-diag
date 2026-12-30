"""Analysis pipeline: load → filter → reassemble → decode → stats."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from vehicle_diag.decoder import j1939 as j1939_dec
from vehicle_diag.decoder import uds as uds_dec
from vehicle_diag.filter import FrameFilter
from vehicle_diag.filter import apply as filter_frames
from vehicle_diag.isotp import IsoTpReassembler
from vehicle_diag.model import CanFrame, IsoTpMessage
from vehicle_diag.reader.loader import load
from vehicle_diag.stats import AnalysisResult, compute


def run(
    path: Path,
    filt: FrameFilter | None = None,
    *,
    enable_uds: bool = True,
    enable_j1939: bool = True,
    on_warning: Callable[[str], None] = lambda _message: None,
) -> tuple[AnalysisResult, list[IsoTpMessage], list[CanFrame]]:
    """Run the full analysis pipeline.

    Returns (stats, iso_tp_messages, frames).
    frames is the filtered list of raw CAN frames used for trace display.
    """
    frames: list[CanFrame] = list(load(path, on_warning))
    if filt is not None:
        frames = list(filter_frames(iter(frames), filt))

    raw_tuples = [(f.timestamp, f.can_id, f.data, f.is_error) for f in frames]
    result = compute(raw_tuples)

    # ISO-TP reassembly
    asm = IsoTpReassembler()
    messages: list[IsoTpMessage] = []
    for frame in frames:
        msg = asm.feed(frame)
        if msg is not None:
            messages.append(msg)

    # UDS summary
    if enable_uds and messages:
        result.uds_summary = _build_uds_summary(messages)

    # J1939 PGN summary
    if enable_j1939 and frames:
        result.j1939_pgn_summary = _build_j1939_summary(frames)

    return result, messages, frames


def _build_uds_summary(messages: list[IsoTpMessage]) -> list[dict[str, object]]:
    # Group by (req_sid, service_name)
    # Track: req_count, pos_count, neg_count, response times
    class SvcAccum:
        def __init__(self) -> None:
            self.service_name = ""
            self.req_count = 0
            self.pos_count = 0
            self.neg_count = 0
            self.response_times: list[float] = []
            self.pending_req_ts: dict[int | None, float] = {}

    accum: dict[int, SvcAccum] = defaultdict(SvcAccum)

    for msg in messages:
        decoded = uds_dec.decode(msg.payload)
        if decoded is None:
            continue
        a = accum[decoded.sid]
        a.service_name = decoded.service_name
        if decoded.is_request:
            a.req_count += 1
            a.pending_req_ts[decoded.did] = msg.timestamp
        elif decoded.is_positive:
            a.pos_count += 1
            req_ts = a.pending_req_ts.pop(decoded.did, None)
            if req_ts is not None:
                a.response_times.append((msg.timestamp - req_ts) * 1000)
        else:
            a.neg_count += 1

    rows = []
    for sid, a in sorted(accum.items()):
        rows.append({
            "sid": sid,
            "service_name": a.service_name,
            "req_count": a.req_count,
            "pos_count": a.pos_count,
            "neg_count": a.neg_count,
            "max_response_ms": max(a.response_times) if a.response_times else None,
        })
    return rows


def _build_j1939_summary(frames: list[CanFrame]) -> list[dict[str, object]]:
    class PgnAccum:
        def __init__(self) -> None:
            self.sa = 0
            self.da = 0
            self.is_broadcast = False
            self.pgn_str = ""
            self.timestamps: list[float] = []

    accum: dict[tuple[int, int], PgnAccum] = defaultdict(PgnAccum)

    for frame in frames:
        if not frame.is_extended:
            continue
        j = j1939_dec.decode_can_id(frame.can_id)
        key = (j.pgn, j.sa)
        a = accum[key]
        a.sa = j.sa
        a.da = j.da
        a.is_broadcast = j.is_broadcast
        a.pgn_str = j.pgn_str()
        a.timestamps.append(frame.timestamp)

    rows = []
    for (_pgn, _sa), a in sorted(accum.items()):
        ts = sorted(a.timestamps)
        intervals = [(ts[i + 1] - ts[i]) * 1000 for i in range(len(ts) - 1)]
        rows.append({
            "pgn_str": a.pgn_str,
            "sa": a.sa,
            "da": a.da,
            "is_broadcast": a.is_broadcast,
            "count": len(a.timestamps),
            "period_mean_ms": sum(intervals) / len(intervals) if intervals else None,
        })
    return rows
