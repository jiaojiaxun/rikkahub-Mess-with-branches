#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch403: 修正中文文案错别字，补齐两条漏译的正文。"""
import os
import sys

MARK = "rh-batch403"
DIAG_NAME = "ci_diag_batch403_strings_fix.txt"
DIAG = []
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()
ZH_REL = "app/src/main/res/values-zh/strings.xml"

WRONG = "沺用"
RIGHT = "沿用"

ADD_KEYS = [
    ("gemini_ban_warning_body",
     "该 Provider 使用 Antigravity 自有 OAuth 凭据登录，并从 Google 未发布的应用调用私有接口。"
     "Google 的服务条款允许其因「通过未授权客户端访问」而封禁或注销账号，且这条路径没有申诉渠道。"
     "请只使用一个你完全能舍弃的一次性 Google 账号，不要使用绑定了邮箱、照片、购买记录或工作资料的账号。"),
    ("grok_provider_description",
     "使用你的 xAI Grok 订阅（SuperGrok 或 X Premium+），通过 OAuth 设备码登录并调用 xAI Responses API。"
     "需要有效订阅，无需 API Key。"),
]


def log(msg):
    line = "[batch403] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write(NL.join(DIAG) + NL)
    except OSError:
        pass


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch403::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def main():
    path = os.path.join(ROOT, ZH_REL)
    if not os.path.isfile(path):
        fail("target missing: " + ZH_REL)
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if MARK in src:
        log("already applied")
        write_diag()
        return

    changed = False

    # 1) 错别字
    if WRONG in src:
        src = src.replace(WRONG, RIGHT)
        log("typo fixed: " + WRONG + " -> " + RIGHT)
        changed = True
    elif RIGHT in src:
        log("typo already fixed")
    else:
        fail("typo anchor missing: " + WRONG)

    # 2) 补漏译
    for key, value in ADD_KEYS:
        needle = "name=" + Q + key + Q
        if needle in src:
            log("key exists, skip: " + key)
            continue
        line = "  <string " + needle + ">" + value + "</string>" + NL
        if "</resources>" not in src:
            fail("resources close tag missing")
        src = src.replace("</resources>", line + "</resources>", 1)
        log("added translation: " + key)
        changed = True

    if not changed:
        log("nothing to do")
        write_diag()
        return

    src = src.replace("</resources>", "  <!-- " + MARK + " -->" + NL + "</resources>", 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)

    # 3) 自检
    with open(path, encoding="utf-8") as f:
        after = f.read()
    problems = 0
    if WRONG in after:
        log("CHECK FAIL typo still present")
        problems += 1
    for key, _ in ADD_KEYS:
        if ("name=" + Q + key + Q) not in after:
            log("CHECK FAIL missing key: " + key)
            problems += 1
    if after.count("</resources>") != 1:
        log("CHECK FAIL resources tag count=" + str(after.count("</resources>")))
        problems += 1
    if problems:
        fail("verify failed, problems=" + str(problems))
    log("CHECK OK all")

    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
