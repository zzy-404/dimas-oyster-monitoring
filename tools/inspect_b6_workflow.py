# -*- coding: utf-8 -*-
"""只读检查 DI-MAS B6 工作流的节点、连线和关键配置。"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKFLOW = (
    ROOT
    / "基线模型和消融模型"
    / "改进模型"
    / "DI-MAS-B6-v0.4-audited-unified-outputs.yml"
)


def load_workflow(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def print_summary(data: dict) -> None:
    graph = data["workflow"]["graph"]
    nodes = graph["nodes"]
    edges = graph["edges"]
    counts = Counter(node["data"].get("type", "unknown") for node in nodes)
    print(f"应用名称: {data['app']['name']}")
    print(f"节点数: {len(nodes)}")
    print(f"连线数: {len(edges)}")
    print("节点类型: " + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))


def print_nodes(data: dict) -> None:
    nodes = data["workflow"]["graph"]["nodes"]
    for node in nodes:
        item = node["data"]
        print(f"{node['id']}\t{item.get('type', '')}\t{item.get('title', '')}")


def print_edges(data: dict) -> None:
    graph = data["workflow"]["graph"]
    titles = {node["id"]: node["data"].get("title", node["id"]) for node in graph["nodes"]}
    for edge in graph["edges"]:
        source = titles.get(edge["source"], edge["source"])
        target = titles.get(edge["target"], edge["target"])
        handle = edge.get("sourceHandle", "source")
        print(f"{source} [{handle}] -> {target}")


def print_details(data: dict, node_filter: str | None = None) -> None:
    nodes = data["workflow"]["graph"]["nodes"]
    for node in nodes:
        item = node["data"]
        title = item.get("title", "")
        node_type = item.get("type", "")
        if node_filter and node_filter not in {node["id"], node_type} and node_filter.lower() not in title.lower():
            continue
        print(f"\n===== {node['id']} | {node_type} | {title} =====")
        print(yaml.safe_dump(item, allow_unicode=True, sort_keys=False, width=120))


def print_source(
    data: dict,
    node_filter: str | None = None,
    start_line: int = 1,
    line_count: int | None = None,
) -> None:
    nodes = data["workflow"]["graph"]["nodes"]
    for node in nodes:
        item = node["data"]
        title = item.get("title", "")
        node_type = item.get("type", "")
        if node_filter and node_filter not in {node["id"], node_type} and node_filter.lower() not in title.lower():
            continue
        print(f"\n===== {node['id']} | {node_type} | {title} =====")
        if node_type == "code":
            source = item.get("code", "")
            lines = source.splitlines()
            start_index = max(start_line - 1, 0)
            end_index = None if line_count is None else start_index + line_count
            for line_number, line in enumerate(lines[start_index:end_index], start=start_index + 1):
                print(f"{line_number:04d}: {line}")
            print(f"[代码总行数: {len(lines)}]")
        elif node_type == "llm":
            print("[模型]")
            print(yaml.safe_dump(item.get("model", {}), allow_unicode=True, sort_keys=False, width=120))
            print("[提示词]")
            for prompt in item.get("prompt_template", []):
                print(f"--- {prompt.get('role', 'unknown')} ---")
                print(prompt.get("text", ""))
        else:
            print(yaml.safe_dump(item, allow_unicode=True, sort_keys=False, width=120))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", type=Path, default=DEFAULT_WORKFLOW)
    parser.add_argument("--mode", choices=("summary", "nodes", "edges", "details", "source", "all"), default="summary")
    parser.add_argument("--node", help="按节点编号、类型或标题关键字筛选详情")
    parser.add_argument("--start-line", type=int, default=1, help="代码原文起始行")
    parser.add_argument("--line-count", type=int, help="代码原文输出行数")
    args = parser.parse_args()
    data = load_workflow(args.workflow)

    if args.mode in {"summary", "all"}:
        print_summary(data)
    if args.mode in {"nodes", "all"}:
        print("\n[节点]")
        print_nodes(data)
    if args.mode in {"edges", "all"}:
        print("\n[连线]")
        print_edges(data)
    if args.mode in {"details", "all"}:
        print("\n[节点详情]")
        print_details(data, args.node)
    if args.mode in {"source", "all"}:
        print("\n[节点原文]")
        print_source(data, args.node, args.start_line, args.line_count)


if __name__ == "__main__":
    main()
