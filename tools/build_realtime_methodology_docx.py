# -*- coding: utf-8 -*-
"""生成 DI-MAS 实时监测版中文方法论 DOCX。"""

from __future__ import annotations

from pathlib import Path
import math
import textwrap

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
PAPER_DIR = ROOT / "论文"
ASSET_DIR = PAPER_DIR / "methodology_assets_v7"
OUT_DOCX = PAPER_DIR / "DI-MAS_Methodology_v7_0_实时监测版_CN.docx"

FONT_MAIN = "Microsoft YaHei"
FONT_FALLBACK = "SimSun"
FONT_PATH = Path("C:/Windows/Fonts/msyh.ttc")
if not FONT_PATH.exists():
    FONT_PATH = Path("C:/Windows/Fonts/simhei.ttf")

COLORS = {
    "ink": "24303F",
    "muted": "596579",
    "blue": "2F80ED",
    "blue_light": "EAF3FF",
    "green": "219653",
    "green_light": "EAF7EE",
    "orange": "F2994A",
    "orange_light": "FFF4E8",
    "red": "C0392B",
    "red_light": "FDEDEC",
    "purple": "7B61FF",
    "purple_light": "F1EEFF",
    "gray_line": "CAD2DF",
    "gray_fill": "F5F7FA",
}


def rgb(hex_color: str) -> tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    if FONT_PATH.exists():
        return ImageFont.truetype(str(FONT_PATH), size=size)
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for ch in text:
        trial = current + ch
        if draw.textbbox((0, 0), trial, font=fnt)[2] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = ch
    if current:
        lines.append(current)
    return lines


