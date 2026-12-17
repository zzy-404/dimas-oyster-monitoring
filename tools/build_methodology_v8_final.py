# -*- coding: utf-8 -*-
"""生成 DI-MAS 正式论文口吻的中文方法论 DOCX。"""

from __future__ import annotations

from pathlib import Path
import textwrap

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle, Ellipse
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
PAPER_DIR = ROOT / "论文"
ASSET_DIR = PAPER_DIR / "methodology_assets_v8"
OUT_DOCX = PAPER_DIR / "DI-MAS_Methodology_v8_0_正式方法论_CN.docx"

FONT_CN = "Microsoft YaHei"
PALETTE = {
    "ink": "#1F2937",
    "muted": "#5B667A",
    "line": "#C8D1DE",
    "blue": "#1F5A99",
    "blue_soft": "#EAF2FB",
    "green": "#2E7D58",
    "green_soft": "#ECF6F0",
    "red": "#B64342",
    "red_soft": "#FBEDEC",
    "violet": "#6046A6",
    "violet_soft": "#F0EDFA",
    "gold": "#B88900",
    "gold_soft": "#FFF7E0",
    "gray": "#F7F9FC",
    "dark": "#3B4351",
}


mpl.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans", "Microsoft YaHei", "sans-serif"],
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "font.size": 7,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "legend.frameon": False,
    }
)


def _wrap(text: str, width: int = 28) -> str:
    return "\n".join(textwrap.wrap(text, width=width, break_long_words=False))


def box(ax, x, y, w, h, title, body="", fc="#FFFFFF", ec=None, lw=1.0, fs=7.2, title_color=None):
    ec = ec or PALETTE["line"]
    title_color = title_color or PALETTE["ink"]
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.015,rounding_size=0.022", fc=fc, ec=ec, lw=lw)
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * (0.64 if body else 0.50), title, ha="center", va="center", fontsize=fs, weight="bold", color=title_color)
    if body:
        ax.text(x + w / 2, y + h * 0.31, body, ha="center", va="center", fontsize=fs - 0.8, color=PALETTE["muted"], linespacing=1.25)
    return patch


def arrow(ax, start, end, color=None, lw=1.1, rad=0.0):
    color = color or PALETTE["dark"]
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=8,
            color=color,
            lw=lw,
            connectionstyle=f"arc3,rad={rad}",
            shrinkA=2,
            shrinkB=2,
        )
    )


def panel(ax, label, title):
    ax.text(0.02, 0.98, label, transform=ax.transAxes, fontsize=9, weight="bold", va="top", color=PALETTE["ink"])
    ax.text(0.075, 0.98, title, transform=ax.transAxes, fontsize=9.2, weight="bold", va="top", color=PALETTE["ink"])


