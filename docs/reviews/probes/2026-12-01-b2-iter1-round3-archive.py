# B2 迭代线第三轮评审（对 fc854eb）的探针存档：archive.py
# 原名：rr_archive.py；来源：组装存档的脚本（本文件）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""第三轮——把评审临时目录里的探针脚本与输出组装成存档（加头注、脱敏），放进 <评审临时目录>/archive/。
用法：python -B rr_archive.py <评审临时目录>   （在被评审的工作树根目录执行；只读工作树里的 git 信息）
脱敏：评审临时目录的绝对路径 → <评审临时目录>；主工作区路径 → <主工作区>；不写入任何真实 server / login。"""
import os
import re
import subprocess
import sys

tmp = sys.argv[1]
REPO = os.getcwd()
MAIN = os.path.dirname(os.path.dirname(REPO))          # 工作树在 <主工作区>/.zcode/workspace/<name> 之下时适用
head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
short = head[:7]
stamp = "2026-12-01"
PREFIX = f"{stamp}-b2-iter1-round3"
out = os.path.join(tmp, "archive")
os.makedirs(out, exist_ok=True)
ITEMS = [  # (存档名, 临时目录里的源文件, 头注里的说明)
    ("baseline.txt", "baseline.txt", "python -B rr_tests.py <评审临时目录>（9 个测试文件各一个 pytest 进程，串行，带 -p pathprobe）"),
    ("paths.txt", "paths-all.txt", "python -B classify_paths.py <基线、H3、M3、R3、R3b、彩排重跑的 pathprobe 日志>（路径按是否在系统临时目录下归类、归一化；系统临时目录之外的真实路径不打印，只计数）"),
    ("probe-holdout.txt", "out-holdout3.txt", "python -B probe_holdout3.py <评审临时目录>"),
    ("probe-defs.txt", "out-defs3.txt", "python -B probe_defs3.py <评审临时目录>"),
    ("probe-cost.txt", "out-cost3.txt", "python -B probe_cost3.py <评审临时目录>"),
    ("probe-mode.txt", "out-mode3.txt", "python -B probe_mode3.py <评审临时目录>"),
    ("probe-g0.txt", "out-g0-3.txt", "python -B -u probe_g0_3.py <评审临时目录>（约 20 分钟）"),
    ("probe-resume.txt", "out-resume3.txt", "python -B -u probe_resume3.py <评审临时目录>（约 9 分钟）"),
    ("probe-resume-b.txt", "out-resume3b.txt", "python -B -u probe_resume3b.py <评审临时目录>（约 3 分钟）"),
    ("mutations.txt", "out-mut3.txt", "python -B -u rr_mutations3.py <评审临时目录>（38 处内存变异，一次一个 pytest 进程）"),
    ("rehearse.txt", "out-rehearse3.txt", "PYTHONPATH=<评审临时目录>/hook PATHPROBE_LOG=… python -B -u rr_rehearse3.py <评审临时目录>（8 个阶段，不写报告进库）"),
    ("probe-hygiene.txt", "out-hygiene3.txt", "python -B probe_hygiene3.py <主工作区> <评审临时目录> <评审临时目录>/archive"),
    ("rrutil.py", "rrutil.py", "探针共用：沙盒目录的建立与删除（删除前核对父目录与前缀）"),
    ("probe_holdout.py", "probe_holdout3.py", "探针 H3 源码"),
    ("probe_defs.py", "probe_defs3.py", "探针 D3 源码"),
    ("probe_cost.py", "probe_cost3.py", "探针 C3 源码"),
    ("probe_mode.py", "probe_mode3.py", "探针 M3 源码"),
    ("probe_g0.py", "probe_g0_3.py", "探针 G3 源码"),
    ("probe_resume.py", "probe_resume3.py", "探针 R3 源码"),
    ("probe_resume_b.py", "probe_resume3b.py", "探针 R3b 源码"),
    ("archive.py", "rr_archive.py", "组装存档的脚本（本文件）"),
    ("mutations.py", "rr_mutations3.py", "定向变异驱动；插件沿用 docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py（原样拷成 mutprobe.py）"),
    ("rehearse.py", "rr_rehearse3.py", "彩排 8 阶段重跑驱动"),
    ("pathprobe-hook.py", "hook/sitecustomize.py", "路径记录钩子（经 PYTHONPATH 自动装载，记子进程的 sqlite 连接与 parquet 读取）"),
    ("classify_paths.py", "classify_paths.py", "pathprobe 日志归类"),
    ("tests.py", "rr_tests.py", "基线驱动"),
    ("probe_hygiene.py", "probe_hygiene3.py", "探针 X3 源码"),
]
paths_tmp = os.path.abspath(tmp)
pat = re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\\/]+[\\/]AppData[\\/]Local[\\/]Temp[\\/]" + re.escape(os.path.basename(paths_tmp)),
                 re.IGNORECASE)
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
    header = (f"{com}B2 迭代线第三轮评审（对 {short}）的探针存档：{name}\n"
              f"{com}原名：{os.path.basename(src)}；来源：{note}\n"
              f"{com}脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。\n")
    dst = os.path.join(out, f"{PREFIX}-{name}")
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(header + text)
    made.append(os.path.basename(dst))
print(f"组装 {len(made)} 个文件 → {out}")
for m in made:
    print("  ", m)