def draw_center_text(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: str = COLORS["ink"],
    line_gap: int = 8,
) -> None:
    x1, y1, x2, y2 = box
    max_width = x2 - x1 - 28
    lines: list[str] = []
    for part in text.split("\n"):
        lines.extend(wrap_text(draw, part, fnt, max_width))
    heights = [draw.textbbox((0, 0), line, font=fnt)[3] - draw.textbbox((0, 0), line, font=fnt)[1] for line in lines]
    total_h = sum(heights) + line_gap * max(0, len(lines) - 1)
    y = y1 + (y2 - y1 - total_h) // 2
    for line, h in zip(lines, heights):
        w = draw.textbbox((0, 0), line, font=fnt)[2]
        draw.text((x1 + (x2 - x1 - w) // 2, y), line, font=fnt, fill=rgb(fill))
        y += h + line_gap


def rounded_box(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
    body: str = "",
    fill: str = COLORS["gray_fill"],
    outline: str = COLORS["gray_line"],
    title_color: str = COLORS["ink"],
    radius: int = 24,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=rgb(fill), outline=rgb(outline), width=3)
    x1, y1, x2, y2 = box
    title_font = font(30, bold=True)
    body_font = font(24)
    if body:
        draw_center_text(draw, (x1 + 10, y1 + 18, x2 - 10, y1 + 72), title, title_font, title_color, 4)
        draw_center_text(draw, (x1 + 16, y1 + 80, x2 - 16, y2 - 14), body, body_font, COLORS["muted"], 6)
    else:
        draw_center_text(draw, box, title, title_font, title_color, 6)


def arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color: str = COLORS["muted"], width: int = 5) -> None:
    draw.line([start, end], fill=rgb(color), width=width)
    sx, sy = start
    ex, ey = end
    angle = math.atan2(ey - sy, ex - sx)
    size = 18
    p1 = (ex, ey)
    p2 = (int(ex - size * math.cos(angle - math.pi / 6)), int(ey - size * math.sin(angle - math.pi / 6)))
    p3 = (int(ex - size * math.cos(angle + math.pi / 6)), int(ey - size * math.sin(angle + math.pi / 6)))
    draw.polygon([p1, p2, p3], fill=rgb(color))


def save_png(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def make_architecture_figure() -> Path:
    W, H = 2400, 1500
    img = Image.new("RGB", (W, H), rgb("FFFFFF"))
    draw = ImageDraw.Draw(img)
    title_font = font(44, bold=True)
    draw.text((90, 55), "图1  DI-MAS 实时监测与多智能体预警架构", font=title_font, fill=rgb(COLORS["ink"]))
    draw.text((92, 115), "1分钟原始采集保留，10分钟窗口触发 Dify 工作流；数值计算由服务器完成，解释与仲裁由受限智能体完成。", font=font(27), fill=rgb(COLORS["muted"]))

    # 层级背景
    bands = [
        (70, 190, 2330, 390, "传感与事件层", COLORS["blue_light"]),
        (70, 440, 2330, 665, "数据与特征层", COLORS["green_light"]),
        (70, 720, 2330, 1085, "DI-MAS 推理层", COLORS["purple_light"]),
        (70, 1140, 2330, 1400, "输出与记忆层", COLORS["orange_light"]),
    ]
    for x1, y1, x2, y2, label, fill_c in bands:
        draw.rounded_rectangle((x1, y1, x2, y2), radius=24, fill=rgb(fill_c), outline=rgb(COLORS["gray_line"]), width=2)
        draw.text((x1 + 25, y1 + 18), label, font=font(28, bold=True), fill=rgb(COLORS["ink"]))

    sensor_boxes = [
        ((170, 255, 590, 350), "五合一海水探头", "温度、盐度、pH\n电导率/TDS辅助"),
        ((710, 255, 1130, 350), "红外心率采集", "CNY-70 + STM32\n每只牡蛎独立通道"),
        ((1250, 255, 1670, 350), "事件日志", "换水、加淡水、维护\n暴雨模拟/标签"),
        ((1790, 255, 2210, 350), "网页/服务器接入", "统一时间戳\nAPI 网关"),
    ]
    for box, title, body in sensor_boxes:
        rounded_box(draw, box, title, body, fill="FFFFFF", outline=COLORS["blue"])

    data_boxes = [
        ((210, 505, 660, 610), "原始数据库", "保存1分钟水质、心率\n不删除瞬时突变"),
        ((805, 505, 1255, 610), "10分钟窗口特征", "均值、极值、斜率\n缺失率、突跳标记"),
        ((1400, 505, 1850, 610), "数据质量控制", "卡死、漂移、越界\n盐度-电导率一致性"),
    ]
    for box, title, body in data_boxes:
        rounded_box(draw, box, title, body, fill="FFFFFF", outline=COLORS["green"])

    agent_boxes = [
        ((185, 805, 595, 930), "水质背景智能体", "只解释温度、盐度、pH\n不输出低氧结论"),
        ((700, 805, 1110, 930), "生理应激智能体", "个体心率基线偏移\n群体异常比例"),
        ((1215, 805, 1625, 930), "传感器可信性智能体", "识别探头/心率通道\n缺失、突跳、漂移"),
        ((1760, 790, 2180, 955), "仲裁智能体", "证据分级、冲突处理\n输出最终风险状态"),
    ]
    for box, title, body in agent_boxes:
        rounded_box(draw, box, title, body, fill="FFFFFF", outline=COLORS["purple"])

    output_boxes = [
        ((210, 1205, 620, 1335), "网页看板", "实时曲线、风险状态\n人工复核入口"),
        ((760, 1205, 1170, 1335), "统一输出", "normal / watch / warning\nsensor_check / uncertain"),
        ((1310, 1205, 1720, 1335), "运行日志", "输入窗口、模型响应\n延迟、成本、版本"),
        ((1860, 1205, 2220, 1335), "病例记忆", "pending 经人工审核后\n进入 verified"),
    ]
    for box, title, body in output_boxes:
        rounded_box(draw, box, title, body, fill="FFFFFF", outline=COLORS["orange"])

    # 主流程箭头
    for s, e in [
        ((590, 302), (700, 302)),
        ((1130, 302), (1240, 302)),
        ((1670, 302), (1780, 302)),
        ((1995, 350), (1535, 500)),
        ((660, 558), (795, 558)),
        ((1255, 558), (1390, 558)),
        ((1625, 860), (1750, 860)),
        ((1970, 955), (1970, 1195)),
        ((1170, 1270), (1300, 1270)),
        ((1720, 1270), (1850, 1270)),
    ]:
        arrow(draw, s, e, COLORS["muted"])
    for x in [390, 905, 1420]:
        arrow(draw, (x, 610), (x, 795), COLORS["muted"])
    arrow(draw, (1630, 558), (1970, 780), COLORS["muted"])
    arrow(draw, (1970, 1195), (965, 1335), COLORS["orange"])

    out = ASSET_DIR / "figure1_architecture.png"
    save_png(img, out)
    return out


def make_experiment_figure() -> Path:
    W, H = 2200, 1300
    img = Image.new("RGB", (W, H), rgb("FFFFFF"))
    draw = ImageDraw.Draw(img)
    draw.text((90, 55), "图2  两桶连续监测实验平台", font=font(44, bold=True), fill=rgb(COLORS["ink"]))
    draw.text((92, 115), "主桶作为正式数据源；备用桶只维持备用牡蛎，不进入主模型训练与评价。", font=font(27), fill=rgb(COLORS["muted"]))

    def bucket(cx: int, top: int, label: str, color: str, body: list[str]) -> None:
        # 桶体
        draw.ellipse((cx - 350, top, cx + 350, top + 120), outline=rgb(color), width=8, fill=rgb("F8FBFF"))
        draw.rectangle((cx - 350, top + 60, cx + 350, top + 560), outline=rgb(color), width=8, fill=rgb("F8FBFF"))
        draw.ellipse((cx - 350, top + 500, cx + 350, top + 620), outline=rgb(color), width=8, fill=rgb("EAF6FF"))
        draw.text((cx - 300, top + 40), label, font=font(34, bold=True), fill=rgb(color))
        y = top + 150
        for line in body:
            draw.text((cx - 285, y), "• " + line, font=font(28), fill=rgb(COLORS["ink"]))
            y += 56
        # 牡蛎示意
        for i in range(10):
            ox = cx - 250 + (i % 5) * 120
            oy = top + 430 + (i // 5) * 62
            draw.ellipse((ox, oy, ox + 70, oy + 38), fill=rgb("D9E2EC"), outline=rgb("93A4B7"), width=3)

    bucket(
        620,
        260,
        "主桶：正式连续监测",
        COLORS["blue"],
        [
            "10-12只牡蛎，其中8只接入心率",
            "海水版多参数探头长期浸没",
            "冷水器、过滤器、打氧机维持环境",
            "30天正式记录，前置3-5天预运行",
        ],
    )
    bucket(
        1580,
        260,
        "备用桶：备用个体维持",
        COLORS["green"],
        [
            "8-10只备用牡蛎，不接心率",
            "平时保证打氧和必要换水",
            "必要时短时接入冷水/过滤设备",
            "不作为主分析数据源",
        ],
    )

    # 传感器与服务器
    rounded_box(draw, (285, 925, 965, 1045), "主桶传感器", "水质数据 + 8通道心率 + 事件日志", fill=COLORS["blue_light"], outline=COLORS["blue"])
    rounded_box(draw, (1235, 925, 1915, 1045), "服务器与数据库", "统一时间戳、原始数据保存、10分钟窗口生成", fill=COLORS["orange_light"], outline=COLORS["orange"])
    rounded_box(draw, (760, 1110, 1440, 1225), "Dify 工作流", "每10分钟调用一次，返回风险等级、解释和建议", fill=COLORS["purple_light"], outline=COLORS["purple"])
    arrow(draw, (965, 985), (1230, 985), COLORS["muted"])
    arrow(draw, (1575, 1045), (1275, 1110), COLORS["muted"])
    arrow(draw, (965, 1110), (620, 1045), COLORS["orange"])

    out = ASSET_DIR / "figure2_experimental_setup.png"
    save_png(img, out)
    return out


def make_timeline_figure() -> Path:
    W, H = 2200, 1100
    img = Image.new("RGB", (W, H), rgb("FFFFFF"))
    draw = ImageDraw.Draw(img)
    draw.text((90, 55), "图3  1分钟采集与10分钟窗口调用策略", font=font(44, bold=True), fill=rgb(COLORS["ink"]))
    draw.text((92, 115), "原始分钟级数据用于追溯和离线回放；Dify 只接收压缩后的10分钟窗口摘要，以降低成本并保留突变信息。", font=font(27), fill=rgb(COLORS["muted"]))

    x0, y = 160, 350
    gap = 165
    draw.line((x0, y, x0 + gap * 10, y), fill=rgb(COLORS["gray_line"]), width=8)
    for i in range(11):
        x = x0 + i * gap
        draw.ellipse((x - 17, y - 17, x + 17, y + 17), fill=rgb(COLORS["blue"]), outline=rgb(COLORS["blue"]), width=2)
        draw.text((x - 42, y + 34), f"t+{i}分", font=font(22), fill=rgb(COLORS["muted"]))
    draw.text((x0, y - 90), "1分钟原始采样点", font=font(30, bold=True), fill=rgb(COLORS["blue"]))

    rounded_box(draw, (260, 520, 760, 670), "原始记录表", "每分钟保存一次，不用平均值替代原始值", fill=COLORS["blue_light"], outline=COLORS["blue"])
    rounded_box(draw, (850, 520, 1350, 670), "窗口特征计算", "均值、最大、最小、斜率、缺失率、质量标记", fill=COLORS["green_light"], outline=COLORS["green"])
    rounded_box(draw, (1440, 520, 1940, 670), "调用 Dify API", "每10分钟一次，输入窗口摘要和事件标签", fill=COLORS["purple_light"], outline=COLORS["purple"])
    rounded_box(draw, (560, 800, 1640, 930), "离线回放评价", "30天历史窗口按真实时间顺序逐条输入基线模型、消融模型和完整 DI-MAS，比较输出稳定性、解释质量和事件一致性。", fill=COLORS["orange_light"], outline=COLORS["orange"])
    arrow(draw, (760, 595), (840, 595), COLORS["muted"])
    arrow(draw, (1350, 595), (1430, 595), COLORS["muted"])
    arrow(draw, (1690, 670), (1360, 800), COLORS["orange"])
    arrow(draw, (510, 520), (510, 390), COLORS["blue"])
    arrow(draw, (1100, 520), (1100, 390), COLORS["green"])
    arrow(draw, (1690, 520), (1690, 390), COLORS["purple"])

    out = ASSET_DIR / "figure3_sampling_window.png"
    save_png(img, out)
    return out


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False, color: str = "000000") -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if len(text) < 12 else WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(text)
    set_run_font(run, bold=bold, color=color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def set_run_font(run, size: int = 10, bold: bool = False, color: str = "000000") -> None:
    run.font.name = FONT_MAIN
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_MAIN)
    run._element.rPr.rFonts.set(qn("w:ascii"), FONT_MAIN)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_MAIN)


def configure_doc(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(1.25)
    section.footer_distance = Cm(1.25)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT_MAIN
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_MAIN)
    normal.paragraph_format.line_spacing = 1.18
    normal.paragraph_format.space_after = Pt(5)

    for style_name, size, color in [
        ("Heading 1", 16, "1F4D78"),
        ("Heading 2", 13, "2E74B5"),
        ("Heading 3", 11.5, "1F4D78"),
    ]:
        style = styles[style_name]
        style.font.name = FONT_MAIN
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_MAIN)
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(5)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("DI-MAS 方法论中文初稿 v7.0（实时监测版）")
    set_run_font(run, size=8, color="777777")


