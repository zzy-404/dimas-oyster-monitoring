from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCE_SUITE_DIR = ROOT / "tests" / "generated" / "b6_v1_6_continuous_suite"
SOURCE_MANIFEST_PATH = SOURCE_SUITE_DIR / "manifest.json"
FINAL_RESULTS_PATH = (
    ROOT
    / "tests"
    / "generated"
    / "b6_v1_6_continuous_regression"
    / "final_canonical_history_raw_results.json"
)
FINAL_AUDIT_PATH = (
    ROOT
    / "tests"
    / "generated"
    / "b6_v1_6_continuous_regression"
    / "final_canonical_history_validation_summary.json"
)
DSL_PATH = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.6-temporal-context.yml"
)
DEFAULT_OUTPUT_DIR = ROOT / "00_项目工作台" / "演示数据" / "B6_v1.6"


CURATED_SPECS = (
    ("C13_AFTER_DO_RECOVERY", "01_历史充分_正常窗口.json", "快速正常路径，不调用大模型"),
    ("C08_DO_DECLINE_4", "02_DO渐进下降_观察.json", "前60分钟趋势首次触发完整水质分析"),
    ("C10_DO_DECLINE_6", "03_DO持续下降_警告.json", "当前偏离与历史下降同时存在"),
    ("C15_HEART_TEMP_RISE_2", "04_群体心率异常_警告.json", "多只牡蛎相对个体基线偏离"),
    ("C18_COMBINED_2", "05_水温与心率复合异常.json", "水质背景与群体生理证据联合仲裁"),
    ("C19_RECOVERY_1", "06_异常后恢复_继续观察.json", "识别当前回落和心率异常比例下降"),
    ("C23_SENSOR_QUALITY", "07_传感器质量异常_人工复核.json", "传感器硬门控、二审、人工升级和待审病例"),
    ("C25_VISIBLE_EVENT", "08_已登记喂食事件.json", "可见事件进入分析但不计入异常检测指标"),
    ("I02_SCHEMA_ERROR", "09_非法协议输入_应被拒绝.json", "入口协议错误，零模型调用"),
)

