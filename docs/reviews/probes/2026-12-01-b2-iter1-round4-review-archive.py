# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：archive.py
# 原名：rr_archive4.py；来源：组装存档的脚本（本文件）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""第四轮——把评审临时目录里的探针脚本与输出组装成存档（加头注、脱敏），放进 <评审临时目录>/archive/。
用法：python -B rr_archive4.py <评审临时目录>   （在被评审的工作树根目录执行；只读工作树里的 git 信息）
脱敏：评审临时目录的绝对路径（长短两种形式）→ <评审临时目录>；主工作区路径 → <主工作区>；工作树路径 → <被评审的工作树>。"""
import os
import re
import subprocess
import sys

tmp = os.path.abspath(sys.argv[1])
REPO = os.getcwd()
MAIN = os.path.dirname(os.path.dirname(REPO))
head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
short = head[:7]
PREFIX = "2026-12-01-b2-iter1-round4-review"
out = os.path.join(tmp, "archive")
os.makedirs(out, exist_ok=True)
ITEMS = [
    ("baseline.txt", "baseline.txt", "python -B rr_tests.py <评审临时目录>（9 个测试文件各一个 pytest 进程，串行，带 -p pathprobe）"),
    ("paths.txt", "paths-all.txt", "python -B classify_paths.py <各 pathprobe 日志>（按是否在系统临时目录下归类、归一化；临时目录之外的真实路径不打印，只计数）"),
    ("probes-donchian.txt", "out-donchian4.txt", "python -B -u probe_donchian4.py <评审临时目录>（约 29 分钟）"),
    ("probes-donchian-d2.txt", "out-donchian4_d2.txt", "python -B probe_donchian4_d2.py <评审临时目录>（D4-2 单独重跑：评审方修正了自己的一处期望）"),
    ("probes-g0probes.txt", "out-g0probes4.txt", "python -B probe_g0probes4.py <评审临时目录>"),
    ("probes-mutspot.txt", "out-mutspot4.txt", "python -B -u probe_mutspot4.py <评审临时目录>（抽查实现者变异存档；一次一个 pytest 进程）"),
    ("probes-runner.txt", "out-runner4.txt", "python -B -u probe_runner4.py <评审临时目录>（真实评估；临时正式库；约 15 分钟）"),
    ("probes-b.txt", "out-b4.txt", "python -B -u probe_b4.py <评审临时目录>"),
    ("mutations.txt", "out-mut4.txt", "python -B -u probe_mut4.py <评审临时目录>（评审方 18 处内存变异；一次一个 pytest 进程）"),
    ("probes-hygiene.txt", "out-hygiene4.txt", "python -B probe_hygiene4.py <主工作区> <评审临时目录> <评审临时目录>/archive"),
    ("rrutil.py", "rrutil.py", "探针共用：沙盒目录的建立与删除（删除前核对父目录与前缀）"),
    ("probe_donchian.py", "probe_donchian4.py", "探针 D4 源码"),
    ("probe_donchian_d2.py", "probe_donchian4_d2.py", "探针 D4-2 源码"),
    ("probe_g0probes.py", "probe_g0probes4.py", "探针 P4 源码"),
    ("probe_mutspot.py", "probe_mutspot4.py", "探针 M4 源码"),
    ("mutcheck.py", "mutcheck.py", "评审方的核对插件：变异没在进程里生效 → 退出码 7"),
    ("probe_runner.py", "probe_runner4.py", "探针 R4 源码"),
    ("probe_b.py", "probe_b4.py", "探针 B4 源码"),
    ("mutations.py", "probe_mut4.py", "评审方定向变异驱动；插件沿用 docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py"),
    ("probe_hygiene.py", "probe_hygiene4.py", "探针 X4 源码"),
    ("pathprobe-hook.py", "hook/sitecustomize.py", "路径记录钩子（经 PYTHONPATH 自动装载）"),
    ("pathprobe.py", "pathprobe.py", "pytest 路径记录插件（沿用第二轮的）"),
    ("classify_paths.py", "classify_paths.py", "pathprobe 日志归类（沿用第三轮的）"),
    ("tests.py", "rr_tests.py", "基线驱动（沿用第三轮的）"),
    ("archive.py", "rr_archive4.py", "组装存档的脚本（本文件）"),
]
pat = re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\\/]+[\\/]AppData[\\/]Local[\\/]Temp[\\/]" + re.escape(os.path.basename(tmp)), re.IGNORECASE)
made = []
for name, src, note in ITEMS:
    p = os.path.join(tmp, src)
    if not os.path.exists(p):
        print(f"（缺）{src}")
        continue
    text = open(p, encoding="utf-8").read()
    text = pat.sub("<评审临时目录>", text)
    text = text.replace(MAIN, "<主工作区>")
    text = re.sub(r"[A-Za-z]:[\\/]Users[\\/][^\\/]+[\\/]\.zcode[\\/]workspace[\\/]b2-iteration", "<被评审的工作树>", text)
    com = "# " if name.endswith(".py") else ""
    header = (f"{com}B2 迭代线第四轮评审（对 {short}）的探针存档：{name}\n"
              f"{com}原名：{os.path.basename(src)}；来源：{note}\n"
              f"{com}脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。\n")
    dst = os.path.join(out, f"{PREFIX}-{name}")
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(header + text)
    made.append(os.path.basename(dst))
print(f"组装 {len(made)} 个文件 → {out}")
for m in made:
    print("  ", m)
