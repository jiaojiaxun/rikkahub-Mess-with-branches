#!/usr/bin/env bash
# 清掉仓库根目录与 scripts/ 下的历史垃圾。需要有人有 push 权限跑一次。
#
#   1. 根目录 ci_diag_*.txt      -> docs/ci-diag/   （docs/** 不触发构建）
#   2. scripts/rh505_rebuild_probe.txt 删除
#   3. scripts/batch442/         -> docs/ci-diag/batch442/
#
# 跑完别忘了一次提交 + 推送（这一提交会触发一次构建，代码没变，构建应当仍然绿）。
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

mkdir -p docs/ci-diag

n=0
for f in ci_diag_*.txt; do
  [ -f "$f" ] || continue
  git mv "$f" docs/ci-diag/
  n=$((n + 1))
done
echo "挪走 ci_diag_*.txt: $n 个"

if [ -f scripts/rh505_rebuild_probe.txt ]; then
  git rm -q scripts/rh505_rebuild_probe.txt
  echo "删掉 scripts/rh505_rebuild_probe.txt"
fi

if [ -d scripts/batch442 ]; then
  git mv scripts/batch442 docs/ci-diag/batch442
  echo "挪走 scripts/batch442/"
fi

git status --short | head -20
echo "共 $(git status --short | wc -l) 项待提交。确认后："
echo "  git commit -m 'hygiene: move legacy ci diag dumps out of the repo root'"
echo "  git push"
