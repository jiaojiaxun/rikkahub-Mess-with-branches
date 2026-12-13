#!/usr/bin/env python3
"""Regenerate scripts/README-batches.md from the patch scripts themselves.

Each patch script carries a module docstring whose first meaningful line is a
human description. Historically the index table was padded with
`Batch-N build-time patches.` placeholders; this script reads the real
docstrings so the table cannot drift away from the code.

Usage:  python3 scripts/gen_index.py
"""
from __future__ import annotations

import ast
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=SyntaxWarning)

ROOT = Path(__file__).resolve().parent
PREFIX = re.compile(r"^(batch\d+|rhPhone\d+)\s*:\s*", re.IGNORECASE)
PLACEHOLDER = re.compile(
    r"^batch[\s\-_]?\d+\s+build[\s\-_]?time\s+patches?.*$", re.IGNORECASE
)

TEMPLATE = re.compile(
    r"^(same convention|anchored|idempotent|whitespace-toleran|the script is|"
    r"this script|re-running|run this|apply this|ok to run|safe to run|"
    r"loud\b|warn-only|exit\(1\)|::error|build-time patches|marker\b)",
    re.IGNORECASE,
)


def describe(path: Path) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        doc = ast.get_docstring(tree) or ""
    except (SyntaxError, ValueError):
        doc = ""

    flat = " ".join(line.strip() for line in doc.splitlines()).strip()
    flat = PREFIX.sub("", flat)
    for sentence in re.split(r"(?<=[.!?])\s+", flat):
        sentence = sentence.strip()
        if not sentence or PLACEHOLDER.match(sentence):
            continue
        if TEMPLATE.match(sentence):
            continue
        if len(sentence) < 8:
            continue
        return sentence.replace("|", r"\|")
    return "_（脚本无说明）_"


def order(path: Path) -> tuple[int, str]:
    m = re.search(r"batch(\d+)", path.name)
    return (int(m.group(1)) if m else 10**9, path.name)


def main() -> int:
    scripts = sorted(ROOT.glob("patch_*.py"), key=order)
    scripts = [p for p in scripts if p.name != "gen_index.py"]
    if not scripts:
        print("no patch scripts found in", ROOT, file=sys.stderr)
        return 1

    out = [
        "# 补丁脚本索引",
        "",
        "> 本文件由 `scripts/gen_index.py` 生成——说明列直接取自每个脚本自己的 docstring。",
        "> 改了脚本就重跑一次：`python3 scripts/gen_index.py`。不要手改表格。",
        "",
        "执行策略：`build-apk.yml` 先把脚本里的 `exit(1)` 改写成 `exit(0)`（warn-only），",
        "再由 batch410 引入的 `.patch_failures.txt` 记录任何锚点失配，并以",
        "`::error title=PatchHealth::` 的形式暴露在构建页面上，不会静默吞掉。",
        "",
        "注意：`fix/batch1` 分支上同时存在「补丁脚本」和「补丁已应用后的源码」。",
        "在一份已经打过补丁的树上重跑这些脚本，多数会以锚点失配告终——",
        "那是重复应用，不是功能缺失。要验证某个补丁是否真的生效，请 clone 干净树后只跑一次。",
        "",
        "按主题归类的用户可感知改动见 [docs/FORK-CHANGELOG.md](../docs/FORK-CHANGELOG.md)。",
        "",
        f"共 {len(scripts)} 个脚本。",
        "",
        "| 编号 | 脚本 | 说明 |",
        "|---|---|---|",
    ]
    for i, path in enumerate(scripts, 1):
        out.append(f"| {i} | `{path.name}` | {describe(path)} |")
    out.append("")

    target = ROOT / "README-batches.md"
    target.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {target} ({len(scripts)} scripts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
