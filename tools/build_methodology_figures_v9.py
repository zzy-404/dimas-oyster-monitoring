# -*- coding: utf-8 -*-
"""生成 DI-MAS 方法论图 v9：论文图像资产与 VisioMaster 场景结构。"""

from __future__ import annotations

import json
from pathlib import Path
import textwrap

import matplotlib as mpl
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.patches import (
    Circle,
    Ellipse,
    FancyArrowPatch,
    FancyBboxPatch,
    PathPatch,
    Rectangle,
)
from matplotlib.path import Path as MplPath


ROOT = Path(__file__).resolve().parents[1]
PAPER_DIR = ROOT / "论文"
ASSET_DIR = PAPER_DIR / "methodology_assets_v9"
RUN_DIR = PAPER_DIR / "figure_framework_runs" / "DI-MAS_figures"
FOUNDATION_DIR = RUN_DIR / "S0-paper-foundation"
STRATEGY_DIR = RUN_DIR / "S1-figure-strategy"
SCENE_DIR = RUN_DIR / "visiomaster_scene"

FONT = "Arial"
PALETTE = {
    "ink": "#1E2733",
    "muted": "#677386",
    "line": "#B9C4D0",
    "line_dark": "#3E4A59",
    "blue": "#1F5A99",
    "blue_soft": "#EAF2FB",
    "teal": "#16827A",
    "teal_soft": "#E9F7F5",
    "green": "#2E7D58",
    "green_soft": "#ECF6F0",
    "red": "#B64342",
    "red_soft": "#FBEDEC",
    "violet": "#6046A6",
    "violet_soft": "#F1EEFA",
    "gold": "#B88900",
    "gold_soft": "#FFF7E0",
    "gray": "#F7F9FC",
    "gray2": "#EDF1F5",
    "white": "#FFFFFF",
}


mpl.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": [FONT, "Helvetica", "DejaVu Sans", "Microsoft YaHei"],
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.size": 7.2,
    }
)


def ensure_dirs() -> None:
    for path in (ASSET_DIR, FOUNDATION_DIR, STRATEGY_DIR, SCENE_DIR):
        path.mkdir(parents=True, exist_ok=True)


def wrap_label(text: str, width: int = 24) -> str:
    return "\n".join(textwrap.wrap(text, width=width, break_long_words=False))


def setup_ax(fig_size=(7.2, 4.2)):
    fig = plt.figure(figsize=fig_size)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


def box(
    ax,
    x,
    y,
    w,
    h,
    title,
    subtitle="",
    fc=None,
    ec=None,
    lw=0.9,
    radius=0.018,
    title_color=None,
    fs=7.2,
    body_fs=6.2,
    align="center",
    z=2,
):
    fc = fc or PALETTE["white"]
    ec = ec or PALETTE["line"]
    title_color = title_color or PALETTE["ink"]
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.008,rounding_size={radius}",
        fc=fc,
        ec=ec,
        lw=lw,
        zorder=z,
    )
    ax.add_patch(patch)
    ha = "center" if align == "center" else "left"
    tx = x + w / 2 if align == "center" else x + 0.018
    if subtitle:
        ax.text(tx, y + h * 0.64, title, ha=ha, va="center", fontsize=fs, weight="bold", color=title_color, zorder=z + 1)
        ax.text(
            tx,
            y + h * 0.34,
            subtitle,
            ha=ha,
            va="center",
            fontsize=body_fs,
            color=PALETTE["muted"],
            linespacing=1.18,
            zorder=z + 1,
        )
    else:
        ax.text(tx, y + h / 2, title, ha=ha, va="center", fontsize=fs, weight="bold", color=title_color, zorder=z + 1)
    return patch


def arrow(ax, start, end, color=None, lw=1.0, rad=0.0, ls="-", mutation=7.5, z=5):
    color = color or PALETTE["line_dark"]
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=mutation,
        color=color,
        lw=lw,
        linestyle=ls,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=2,
        shrinkB=2,
        zorder=z,
    )
    ax.add_patch(patch)
    return patch


def line(ax, start, end, color=None, lw=0.9, ls="-", z=3):
    color = color or PALETTE["line"]
    ax.plot([start[0], end[0]], [start[1], end[1]], color=color, lw=lw, ls=ls, zorder=z)


def small_label(ax, x, y, text, color=None, fs=5.9, ha="center", va="center"):
    ax.text(x, y, text, ha=ha, va=va, fontsize=fs, color=color or PALETTE["muted"], linespacing=1.15)


