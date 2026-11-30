"""变异锚文本的干跑核对（不起 pytest）：每处变异的 old 文本在被评审模块里必须恰好命中期望次数。
用法：python -B rr_dryrun.py（任意工作目录；读的是被评审工作树里的文件，只读）"""
import ast
import os
import re
import sys

REPO = sys.argv[1]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rr_mutations.py"), encoding="utf-8").read()
head = src[:src.index("log = os.path.join(tmp, ")]      # 只执行到变异表为止（不跑 pytest）
ns = {"__name__": "rr_mutations_table", "__file__": os.path.join(os.path.dirname(os.path.abspath(__file__)), "rr_mutations.py")}
exec(compile(head, "rr_mutations_table", "exec"), ns)
MUTS = ns["MUTS"]
bad = 0
for mid, (what, module, spec, plan) in ns["MUTS"].items():
    path = os.path.join(REPO, "src", *module.split(".")) + ".py"
    text = open(path, encoding="utf-8").read()
    for old, new, cnt in spec:
        got = text.count(old)
        flag = "ok " if got == cnt else "XX "
        bad += got != cnt
        print(f"{flag}{mid:<4} {module.rsplit('.', 1)[-1]:<13} 命中 {got}（期望 {cnt}）：{old.strip().splitlines()[0][:70]}")
print("锚文本不符的替换：", bad)
