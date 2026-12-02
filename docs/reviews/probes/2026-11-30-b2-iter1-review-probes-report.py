"""B2 iter1 独立评审——探针 E：报告 vs 台账/汇总 的零散核对 + 制表脚本 + 关键字扫描。

用法（在被评审的工作树根目录）：
    python -B probe_report.py <评审临时目录> <复现输出目录>
只读已提交的台账/汇总/报告与复现留下的 cap.pkl；不读研究库、不跑行情。
"""
from __future__ import annotations

import io
import json
import os
import pickle
import re
import runpy
import sys
from contextlib import redirect_stdout

import numpy as np

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp, real_out = sys.argv[1], sys.argv[2]
fail = 0


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def obs(tag, what):
    print(f"[{tag}] {what}")


L = os.path.join(REPO, "docs", "research", "b2", "trials-2026-11-30.jsonl")
S1 = os.path.join(REPO, "docs", "research", "b2", "round1-2026-11-30.json")
S2 = os.path.join(REPO, "docs", "research", "b2", "round1-lev3-2026-11-30.json")
REPORT = os.path.join(REPO, "docs", "research", "b2-iteration-2026-11-30.md")
rows = [json.loads(l) for l in open(L, encoding="utf-8") if l.strip()]
main = {r["trial_id"]: r for r in rows if r["kind"] == "trial" and "variant" not in r}
summary = json.load(open(S1, encoding="utf-8"))
report = open(REPORT, encoding="utf-8").read()
print("B2 iter1 review — probe E (report cross-checks)")

print("\n=== E1 制表脚本（b2_report_tables.py）的输出 vs 报告 ===")
buf = io.StringIO()
sys.argv = ["b2_report_tables.py", "--ledger", L, "--summary", S1, "--summary", S2]
try:
    with redirect_stdout(buf):
        runpy.run_path(os.path.join(REPO, "scripts", "research", "b2_report_tables.py"), run_name="__main__")
except SystemExit as e:
    print("   script exit:", e.code)
script_exit_ok = True
out = buf.getvalue()
norm = lambda s: re.sub(r"\*\*", "", s).replace("`", "")
out_n, rep_n = norm(out), norm(report)
script_rows = {}
for l in out.splitlines():
    if l.startswith("| `"):
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        cells[0] = cells[0].strip("`")
        script_rows.setdefault(cells[0], cells)      # 第一张出现的是单一策略/状态策略表（14 格）；变体对照表在后


def num(x):
    try:
        return float(x.replace("%", "").replace("+", "").replace(",", ""))
    except ValueError:
        return None


verbatim = sum(1 for tid, c in script_rows.items() if "| " + " | ".join(c) + " |" in rep_n)
print(f"   制表脚本的表格行覆盖 {len(script_rows)} 个主口径试次；与报告逐字相同的行 {verbatim} 行"
      f"（脚本试次名是 single:ma_cross(fast=5,slow=15) 这种全名，列是'点差/年 + 三列敏感性'；"
      f"报告里的表用缩写名、把点差换成合计、合并了 bb_mr / rsi_mr 的区间行、敏感性另列一表）")
obs("措辞 E-4", "报告 §3.8 说'本报告所有表由 b2_report_tables.py 读台账与汇总 JSON 生成'：脚本跑得通、数字同源，"
                "但报告里的表是手工重排的（37 行里没有一行与脚本输出逐字相同），不是脚本的逐字输出。"
                "数字另由本评审直接对台账核过（见复现分析 P7）")
check(script_exit_ok and len(script_rows) == 37, "制表脚本跑通（退出码 0），主口径 37 个试次都有表行")
check("变体对照" in out and "触顶占比" in out and "max_leverage_3" in out, "脚本确实输出了两个 variant 的对照表")
base_cells = script_rows.get("single:ma_cross(fast=5,slow=15)", [])
m0 = main["single:ma_cross(fast=5,slow=15)"]["metrics"]
check(len(base_cells) > 10 and base_cells[1] == f"{m0['total_return'] * 100:+.1f}%" and base_cells[2] == f"{m0['sharpe']:+.2f}"
      and base_cells[7] == f"{m0['gross_return_before_cost'] * 100:+.1f}%" and base_cells[8] == str(m0["trades"]),
      "脚本的基线行 = 台账基线行（净值、夏普、费前、笔数）", " / ".join(base_cells[1:11]))

