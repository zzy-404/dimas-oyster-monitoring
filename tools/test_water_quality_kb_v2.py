from __future__ import annotations

import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KB_PATH = ROOT / "知识库" / "当前版_v2" / "water_quality_expert_knowledge_v2.md"
SOURCE_PATH = ROOT / "知识库" / "当前版_v2" / "water_quality_sources_v2.md"

EXPECTED_IDS = [f"WQ-{index:02d}" for index in range(30)]
REQUIRED_TAGS = (
    "[SEGMENT_ID]",
    "[DOMAIN]",
    "[QUERY_TERMS]",
    "[SOURCE_KEYS]",
    "[EVIDENCE_LEVEL]",
)
CORE_FIELDS = (
    "temperature_c",
    "salinity_ppt",
    "ph",
    "dissolved_oxygen_mg_l",
)
REMOVED_WEATHER_FIELDS = (
    "precipitation_1h",
    "max_hourly_precipitation_24h",
    "official_alert_count",
    "wind_class",
    "wind_dir",
    "weather_summary",
)
ALLOWED_SOURCE_KEYS = {
    "P00",
    "M01",
    *(f"S{index:02d}" for index in range(1, 11)),
    *(f"G{index:02d}" for index in range(1, 7)),
}
MAX_SEGMENT_CHARS = 1200


def split_segments(text: str) -> list[str]:
    parts = re.split(r"(?m)^---\s*$", text)
    return [part.strip() for part in parts if "[SEGMENT_ID]" in part]


def source_keys(segment: str) -> set[str]:
    match = re.search(r"(?m)^\[SOURCE_KEYS\]:\s*(.+?)\s*$", segment)
    if not match:
        return set()
    return set(re.findall(r"\b(?:P|M|S|G)\d{2}\b", match.group(1)))


def main() -> None:
    errors: list[str] = []
    kb_text = KB_PATH.read_text(encoding="utf-8")
    source_text = SOURCE_PATH.read_text(encoding="utf-8")
    segments = split_segments(kb_text)

    ids: list[str] = []
    for index, segment in enumerate(segments, start=1):
        match = re.search(r"\[SEGMENT_ID\]:\s*(WQ-\d{2})", segment)
        if not match:
            errors.append(f"第{index}段缺少合法SEGMENT_ID")
            continue
        segment_id = match.group(1)
        ids.append(segment_id)

        for tag in REQUIRED_TAGS:
            if tag not in segment:
                errors.append(f"{segment_id}缺少{tag}")

        if len(segment) > MAX_SEGMENT_CHARS:
            errors.append(
                f"{segment_id}长度为{len(segment)}字符，超过{MAX_SEGMENT_CHARS}字符"
            )

        keys = source_keys(segment)
        if not keys:
            errors.append(f"{segment_id}没有可解析的来源键")
        unknown_keys = sorted(keys - ALLOWED_SOURCE_KEYS)
        if unknown_keys:
            errors.append(f"{segment_id}含未知来源键：{', '.join(unknown_keys)}")
        for key in keys:
            if f"### {key} |" not in source_text:
                errors.append(f"{segment_id}引用的{key}未在来源审计中定义")

    if ids != EXPECTED_IDS:
        errors.append(f"分段编号不连续：实际为{ids}")
    if len(ids) != len(set(ids)):
        errors.append("存在重复SEGMENT_ID")

    for field in CORE_FIELDS:
        if field not in kb_text:
            errors.append(f"缺少核心字段{field}")

    for field in REMOVED_WEATHER_FIELDS:
        if field in kb_text:
            errors.append(f"仍含已删除天气字段{field}")

    if "status=critical" in kb_text or '"critical"' in kb_text:
        errors.append("知识库仍可能引导输出critical状态")
    if "pH 7.4只能证明" not in kb_text:
        errors.append("缺少pH 7.4幼虫证据的外推限制")
    if "不是“安全以上、危险以下”的通用分界" not in kb_text:
        errors.append("缺少DO 2 mg/L的阈值限制")
    if "不能当成两份独立生态证据" not in kb_text:
        errors.append("缺少盐度与电导率非独立性规则")

    digest = hashlib.sha256(KB_PATH.read_bytes()).hexdigest()
    max_length = max((len(segment) for segment in segments), default=0)

    if errors:
        print("水质知识库v2检查失败：")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("水质知识库v2检查通过")
    print(f"分段数：{len(segments)}")
    print(f"最大分段长度：{max_length}字符")
    print(f"SHA-256：{digest}")


if __name__ == "__main__":
    main()