def save_fig(fig, name: str) -> Path:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    stem = ASSET_DIR / name
    fig.savefig(stem.with_suffix(".svg"), bbox_inches="tight")
    fig.savefig(stem.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(stem.with_suffix(".png"), dpi=450, bbox_inches="tight")
    plt.close(fig)
    return stem.with_suffix(".png")


def make_fig1_framework() -> Path:
    fig = plt.figure(figsize=(7.2, 4.6))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    panel(ax, "a", "Continuous sensing, data storage and DI-MAS inference")
    ax.text(0.075, 0.925, "Minute-level observations are archived; ten-minute windows are submitted for structured inference.", fontsize=7.0, color=PALETTE["muted"])

    zone_specs = [
        (0.04, 0.18, 0.23, 0.64, "Experimental monitoring", PALETTE["blue_soft"], PALETTE["blue"]),
        (0.315, 0.18, 0.22, 0.64, "Data layer", PALETTE["green_soft"], PALETTE["green"]),
        (0.585, 0.18, 0.23, 0.64, "DI-MAS reasoning", PALETTE["violet_soft"], PALETTE["violet"]),
        (0.855, 0.18, 0.11, 0.64, "Decision", PALETTE["gold_soft"], PALETTE["gold"]),
    ]
    for x, y, w, h, title, fc, ec in zone_specs:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.025", fc=fc, ec=ec, lw=0.9))
        ax.text(x + 0.015, y + h - 0.045, title, fontsize=7.4, weight="bold", color=ec)

    box(ax, 0.065, 0.62, 0.18, 0.09, "Water quality", "temperature, salinity, pH", ec=PALETTE["blue"])
    box(ax, 0.065, 0.47, 0.18, 0.09, "Oyster heart rate", "individual infrared channels", ec=PALETTE["red"])
    box(ax, 0.065, 0.32, 0.18, 0.09, "Event log", "maintenance and weather-related events", ec=PALETTE["blue"])

    box(ax, 0.34, 0.63, 0.17, 0.08, "Raw tables", "minute-level records", ec=PALETTE["green"])
    box(ax, 0.34, 0.49, 0.17, 0.08, "Window features", "mean, range, slope, flags", ec=PALETTE["green"])
    box(ax, 0.34, 0.35, 0.17, 0.08, "Quality control", "missing, spike, drift, stuck", ec=PALETTE["green"])

    box(ax, 0.61, 0.64, 0.18, 0.08, "Water-context agent", "temperature-salinity-pH evidence", ec=PALETTE["violet"])
    box(ax, 0.61, 0.50, 0.18, 0.08, "Physiology agent", "baseline-normalized heart rate", ec=PALETTE["violet"])
    box(ax, 0.61, 0.36, 0.18, 0.08, "Plausibility agent", "sensor-quality interpretation", ec=PALETTE["violet"])
    box(ax, 0.61, 0.22, 0.18, 0.08, "Adjudicator", "evidence hierarchy and final state", fc="#FFFFFF", ec=PALETTE["gold"], title_color=PALETTE["gold"])

    box(ax, 0.875, 0.56, 0.07, 0.10, "Risk", "state", fc="#FFFFFF", ec=PALETTE["gold"])
    box(ax, 0.875, 0.39, 0.07, 0.10, "Action", "advice", fc="#FFFFFF", ec=PALETTE["gold"])
    box(ax, 0.875, 0.22, 0.07, 0.10, "Log", "trace", fc="#FFFFFF", ec=PALETTE["gold"])

    for y in [0.665, 0.515, 0.365]:
        arrow(ax, (0.245, y), (0.335, y), PALETTE["dark"])
    for y in [0.67, 0.53, 0.39]:
        arrow(ax, (0.51, y), (0.605, y), PALETTE["dark"])
    arrow(ax, (0.70, 0.36), (0.70, 0.305), PALETTE["dark"])
    arrow(ax, (0.79, 0.26), (0.87, 0.60), PALETTE["gold"], rad=-0.08)
    arrow(ax, (0.79, 0.26), (0.87, 0.44), PALETTE["gold"], rad=0.0)
    arrow(ax, (0.79, 0.26), (0.87, 0.27), PALETTE["gold"], rad=0.08)

    ax.text(0.34, 0.245, "Database tables retain raw observations and model run logs.", fontsize=6.4, color=PALETTE["muted"])
    ax.text(0.61, 0.165, "Only structured summaries, not unrestricted raw context, are exposed to agents.", fontsize=6.4, color=PALETTE["muted"])
    return save_fig(fig, "figure1_framework")


def make_fig2_domain() -> Path:
    fig = plt.figure(figsize=(7.2, 4.2))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    panel(ax, "b", "Domain isolation and conflict-aware adjudication")

    agents = [
        (0.06, "Water-context analyst", "Allowed: temperature, salinity, pH, event timing\nForbidden: disease, mortality or oxygen-risk claims", PALETTE["blue"], PALETTE["blue_soft"]),
        (0.37, "Physiology analyst", "Allowed: individual baseline shifts and group response\nForbidden: environmental causality or pathogen claims", PALETTE["red"], PALETTE["red_soft"]),
        (0.68, "Sensor-plausibility analyst", "Allowed: missingness, spike, drift and channel faults\nForbidden: biological-stress attribution", PALETTE["dark"], PALETTE["gray"]),
    ]
    for x, title, body, ec, fc in agents:
        box(ax, x, 0.50, 0.25, 0.28, title, body, fc=fc, ec=ec, lw=1.1, fs=7.0, title_color=ec)
        box(ax, x + 0.02, 0.39, 0.21, 0.065, "Structured JSON", "claims, evidence, violations, confidence", ec=ec, fs=6.5)
        arrow(ax, (x + 0.125, 0.50), (x + 0.125, 0.455), ec)

    # 信息隔离墙
    for x in [0.335, 0.645]:
        ax.plot([x, x], [0.36, 0.82], color=PALETTE["line"], lw=1.0, ls="--")
        ax.text(x, 0.84, "information\nbarrier", fontsize=5.9, color=PALETTE["muted"], ha="center")

    box(ax, 0.24, 0.18, 0.52, 0.12, "Cross-domain adjudicator", "checks format validity, sensor plausibility, agent consistency, retrieved evidence and approved case memory", fc=PALETTE["violet_soft"], ec=PALETTE["violet"], fs=7.4, title_color=PALETTE["violet"])
    for x in [0.185, 0.495, 0.805]:
        arrow(ax, (x, 0.39), (0.50, 0.30), PALETTE["dark"], rad=0.05 if x < 0.5 else -0.05)
    box(ax, 0.08, 0.08, 0.24, 0.055, "normal / watch / warning", ec=PALETTE["green"], fs=6.6)
    box(ax, 0.38, 0.08, 0.24, 0.055, "sensor_check / uncertain", ec=PALETTE["gold"], fs=6.6)
    box(ax, 0.68, 0.08, 0.24, 0.055, "pending case memory", ec=PALETTE["violet"], fs=6.6)
    arrow(ax, (0.50, 0.18), (0.20, 0.135), PALETTE["green"], rad=0.05)
    arrow(ax, (0.50, 0.18), (0.50, 0.135), PALETTE["gold"])
    arrow(ax, (0.50, 0.18), (0.80, 0.135), PALETTE["violet"], rad=-0.05)
    return save_fig(fig, "figure2_domain_isolation")


def make_fig3_protocol() -> Path:
    fig = plt.figure(figsize=(7.2, 3.7))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    panel(ax, "c", "Monitoring protocol and chronological evaluation")

    stages = [
        (0.06, 0.62, "System run-in", "3-5 d\nprobe stability, heart-rate sealing, data upload"),
        (0.28, 0.62, "Continuous monitoring", "30 d\nminute-level raw data and event logs"),
        (0.52, 0.62, "Window generation", "10 min\nsummary features and QC flags"),
        (0.74, 0.62, "Online inference", "API call\nstructured risk report"),
    ]
    for x, y, title, body in stages:
        box(ax, x, y, 0.18, 0.16, title, body, fc="#FFFFFF", ec=PALETTE["blue"], fs=6.8, title_color=PALETTE["blue"])
    for s, e in [((0.24, 0.70), (0.28, 0.70)), ((0.46, 0.70), (0.52, 0.70)), ((0.70, 0.70), (0.74, 0.70))]:
        arrow(ax, s, e, PALETTE["dark"])

    ax.plot([0.10, 0.90], [0.45, 0.45], color=PALETTE["line"], lw=1.2)
    for x, lab in [(0.10, "raw records"), (0.32, "event anchors"), (0.55, "window sequence"), (0.78, "model outputs"), (0.90, "review labels")]:
        ax.add_patch(Circle((x, 0.45), 0.012, fc=PALETTE["green"], ec="white", lw=0.7))
        ax.text(x, 0.40, lab, ha="center", va="top", fontsize=6.4, color=PALETTE["muted"])

    box(ax, 0.10, 0.19, 0.26, 0.12, "Baseline comparison", "threshold rules, machine learning, single-LLM and LLM-RAG baselines", fc=PALETTE["green_soft"], ec=PALETTE["green"], fs=6.8, title_color=PALETTE["green"])
    box(ax, 0.41, 0.19, 0.24, 0.12, "Ablation studies", "domain isolation, heart rate, sensor plausibility and verified memory", fc=PALETTE["violet_soft"], ec=PALETTE["violet"], fs=6.8, title_color=PALETTE["violet"])
    box(ax, 0.70, 0.19, 0.20, 0.12, "Evaluation", "event consistency, domain violation, latency and reproducibility", fc=PALETTE["gold_soft"], ec=PALETTE["gold"], fs=6.8, title_color=PALETTE["gold"])
    arrow(ax, (0.55, 0.45), (0.23, 0.31), PALETTE["green"], rad=0.08)
    arrow(ax, (0.61, 0.45), (0.53, 0.31), PALETTE["violet"], rad=0.05)
    arrow(ax, (0.78, 0.45), (0.80, 0.31), PALETTE["gold"])
    return save_fig(fig, "figure3_protocol")


def set_run_font(run, size=10.5, bold=False, color="000000"):
    run.font.name = FONT_CN
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    run._element.rPr.rFonts.set(qn("w:ascii"), FONT_CN)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_CN)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def configure_doc(doc: Document):
    sec = doc.sections[0]
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.35)
    sec.right_margin = Cm(2.35)
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT_CN
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    normal.paragraph_format.line_spacing = 1.22
    normal.paragraph_format.space_after = Pt(5)
    for name, size, color in [("Heading 1", 15.5, "1F2937"), ("Heading 2", 12.5, "1F5A99"), ("Heading 3", 11, "3B4351")]:
        st = styles[name]
        st.font.name = FONT_CN
        st.font.size = Pt(size)
        st.font.color.rgb = RGBColor.from_string(color)
        st._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
        st.paragraph_format.space_before = Pt(10)
        st.paragraph_format.space_after = Pt(5)


