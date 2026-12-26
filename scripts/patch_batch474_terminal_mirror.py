#!/usr/bin/env python3
# rhOps474: batch355b 的下载改成多镜像 + 重试，并把"全挂"变成可读的失败。
# 背景（run818 / run819 两次红）：355b 从 raw.githubusercontent 拉 Termux 源文件，
# 网络抖一下就 FileNotFoundError 崩在 open(SESSION) 上——diag 都没来得及写，
# 报错看起来像代码 bug。这里：raw → jsdelivr 两源、每源两轮、每轮退避 4s；
# 真的全拉不到时先写 ci_diag_batch355b_remote.txt，再干净地失败。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = "scripts/patch_batch355b_remote_terminal_emulator.py"

OLD_IMPORT = "import os\nimport urllib.request\n"
NEW_IMPORT = "import os\nimport time\nimport urllib.request\n"

OLD_LOOP = (
    "diag = []\n"
    "ok = True\n"
    "for name in FILES:\n"
    "    dest = os.path.join(DEST, name)\n"
    "    if os.path.exists(dest):\n"
    "        diag.append(name + \":exists\")\n"
    "        continue\n"
    "    url = BASE + name\n"
    "    try:\n"
    "        urllib.request.urlretrieve(url, dest)\n"
    "        size = os.path.getsize(dest)\n"
    "        if size < 500:\n"
    "            diag.append(name + \":TOO-SMALL(\" + str(size) + \")\")\n"
    "            ok = False\n"
    "        else:\n"
    "            diag.append(name + \":downloaded(\" + str(size) + \")\")\n"
    "    except Exception as e:\n"
    "        diag.append(name + \":FAILED(\" + str(e)[:80] + \")\")\n"
    "        ok = False\n"
)

NEW_LOOP = (
    "diag = []\n"
    "ok = True\n"
    "# rhOps474: raw 先试，jsdelivr 兜底；每源两轮，中间退避。单点网络抖动不该炸整个构建。\n"
    "MIRRORS = [\n"
    "    (\"raw\", BASE),\n"
    "    (\"jsdelivr\", \"https://cdn.jsdelivr.net/gh/rikkahub/rikkahub@master/terminal/src/main/java/com/termux/terminal/\"),\n"
    "]\n"
    "try:\n"
    "    os.makedirs(DEST, exist_ok=True)\n"
    "except Exception as e:\n"
    "    diag.append(\"MKDIR-FAILED(\" + str(e)[:60] + \")\")\n"
    "\n"
    "for name in FILES:\n"
    "    dest = os.path.join(DEST, name)\n"
    "    if os.path.exists(dest):\n"
    "        diag.append(name + \":exists\")\n"
    "        continue\n"
    "    got = False\n"
    "    for round_no in range(2):\n"
    "        for tag, base in MIRRORS:\n"
    "            try:\n"
    "                urllib.request.urlretrieve(base + name, dest)\n"
    "                size = os.path.getsize(dest)\n"
    "                if size < 500:\n"
    "                    diag.append(name + \":TOO-SMALL(\" + str(size) + \")@\" + tag)\n"
    "                    continue\n"
    "                diag.append(name + \":downloaded(\" + str(size) + \")@\" + tag)\n"
    "                got = True\n"
    "                break\n"
    "            except Exception as e:\n"
    "                diag.append(name + \":FAILED(\" + str(e)[:60] + \")@\" + tag)\n"
    "        if got:\n"
    "            break\n"
    "        time.sleep(4)\n"
    "    if not got:\n"
    "        ok = False\n"
)

OLD_GUARD = (
    "# 自检: transport 构造器必须保留, 关键结构必须存在\n"
    "with open(SESSION, \"r\", encoding=\"utf-8\") as f:\n"
)
NEW_GUARD = (
    "# 自检: transport 构造器必须保留, 关键结构必须存在\n"
    "if not os.path.exists(SESSION):\n"
    "    diag.append(\"RESULT:FAIL(SESSION absent)\")\n"
    "    with open(os.path.join(ROOT, DIAG), \"w\", encoding=\"utf-8\") as f:\n"
    "        f.write(\"\\n\".join(diag) + \"\\n\")\n"
    "    print(\" | \".join(diag))\n"
    "    print(\"::error title=batch355b::SESSION absent - every mirror refused the download\")\n"
    "    raise SystemExit(1)\n"
    "with open(SESSION, \"r\", encoding=\"utf-8\") as f:\n"
)

EDITS = [(OLD_IMPORT, NEW_IMPORT), (OLD_LOOP, NEW_LOOP), (OLD_GUARD, NEW_GUARD)]

full = os.path.join(ROOT, TARGET)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps474" in text:
    print("SKIP " + TARGET)
else:
    for old, new in EDITS:
        if old not in text:
            print("ABORT anchor missing: " + repr(old[:60]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + TARGET)
print("RESULT:OK rhOps474")