STORY_SPECS = (
    ("C07_DO_DECLINE_3", "01_下降早期_快速正常.json", "下降尚未达到触发条件"),
    ("C08_DO_DECLINE_4", "02_历史趋势触发_观察.json", "前60分钟渐进下降触发观察"),
    ("C09_DO_DECLINE_5", "03_当前偏离_警告.json", "当前偏离与历史趋势叠加"),
    ("C10_DO_DECLINE_6", "04_持续偏离_警告.json", "持续下降后的警告窗口"),
    ("C11_DO_RECOVERY_1", "05_首个恢复窗口_继续观察.json", "当前值回升但历史异常仍在窗口内"),
    ("C12_DO_RECOVERY_2", "06_恢复后_快速正常.json", "恢复后返回快速路径"),
    ("C13_AFTER_DO_RECOVERY", "07_稳定结束_快速正常.json", "历史充分的稳定窗口"),
)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _case_index(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    items = [*manifest.get("cases", []), *manifest.get("input_errors", [])]
    return {str(item["case_id"]): dict(item) for item in items}


def _result_index(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(item["case_id"]): item for item in records}


def _copy_group(
    specs: tuple[tuple[str, str, str], ...],
    *,
    group_dir: Path,
    output_dir: Path,
    cases: dict[str, dict[str, Any]],
    results: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    group_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for case_id, demo_filename, focus in specs:
        case = cases[case_id]
        record = results[case_id]
        result = record["result"]
        source_filename = str(case["filename"])
        source_path = SOURCE_SUITE_DIR / source_filename
        target_path = group_dir / demo_filename
        target_path.write_bytes(source_path.read_bytes())
        relative_path = target_path.relative_to(output_dir).as_posix()
        entries.append(
            {
                "source_case_id": case_id,
                "source_filename": source_filename,
                "relative_path": relative_path,
                "payload_schema": (
                    "invalid_example" if case_id.startswith("I") else "dimas.window.v2"
                ),
                "expected_entry_route": record.get("expected_route"),
                "expected_trigger_reasons": case.get("expected_trigger_reasons", []),
                "verified_analysis_route": result.get("analysis_route"),
                "verified_status": result.get("status"),
                "verified_risk_type": result.get("risk_type"),
                "needs_human_review": result.get("needs_human_review"),
                "typical_model_calls": result.get("processing", {}).get("llm_call_count"),
                "display_focus": focus,
                "source_sha256": _sha256(source_path),
            }
        )
    return entries


def _render_case_rows(items: list[dict[str, Any]]) -> str:
    rows = []
    for index, item in enumerate(items, start=1):
        rows.append(
            "| "
            + " | ".join(
                (
                    str(index),
                    f"`{item['source_case_id']}`",
                    f"`{item['expected_entry_route']}`",
                    f"`{item['verified_status']}`",
                    str(item["typical_model_calls"]),
                    str(item["display_focus"]),
                )
            )
            + " |"
        )
    return "\n".join(rows)


def _render_readme(manifest: dict[str, Any]) -> str:
    curated_rows = _render_case_rows(manifest["curated_cases"])
    story_rows = _render_case_rows(manifest["continuous_story"])
    return f"""# B6 v1.6 连续窗口演示包

本目录中的 JSON 均直接复制自通过最终审计的 B6 v1.6 连续回放套件，没有改写数据。它们用于本人熟悉工作流和向教师展示软件方法，不能当作真实养殖实验结果。

## 一、在 Dify 中运行

1. 打开 `DI-MAS-B6-v1.6-temporal-context` 工作流。
2. 点击“运行”，找到唯一输入变量 `window_payload`。
3. 打开一个 JSON 文件，全选其完整内容并粘贴到 `window_payload`。
4. 运行后重点查看 `analysis_route`、`status`、`risk_type`、`summary`、`action`、`trigger_reasons`和`needs_human_review`。

普通快速路径通常不到 1 秒；完整分析通常约 15 至 30 秒。大模型可能因真实冲突而在首轮和二审之间变化，但确定性入口路由、协议错误处理和传感器硬门控不应漂移。

## 二、推荐教师演示顺序

时间有限时依次展示：

1. `01_精选独立案例/01_历史充分_正常窗口.json`：说明普通窗口零模型调用。
2. `01_精选独立案例/02_DO渐进下降_观察.json`：说明前 60 分钟趋势可以触发完整分析。
3. `01_精选独立案例/05_水温与心率复合异常.json`：说明水质、生理和传感器三域协作。
4. `01_精选独立案例/06_异常后恢复_继续观察.json`：说明系统能区分历史异常与当前恢复。
5. `01_精选独立案例/07_传感器质量异常_人工复核.json`：说明二审、人工升级和防止错误生态解释。

第 5 个案例会向待审核病例知识库写入一条名称以 `待审核病例_CONT_B6_23_`开头的合成病例。演示后应在 Dify 待审核知识库中删除该测试文档，不要移动到已审核病例库。

## 三、精选独立案例

| 顺序 | 来源案例 | 预期入口 | 最近验证状态 | 典型模型调用 | 展示重点 |
| ---: | --- | --- | --- | ---: | --- |
{curated_rows}

## 四、DO 连续下降与恢复剧情

按文件名前缀 01 至 07 依次运行。每个文件都自带此前 60 分钟六槽摘要，因此可以连续演示，也可以单独运行。

| 顺序 | 来源案例 | 预期入口 | 最近验证状态 | 典型模型调用 | 窗口含义 |
| ---: | --- | --- | --- | ---: | --- |
{story_rows}

## 五、解读边界

- `expected_entry_route`是独立测试清单给出的确定性预期，不是工作流自己生成的答案。
- `verified_status`来自 2026-07-26 最终连续回放，仅用于说明最近一次验证结果。
- 合成窗口能证明输入契约、路由、智能体协作和输出协议可运行，不能证明 DO 或心率变化已经造成某种牡蛎生理效应。
- 非法输入案例应输出 `INPUT_ERROR`并保持零模型调用，这属于正确拒绝，而不是系统故障。

完整来源、哈希和最近验证结果见 `manifest.json`。
"""


def build_demo_package(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    manifest_source = _load_json(SOURCE_MANIFEST_PATH)
    records = _load_json(FINAL_RESULTS_PATH)
    audit = _load_json(FINAL_AUDIT_PATH)
    if audit.get("passed") is not True or int(audit.get("issue_count", -1)) != 0:
        raise RuntimeError("最终连续回放审计未通过，拒绝生成教师演示包。")

    output_dir.mkdir(parents=True, exist_ok=True)
    cases = _case_index(manifest_source)
    results = _result_index(records)
    curated = _copy_group(
        CURATED_SPECS,
        group_dir=output_dir / "01_精选独立案例",
        output_dir=output_dir,
        cases=cases,
        results=results,
    )
    story = _copy_group(
        STORY_SPECS,
        group_dir=output_dir / "02_DO连续下降与恢复",
        output_dir=output_dir,
        cases=cases,
        results=results,
    )
    manifest = {
        "package": "DI-MAS B6 v1.6 demo windows",
        "source_suite": manifest_source.get("suite"),
        "source_validation_passed": True,
        "source_validation_issue_count": 0,
        "frozen_dsl_sha256": _sha256(DSL_PATH),
        "final_results_sha256": _sha256(FINAL_RESULTS_PATH),
        "final_audit_sha256": _sha256(FINAL_AUDIT_PATH),
        "curated_cases": curated,
        "continuous_story": story,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "README_演示说明.md").write_text(
        _render_readme(manifest),
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    manifest = build_demo_package()
    print(
        json.dumps(
            {
                "output_dir": str(DEFAULT_OUTPUT_DIR),
                "curated_case_count": len(manifest["curated_cases"]),
                "continuous_story_count": len(manifest["continuous_story"]),
                "source_validation_passed": manifest["source_validation_passed"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
