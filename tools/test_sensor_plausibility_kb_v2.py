from __future__ import annotations

import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KB_PATH = ROOT / "知识库" / "当前版_v2" / "sensor_plausibility_expert_knowledge_v2.md"
SOURCE_PATH = ROOT / "知识库" / "当前版_v2" / "sensor_plausibility_sources_v2.md"
ACCEPTANCE_PATH = ROOT / "知识库" / "当前版_v2" / "sensor_plausibility_import_acceptance_v2.md"

EXPECTED_IDS = [f"SEN-{index:02d}" for index in range(30)]
REQUIRED_TAGS = (
    "[SEGMENT_ID]",
    "[DOMAIN]",
    "[QUERY_TERMS]",
    "[SOURCE_KEYS]",
    "[EVIDENCE_LEVEL]",
)
ALLOWED_SOURCE_KEYS = {
    "P00",
    *(f"Q{index:02d}" for index in range(1, 8)),
    *(f"D{index:02d}" for index in range(1, 3)),
    *(f"H{index:02d}" for index in range(1, 3)),
}
MAX_SEGMENT_CHARS = 1200

REQUIRED_SNIPPETS = (
    "status=reliable|suspected_fault|fault|uncertain",
    "pattern=none|missing|spike|stuck|drift|gross_range|cross_sensor_inconsistency|heart_rate_signal_quality|multiple|unknown",
    "故障级数据质量结论，不是具体硬件根因结论",
    "不自行设置`signal_quality`阈值",
    "盐度、电导率和TDS不是三份独立证据",
    "DO浓度与DO饱和度不是两份独立证据",
    "共享同一探头、供电、API和时间戳链路",
    "8路分钟级轮询的数据量远低于总线容量",
    "低质量只表示该通道心率不可可靠解释",
    "block_ecological_interpretation",
    "duplicate_records",
    "evidence_strength",
    "summary",
    "unsupported_claims",
    "domain_violations",
)

FORBIDDEN_SNIPPETS = (
    "water_temp",
    "ph_value",
    "oyster_heart_rate",
    "history_count",
    "confirmed_fault",
    "plausible_environmental_change",
    "should_block_risk_reasoning",
    "sensor_fault_score",
    "CNY70",
    "STM32",
    "LM358",
    "PowerLab",
    "LabChart",
    "missing_rate >=",
    "missing_rate>=",
    "status=normal",
    "status=critical",
)

REQUIRED_ACCEPTANCE_SNIPPETS = (
    "blocked_domains",
    "blocked_variables",
    "B6 v1.5必须处理的字段缺口",
)


def split_segments(text: str) -> list[str]:
    parts = re.split(r"(?m)^---\s*$", text)
    return [part.strip() for part in parts if "[SEGMENT_ID]" in part]


def source_keys(segment: str) -> set[str]:
    match = re.search(r"(?m)^\[SOURCE_KEYS\]:\s*(.+?)\s*$", segment)
    if not match:
        return set()
    return set(re.findall(r"\b(?:P|Q|D|H)\d{2}\b", match.group(1)))


def main() -> None:
    errors: list[str] = []
    kb_text = KB_PATH.read_text(encoding="utf-8")
    source_text = SOURCE_PATH.read_text(encoding="utf-8")
    acceptance_text = ACCEPTANCE_PATH.read_text(encoding="utf-8")
    segments = split_segments(kb_text)

    ids: list[str] = []
    for index, segment in enumerate(segments, start=1):
        match = re.search(r"\[SEGMENT_ID\]:\s*(SEN-\d{2})", segment)
        if not match:
            errors.append(f"第{index}段缺少合法 SEGMENT_ID")
            continue
        segment_id = match.group(1)
        ids.append(segment_id)

        for tag in REQUIRED_TAGS:
            if tag not in segment:
                errors.append(f"{segment_id} 缺少 {tag}")

        if "[DOMAIN]: sensor_plausibility" not in segment:
            errors.append(f"{segment_id} DOMAIN 不是 sensor_plausibility")

        if len(segment) > MAX_SEGMENT_CHARS:
            errors.append(
                f"{segment_id} 长度为 {len(segment)} 字符，超过 {MAX_SEGMENT_CHARS}"
            )

        keys = source_keys(segment)
        if not keys:
            errors.append(f"{segment_id} 没有可解析的来源键")
        unknown_keys = sorted(keys - ALLOWED_SOURCE_KEYS)
        if unknown_keys:
            errors.append(f"{segment_id} 含未知来源键：{', '.join(unknown_keys)}")
        for key in keys:
            if f"### {key} |" not in source_text:
                errors.append(f"{segment_id} 引用的 {key} 未在来源审计中定义")

    if ids != EXPECTED_IDS:
        errors.append(f"分段编号不连续：实际为 {ids}")
    if len(ids) != len(set(ids)):
        errors.append("存在重复 SEGMENT_ID")

    for snippet in REQUIRED_SNIPPETS:
        if snippet not in kb_text:
            errors.append(f"缺少必要表述：{snippet}")

    for snippet in FORBIDDEN_SNIPPETS:
        if snippet in kb_text:
            errors.append(f"正文仍包含禁止旧内容：{snippet}")

    for snippet in REQUIRED_ACCEPTANCE_SNIPPETS:
        if snippet not in acceptance_text:
            errors.append(f"导入验收文件缺少结构提醒：{snippet}")

    if "10.1242/bio.020909" not in source_text:
        errors.append("Seo等文献DOI未使用已核验的10.1242/bio.020909")
    if "10.1242/bio.021204" in source_text:
        errors.append("来源审计仍含错误DOI 10.1242/bio.021204")

    allowed_statuses = {"reliable", "suspected_fault", "fault", "uncertain"}
    enum_statuses = set(re.findall(r"\bstatus=([a-z_]+)\b", kb_text))
    bad_statuses = enum_statuses - allowed_statuses
    if bad_statuses:
        errors.append(f"发现未允许的状态：{', '.join(sorted(bad_statuses))}")

    allowed_patterns = {
        "none",
        "missing",
        "spike",
        "stuck",
        "drift",
        "gross_range",
        "cross_sensor_inconsistency",
        "heart_rate_signal_quality",
        "multiple",
        "unknown",
    }
    enum_patterns = set(re.findall(r"\bpattern=([a-z_]+)\b", kb_text))
    bad_patterns = enum_patterns - allowed_patterns
    if bad_patterns:
        errors.append(f"发现未允许的模式：{', '.join(sorted(bad_patterns))}")

    digest = hashlib.sha256(KB_PATH.read_bytes()).hexdigest()
    max_length = max((len(segment) for segment in segments), default=0)

    if errors:
        print("传感器可信性知识库 v2 检查失败：")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("传感器可信性知识库 v2 检查通过")
    print(f"分段数：{len(segments)}")
    print(f"最大分段长度：{max_length} 字符")
    print(f"SHA-256：{digest}")


if __name__ == "__main__":
    main()
