# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_hygiene.py
# 原名：probe_hygiene3.py；来源：探针 X3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 X3：卫生。用主工作区隔离研究库 meta.json 里的真实 server / login / source_root
（只读；值不打印）去对本轮改动的文件、两轮的探针存档与实现者的存档；再查通用的本机路径样式与调试残留。
用法（在被评审的工作树根目录）：python -B probe_hygiene3.py <主工作区路径> <评审临时目录> [待存档的探针输出目录]
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

REPO = os.getcwd()
MAIN, tmp = sys.argv[1], sys.argv[2]
extra = sys.argv[3] if len(sys.argv) > 3 else None
fail = 0
print("B2 第三轮评审 — 探针 X3（卫生）")


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, obj


meta = json.load(open(os.path.join(MAIN, "data_research", "bars", "XAUUSD", "H1", "meta.json"), encoding="utf-8"))
secrets = {}
for p, v in walk(meta):
    leaf = p.rsplit(".", 1)[-1].split("[")[0].lower()
    if leaf in ("server", "login", "account", "source_root") and isinstance(v, (str, int)) and str(v).strip():
        secrets[f"{leaf}（长度 {len(str(v))}）"] = str(v)
print(f"   研究库 meta.json 里找到的真实标识：{sorted(secrets)}（值不打印）")


def git_files(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\n")


changed = [f for f in git_files("diff", "--name-only", "e2b2f39..fc854eb") if f]
groups = {
    "本轮改动的 B2 文件（7 个提交）": [f for f in changed if not f.startswith("docs/reviews/probes/")],
    "实现者的探针存档（iter2-followup）": [f for f in changed if f.startswith("docs/reviews/probes/2026-12-01-b2-iter2-followup")],
    "评审记录与前两轮探针存档": [f for f in git_files("ls-files", "docs/reviews") if "b2-iter1" in f],
    "本轮的文档（草案、披露、彩排报告）": [f for f in changed if f.startswith("docs/research/")],
}
if extra and os.path.isdir(extra):
    groups["本轮待存档的探针输出"] = [os.path.join(extra, f) for f in os.listdir(extra) if f.endswith((".txt", ".py"))]

total_hits = 0
for name, files in groups.items():
    hits = {}
    n = 0
    for f in files:
        p = f if os.path.isabs(f) else os.path.join(REPO, f)
        if not os.path.isfile(p):
            continue
        n += 1
        try:
            text = open(p, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        for label, val in secrets.items():
            if val in text:
                hits.setdefault(os.path.basename(p), []).append(label)
    total_hits += sum(len(v) for v in hits.values())
    print(f"   {name}：{n} 个文件；含真实标识的文件 {len(hits)} 个" + (f" → {sorted(hits)}" if hits else ""))
print(f"[{'PASS' if total_hits == 0 else 'FAIL'}] 真实 server / login / source_root 在上述全部文件里的出现次数 = {total_hits}")
if total_hits:
    fail += 1

# 通用样式
patterns = {
    "本机用户目录（C:\\\\Users 或 /Users/）": r"[A-Za-z]:\\\\Users\\\\|(?<![\w.])/Users/\w+|(?<![\w.])/home/\w+",
    "mt5-prod": r"mt5-prod",
    "terminal64": r"terminal64",
    "IPv4 字面量": r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)",
    "调试断点/打印（src）": r"breakpoint\(|^\s*print\(|pdb\.set_trace",
    "TODO/FIXME/XXX": r"\b(TODO|FIXME|XXX)\b",
}
code = [f for f in groups["本轮改动的 B2 文件（7 个提交）"] if f.endswith(".py")]
src_only = [f for f in code if f.startswith("src/")]
for name, pat in patterns.items():
    hits = []
    for f in (src_only if name.startswith("调试") else code):     # print 只对 src 查：脚本的命令行输出本来就该打印
        text = open(os.path.join(REPO, f), encoding="utf-8").read()
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(pat, line):
                hits.append(f"{os.path.basename(f)}:{i}")
    print(f"   {name}：{len(hits)} 处" + (f" → {hits[:8]}" if hits else ""))
    if name in ("本机用户目录", "mt5-prod", "terminal64", "调试断点/打印（src）", "TODO/FIXME/XXX") and hits:
        fail += 1
# 文档里的引用是否指向存在的文件
docs = groups["本轮的文档（草案、披露、彩排报告）"]
refs = []
for f in docs:
    text = open(os.path.join(REPO, f), encoding="utf-8").read()
    for m in re.finditer(r"`((?:docs|scripts|src|tests)/[\w./-]+\.(?:md|py|json|toml))`", text):
        if not os.path.exists(os.path.join(REPO, m.group(1))):
            refs.append((os.path.basename(f), m.group(1)))
print(f"   文档里用反引号引用、但仓库里不存在的文件：{len(refs)}" + (f" → {sorted(set(refs))}" if refs else ""))
stale = []
for f in code:
    text = open(os.path.join(REPO, f), encoding="utf-8").read()
    for m in re.finditer(r"(tests/test_[\w]+\.py)", text):
        if not os.path.exists(os.path.join(REPO, m.group(1))):
            stale.append((os.path.basename(f), m.group(1)))
print(f"   源码/脚本里引用、但仓库里不存在的测试文件：{len(stale)}" + (f" → {sorted(set(stale))}" if stale else ""))
print(f"\nSUMMARY: fail={fail}")
