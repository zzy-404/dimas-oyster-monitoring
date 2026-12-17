from __future__ import annotations

import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KB_PATH = ROOT / "知识库" / "当前版_v2" / "physiological_expert_knowledge_v2.md"
SOURCE_PATH = ROOT / "知识库" / "当前版_v2" / "physiological_sources_v2.md"

EXPECTED_IDS = [f"PHY-{index:02d}" for index in range(26)]
REQUIRED_TAGS = (
    "[SEGMENT_ID]",
    "[DOMAIN]",
    "[QUERY_TERMS]",
    "[SOURCE_KEYS]",
    "[EVIDENCE_LEVEL]",
)
ALLOWED_SOURCE_KEYS = {"P00", *(f"H{index:02d}" for index in range(1, 13))}
MAX_SEGMENT_CHARS = 1200

REQUIRED_SNIPPETS = (
    "项目门控规则，不是通用生物损伤阈值",
    "大模型不能重新计算或推翻服务器的异常标记",
    "低质量、缺失通道不能算异常",
    "群体异常比例分母是当前有效个体数",
    "status=normal|watch|warning|uncertain",
    "pattern=stable|group_elevated|group_depressed|mixed|insufficient_valid_individuals|unknown",
    "review_status=resolved|unresolved|sensor_check_required",
    "sensor_artifact_possible",
)

FORBIDDEN_SNIPPETS = (
    "ph_value",
    "pH_associated_stress",
    "heart_rate_elevation",
    "heart_rate_depression",
    "unstable_heart_rate",
    "severe_stress",
    "status = stress",
    "status=stress",
    "status = caution",
    "status=caution",
    "CNY70",
    "PowerLab",
    "LabChart",
    "temperature_c",
    "salinity_ppt",
    "dissolved_oxygen_mg_l",
)


def split_segments(text: str) -> list[str]:
    parts = re.split(r"(?m)^---\s*$", text)
    return [part.strip() for part in parts if "[SEGMENT_ID]" in part]


def source_keys(segment: str) -> set[str]:
    match = re.search(r"(?m)^\[SOURCE_KEYS\]:\s*(.+?)\s*$", segment)
    if not match:
        return set()
    return set(re.findall(r"\b(?:P|H)\d{2}\b", match.group(1)))


def main() -> None:
    errors: list[str] = []
    kb_text = KB_PATH.read_text(encoding="utf-8")
    source_text = SOURCE_PATH.read_text(encoding="utf-8")
    segments = split_segments(kb_text)

    ids: list[str] = []
    for index, segment in enumerate(segments, start=1):
        match = re.search(r"\[SEGMENT_ID\]:\s*(PHY-\d{2})", segment)
        if not match:
            errors.append(f"第{index}段缺少合法 SEGMENT_ID")
            continue
        segment_id = match.group(1)
        ids.append(segment_id)

        for tag in REQUIRED_TAGS:
            if tag not in segment:
                errors.append(f"{segment_id} 缺少 {tag}")

        if "[DOMAIN]: physiological" not in segment:
            errors.append(f"{segment_id} DOMAIN 不是 physiological")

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
            errors.append(f"正文仍包含禁止旧内容或跨域字段：{snippet}")

    if "10.1242/bio.020909" not in source_text:
        errors.append("Seo等文献DOI未使用已核验的10.1242/bio.020909")
    if "10.1242/bio.021204" in source_text:
        errors.append("来源审计仍含错误DOI 10.1242/bio.021204")

    if "pH" in kb_text:
        errors.append("正文仍包含 pH 表述，可能重新引入旧桥接变量")

    allowed_statuses = {"normal", "watch", "warning", "uncertain"}
    allowed_patterns = {
        "stable",
        "group_elevated",
        "group_depressed",
        "mixed",
        "insufficient_valid_individuals",
        "unknown",
        "sensor_artifact_possible",
    }
    enum_like_tokens = set(re.findall(r"\b(?:status|pattern|revised_pattern)=([a-z_]+)\b", kb_text))
    bad_tokens = enum_like_tokens - allowed_statuses - allowed_patterns
    if bad_tokens:
        errors.append(f"发现未允许的枚举值：{', '.join(sorted(bad_tokens))}")

    digest = hashlib.sha256(KB_PATH.read_bytes()).hexdigest()
    max_length = max((len(segment) for segment in segments), default=0)

    if errors:
        print("生理知识库 v2 检查失败：")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("生理知识库 v2 检查通过")
    print(f"分段数：{len(segments)}")
    print(f"最大分段长度：{max_length} 字符")
    print(f"SHA-256：{digest}")


if __name__ == "__main__":
    main()
