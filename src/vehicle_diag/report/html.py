"""HTML report generator."""

from __future__ import annotations

import base64
import io
from datetime import datetime
from pathlib import Path
from typing import cast

import matplotlib
import matplotlib.pyplot as plt
from jinja2 import Environment, FileSystemLoader

from vehicle_diag.stats import AnalysisResult, FrameStats

matplotlib.use("Agg")

_TEMPLATE_DIR = Path(__file__).parent.parent.parent.parent / "templates"


def _busload_chart_b64(busload_samples: list[tuple[float, float]]) -> str:
    if not busload_samples:
        return ""
    xs = [s[0] for s in busload_samples]
    ys = [s[1] for s in busload_samples]
    fig, ax = plt.subplots(figsize=(6, 2.5), facecolor="#161b22")
    ax.set_facecolor("#0d1117")
    ax.plot(xs, ys, color="#3fb950", linewidth=1.2)
    ax.fill_between(xs, ys, alpha=0.15, color="#3fb950")
    ax.set_ylim(0, max(max(ys) * 1.1, 10))
    ax.set_xlabel("時刻 [s]", color="#8b949e", fontsize=8)
    ax.set_ylabel("Bus Load [%]", color="#8b949e", fontsize=8)
    ax.tick_params(colors="#8b949e", labelsize=7)
    for spine in ax.spines.values():
        spine.set_edgecolor("#30363d")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="svg", facecolor=fig.get_facecolor())
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _frame_period_rows(frame_stats: dict[int, FrameStats]) -> list[dict[str, object]]:
    rows = []
    for can_id, s in sorted(frame_stats.items()):
        if s.count < 2:
            continue
        rows.append({
            "can_id_str": f"0x{can_id:08X}",
            "count": s.count,
            "mean_ms": s.period_mean_ms(),
            "max_ms": s.period_max_ms(),
            "min_ms": s.period_min_ms(),
            "stdev_ms": s.period_stdev_ms(),
        })
    return rows


def render(
    result: AnalysisResult,
    *,
    source_file: str,
    output_path: Path,
) -> None:
    env = Environment(loader=FileSystemLoader(str(_TEMPLATE_DIR)), autoescape=True)
    template = env.get_template("report.html.j2")

    uds_req_count = sum(cast(int, r.get("req_count", 0)) for r in result.uds_summary)
    nrc_count = sum(cast(int, r.get("neg_count", 0)) for r in result.uds_summary)
    isotp_count: int = sum(
        cast(int, r.get("req_count", 0))
        + cast(int, r.get("pos_count", 0))
        + cast(int, r.get("neg_count", 0))
        for r in result.uds_summary
    )

    html = template.render(
        source_file=source_file,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        duration_s=result.duration_s,
        total_frames=result.total_frames,
        error_frames=result.error_frames,
        unique_can_ids=len(result.frame_stats),
        isotp_count=isotp_count,
        uds_req_count=uds_req_count,
        nrc_count=nrc_count,
        busload_chart=_busload_chart_b64(result.busload_samples),
        uds_summary=result.uds_summary,
        j1939_summary=result.j1939_pgn_summary,
        frame_period_stats=_frame_period_rows(result.frame_stats),
    )
    output_path.write_text(html, encoding="utf-8")