def section_label(ax, x, y, text, color):
    ax.text(x, y, text, ha="left", va="center", fontsize=7.0, color=color, weight="bold")
    ax.plot([x, x + 0.11], [y - 0.025, y - 0.025], color=color, lw=1.0)


def db_cylinder(ax, x, y, w, h, title, subtitle="", ec=None, fc=None):
    ec = ec or PALETTE["green"]
    fc = fc or PALETTE["green_soft"]
    ax.add_patch(Rectangle((x, y + h * 0.08), w, h * 0.84, fc=fc, ec=ec, lw=0.9, zorder=2))
    ax.add_patch(Ellipse((x + w / 2, y + h * 0.92), w, h * 0.16, fc=fc, ec=ec, lw=0.9, zorder=3))
    ax.add_patch(Ellipse((x + w / 2, y + h * 0.08), w, h * 0.16, fc=fc, ec=ec, lw=0.9, zorder=3))
    ax.text(x + w / 2, y + h * 0.55, title, ha="center", va="center", fontsize=7.0, weight="bold", color=ec)
    if subtitle:
        ax.text(x + w / 2, y + h * 0.31, subtitle, ha="center", va="center", fontsize=5.8, color=PALETTE["muted"])


def save_figure(fig, stem: str) -> dict[str, str]:
    paths = {
        "svg": ASSET_DIR / f"{stem}.svg",
        "pdf": ASSET_DIR / f"{stem}.pdf",
        "png": ASSET_DIR / f"{stem}.png",
    }
    fig.savefig(paths["svg"], bbox_inches="tight", pad_inches=0.04)
    fig.savefig(paths["pdf"], bbox_inches="tight", pad_inches=0.04)
    fig.savefig(paths["png"], dpi=450, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    return {k: str(v) for k, v in paths.items()}


def draw_tank(ax, x, y, w, h):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.015", fc=PALETTE["white"], ec=PALETTE["blue"], lw=1.0, zorder=2))
    water_y = y + h * 0.18
    ax.add_patch(Rectangle((x + 0.01, water_y), w - 0.02, h * 0.53, fc="#DCECF9", ec="none", alpha=0.82, zorder=1))
    line(ax, (x + 0.018, water_y + h * 0.53), (x + w - 0.018, water_y + h * 0.53), PALETTE["blue"], lw=0.8)
    ax.text(x + 0.016, y + h - 0.035, "main monitoring tank", ha="left", va="center", fontsize=6.4, weight="bold", color=PALETTE["blue"])

    probe_x = x + w * 0.18
    ax.add_patch(Rectangle((probe_x, water_y + h * 0.21), w * 0.035, h * 0.50, fc=PALETTE["white"], ec=PALETTE["teal"], lw=0.9, zorder=4))
    ax.add_patch(Rectangle((probe_x - w * 0.018, water_y + h * 0.13), w * 0.071, h * 0.10, fc=PALETTE["teal_soft"], ec=PALETTE["teal"], lw=0.8, zorder=4))
    small_label(ax, probe_x + w * 0.018, y + h * 0.14, "T / salinity / pH", PALETTE["teal"], fs=5.3)

    oyster_centers = [(x + w * 0.46, y + h * 0.34), (x + w * 0.58, y + h * 0.42), (x + w * 0.69, y + h * 0.31), (x + w * 0.80, y + h * 0.42)]
    for i, (cx, cy) in enumerate(oyster_centers):
        ax.add_patch(Ellipse((cx, cy), w * 0.105, h * 0.060, angle=12 if i % 2 else -8, fc="#F1F0EC", ec="#A7A39A", lw=0.7, zorder=4))
        ax.add_patch(Circle((cx + w * 0.025, cy + h * 0.020), w * 0.012, fc=PALETTE["red"], ec="white", lw=0.4, zorder=5))
    small_label(ax, x + w * 0.64, y + h * 0.22, "8 heart-rate channels", PALETTE["red"], fs=5.3)


def make_figure1() -> dict[str, str]:
    fig, ax = setup_ax((7.2, 4.35))
    ax.text(0.025, 0.955, "a", fontsize=10.5, weight="bold", color=PALETTE["ink"])
    section_label(ax, 0.07, 0.91, "continuous monitoring and data chain", PALETTE["blue"])

    draw_tank(ax, 0.055, 0.47, 0.29, 0.33)
    box(ax, 0.070, 0.28, 0.105, 0.082, "chiller", "temperature\ncontrol", fc=PALETTE["blue_soft"], ec=PALETTE["blue"], fs=6.3, body_fs=5.2)
    box(ax, 0.188, 0.28, 0.105, 0.082, "filter", "circulation", fc=PALETTE["blue_soft"], ec=PALETTE["blue"], fs=6.3, body_fs=5.2)
    box(ax, 0.306, 0.28, 0.105, 0.082, "aerator", "routine\naeration", fc=PALETTE["gray"], ec=PALETTE["line_dark"], fs=6.3, body_fs=5.2)
    small_label(ax, 0.235, 0.235, "equipment maintains culture conditions; it is not a separate risk input", fs=5.5)

    box(ax, 0.415, 0.70, 0.155, 0.095, "RS485 probe", "1-min water-quality\nrecords", fc=PALETTE["teal_soft"], ec=PALETTE["teal"], fs=6.7, body_fs=5.6)
    box(ax, 0.415, 0.54, 0.155, 0.095, "STM32 heart-rate", "ADC, filtering,\npeak detection", fc=PALETTE["red_soft"], ec=PALETTE["red"], fs=6.7, body_fs=5.6)
    box(ax, 0.415, 0.38, 0.155, 0.095, "event log", "maintenance,\nweather notes", fc=PALETTE["gray"], ec=PALETTE["line_dark"], fs=6.7, body_fs=5.6)
    db_cylinder(ax, 0.615, 0.49, 0.128, 0.18, "database", "raw + cleaned tables")

    box(ax, 0.785, 0.65, 0.145, 0.090, "window builder", "10-min features\nand QC flags", fc=PALETTE["green_soft"], ec=PALETTE["green"], fs=6.7, body_fs=5.4)
    box(ax, 0.785, 0.50, 0.145, 0.090, "Dify API", "structured\nmodel call", fc=PALETTE["violet_soft"], ec=PALETTE["violet"], fs=6.8, body_fs=5.4)
    box(ax, 0.785, 0.35, 0.145, 0.090, "risk report", "state, evidence,\naction", fc=PALETTE["gold_soft"], ec=PALETTE["gold"], fs=6.8, body_fs=5.4)

    arrow(ax, (0.345, 0.655), (0.412, 0.747), PALETTE["teal"], lw=1.0)
    arrow(ax, (0.345, 0.555), (0.412, 0.585), PALETTE["red"], lw=1.0)
    arrow(ax, (0.57, 0.748), (0.615, 0.625), PALETTE["teal"], lw=0.95, rad=-0.08)
    arrow(ax, (0.57, 0.585), (0.615, 0.585), PALETTE["red"], lw=0.95)
    arrow(ax, (0.57, 0.425), (0.615, 0.535), PALETTE["line_dark"], lw=0.95, rad=0.06)
    arrow(ax, (0.743, 0.59), (0.785, 0.695), PALETTE["green"], lw=1.0, rad=-0.05)
    arrow(ax, (0.858, 0.65), (0.858, 0.59), PALETTE["violet"], lw=1.0)
    arrow(ax, (0.858, 0.50), (0.858, 0.44), PALETTE["gold"], lw=1.0)

    small_label(ax, 0.485, 0.835, "raw observations", PALETTE["muted"], fs=5.7)
    small_label(ax, 0.704, 0.735, "archive before inference", PALETTE["muted"], fs=5.7)
    small_label(ax, 0.925, 0.575, "online path", PALETTE["violet"], fs=5.7, ha="right")
    ax.plot([0.758, 0.758], [0.30, 0.78], color=PALETTE["line"], lw=0.8, ls="--")
    small_label(ax, 0.758, 0.805, "10-min\naggregation", PALETTE["green"], fs=5.5)

    return save_figure(fig, "figure1_continuous_monitoring_data_chain")


def make_figure2() -> dict[str, str]:
    fig, ax = setup_ax((7.2, 4.25))
    ax.text(0.025, 0.955, "b", fontsize=10.5, weight="bold", color=PALETTE["ink"])
    section_label(ax, 0.07, 0.91, "domain-isolated multi-agent reasoning", PALETTE["violet"])

    box(ax, 0.06, 0.72, 0.18, 0.080, "10-min window", "summary features", fc=PALETTE["green_soft"], ec=PALETTE["green"], fs=6.8, body_fs=5.5)
    box(ax, 0.29, 0.72, 0.20, 0.080, "field-level router", "allowed variables only", fc=PALETTE["gray"], ec=PALETTE["line_dark"], fs=6.8, body_fs=5.5)
    arrow(ax, (0.24, 0.76), (0.29, 0.76), PALETTE["line_dark"], lw=1.0)

    lane_specs = [
        (0.055, "water-context agent", "T, salinity, pH\nEvent tags", PALETTE["blue"], PALETTE["blue_soft"], "water evidence"),
        (0.305, "physiology agent", "baseline shifts\ngroup abnormality", PALETTE["red"], PALETTE["red_soft"], "physiological evidence"),
        (0.555, "sensor-plausibility agent", "missing, spike/stuck\ndrift, consistency", PALETTE["line_dark"], PALETTE["gray"], "artifact evidence"),
    ]
    for x, title, body, color, fill, out_label in lane_specs:
        box(ax, x, 0.49, 0.205, 0.145, title, body, fc=fill, ec=color, fs=6.6, body_fs=5.4, title_color=color)
        box(ax, x + 0.015, 0.39, 0.175, 0.058, "structured output", "claims | evidence | confidence", fc=PALETTE["white"], ec=color, fs=5.9, body_fs=4.9)
        arrow(ax, (0.39, 0.72), (x + 0.103, 0.638), color, lw=0.9, rad=0.05 if x < 0.25 else -0.03)
        arrow(ax, (x + 0.103, 0.49), (x + 0.103, 0.448), color, lw=0.9)
        small_label(ax, x + 0.103, 0.670, out_label, color, fs=5.4)

    for x in [0.277, 0.527]:
        ax.plot([x, x], [0.36, 0.67], color=PALETTE["line"], lw=0.9, ls=(0, (3, 2)))
        small_label(ax, x, 0.690, "domain\nboundary", PALETTE["muted"], fs=5.0)

    box(ax, 0.805, 0.555, 0.135, 0.075, "violation gate", "reject unsupported\ncross-domain claims", fc=PALETTE["white"], ec=PALETTE["red"], fs=6.1, body_fs=5.0, title_color=PALETTE["red"])
    box(ax, 0.345, 0.215, 0.300, 0.105, "evidence adjudicator", "checks agreement, uncertainty and evidence hierarchy", fc=PALETTE["violet_soft"], ec=PALETTE["violet"], fs=7.2, body_fs=5.7, title_color=PALETTE["violet"])
    box(ax, 0.760, 0.220, 0.170, 0.085, "verified memory", "human-approved\ncases only", fc=PALETTE["white"], ec=PALETTE["violet"], fs=6.6, body_fs=5.2, title_color=PALETTE["violet"])
    box(ax, 0.090, 0.110, 0.165, 0.065, "normal / watch", "", fc=PALETTE["green_soft"], ec=PALETTE["green"], fs=6.5, title_color=PALETTE["green"])
    box(ax, 0.300, 0.110, 0.165, 0.065, "warning", "", fc=PALETTE["gold_soft"], ec=PALETTE["gold"], fs=6.5, title_color=PALETTE["gold"])
    box(ax, 0.510, 0.110, 0.190, 0.065, "sensor_check / uncertain", "", fc=PALETTE["gray"], ec=PALETTE["line_dark"], fs=6.5)

    merge_points = [(0.158, 0.425, 0.04), (0.408, 0.495, 0.0), (0.658, 0.565, -0.04)]
    for x, target_x, rad in merge_points:
        arrow(ax, (x, 0.39), (target_x, 0.32), PALETTE["line_dark"], lw=0.9, rad=rad)
    arrow(ax, (0.665, 0.49), (0.805, 0.595), PALETTE["red"], lw=0.9, rad=-0.08)
    arrow(ax, (0.645, 0.270), (0.760, 0.265), PALETTE["violet"], lw=0.9, ls="--")
    arrow(ax, (0.845, 0.220), (0.630, 0.255), PALETTE["violet"], lw=0.9, ls="--", rad=-0.06)
    arrow(ax, (0.430, 0.215), (0.175, 0.175), PALETTE["green"], lw=1.0, rad=0.05)
    arrow(ax, (0.495, 0.215), (0.382, 0.175), PALETTE["gold"], lw=1.0)
    arrow(ax, (0.560, 0.215), (0.606, 0.175), PALETTE["line_dark"], lw=1.0)

    small_label(ax, 0.840, 0.135, "memory is updated after manual review,\nnot from raw model output", PALETTE["muted"], fs=5.4)
    return save_figure(fig, "figure2_domain_isolated_reasoning")


def make_figure3() -> dict[str, str]:
    fig, ax = setup_ax((7.2, 4.15))
    ax.text(0.025, 0.955, "c", fontsize=10.5, weight="bold", color=PALETTE["ink"])
    section_label(ax, 0.07, 0.91, "monitoring protocol and evaluation design", PALETTE["green"])

    # 主时间线
    y = 0.70
    x0 = 0.070
    stages = [
        ("run-in", "3-5 d\nstability check", 0.145, PALETTE["gray"], PALETTE["line_dark"]),
        ("formal monitoring", "30 d\ncontinuous records", 0.205, PALETTE["blue_soft"], PALETTE["blue"]),
        ("data cleaning", "timestamp alignment\nquality flags", 0.170, PALETTE["green_soft"], PALETTE["green"]),
        ("10-min windows", "feature sequence", 0.150, PALETTE["green_soft"], PALETTE["green"]),
    ]
    cursor = x0
    prev_end = None
    for title, sub, w, fc, ec in stages:
        box(ax, cursor, y, w, 0.105, title, sub, fc=fc, ec=ec, fs=6.7, body_fs=5.4, title_color=ec if ec != PALETTE["line_dark"] else PALETTE["ink"])
        if prev_end:
            arrow(ax, (prev_end, y + 0.053), (cursor, y + 0.053), PALETTE["line_dark"], lw=0.9)
        prev_end = cursor + w
        cursor += w + 0.040

    ax.plot([0.150, 0.822], [0.602, 0.602], color=PALETTE["line"], lw=1.0)
    for x, lab in [(0.150, "raw archive"), (0.345, "event logs"), (0.540, "window sequence"), (0.712, "expert/rule labels"), (0.822, "outputs")]:
        ax.add_patch(Circle((x, 0.602), 0.010, fc=PALETTE["green"], ec=PALETTE["white"], lw=0.5))
        small_label(ax, x, 0.566, lab, fs=5.4)

    box(ax, 0.130, 0.390, 0.210, 0.095, "offline chronological replay", "historical windows are replayed\nin original time order", fc=PALETTE["white"], ec=PALETTE["blue"], fs=6.7, body_fs=5.3, title_color=PALETTE["blue"])
    box(ax, 0.395, 0.390, 0.170, 0.095, "model set", "DI-MAS, baselines,\nablations", fc=PALETTE["violet_soft"], ec=PALETTE["violet"], fs=6.7, body_fs=5.3, title_color=PALETTE["violet"])
    box(ax, 0.620, 0.390, 0.205, 0.095, "evaluation", "event consistency, violation rate,\nsensor_check, latency", fc=PALETTE["gold_soft"], ec=PALETTE["gold"], fs=6.7, body_fs=5.3, title_color=PALETTE["gold"])
    arrow(ax, (0.235, 0.602), (0.235, 0.485), PALETTE["blue"], lw=1.0)
    arrow(ax, (0.340, 0.438), (0.395, 0.438), PALETTE["violet"], lw=1.0)
    arrow(ax, (0.565, 0.438), (0.620, 0.438), PALETTE["gold"], lw=1.0)

    box(ax, 0.165, 0.180, 0.165, 0.070, "baseline models", "rules / ML / LLM+RAG", fc=PALETTE["green_soft"], ec=PALETTE["green"], fs=6.2, body_fs=4.8, title_color=PALETTE["green"])
    box(ax, 0.395, 0.180, 0.165, 0.070, "ablation models", "No HR / No isolation / No QC", fc=PALETTE["violet_soft"], ec=PALETTE["violet"], fs=6.2, body_fs=4.8, title_color=PALETTE["violet"])
    box(ax, 0.625, 0.180, 0.165, 0.070, "online demo", "2-6 h live API demo", fc=PALETTE["white"], ec=PALETTE["teal"], fs=6.2, body_fs=4.8, title_color=PALETTE["teal"])
    arrow(ax, (0.480, 0.390), (0.248, 0.250), PALETTE["green"], lw=0.8, rad=0.06)
    arrow(ax, (0.480, 0.390), (0.478, 0.250), PALETTE["violet"], lw=0.8)
    arrow(ax, (0.735, 0.700), (0.708, 0.250), PALETTE["teal"], lw=0.85, rad=-0.10)

    small_label(ax, 0.500, 0.115, "Long-term evaluation uses archived continuous records; short online demonstration verifies real-time operability.", fs=5.8)
    return save_figure(fig, "figure3_monitoring_evaluation_protocol")


def write_foundation_and_strategy(paths: dict[str, dict[str, str]]) -> None:
    foundation = """# S0 Paper Foundation Report

## Source-Fact Lock

- Target study: DI-MAS, a domain-isolated multi-agent framework for continuous physiological early warning in oyster aquaculture.
- Core monitoring variables: water temperature, salinity, pH, and oyster heart rate.
- Auxiliary fields: conductivity/TDS for salinity consistency and sensor plausibility; event logs for maintenance, weather-related and operational context.
- Experimental design: one formal monitoring tank as the primary data source; one maintenance tank for spare oysters, not a modelling data source.
- Monitoring protocol: 3-5 d run-in/adaptation, then 30 d formal continuous monitoring.
- Sampling route: minute-level raw observations are archived; ten-minute feature windows are submitted to DI-MAS/Dify API.
- Heart-rate route: CNY-70 infrared reflective measurement is used as a physiological evidence layer; individual baselines precede group-level aggregation.
- Software route: raw observations enter a server/database first; deterministic code computes window summaries and quality flags; Dify receives structured summaries rather than uncontrolled raw context.
- Evaluation route: long-term validation uses chronological offline replay of the 30 d records; a short 2-6 h online demonstration verifies real-time ingestion and inference.

## Forbidden or Caption-Only Content

- Do not draw dissolved oxygen, hypoxia, CO2 acidification, N2 deoxygenation, or low-oxygen risk as current inputs or validated functions.
- Do not depict the maintenance tank as a second data source.
- Do not imply full 30 d online LLM inference unless that is actually performed.
- Do not use heart rate as ground-truth labels; it is an input/evidence layer.
- Do not draw conductivity or TDS as independent ecological stressors.

## Readiness

State: S0_FOUNDATION_READY_WITH_RISK.

Residual risks: final sensor field names, heart-rate sampling rate, event-log format, database schema and actual online-demo duration remain to be filled after hardware/software integration.
"""
    risk = """# Framework Figure Risk Register

| Risk | Figure Impact | Mitigation |
| --- | --- | --- |
| Dissolved oxygen accidentally reappears as a core input | Contradicts current experiment and procurement decision | Exclude DO from all visible input blocks; mention only in limitations/future work |
| Maintenance tank is read as a second experimental group | Weakens one-primary-data-source design | Do not place maintenance tank in main figure; if needed, caption-only |
| Dify is shown as a raw database | Misstates software boundary | Show database/window builder before Dify API |
| Heart-rate channels are averaged too early | Loses individual-baseline contribution | Use individual channels and baseline-normalized features |
| Multi-agent diagram becomes a list of prompts | Hides mechanism innovation | Show field-level router, domain boundaries, structured outputs, adjudication and memory gate |
| Evaluation diagram suggests a fully labelled supervised dataset | Overclaims label quality | Show event logs, expert/rule labels and replay protocol without fabricating accuracy claims |
"""
    strategy = """# S1 Figure Strategy Matrix

| Figure | Manuscript Role | Layout Grammar | Main Reader Question | Density Budget | Connector Strategy |
| --- | --- | --- | --- | --- | --- |
| Fig. 1 | Experimental sensing and data chain | left-to-right physical-to-digital pipeline | Where do the data come from, and how do they reach the model? | medium, compact physical setup | one canonical path: sensors -> database -> window -> API/report |
| Fig. 2 | Core DI-MAS mechanism | parallel domain lanes with adjudication | Why is the framework more than a single LLM prompt? | medium, mechanism-focused | router fans out fields; agents converge to adjudicator; memory is dashed gated flow |
| Fig. 3 | Validation protocol | timeline plus online/offline branches | How is the system evaluated without overclaiming full online inference? | sparse-to-medium | time order first; replay/evaluation branch second; online demo as separate branch |

## Visual Policy

- Surface: formal publication line-art schematic, white background, thin strokes, sparse color and compact labels.
- Repetition: 8 heart-rate channels are represented by exemplar oysters and a label, not eight full duplicated pipelines.
- Variables and metrics stay as labels/tags, not peer modules.
- Arrows carry only supported relations from the source-fact lock.
- Captions carry detailed explanations; in-image labels remain short.
"""
    captions = """# 图注草案

**图1 连续监测系统与数据链路。** 主监测水槽接入海水水质探头和牡蛎红外心率采集通道，水温、盐度、pH 与个体心率结果以分钟级原始记录进入数据库。服务器端对原始记录、事件日志和质量控制标记进行归档，并生成 10 min 窗口特征后调用 Dify API 形成结构化风险报告。

**图2 DI-MAS 的领域隔离推理机制。** 窗口特征首先经字段级路由器分配给水质背景、生理应激和传感器可信性智能体。每个智能体只接收本领域允许字段并输出结构化证据，仲裁智能体对证据一致性、领域越权、传感器可信性和人工审核记忆进行综合判断，最终输出 normal、watch、warning、sensor_check 或 uncertain 状态。

**图3 连续监测与评价协议。** 实验包括 3-5 d 预运行和 30 d 正式连续监测。长期评价阶段采用按真实时间顺序排列的历史窗口进行离线回放，并在同一窗口序列上比较 DI-MAS、基线模型和消融模型；短时在线演示用于验证实时采集、入库、窗口生成和 API 推理链路的可运行性。
"""

    manifest = {
        "project_id": "DI-MAS_figures",
        "asset_dir": str(ASSET_DIR),
        "figures": paths,
        "visiomaster_note": "Local Microsoft Visio was not detected; scene JSON files are provided for later reconstruction.",
        "style": "formal publication line-art schematic",
    }

    (FOUNDATION_DIR / "paper-foundation-report.md").write_text(foundation, encoding="utf-8")
    (FOUNDATION_DIR / "framework-figure-risk-register.md").write_text(risk, encoding="utf-8")
    (STRATEGY_DIR / "figure-strategy-matrix.md").write_text(strategy, encoding="utf-8")
    (ASSET_DIR / "figure_captions_CN.md").write_text(captions, encoding="utf-8")
    (RUN_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def make_scene_json() -> None:
    scenes = {
        "figure1_continuous_monitoring_data_chain": {
            "page": {"width": 7.2, "height": 4.35, "units": "in"},
            "style_profile": "paper_white_line_art",
            "nodes": [
                {"id": "main_tank", "component": "group_container", "label": "main monitoring tank", "bbox": [0.055, 0.47, 0.29, 0.33]},
                {"id": "water_probe", "component": "process_box", "label": "T / salinity / pH", "bbox": [0.10, 0.58, 0.04, 0.16]},
                {"id": "oyster_hr_group", "component": "grouped_exemplar", "label": "8 heart-rate channels", "bbox": [0.18, 0.54, 0.13, 0.16]},
                {"id": "rs485_probe", "component": "process_box", "label": "RS485 probe\\n1-min water-quality records", "bbox": [0.415, 0.70, 0.155, 0.095]},
                {"id": "stm32_hr", "component": "process_box", "label": "STM32 heart-rate\\nADC, filtering, peak detection", "bbox": [0.415, 0.54, 0.155, 0.095]},
                {"id": "event_log", "component": "process_box", "label": "event log\\nmaintenance, weather notes", "bbox": [0.415, 0.38, 0.155, 0.095]},
                {"id": "database", "component": "database", "label": "database\\nraw + cleaned tables", "bbox": [0.615, 0.49, 0.128, 0.18]},
                {"id": "window_builder", "component": "process_box", "label": "window builder\\n10-min features and QC flags", "bbox": [0.785, 0.65, 0.145, 0.09]},
                {"id": "dify_api", "component": "process_box", "label": "Dify API\\nstructured model call", "bbox": [0.785, 0.50, 0.145, 0.09]},
                {"id": "risk_report", "component": "process_box", "label": "risk report\\nstate, evidence, action", "bbox": [0.785, 0.35, 0.145, 0.09]},
            ],
            "edges": [
                {"from": "water_probe", "to": "rs485_probe", "label": "1-min raw observations"},
                {"from": "oyster_hr_group", "to": "stm32_hr", "label": "per-oyster HR"},
                {"from": "rs485_probe", "to": "database", "label": "archive"},
                {"from": "stm32_hr", "to": "database", "label": "archive"},
                {"from": "event_log", "to": "database", "label": "event context"},
                {"from": "database", "to": "window_builder", "label": "10-min aggregation"},
                {"from": "window_builder", "to": "dify_api", "label": "structured summary"},
                {"from": "dify_api", "to": "risk_report", "label": "risk state"},
            ],
        },
        "figure2_domain_isolated_reasoning": {
            "page": {"width": 7.2, "height": 4.25, "units": "in"},
            "style_profile": "paper_white_line_art",
            "nodes": [
                {"id": "window", "component": "process_box", "label": "10-min window"},
                {"id": "router", "component": "process_box", "label": "field-level router"},
                {"id": "water_agent", "component": "group_container", "label": "water-context agent"},
                {"id": "physiology_agent", "component": "group_container", "label": "physiology agent"},
                {"id": "plausibility_agent", "component": "group_container", "label": "sensor-plausibility agent"},
                {"id": "violation_gate", "component": "decision_gate", "label": "violation gate"},
                {"id": "adjudicator", "component": "process_box", "label": "evidence adjudicator"},
                {"id": "verified_memory", "component": "process_box", "label": "verified memory"},
                {"id": "outputs", "component": "output_group", "label": "normal/watch/warning/sensor_check/uncertain"},
            ],
            "edges": [
                {"from": "window", "to": "router", "label": "window features"},
                {"from": "router", "to": "water_agent", "label": "T/salinity/pH/event tags"},
                {"from": "router", "to": "physiology_agent", "label": "baseline-normalized HR"},
                {"from": "router", "to": "plausibility_agent", "label": "quality flags"},
                {"from": "water_agent", "to": "adjudicator", "label": "structured evidence"},
                {"from": "physiology_agent", "to": "adjudicator", "label": "structured evidence"},
                {"from": "plausibility_agent", "to": "adjudicator", "label": "structured evidence"},
                {"from": "plausibility_agent", "to": "violation_gate", "label": "unsupported claims"},
                {"from": "verified_memory", "to": "adjudicator", "label": "human-approved cases", "style": "dashed"},
                {"from": "adjudicator", "to": "outputs", "label": "final risk state"},
            ],
        },
        "figure3_monitoring_evaluation_protocol": {
            "page": {"width": 7.2, "height": 4.15, "units": "in"},
            "style_profile": "paper_white_line_art",
            "nodes": [
                {"id": "run_in", "component": "process_box", "label": "run-in\\n3-5 d"},
                {"id": "monitoring", "component": "process_box", "label": "formal monitoring\\n30 d"},
                {"id": "cleaning", "component": "process_box", "label": "data cleaning"},
                {"id": "windows", "component": "process_box", "label": "10-min windows"},
                {"id": "offline_replay", "component": "process_box", "label": "offline chronological replay"},
                {"id": "model_set", "component": "process_box", "label": "DI-MAS, baselines, ablations"},
                {"id": "evaluation", "component": "process_box", "label": "evaluation metrics"},
                {"id": "online_demo", "component": "process_box", "label": "2-6 h online demo"},
            ],
            "edges": [
                {"from": "run_in", "to": "monitoring", "label": "start formal stage"},
                {"from": "monitoring", "to": "cleaning", "label": "archive"},
                {"from": "cleaning", "to": "windows", "label": "time alignment"},
                {"from": "windows", "to": "offline_replay", "label": "historical window sequence"},
                {"from": "offline_replay", "to": "model_set", "label": "same chronological inputs"},
                {"from": "model_set", "to": "evaluation", "label": "comparison"},
                {"from": "windows", "to": "online_demo", "label": "live chain"},
            ],
        },
    }
    for name, scene in scenes.items():
        (SCENE_DIR / f"{name}.scene.json").write_text(json.dumps(scene, ensure_ascii=False, indent=2), encoding="utf-8")

    note = """# VisioMaster 使用说明

本机未检测到 Microsoft Visio，因此本轮没有直接导出 `.vsdx`。本目录提供每张图的 `*.scene.json`，它记录了页面尺寸、主要节点、组件类型和连线语义。后续如果在安装 Visio 的 Windows 环境中继续处理，可按以下原则重建：

1. 以 `scene.json` 的节点和连线为语义蓝本，不要整张贴图。
2. 先重建容器、主节点和主箭头，再补充短标签。
3. 保持白底、细线、少量颜色和可读小字号。
4. 不要新增 DO、低氧、CO2 酸化或第二数据桶等当前论文未验证内容。
5. 如果导入 SVG 到 Visio，请优先拆分为可编辑形状；不能拆分时以 `scene.json` 手工重画更稳。
"""
    (SCENE_DIR / "README_visiomaster.md").write_text(note, encoding="utf-8")


def make_contact_sheet(paths: dict[str, dict[str, str]]) -> str:
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.3))
    for ax, (name, p) in zip(axes, paths.items()):
        ax.imshow(mpimg.imread(p["png"]))
        ax.set_title(name.replace("_", " "), fontsize=8, color=PALETTE["ink"])
        ax.axis("off")
    fig.tight_layout(pad=0.5)
    out = ASSET_DIR / "contact_sheet_v9.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    return str(out)


def main() -> None:
    ensure_dirs()
    paths = {
        "figure1": make_figure1(),
        "figure2": make_figure2(),
        "figure3": make_figure3(),
    }
    paths["contact_sheet"] = {"png": make_contact_sheet(paths)}
    write_foundation_and_strategy(paths)
    make_scene_json()
    print(json.dumps({"asset_dir": str(ASSET_DIR), "run_dir": str(RUN_DIR), "figures": paths}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
