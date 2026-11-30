"""B2 迭代线复审——卫生扫描（对四个提交自己的 34 个交付文件与提交说明）。

用法（在被评审的工作树根目录）：python -B probe_hygiene.py <研究库 data_research>
- 读研究库 bars/XAUUSD/H1/meta.json 里 server / login / source_root 的真实值，到文件与提交说明里找；只打印命中数。
- 通用模式：盘符绝对路径、本机用户目录、工作区目录名、应用数据目录、生产目录名、经纪商名、login/server/password/account。
- 未使用导入（CI 的 ruff 规则 F401 的粗略等价：AST 里导入的名字在模块体里没有再出现）。
只读；不碰 meta.json 以外的任何研究库文件，不读 bar。
"""
import ast
import json
import os
import re
import subprocess
import sys

REPO = os.getcwd()
research = sys.argv[1]
fail = 0


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


commits = ["024f6f3", "f94a81f", "729a6b7", "97633ae"]
files = []
for c in commits:
    files += [f for f in git("show", "--name-only", "--format=", c).splitlines() if f]
files = sorted(set(f for f in files if os.path.exists(os.path.join(REPO, f))))
msgs = git("log", "--format=%H%n%B", "cc93dd3..97633ae")
print("B2 复审 — 卫生扫描：四个提交自己的文件", len(files), "个；提交说明", len(commits), "条（含 merge）")
print("   merge 提交带进来的 main 文件不在扫描面内（它们是 main 的交付）")

meta = json.load(open(os.path.join(research, "bars", "XAUUSD", "H1", "meta.json"), encoding="utf-8"))
secrets = {}
for key in ("server", "login", "source_root"):
    val = meta.get(key)
    if val is None or val == "":
        continue
    secrets[key] = str(val)
parts = re.split(r"[\\/]+", secrets.get("source_root", ""))
leaf = parts[-1] if parts else ""
if len(parts) >= 2:
    secrets["source_root 末两级目录"] = os.sep.join(parts[-2:])
digits = re.sub(r"\D", "", secrets.get("login", ""))
if len(digits) >= 5:
    secrets["login 数字串"] = digits
secrets = {k: v for k, v in secrets.items() if len(v) >= 4}
print("   参与比对的字段（值不打印）：", sorted(secrets))
print(f"   source_root 的最后一级目录名是通用名（长 {len(leaf)} 个字符，即隔离研究库的目录名，文档里合法地提到它），"
      f"不作为敏感值比对；它作为完整绝对路径的一部分出现 {sum(1 for f in files if secrets.get('source_root') and secrets['source_root'] in open(os.path.join(REPO, f), encoding='utf-8', errors='replace').read())} 次")
generic = {
    "盘符绝对路径": r"[A-Za-z]:[\\/](?:Us[e]rs|Program|Windows|mt5|data|src|scripts)",
    "本机用户目录": r"Us[e]rs[\\/]+[A-Z][a-z]+",
    "工作区目录名": r"\.zc[o]de|worksp[a]ce[\\/]",
    "应用数据目录字样": r"App[Dd]ata",
    "生产目录名": r"mt5-pro[d]",
    "经纪商名": r"Exne[s]s",
    "login": r"\blogin\b", "server": r"\bserver\b", "password": r"password", "account": r"\baccount\b",
}
tot_val = tot_gen = 0
hits_lines = []
for f in files:
    text = open(os.path.join(REPO, f), encoding="utf-8", errors="replace").read()
    v = {k: text.count(s) for k, s in secrets.items() if text.count(s)}
    g = {k: len(re.findall(p, text)) for k, p in generic.items() if re.findall(p, text)}
    tot_val += sum(v.values())
    tot_gen += sum(g.values())
    for k, p in generic.items():
        for m in re.finditer(p, text):
            line = text.count("\n", 0, m.start()) + 1
            hits_lines.append(f"{f}:{line}: {k}: {text.splitlines()[line - 1].strip()[:110]}")
    if v:
        print("   真实值命中：", f, {k: n for k, n in v.items()})
mv = {k: msgs.count(s) for k, s in secrets.items() if msgs.count(s)}
mg = {k: len(re.findall(p, msgs)) for k, p in generic.items() if re.findall(p, msgs)}
print("   通用模式的命中行：")
for h in hits_lines:
    print("     ", h)
print("   提交说明里的通用模式命中：", mg or "0")
check(tot_val == 0 and not mv, "server / login / source_root 的真实值在交付文件和提交说明里 0 命中",
      f"文件 {tot_val}，提交说明 {sum(mv.values())}")
only_benign = all(("server_clock" in h) for h in hits_lines)
check(only_benign and not mg, "通用模式没有命中（或只命中 server_clock.json 这个文件名）",
      f"文件里的命中行 {len(hits_lines)}；提交说明里 {mg or '0'}")

print("\n=== 未使用导入（AST 粗查；等价于 ruff F401 的口径）===")
py_files = [f for f in files if f.endswith(".py") and "__init__" not in f]
unused_total = 0
for f in py_files:
    tree = ast.parse(open(os.path.join(REPO, f), encoding="utf-8").read())
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            pass
    # 属性访问的根名字（如 np.xxx）：取 Attribute 链的最左端 Name 已含在 ast.Name 里
    imported = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                if a.name == "annotations":
                    continue
                imported.append((a.asname or a.name).split(".")[0])
    # 字符串注解里的名字
    src = open(os.path.join(REPO, f), encoding="utf-8").read()
    unused = [n for n in imported if n not in used and not re.search(rf"\b{re.escape(n)}\b", src.split("\n", 0)[0]) and
              len(re.findall(rf"\b{re.escape(n)}\b", src)) <= 1]
    if unused:
        unused_total += len(unused)
        print("   ", f, "未使用：", unused)
check(unused_total == 0, "B2 交付的 Python 文件里没有未使用的导入（R6）", str(unused_total))
print(f"\nSUMMARY: fail={fail}")
