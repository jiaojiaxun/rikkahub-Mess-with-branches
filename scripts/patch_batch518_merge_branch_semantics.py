#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh518 占位脚本（已被拆成三个脚本，本文件不做任何修改）。

rh518 原为一个 820 行的大脚本，推送工具对单文件内容有大小限制，遂按 CI 的 sort -V 顺序拆成：
  scripts/patch_batch518a_merge_relation.py   MergePlan / MessageSignature / ConversationMergeAnalyzer
  scripts/patch_batch518b_merge_applier.py    BackupMergeScanner / MergeDecisionApplier
  scripts/patch_batch518c_merge_ui.py         BackupArchiveRestorer / MergeConfirmDialog / BackupVM / 标记 / 说明

三个脚本合起来的产物与拆分前逐字节相同（已在新基线的干净树上重放比对）。
"""

import sys


def main():
    print('SKIP rh518 (split into patch_batch518a/b/c_*.py, nothing to do here)')
    sys.exit(0)


if __name__ == '__main__':
    main()