def add_title(doc: Document) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run("DI-MAS：面向牡蛎养殖实时生理预警的领域隔离多智能体方法论")
    set_run_font(r, size=18, bold=True, color="0B2545")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("中文方法论初稿 v7.0｜实时监测版｜后续可按实验结果继续修订")
    set_run_font(r, size=10, color="666666")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("目标期刊：Smart Agricultural Technology；当前阶段：方法学框架、实验流程与软件评价方案定稿前草案")
    set_run_font(r, size=9, color="666666")


def add_callout(doc: Document, title: str, body: str, fill: str = "F4F6F9") -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    p = cell.paragraphs[0]
    r = p.add_run(title + "：")
    set_run_font(r, size=10.5, bold=True, color="1F4D78")
    r = p.add_run(body)
    set_run_font(r, size=10, color="24303F")
    doc.add_paragraph()


def add_para(doc: Document, text: str, style: str | None = None) -> None:
    p = doc.add_paragraph(style=style)
    r = p.add_run(text)
    set_run_font(r, size=10.5, color="222222")


def add_bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.first_line_indent = Cm(-0.25)
        r = p.add_run(item)
        set_run_font(r, size=10.2, color="222222")


def add_numbered(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.first_line_indent = Cm(-0.25)
        r = p.add_run(item)
        set_run_font(r, size=10.2, color="222222")


def add_placeholder(doc: Document, text: str, comment: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.25)
    r = p.add_run("【待补充】" + text)
    set_run_font(r, size=10, bold=True, color="9B1C1C")
    doc.add_comment(r, text=comment, author="Codex", initials="CX")


def add_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    set_run_font(r, size=9, color="555555")


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        set_cell_shading(hdr[i], "E8EEF5")
        set_cell_text(hdr[i], h, bold=True, color="1F4D78")
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            set_cell_text(cells[i], val)
    if widths:
        for row in table.rows:
            for idx, width in enumerate(widths):
                row.cells[idx].width = Cm(width)
    doc.add_paragraph()


def build_doc() -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    fig1 = make_architecture_figure()
    fig2 = make_experiment_figure()
    fig3 = make_timeline_figure()

    doc = Document()
    configure_doc(doc)
    add_title(doc)
    add_callout(
        doc,
        "本文方法论的一句话论证",
        "本研究构建一个以分钟级水质和牡蛎心率连续记录为基础的实时监测链路，通过10分钟窗口特征、领域隔离智能体、传感器可信性判断和仲裁机制，实现面向牡蛎养殖的可解释早期风险预警；其验证边界限定为小规模主桶连续监测、短时在线演示和历史数据时间顺序回放。",
        fill="EAF3FF",
    )
    add_callout(
        doc,
        "当前版本边界",
        "本文不把溶解氧作为核心输入，不声称识别低氧风险；不把心率当作真值标签；不声称单主桶结果可直接外推到大规模养殖场。电导率和TDS仅作为盐度一致性和传感器可信性辅助字段。",
        fill="FFF4E8",
    )

    doc.add_heading("3. 材料与方法", level=1)
    doc.add_heading("3.1 研究任务与系统边界", level=2)
    add_para(
        doc,
        "本研究面向牡蛎实验室连续养殖监测场景，任务不是对单一水质因子进行受控胁迫归因，也不是诊断特定疾病，而是在真实连续数据流中识别需要关注的环境波动、生理偏离和传感器异常。系统输入包括水温、盐度、pH、牡蛎个体心率、心率信号质量、事件日志以及探头附带的电导率和TDS等辅助字段；系统输出为结构化风险状态、风险类型、置信度、证据摘要和建议操作。"
    )
    add_para(
        doc,
        "DI-MAS 的核心设计原则是“确定性计算负责数值，领域隔离智能体负责解释，仲裁智能体负责合并证据”。因此，窗口统计、缺失值、极值、斜率、心率基线偏移和传感器质量标记由服务器端程序计算；大语言模型智能体只在已约束的字段和知识库范围内解释证据，避免把数据噪声、设备故障或事件标签直接写成生物胁迫结论。"
    )
    add_bullets(
        doc,
        [
            "主要研究对象：主桶中连续养殖的牡蛎个体及其分钟级水质和心率记录。",
            "核心变量：水温、盐度、pH、牡蛎心率。",
            "辅助字段：电导率、TDS、心率信号质量、事件标签、电池/设备状态。",
            "主要输出：normal、watch、warning、sensor_check、uncertain 等预警状态。",
            "验证方式：30天历史窗口按时间顺序回放、短时在线演示、基线模型比较和消融实验。",
        ],
    )

    doc.add_picture(str(fig1), width=Inches(6.35))
    add_caption(doc, "图1. DI-MAS 实时监测与多智能体预警架构示意图。")

    doc.add_heading("3.2 两桶连续监测实验系统", level=2)
    add_para(
        doc,
        "实验平台采用两桶方案，而不是多桶受控胁迫方案。主桶作为正式数据源，用于连续记录水质和牡蛎心率；备用桶用于维持备用牡蛎并提供必要替补，不进入主模型训练与主要评价。这样的设计降低了硬件成本和维护复杂度，同时把第一篇论文的重点集中在实时数据链路和多智能体预警框架的可复现验证上。"
    )
    add_para(
        doc,
        "主桶建议放置10-12只牡蛎，其中8只安装红外心率采集模块，最低保留6只有效心率个体用于正式分析。备用桶建议放置8-10只牡蛎，平时主要保证打氧、换水和必要的温度维持；备用桶中的个体不接入心率传感器，也不作为主模型评价数据源。正式实验前设置3-5天预运行期，用于检查探头长期浸没、心率防水封装、供电稳定性、数据入库和Dify调用流程；正式监测期以30天连续记录为核心。"
    )
    add_placeholder(
        doc,
        "牡蛎来源、品种、壳长范围、湿质量范围、驯化盐度和实验开始日期。",
        "这部分需要等实际采购和入缸后填写，不能提前编。建议记录养殖场/市场来源、规格范围、到货时间、暂养时间和死亡/替换情况。",
    )
    add_placeholder(
        doc,
        "主桶和备用桶的实际容积、海水配制方式、换水频率、投喂策略和水温控制目标。",
        "这些属于方法可复现信息。若不投喂或少投喂，也应说明原因和周期。",
    )
    doc.add_picture(str(fig2), width=Inches(6.35))
    add_caption(doc, "图2. 两桶连续监测实验平台与传感器部署示意图。")

    add_table(
        doc,
        ["组成", "主桶", "备用桶", "论文用途"],
        [
            ["牡蛎", "10-12只，8只接心率", "8-10只，不接心率", "主桶作为正式数据源；备用桶仅作替补"],
            ["水质探头", "海水版多参数探头", "可不长期接入", "主桶记录水温、盐度、pH等"],
            ["心率采集", "CNY-70红外反射式方案", "不接入", "形成生理证据层"],
            ["环境维持", "冷水、过滤、打氧长期运行", "打氧为主，必要时短时过滤/降温", "降低非研究性死亡风险"],
            ["数据角色", "正式建模与评价", "不进入主分析", "避免备用桶数据稀疏造成混淆"],
        ],
        widths=[2.0, 4.0, 4.0, 5.0],
    )

    doc.add_heading("3.3 传感器、心率采集与事件记录", level=2)
    doc.add_heading("3.3.1 水质传感器与核心变量", level=3)
    add_para(
        doc,
        "主桶使用海水版多参数探头连续记录水温、盐度和pH。电导率和TDS作为探头附带字段同步保存，但不作为独立生态风险变量进入论文主论证；它们主要用于盐度读数一致性检查、探头漂移识别和数据追溯。若探头平台只能导出Excel文件，该流程仍然可接受，但必须保证时间戳完整、字段单位明确、导出文件可追溯，并在服务器端或后处理脚本中统一导入数据库。"
    )
    add_placeholder(
        doc,
        "五合一探头最终品牌型号、量程、精度、海水版确认信息、软件导出字段名和时间戳格式。",
        "收到设备后把商家参数页、导出Excel表头和1分钟采样设置截图保存下来，后面可直接写入方法和补充材料。",
    )
    doc.add_heading("3.3.2 牡蛎心率采集", level=3)
    add_para(
        doc,
        "牡蛎心率采集采用CNY-70红外反射式传感思路，参考已有红外心率测定研究，将心率作为生理证据层纳入预警系统。该硬件部分不是本文的核心原创点，本文的重点在于把可获得的个体心率信号与水质背景、传感器可信性和多智能体仲裁结合，形成连续预警框架。"
    )
    add_para(
        doc,
        "实际安装时，传感器并非让红外光照穿牡蛎壳体，而是在心脏对应位置钻孔，使CNY-70正面窗口朝向孔位并读取组织反射变化。防水封装应保护传感器背面、焊点和线缆出口，同时避免透明树脂覆盖正面光学窗口造成发射端到接收端的光学串扰。正式实验不应依赖面包板，建议使用焊接小板、洞洞板或定制小板，并将放大、滤波和主控电路放置在干燥盒内。"
    )
    add_para(
        doc,
        "心率原始光电信号经模拟放大、滤波和STM32采样后，在数字端进行带通滤波和峰值检测，最终按每只牡蛎每分钟输出一次心率结果。后续分析不直接把8只牡蛎粗暴平均为单条曲线，而是先为每只牡蛎建立个体基线，再计算相对自身基线的偏移、Z分数、信号质量和群体异常比例。"
    )
    add_placeholder(
        doc,
        "心率电路最终采样率、滤波参数、峰值检测算法、心率有效范围、信号质量评分规则和封装材料。",
        "这部分应等师弟完成硬件调试后写成真实参数。若某些参数在预实验中调整，应记录版本。",
    )
    doc.add_heading("3.3.3 事件日志与天气/暴雨模拟标签", level=3)
    add_para(
        doc,
        "事件日志用于解释连续数据中的非生物扰动，包括换水、加淡水、设备断电、过滤器维护、冷水器启停、探头校准、心率传感器脱落、异常天气和人为模拟事件。对于暴雨场景，可通过向主桶加入适量淡水模拟短时盐度下降，并在事件日志中标记“暴雨模拟”或“加淡水事件”。该标签只能作为解释上下文，不能单独触发warning；系统必须同时检查盐度、pH、水温和心率是否出现可观测变化。"
    )
    add_placeholder(
        doc,
        "暴雨模拟是否执行、淡水加入量、加入方式、持续时间和伦理/安全控制。",
        "如果后续不做暴雨模拟，就把这段改成仅记录真实天气和维护事件；不要写成已执行实验。",
    )

    doc.add_heading("3.4 实时数据链路与数据库设计", level=2)
    add_para(
        doc,
        "实时链路采用“分钟级原始数据保存 + 十分钟窗口推理”的设计。水质探头和心率系统每1分钟产生一次带时间戳的原始记录，服务器先将原始记录写入数据库，再按10分钟滚动或固定窗口生成摘要特征，并调用Dify工作流API。这样既能避免每分钟调用大模型造成成本和延迟压力，又能保留原始数据用于突变追溯、异常复核和离线时间顺序回放。"
    )
    doc.add_picture(str(fig3), width=Inches(6.35))
    add_caption(doc, "图3. 分钟级采集、十分钟窗口特征和Dify API调用策略。")
    add_para(
        doc,
        "Dify不承担原始传感器数据库的角色。原始水质、原始心率、窗口特征、Dify输入、Dify输出、人工事件日志和人工审核结果都应在师弟服务器或本地数据库中保存。Dify作为实时分析与解释层，通过工作流API接收窗口摘要并返回结构化结论。API密钥只应保存在服务器端，不应暴露在网页前端。"
    )
    add_table(
        doc,
        ["数据表", "主要字段", "作用"],
        [
            ["water_quality_raw", "timestamp, water_temp, salinity, ph_value, conductivity, tds", "保存1分钟水质原始记录"],
            ["heart_rate_raw", "timestamp, oyster_id, heart_rate, signal_quality", "保存每只牡蛎心率结果"],
            ["event_log", "start_time, end_time, event_label, operator_note", "保存换水、暴雨模拟、维护和故障"],
            ["window_features", "window_start, window_end, mean/min/max/slope, flags", "保存10分钟窗口摘要"],
            ["dimas_run_log", "request_json, response_json, latency, workflow_version", "保存每次Dify调用和返回"],
            ["case_memory", "case_status, evidence, reviewer, decision", "保存待审核和已审核案例"],
        ],
        widths=[3.3, 6.8, 5.4],
    )
    add_placeholder(
        doc,
        "最终数据库类型、服务器部署方式、API接口样例JSON和网页数据展示方案。",
        "等师弟给出网页/API方案后，应把这里改成真实实现。推荐服务器主动调用Dify Workflow API。",
    )

    doc.add_heading("3.5 十分钟窗口特征与数据质量控制", level=2)
    add_para(
        doc,
        "每个10分钟窗口至少包含水温、盐度、pH和心率的均值、最小值、最大值、标准差、斜率和有效样本数。只使用窗口均值是不够的，因为短时突变可能被平均值抹平；因此必须同时保留极值、变化率、缺失率和突跳标记。若某窗口内有效样本数不足，系统应降低置信度或输出sensor_check/uncertain，而不是强行给出生物风险解释。"
    )
    add_para(
        doc,
        "心率特征按个体建立。对第i只牡蛎，系统先在稳定适应期或正式记录早期建立个体基线，再计算窗口心率均值相对基线的偏移和Z分数。群体层面则统计异常个体数量、异常个体比例、群体中位偏移和异常持续时间。该设计避免把牡蛎个体差异误写成环境胁迫，也为NoHeartRate消融实验提供明确比较对象。"
    )
    add_bullets(
        doc,
        [
            "水质窗口特征：均值、中位数、最大值、最小值、标准差、斜率、突跳标记、缺失率。",
            "心率窗口特征：个体均值、个体基线偏移、Z分数、信号质量、群体异常比例、异常持续时间。",
            "传感器可信性特征：missing_rate、stuck_flag、spike_flag、out_of_range、drift_flag、salinity_conductivity_consistency。",
            "事件上下文特征：event_label、event_elapsed_time、maintenance_flag、rainfall_simulation_flag。",
        ],
    )

    doc.add_heading("3.6 DI-MAS领域隔离多智能体框架", level=2)
    add_para(
        doc,
        "DI-MAS由三个领域隔离解释智能体和一个仲裁智能体组成。三个解释智能体分别处理水质背景、生理应激和传感器可信性；它们只接收本领域允许字段，并挂载对应知识库。仲裁智能体接收三个解释智能体的结构化输出，检查证据冲突、领域越权和不支持结论，再生成最终风险状态。该架构的目标不是增加智能体数量，而是在架构层面限制无证据跨域归因。"
    )
    add_table(
        doc,
        ["模块", "允许解释", "禁止越界", "消融对应"],
        [
            ["水质背景智能体", "温度、盐度、pH趋势与事件日志", "不得输出低氧结论，不得单凭标签报警", "A1中取消隔离后观察越权"],
            ["生理应激智能体", "心率基线偏移、群体异常比例、信号质量", "不得推断病原体、污染物来源或确定死亡", "A2移除心率证据"],
            ["传感器可信性智能体", "缺失、突跳、卡死、漂移、通道不一致", "不得把所有异常都解释为生物胁迫", "A3移除此智能体"],
            ["仲裁智能体", "合并证据、降权越权输出、生成最终状态", "不得把低证据窗口写成确定风险", "完整B6与A1-A4比较"],
        ],
        widths=[3.0, 4.2, 4.4, 4.0],
    )
    add_para(
        doc,
        "每个智能体输出结构化JSON，至少包含claims、evidence、unsupported_claims、domain_violations、confidence和recommended_action。仲裁智能体首先检查传感器可信性，如果数据质量不足，则优先输出sensor_check或uncertain；其次检查心率证据与水质背景是否同步或冲突；最后根据证据强度输出normal、watch或warning。"
    )
    add_para(
        doc,
        "情景记忆采用人工门控机制。模型输出不得直接写入正式病例库，只能进入pending_case_memory；经人工复核确认后，典型事件才能进入verified_case_memory，用于后续相似窗口检索和解释一致性增强。被拒绝或证据不足的案例进入rejected_case_memory，避免错误解释在系统中自我强化。"
    )

    doc.add_heading("3.7 Dify工作流实现与统一输出", level=2)
    add_para(
        doc,
        "工作流实现分为输入解析、窗口摘要整理、智能体并行推理、仲裁、输出格式化和日志保存六个阶段。实时部署时，师弟服务器每10分钟向Dify工作流API提交latest_window、recent_history和event_context；Dify返回统一结构化字段，并由服务器写回dimas_run_log和网页看板。离线回放时，历史30天窗口按真实时间顺序逐条提交给同一套工作流或等价脚本，以保证与实时链路的输入格式一致。"
    )
    add_bullets(
        doc,
        [
            "final_route：最终路径，如常规监测、事件关注、传感器检查或人工复核。",
            "risk_level：normal、watch、warning、sensor_check或uncertain。",
            "risk_type：环境波动、生理偏离、传感器异常、证据不足等。",
            "confidence：0-1之间的置信度或分级置信表达。",
            "decision_summary：面向论文和日志的证据摘要。",
            "recommended_action：面向养殖管理者的操作建议。",
            "final_display_message：网页端可直接展示的简明说明。",
            "simple_output_json与final_output_json：用于数据库保存和后续评价。",
        ],
    )
    add_placeholder(
        doc,
        "Dify版本、模型供应商、主模型名称、温度参数、知识库检索设置、工作流API输入字段。",
        "这部分应与实际导入Dify的yml和运行配置一致。若后续换模型供应商，方法中只写最终定稿版本。",
    )

    doc.add_heading("3.8 基线模型与消融实验", level=2)
    add_para(
        doc,
        "完整DI-MAS用于实时监测演示和历史窗口回放评价。基线模型和消融模型不需要全部部署为实时系统，而应使用同一批30天历史窗口按时间顺序离线回放。这样可以保证比较公平：所有模型看到相同的输入窗口、事件日志和评价标签，只比较模型结构带来的差异，而不混入硬件部署差异。"
    )
    add_table(
        doc,
        ["模型", "角色", "比较目的"],
        [
            ["B1 IoT阈值基线", "仅使用规则阈值", "检验多智能体是否优于简单报警"],
            ["B2传统机器学习", "使用窗口数值特征", "检验DI-MAS相对传统分类/异常检测的解释优势"],
            ["B3 LSTM自编码器", "时序异常检测", "检验深度时序模型能否发现异常但解释不足"],
            ["B4单体LLM", "无RAG、无领域隔离", "检验无边界LLM的越权和误归因风险"],
            ["B5单体LLM+RAG", "有知识库但无多智能体仲裁", "检验知识增强是否足以替代领域隔离"],
            ["A1-NoDomainIsolation", "取消领域隔离", "检验字段隔离和边界约束的作用"],
            ["A2-NoHeartRate", "移除心率证据", "检验心率生理证据层贡献"],
            ["A3-NoSensorPlausibility", "移除传感器可信性智能体", "检验传感器异常防线贡献"],
            ["A4-NoEpisodicMemory", "移除已审核病例记忆", "检验记忆对重复事件解释一致性的作用"],
        ],
        widths=[3.6, 4.0, 7.8],
    )
    add_para(
        doc,
        "如果30天数据中重复事件不足，A4记忆消融不应被写成强统计结论，而应降级为案例分析或稳定性分析。若后续希望专门评价“个体基线”的贡献，可另设NoIndividualBaseline补充实验，但当前改进模型文件中A4对应的是情景记忆消融。"
    )

    doc.add_heading("3.9 标注策略与评价指标", level=2)
    add_para(
        doc,
        "评价标签不应由心率直接生成，因为心率本身是模型输入；否则会形成循环论证。事件窗口由人工日志、维护记录、规则初筛和专家复核共同确定。对于可明确记录的事件，如加淡水、换水、设备断电和探头脱落，可使用事件日志作为时间锚点；对于生理风险窗口，应由水质变化、心率偏移、持续时间和人工观察共同支持。"
    )
    add_bullets(
        doc,
        [
            "数据链路指标：记录完整率、缺失率、有效心率个体数、数据库导入成功率。",
            "实时工程指标：单次Dify调用延迟、API失败率、网页展示延迟、日志完整性。",
            "预警一致性指标：与人工事件/专家复核标签的一致性、误报率、漏报率、F1值；仅在标签足够可靠时使用。",
            "解释质量指标：领域越权率、unsupported_claim_rate、证据完整性评分、输出JSON有效率。",
            "传感器可信性指标：已知维护或故障窗口中sensor_check的识别率。",
        ],
    )
    add_para(
        doc,
        "统计分析应服从数据质量。若事件数量充足，可报告Precision、Recall、F1和混淆矩阵；若事件数量有限，则优先报告案例级证据链、专家一致性和消融前后的越权率/误归因率变化。所有性能数字必须等实验数据产生后再填写，初稿阶段不预设结果。"
    )
    add_placeholder(
        doc,
        "专家复核人员、标签规则、事件日志模板、是否有导师/水产学院老师参与标注。",
        "这是审稿人会关心的真值来源。若没有正式专家标注，就把评价写成规则标签+人工复核+案例分析，不要冒充强监督数据集。",
    )

    doc.add_heading("3.10 可复现性、数据管理与伦理边界", level=2)
    add_para(
        doc,
        "为保证可复现性，实验期间应保存原始导出文件、数据库备份、窗口特征脚本、Dify工作流yml、模型版本、API调用日志和人工事件日志。数据清洗不应覆盖原始数据；异常值剔除、插补和窗口丢弃规则应以脚本形式记录，并在论文或补充材料中说明。"
    )
    add_para(
        doc,
        "牡蛎钻孔和传感器固定可能影响个体状态，因此预运行期和恢复期应明确记录。正式分析中，应报告传感器脱落、个体死亡、信号质量不足和替换情况。若某个体心率通道长期质量不足，应从正式心率分析中剔除，但保留剔除原因。本文的伦理边界是小规模实验室养殖方法验证，不应写成已完成养殖场大规模部署。"
    )

    doc.add_heading("3.11 待补充信息清单", level=2)
    add_table(
        doc,
        ["优先级", "待补充项", "为什么重要"],
        [
            ["高", "牡蛎来源、规格、驯化和死亡/替换记录", "决定实验可复现性和样本可信度"],
            ["高", "水质探头型号、量程、精度、导出表头", "决定变量单位和数据质量判断"],
            ["高", "心率硬件采样率、滤波、峰值检测、封装材料", "决定心率证据层是否可信"],
            ["高", "API样例JSON、数据库类型、表结构和服务器部署", "决定实时链路能否落地"],
            ["中", "Dify模型供应商、版本、知识库设置和工作流版本", "决定软件方法可复现"],
            ["中", "事件日志模板和专家复核规则", "决定评价标签可信度"],
            ["中", "短时在线演示时长、延迟和失败重试机制", "决定工程可运行性证据"],
        ],
        widths=[2.0, 6.5, 7.0],
    )

    doc.add_heading("3.12 方法学小结", level=2)
    add_para(
        doc,
        "本方法论将论文主线从多因素受控胁迫实验收束为实时连续监测系统验证。其关键不是堆叠更多传感器变量，而是建立一条可追溯的数据链路：分钟级原始数据保存、十分钟窗口摘要、领域隔离推理、传感器可信性防线、人工门控病例记忆和历史窗口离线回放。该设计既符合当前硬件采购和本科项目可执行性，也能形成面向Smart Agricultural Technology的系统方法学贡献。"
    )

    # 基础结构审计信息写入文档属性不便，这里用隐藏之外的版本说明保留。
    core_props = doc.core_properties
    core_props.title = "DI-MAS 中文方法论 v7.0 实时监测版"
    core_props.subject = "牡蛎养殖实时监测；领域隔离多智能体；Dify工作流"
    core_props.author = "Codex"

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT_DOCX)


if __name__ == "__main__":
    build_doc()
    print(OUT_DOCX)