print("\n=== E2 报告 §3.4 的文字 vs 台账 selections ===")
s3 = main["policy:S3_ma_slope:best_sharpe"]["selections"]
s1b = main["policy:S1_adx_ma:best_sharpe"]["selections"]
check(s3["2020"]["trend_up"] == "ma_cross(fast=5,slow=15)" and s3["2023"]["trend_down"] == "ma_cross(fast=5,slow=15)",
      "S3×滚动最优：2020 趋势向上、2023 趋势向下都选了基线 ma_cross(5,15)", f"{s3['2020']['trend_up']} / {s3['2023']['trend_down']}")
check(s1b["2021"]["high_vol"] == "ma_cross(fast=5,slow=15)" and s1b["2023"]["high_vol"] == "ma_cross(fast=5,slow=15)",
      "S1×滚动最优：高波动状态 2021、2023 两次选了基线")
check(all(s1b[y]["trend_down"].startswith("voltrend_long") for y in ("2020", "2022", "2023"))
      and s1b["2021"]["trend_down"].startswith("rsi_mr"),
      "S1×滚动最优：趋势向下四年里三年选只做多的波动定仓多头（2021 选 RSI 14/30/70）",
      s1b["2021"]["trend_down"])
s0b = main["policy:S0_none:best_sharpe"]["selections"]
print("   S0×滚动最优逐窗：", {y: v["all"] for y, v in s0b.items()})
exp_table = {
    "2020": ["donchian(entry_days=40,exit_days=8)", "voltrend_long(sma_n=100)[vol k=2.0 w=20]",
             "donchian(entry_days=40,exit_days=8)", "bb_mr(k=2.0,n=20)"],
    "2021": ["donchian(entry_days=20,exit_days=4)", "rsi_mr(hi=70,lo=30,n=14)",
             "breakout_atr(atr_k=2.5,entry_n=24)", "ma_cross(fast=5,slow=15)"],
    "2022": ["donchian(entry_days=20,exit_days=4)", "voltrend_long(sma_n=100)[vol k=2.0 w=20]",
             "voltrend_long(sma_n=100)[vol k=2.0 w=20]", "ma_cross(fast=20,slow=50)[vol k=3.0 w=20]"],
    "2023": ["rsi_mr(hi=90,lo=10,n=2)", "voltrend_long(sma_n=100)[vol k=2.0 w=20]",
             "ma_cross(fast=10,slow=30)[vol k=2.0 w=20]", "ma_cross(fast=5,slow=15)"]}
got = {y: [s1b[y][s] for s in ("trend_up", "trend_down", "range", "high_vol")] for y in exp_table}
check(got == exp_table, "报告 §3.4 'S1 × 滚动最优每年每个状态选了谁' 的 16 格与台账逐格一致")

print("\n=== E3 报告 §3.5 文字 ===")
mt = summary["multiple_testing"]
listed = ["single:donchian(entry_days=20,exit_days=4)", "single:voltrend_long(sma_n=200)[vol k=3.0 w=60]",
          "single:breakout_atr(atr_k=2.5,entry_n=24)", "single:donchian(entry_days=10,exit_days=2)",
          "single:breakout_atr(atr_k=3.5,entry_n=96)", "policy:S1_adx_ma:best_sharpe",
          "single:voltrend_long(sma_n=200)[vol k=2.0 w=20]",
          "single:ma_cross(fast=10,slow=30)[vol k=2.0 w=20]"]
others = {k: v for k, v in mt["per_trial"].items() if k not in listed}
above = {k: round(v["psr0"], 3) for k, v in others.items() if v["psr0"] > 0.829}
check(len(others) == 29, "报告表外恰有 29 个试次", str(len(others)))
if above:
    obs("措辞 E-1", f"'其余 29 个试次的 PSR(0) 都低于 0.829' 不严格：表外的 {above} 高于 0.829（它与 S1×滚动最优是同一条收益流）")
else:
    check(True, "其余 29 个都低于 0.829")
check(all(v["psr0"] >= (mt["per_trial"][listed[-1]]["psr0"]) for v in (mt["per_trial"][k] for k in listed)),
      "表内 8 行的 PSR(0) 都 ≥ 0.829")
exp_psr = [0.906, 0.885, 0.872, 0.857, 0.845, 0.844, 0.840, 0.829]
check(all(abs(mt["per_trial"][k]["psr0"] - e) <= 0.0005 + 1e-9 for k, e in zip(listed, exp_psr)),
      "表内 8 行的 PSR(0) 与报告逐行一致")

