from __future__ import annotations

import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KB_PATH = ROOT / "知识库" / "当前版_v2" / "adjudication_expert_knowledge_v2.md"
SOURCE_PATH = ROOT / "知识库" / "当前版_v2" / "adjudication_sources_v2.md"
ACCEPTANCE_PATH = ROOT / "知识库" / "当前版_v2" / "adjudication_import_acceptance_v2.md"

EXPECTED_IDS = [f"ADJ-{index:02d}" for index in range(34)]
REQUIRED_TAGS = (
    "[SEGMENT_ID]",
    "[DOMAIN]",
    "[QUERY_TERMS]",
    "[SOURCE_KEYS]",
    "[EVIDENCE_LEVEL]",
)
ALLOWED_SOURCE_KEYS = {
    *(f"P{index:02d}" for index in range(5)),
    *(f"G{index:02d}" for index in range(1, 7)),
}
MAX_SEGMENT_CHARS = 1200

REQUIRED_SNIPPETS = (
    "不是让三个智能体按状态多数投票",
    "知识库、病例相似度、叙述流畅度和`evidence_strength`均无权取消这些触发",
    "status=normal|watch|warning|sensor_check|uncertain",
    "risk_type=none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence",
    "adjudication_status=final",
    "second_pass_required",
    "sensor_check_required",
    "conflict_type`只允许`sensor_plausibility|water_physio|event_water|knowledge_conflict|memory_conflict",
    "单领域证据足够时可以定为对应单领域风险",
    "不自动证明前者导致后者",
    "`evidence_strength=low|moderate|high`是对证据充分性、可靠性和独立性的有序描述",
    "当`visible_to_agents=false`时",
    "待审病例不得被已审核病例检索，也不得自动晋升",
    "review_status`只允许`resolved|unresolved|sensor_check_required",
    "conflicts_remaining",
    "needs_human_review=true",
    "memory_candidate=null",
    "block_ecological_interpretation",
    "blocked_domains",
    "blocked_variables",
)

FORBIDDEN_SNIPPETS = (
    "hydrometeorological_analyst",
    "hydrometeorological_output",
    "weather_watch_only",
    "weather_watch_context",
    "precipitation_1h",
    "max_hourly_precipitation_24h",
    "AUTO_FINAL",
    "SYSTEM_ERROR",
    "risk_level",
    "recommended_action",
    "memory_update_candidate",
    "fault_score",
    "should_block_risk_reasoning",
    "confirmed_fault",
    "plausible_environmental_change",
    "status=caution",
    "status=critical",
    "risk_type=sensor_fault",
    "confidence >=",
    "confidence <",
    "CNY70",
    "STM32",
    "LM358",
)

REQUIRED_ACCEPTANCE_SNIPPETS = (
    "领域隔离证据仲裁、证据不足、传感器优先和人工复核规则",
    "B6 v1.5建议处理的三个结构缺口",
    "blocked_domains",
    "blocked_variables",
    "相邻十分钟候选",
    "34条验收查询",
)


def split_segments(text: str) -> list[str]:
    parts = re.split(r"(?m)^---\s*$", text)
    return [part.strip() for part in parts if "[SEGMENT_ID]" in part]


def source_keys(segment: str) -> set[str]:
    match = re.search(r"(?m)^\[SOURCE_KEYS\]:\s*(.+?)\s*$", segment)
    if not match:
        return set()
    return set(re.findall(r"\b(?:P|G)\d{2}\b", match.group(1)))


def enum_tokens(text: str, field: str) -> set[str]:
    values: set[str] = set()
    for match in re.finditer(rf"(?<![A-Za-z0-9_]){field}=([a-z_|]+)", text):
        values.update(token for token in match.group(1).split("|") if token)
    return values


def main() -> None:
    errors: list[str] = []
    kb_text = KB_PATH.read_text(encoding="utf-8")
    source_text = SOURCE_PATH.read_text(encoding="utf-8")
    acceptance_text = ACCEPTANCE_PATH.read_text(encoding="utf-8")
    segments = split_segments(kb_text)

    ids: list[str] = []
    for index, segment in enumerate(segments, start=1):
        match = re.search(r"\[SEGMENT_ID\]:\s*(ADJ-\d{2})", segment)
        if not match:
            errors.append(f"第{index}段缺少合法 SEGMENT_ID")
            continue
        segment_id = match.group(1)
        ids.append(segment_id)

        for tag in REQUIRED_TAGS:
            if tag not in segment:
                errors.append(f"{segment_id} 缺少 {tag}")

        if "[DOMAIN]: adjudication" not in segment:
            errors.append(f"{segment_id} DOMAIN 不是 adjudication")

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
            errors.append(f"导入验收文件缺少必要说明：{snippet}")

    allowed_statuses = {"normal", "watch", "warning", "sensor_check", "uncertain"}
    bad_statuses = enum_tokens(kb_text, "status") - allowed_statuses
    if bad_statuses:
        errors.append(f"发现未允许的状态：{', '.join(sorted(bad_statuses))}")

    allowed_risks = {
        "none",
        "water_quality_shift",
        "physiological_deviation",
        "combined_anomaly",
        "sensor_anomaly",
        "insufficient_evidence",
    }
    bad_risks = enum_tokens(kb_text, "risk_type") - allowed_risks
    if bad_risks:
        errors.append(f"发现未允许的风险类型：{', '.join(sorted(bad_risks))}")

    allowed_adjudication = {
        "final",
        "second_pass_required",
        "sensor_check_required",
        "uncertain",
    }
    bad_adjudication = enum_tokens(kb_text, "adjudication_status") - allowed_adjudication
    if bad_adjudication:
        errors.append(f"发现未允许的首轮裁决状态：{', '.join(sorted(bad_adjudication))}")

    allowed_review = {"resolved", "unresolved", "sensor_check_required", "pending"}
    bad_review = enum_tokens(kb_text, "review_status") - allowed_review
    if bad_review:
        errors.append(f"发现未允许的复核状态：{', '.join(sorted(bad_review))}")

    verified_sources = (
        "10.6028/NIST.AI.100-1",
        "10.6028/NIST.AI.600-1",
        "10.1145/3571730",
        "10.1145/3290605.3300233",
        "2005.11401",
        "PMLR 235:11733-11763",
    )
    for citation in verified_sources:
        if citation not in source_text:
            errors.append(f"来源审计缺少已核验题录：{citation}")

    digest = hashlib.sha256(KB_PATH.read_bytes()).hexdigest()
    max_length = max((len(segment) for segment in segments), default=0)

    if errors:
        print("仲裁规则知识库 v2 检查失败：")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("仲裁规则知识库 v2 检查通过")
    print(f"分段数：{len(segments)}")
    print(f"最大分段长度：{max_length} 字符")
    print(f"SHA-256：{digest}")


if __name__ == "__main__":
    main()
