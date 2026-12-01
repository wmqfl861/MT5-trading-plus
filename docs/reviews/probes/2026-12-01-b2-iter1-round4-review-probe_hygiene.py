# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_hygiene.py
# 原名：probe_hygiene4.py；来源：探针 X4 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 X4：卫生。用主工作区隔离研究库 meta.json 里的真实 server / login / source_root
（只读；值不打印）去对本轮改动的文件、实现者的变异存档与本轮的文档；再查通用的本机路径样式与调试残留。
用法（在被评审的工作树根目录）：python -B probe_hygiene4.py <主工作区路径> <评审临时目录> [待存档的探针输出目录]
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
print("B2 第四轮评审 — 探针 X4（卫生）")


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, obj


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\n")


meta = json.load(open(os.path.join(MAIN, "data_research", "bars", "XAUUSD", "H1", "meta.json"), encoding="utf-8"))
secrets = {}
for p, v in walk(meta):
    leaf = p.rsplit(".", 1)[-1].split("[")[0].lower()
    if leaf in ("server", "login", "account", "source_root") and isinstance(v, (str, int)) and str(v).strip():
        secrets[f"{leaf}（长度 {len(str(v))}）"] = str(v)
print(f"   研究库 meta.json 里找到的真实标识：{sorted(secrets)}（值不打印）")
# 本轮 B2 的提交（第一父链上 70937cc..HEAD 里的非合并提交）改动的、属于 B2 的文件
B2_PREFIXES = ("src/mt5quant/research/iterate/", "scripts/research/b2_", "tests/test_iterate_",
               "docs/research/b2-", "docs/research/rehearse-B2-R1-20261201", "docs/reviews/probes/2026-12-01-b2-iter1-round4-",
               "docs/reviews/2026-11-30-b2-prereg2-codex-ruling.md")
changed = sorted({f for f in git("diff", "--name-only", "70937cc..HEAD") if f.startswith(B2_PREFIXES) and f})
code = [f for f in changed if f.endswith(".py")]
src_only = [f for f in code if f.startswith("src/")]
groups = {
    "本轮改动的 B2 文件（70937cc..HEAD）": changed,
    "评审记录与前三轮探针存档": [f for f in git("ls-files", "docs/reviews") if "b2-iter1" in f],
    "本轮待存档的探针输出": ([os.path.join(extra, f) for f in os.listdir(extra)] if extra and os.path.isdir(extra) else []),
}
total_hits = 0
for name, files in groups.items():
    hits, n = {}, 0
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
patterns = {
    "本机用户目录": r"[A-Za-z]:\\\\Users\\\\|(?<![\w.])/Users/\w+|(?<![\w.])/home/\w+",
    "mt5-prod": r"mt5-prod",
    "terminal64": r"terminal64",
    "IPv4 字面量": r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)",
    "调试断点": r"breakpoint\(|pdb\.set_trace",
    "src 里的 print": r"^\s*print\(",
    "TODO/FIXME/XXX": r"\b(TODO|FIXME|XXX)\b",
}
for name, pat in patterns.items():
    hits = []
    for f in (src_only if name == "src 里的 print" else code):
        text = open(os.path.join(REPO, f), encoding="utf-8").read()
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(pat, line):
                hits.append(f"{os.path.basename(f)}:{i}")
    print(f"   {name}：{len(hits)} 处" + (f" → {hits[:8]}" if hits else ""))
    if hits and name != "IPv4 字面量":
        fail += 1
docs = [f for f in changed if f.startswith("docs/research/") and f.endswith(".md")]
refs = []
for f in docs:
    text = open(os.path.join(REPO, f), encoding="utf-8").read()
    for m in re.finditer(r"`((?:docs|scripts|src|tests)/[\w./-]+\.(?:md|py|json|toml))`", text):
        if not os.path.exists(os.path.join(REPO, m.group(1))):
            refs.append((os.path.basename(f), m.group(1)))
print(f"   本轮文档里用反引号引用、但仓库里不存在的文件：{len(refs)}" + (f" → {sorted(set(refs))}" if refs else ""))
stale = []
for f in code:
    text = open(os.path.join(REPO, f), encoding="utf-8").read()
    for m in re.finditer(r"(tests/test_[\w]+\.py)", text):
        if not os.path.exists(os.path.join(REPO, m.group(1))):
            stale.append((os.path.basename(f), m.group(1)))
print(f"   源码/脚本/测试里引用、但仓库里不存在的测试文件：{len(stale)}" + (f" → {sorted(set(stale))}" if stale else ""))
# 行数说明（D71）
long_files = []
for f in src_only + [x for x in changed if x.startswith("scripts/research/b2_") and x.endswith(".py")]:
    n = len(open(os.path.join(REPO, f), encoding="utf-8").read().splitlines())
    if n > 300:
        long_files.append((os.path.basename(f), n, "行数说明（D71）" in open(os.path.join(REPO, f), encoding="utf-8").read()))
print(f"   超过 300 行的文件与是否带行数说明：{long_files}")
print(f"\nSUMMARY: fail={fail}")