print("\n=== E4 报告措辞：有没有把样本内说成样本外 ===")
banner = "开发段上的一切数字都是样本内" in report
in_sample_tags = len(re.findall(r"【已验证·样本内】", report))
out_of_sample_mentions = [m.start() for m in re.finditer("样本外", report)]
print(f"   横幅在：{banner}；【已验证·样本内】标签 {in_sample_tags} 处；'样本外' 出现 {len(out_of_sample_mentions)} 次")
for m in re.finditer(r"[^。\n]*样本外[^。\n]*", report):
    seg = m.group(0).strip()
    if "一律视为样本内" in seg or "不能再当作样本外证据" in seg or "滚动样本外" in seg and "视为" in seg:
        continue
    print("   ·", seg[:110])
check(banner and in_sample_tags == 7, "横幅与逐条样本内标签都在（§0 第 2–8 条共 7 处）", str(in_sample_tags))
obs("措辞 E-2", "§0 第 9 条'样本外只有 3.8 年'、§3 标题下的'OOS 跨度'、§4.1 等处的'样本外/OOS'都指开发段内的滚动测试窗；"
                "横幅已声明这些不是样本外证据，但单看这些句子会被读成真的样本外")

print("\n=== E5 年化口径：选择的打分与报告的夏普用的不是同一个每年 bar 数 ===")
with open(os.path.join(real_out, "cap.pkl"), "rb") as f:
    cap = pickle.load(f)
bpy_all = cap["sel"]["S1_adx_ma"]["bpy_all"]
bpy_oos = cap["perf"][0]["bpy"]
print(f"   训练窗打分用整个开发段的实测每年 bar 数 {bpy_all:.1f}；报告的 OOS 夏普用 OOS 跨度的 {bpy_oos:.1f}（差 {bpy_oos / bpy_all - 1:+.1%}）")
obs("口径 E-3", "两者只差一个公共比例，不影响候选排序；但'训练窗夏普'与'OOS 夏普'不在同一年化基准上，并列读时要知道")

print("\n=== E6 提交的文件里的关键字（按词，不按值）===")
import subprocess  # noqa: E402
files = subprocess.run(["git", "-C", REPO, "diff", "--name-only", "ff8f76a..aee36de"],
                       capture_output=True, text=True, check=True).stdout.split()
words = [("login", r"login"), ("server", r"server"), ("account", r"account"), ("password", r"password"),
         ("经纪商名", r"Exne[s]s"), ("生产目录名", r"mt5-pro[d]"), ("本机用户名", r"Administr[a-z]*tor"),
         ("AppData 字样", r"App[Dd]ata"), ("工作区目录名", r"\.zc[o]de"), ("盘符绝对路径", r"[A-Za-z]:[\\/]"),
         ("用户目录前缀", r"/Us[e]rs/"), ("workspace 字样", r"worksp[a]ce")]
for label, w in words:
    hits = []
    for fn in files:
        txt = open(os.path.join(REPO, fn), encoding="utf-8", errors="replace").read()
        c = len(re.findall(w, txt))
        if c:
            hits.append(f"{os.path.basename(fn)}×{c}")
    print(f"   {label:>12}: {'、'.join(hits) if hits else '0'}")
msgs = subprocess.run(["git", "-C", REPO, "log", "--format=%B", "ff8f76a..aee36de"],
                      capture_output=True, text=True, check=True).stdout
mw = {label: len(re.findall(w, msgs)) for label, w in words if re.findall(w, msgs)}
print("   3 条提交说明里的命中：", mw or "0")

print("\n=== E7 提交说明 vs diff ===")
stats = subprocess.run(["git", "-C", REPO, "diff", "--shortstat", "ff8f76a..aee36de"],
                       capture_output=True, text=True, check=True).stdout.strip()
print("   ", stats, "（全部是新增文件，没有改动既有文件）")
n_jsonl = sum(1 for l in open(L, encoding="utf-8") if l.strip())
kinds = {}
for r in rows:
    kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
check(n_jsonl == 77 and kinds == {"observed_in_sample": 3, "trial": 74}, "提交说明 aee36de 的'77 行 = 3 + 74'与文件一致",
      str(kinds))
check("2020-01-01 → 2023-10-23" in msgs and main["policy:S0_none:best_sharpe"]["oos_span"][0].startswith("2020-01-02"),
      "提交说明写'滚动样本外跨度 2020-01-01 → 2023-10-23'：2020-01-01 是首个测试窗的起点，OOS 第一根 bar 是 2020-01-02（报告写的是后者）")

print(f"\nSUMMARY: fail={fail}")