def add_p(doc: Document, text: str, style=None):
    p = doc.add_paragraph(style=style)
    r = p.add_run(text)
    set_run_font(r)
    return p


def add_caption(doc: Document, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    set_run_font(r, size=8.8, color="555555")


def add_comment_placeholder(doc: Document, text: str, comment: str):
    p = doc.add_paragraph()
    r = p.add_run("[待补充：" + text + "]")
    set_run_font(r, size=10, bold=True, color="9B1C1C")
    doc.add_comment(r, text=comment, author="Codex", initials="CX")


def cell_text(cell, text, bold=False):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(text)
    set_run_font(r, size=9.4, bold=bold, color="1F2937")
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_table(doc: Document, headers, rows, widths=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        set_cell_shading(table.rows[0].cells[i], "E8EEF5")
        cell_text(table.rows[0].cells[i], h, bold=True)
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cell_text(cells[i], value)
    if widths:
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()


def title_block(doc: Document):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("3. 材料与方法")
    set_run_font(r, size=18, bold=True, color="1F2937")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("DI-MAS：面向牡蛎养殖实时生理预警的领域隔离多智能体框架")
    set_run_font(r, size=11, color="5B667A")


def build_doc():
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    fig1 = make_fig1_framework()
    fig2 = make_fig2_domain()
    fig3 = make_fig3_protocol()
    doc = Document()
    configure_doc(doc)
    title_block(doc)

    doc.add_heading("3.1 研究对象与任务定义", level=2)
    add_p(doc, "本研究面向牡蛎实验室养殖条件下的连续监测与早期预警问题，构建领域隔离多智能体框架 DI-MAS。研究目标并非证明单一水质因子对牡蛎产生确定因果胁迫，也不承担疾病诊断功能，而是评估多源连续传感数据在实时风险识别、证据解释和传感器异常区分中的方法学价值。系统以水温、盐度、pH 和牡蛎心率为核心输入，将电导率、TDS、心率信号质量和事件记录作为辅助信息，用于数据一致性判断、事件解释和可追溯分析。")
    add_p(doc, "对于任一时间窗口，DI-MAS 输出结构化预警结果，包括风险状态、风险类型、证据摘要、置信度和建议操作。风险状态设置为 normal、watch、warning、sensor_check 和 uncertain。normal 表示当前窗口未见明确异常证据；watch 表示存在需要连续关注的环境或生理偏离；warning 表示多源证据支持较高风险；sensor_check 表示当前窗口首先应排查传感器或数据链路；uncertain 表示证据不足或证据冲突尚不能支持稳定判断。")
    add_comment_placeholder(doc, "牡蛎品种、来源地点、规格范围、入缸日期和驯化条件", "该信息应由正式实验记录补充。建议包括壳长范围、湿质量范围、运输方式、暂养盐度、暂养温度和死亡/替换记录。")

    doc.add_picture(str(fig1), width=Inches(6.25))
    add_caption(doc, "图1. 连续感知、数据保存与 DI-MAS 推理框架。")

    doc.add_heading("3.2 实验监测系统", level=2)
    add_p(doc, "实验系统由一个正式监测水槽和一个个体维持水槽组成。正式监测水槽用于获取论文的主要数据流，水槽内放置待观测牡蛎，并安装海水多参数探头和红外心率采集模块。个体维持水槽用于维持同批次牡蛎的基本活性和必要替补，不纳入主要建模与统计评价。该设计旨在降低小规模方法验证阶段的系统复杂度，同时保证正式监测水槽的数据来源、设备条件和评价边界清晰。")
    add_p(doc, "正式监测水槽中计划布设 10 至 12 只牡蛎，其中 8 只接入红外心率传感器。若实验过程中出现传感器脱落、个体死亡或长期信号质量不足，正式心率分析至少保留 6 只有效个体。实验开始前设置 3 至 5 天系统预运行期，用于检查探头稳定性、心率传感器封装、供电、数据上传和数据库写入流程；正式监测期设定为 30 天。")
    add_comment_placeholder(doc, "水槽容积、海水配制方式、温度控制范围、换水频率和投喂策略", "这部分属于方法可复现信息，需要按实际执行填写。若不投喂或低频投喂，也应说明控制理由。")

    doc.add_heading("3.3 水质与心率数据采集", level=2)
    add_p(doc, "水质数据由海水版多参数探头采集，核心记录变量包括水温、盐度和 pH。电导率和 TDS 随探头同步保存，但在本文中不作为独立生态风险变量解释，仅用于盐度读数一致性、传感器漂移和原始数据追溯。水质记录以 1 min 为原始采样间隔，所有记录均保留原始时间戳。")
    add_p(doc, "牡蛎心率采用红外反射式传感方案采集。传感器安装于牡蛎心脏对应壳体区域，通过孔位读取软体组织反射信号的周期性变化。该方案不要求红外光穿透完整贝壳。传感器正面光学窗口需保持有效暴露，背面焊点、引脚和线缆出口需进行防水封装，以降低海水浸泡、漏电和光学串扰对信号的影响。心率原始信号经模拟放大、滤波和微控制器采样后，通过数字滤波与峰值检测得到每只牡蛎的分钟级心率结果。")
    add_p(doc, "心率分析采用个体基线而非固定通用阈值。对每只接入传感器的牡蛎，系统先建立个体基线，再计算窗口心率相对于自身基线的偏移、标准化分数、信号质量和异常持续时间。群体层面进一步计算异常个体数量、异常个体比例和群体中位偏移。该处理方式用于降低个体差异对预警判断的干扰。")
    add_comment_placeholder(doc, "多参数探头品牌型号、量程、精度、校准方式和导出字段名", "收到设备后应按说明书和导出 Excel 表头填写，避免在论文中使用模糊描述。")
    add_comment_placeholder(doc, "心率采集电路参数、采样率、滤波范围、峰值检测规则和信号质量阈值", "应按硬件调试后的最终版本填写。若预实验阶段发生调整，建议记录版本号。")

    doc.add_heading("3.4 数据管理与十分钟窗口构建", level=2)
    add_p(doc, "原始数据不直接由大语言模型处理，而是首先写入数据库并由确定性程序完成窗口统计。每 10 min 生成一个分析窗口，窗口特征包括均值、中位数、最大值、最小值、标准差、斜率、变化幅度、有效样本数和缺失率。仅使用窗口均值会掩盖短时突变，因此极值、斜率、突跳标记和数据质量标记均保留为模型输入。")
    add_p(doc, "数据库至少包含水质原始表、心率原始表、事件记录表、窗口特征表、DI-MAS 调用日志表和病例记忆表。水质和心率原始表用于保存分钟级传感器记录；事件记录表用于标记换水、加淡水、设备维护、断电、探头校准和天气相关事件；窗口特征表用于保存送入模型的结构化摘要；调用日志表用于保存每次模型输入、输出、延迟和工作流版本；病例记忆表用于保存经人工复核的典型事件。")
    add_comment_placeholder(doc, "数据库类型、表结构、API 输入 JSON 样例和部署环境", "正式写入论文前，应以实际服务器和数据库实现为准。API 密钥不应暴露在网页前端。")

    doc.add_heading("3.5 DI-MAS 领域隔离推理框架", level=2)
    add_p(doc, "DI-MAS 由水质背景智能体、生理应激智能体、传感器可信性智能体和跨域仲裁智能体组成。前三个智能体分别接收受限字段和对应知识库，以避免无证据跨域归因。水质背景智能体解释水温、盐度和 pH 的变化趋势及其与事件记录的时间关系；生理应激智能体解释牡蛎心率相对于个体基线的变化及群体响应；传感器可信性智能体判断缺失、突跳、卡死、漂移和通道不一致等数据质量问题。")
    add_p(doc, "每个领域智能体均输出结构化结果，包括判断声明、证据字段、不支持声明、领域越权标记和置信度。仲裁智能体接收三个智能体的结构化输出，并按照证据层级进行综合判断。若传感器可信性证据提示数据链路异常，仲裁过程优先输出 sensor_check 或 uncertain；若水质背景与心率证据在时间上相互支持，则根据证据强度输出 watch 或 warning；若证据不足或智能体输出存在冲突，则降低置信度并给出复核建议。")
    doc.add_picture(str(fig2), width=Inches(6.25))
    add_caption(doc, "图2. 领域隔离智能体与冲突感知仲裁机制。")

    doc.add_heading("3.6 人工门控病例记忆", level=2)
    add_p(doc, "病例记忆用于提高重复事件的解释一致性，但不允许模型输出直接进入正式记忆库。DI-MAS 的候选案例首先写入待审核记忆区，经人工复核后才可进入已验证记忆区。复核依据包括证据是否充分、是否存在领域越权、建议操作是否可执行以及事件记录是否支持该解释。被拒绝或证据不足的案例被保留为不可检索记录，以减少错误解释在后续推理中的累积。")
    add_p(doc, "在线推理时，系统可检索已验证记忆中与当前窗口相似的历史案例，作为仲裁智能体的辅助证据。记忆检索不替代当前窗口的传感器证据，也不作为风险标签来源。该设计使系统能够在保留人工审核边界的前提下利用历史经验。")

    doc.add_heading("3.7 实时推理与历史回放评价", level=2)
    add_p(doc, "实时运行阶段由外部服务器定时调用 DI-MAS 工作流接口。服务器每 10 min 将最新窗口摘要、近期历史窗口和事件上下文提交至工作流，工作流返回统一结构化风险报告。该接口设计用于验证系统具备实时采集、入库、窗口生成、模型推理和结果展示能力。")
    add_p(doc, "模型评价阶段采用同一批 30 天历史数据进行时间顺序回放。所有基线模型、消融模型和完整 DI-MAS 均按真实时间顺序接收相同窗口输入，以保证比较公平。该策略避免将不同部署条件引入模型比较，同时保留连续监测任务的时间结构。")
    doc.add_picture(str(fig3), width=Inches(6.25))
    add_caption(doc, "图3. 连续监测、实时推理与离线时间顺序回放评价流程。")

    doc.add_heading("3.8 基线模型、消融实验与评价指标", level=2)
    add_p(doc, "为评估 DI-MAS 的结构贡献，本文设置五类基线模型和四类消融模型。基线模型包括基于固定阈值的物联网规则模型、传统机器学习模型、时序异常检测模型、单体大语言模型和单体大语言模型加检索增强模型。消融模型分别移除领域隔离、心率证据、传感器可信性模块和已验证病例记忆，用于分析关键设计对预警一致性、解释质量和误归因控制的影响。")
    add_table(
        doc,
        ["模型类别", "设置", "评价目的"],
        [
            ["规则基线", "仅使用水温、盐度和 pH 的固定阈值", "评估多智能体方法相对传统报警的增益"],
            ["传统机器学习", "使用窗口数值特征进行分类或异常检测", "评估结构化数值模型的基线能力"],
            ["单体 LLM", "单一模型接收完整窗口摘要", "评估无隔离推理的越权和误归因风险"],
            ["NoDomainIsolation", "取消字段和知识边界", "评估领域隔离的必要性"],
            ["NoHeartRate", "移除牡蛎心率特征", "评估生理证据层贡献"],
            ["NoSensorPlausibility", "移除传感器可信性判断", "评估数据质量防线贡献"],
            ["NoEpisodicMemory", "移除已验证病例记忆", "评估历史案例对重复事件解释一致性的作用"],
        ],
        widths=[3.8, 5.5, 6.0],
    )
    add_p(doc, "评价指标包括数据完整率、有效心率个体数、事件窗口识别一致性、误报率、漏报率、领域越权率、不支持声明比例、结构化输出有效率、传感器异常识别率、单窗口推理延迟和接口调用成功率。若正式实验中事件数量不足以支持稳定分类指标，预警性能将以案例级证据链、专家复核一致性和消融前后错误类型变化为主进行报告。")
    add_comment_placeholder(doc, "事件标签规则、专家复核人员、复核流程和一致性统计方法", "这是审稿人判断评价可靠性的关键。若没有正式专家标注，应明确写成规则初筛与人工复核相结合。")

    doc.add_heading("3.9 可复现性与研究边界", level=2)
    add_p(doc, "为保证方法可复现，实验期间将保存原始导出文件、数据库备份、窗口特征生成脚本、Dify 工作流配置、模型版本、API 调用日志和人工事件记录。数据清洗不覆盖原始数据，异常值剔除、插补和窗口丢弃规则以脚本形式记录。")
    add_p(doc, "本研究的结论边界限定于小规模实验室连续监测和方法学验证。当前版本不接入溶解氧传感器，因此不验证低氧预警；单一正式监测水槽不能代表养殖场规模部署；自制心率采集链路可能受到封装稳定性、个体差异和光学噪声影响。上述限制将在讨论中作为后续多水槽、多季节和现场验证的基础。")

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT_DOCX)
    print(OUT_DOCX)


if __name__ == "__main__":
    build_doc()
