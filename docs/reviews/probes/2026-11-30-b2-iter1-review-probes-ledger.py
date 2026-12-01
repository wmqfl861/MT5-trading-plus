"""B2 iter1 独立评审——探针 D：台账（哈希链能不能被改而不被发现、预算、留痕顺序）与卫生扫描。

用法（在被评审的工作树根目录）：
    python -B probe_ledger.py <评审临时目录> [<研究库 data_research>]

已提交的台账只读；所有篡改实验都在评审临时目录里的**副本**上做。
卫生扫描：读研究库 meta.json 里的 server / login / source_root 的真实值，到本分支新增的
23 个文件和 3 条提交说明里找；只打印命中数，不打印值本身。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp_base = sys.argv[1]
real_root = sys.argv[2] if len(sys.argv) > 2 else ""
LEDGER = os.path.join(REPO, "docs", "research", "b2", "trials-2026-11-30.jsonl")
work = tempfile.mkdtemp(prefix="probeD_", dir=tmp_base)
fail = 0


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


from mt5quant.research.iterate.ledger import (  # noqa: E402
    LedgerTamperedError, TrialBudgetExceededError, TrialLedger, canonical_json)


def my_verify(path):
    """独立实现的链核对：返回 (行数, 头哈希)；不符即抛。"""
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    prev = ""
    for i, r in enumerate(rows, 1):
        if r["seq"] != i or r["prev_hash"] != prev:
            raise ValueError(f"seq/prev_hash 断在第 {i} 行")
        body = {k: v for k, v in r.items() if k != "row_hash"}
        digest = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
        if digest != r["row_hash"]:
            raise ValueError(f"row_hash 不符在第 {i} 行")
        prev = digest
    return len(rows), prev


def caught(fn):
    try:
        return "ok", fn()
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)[:120]


raw = open(LEDGER, "rb").read()
rows = [json.loads(l) for l in raw.decode("utf-8").splitlines() if l.strip()]
kinds = {}
for r in rows:
    kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
n_rows, head = my_verify(LEDGER)
print("B2 iter1 review — probe D (ledger + hygiene)")
print(f"已提交台账：{n_rows} 行，sha256(文件) = {hashlib.sha256(raw).hexdigest()}")
print(f"  kinds = {kinds}；链头（seq {n_rows} 的 row_hash）= {head}")
check(n_rows == 77 and kinds == {"observed_in_sample": 3, "trial": 74}, "独立实现核对哈希链：77 行、3 + 74")
k, v = caught(lambda: TrialLedger(LEDGER))
check(k == "ok" and v.verify() == 77 and v.count() == 74 and v.remaining() == 126,
      "TrialLedger 打开已提交台账即核对通过；缺省预算 200 下剩 126", f"{k}: {getattr(v, 'remaining', lambda: v)()}")
check(raw == open(LEDGER, "rb").read(), "打开已提交台账没有改动文件（只读核对）")

print("\n=== D2 篡改实验（副本）===")


def copy():
    p = os.path.join(work, f"t{len(os.listdir(work))}.jsonl")
    shutil.copyfile(LEDGER, p)
    return p


def rewrite(path, new_rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in new_rows:
            f.write(canonical_json(r) + "\n")


def rechain(rows_):
    """按台账同一算法（无密钥）重算后半条链。"""
    prev = ""
    for i, r in enumerate(rows_, 1):
        r["seq"] = i
        r["prev_hash"] = prev
        body = {k: v for k, v in r.items() if k != "row_hash"}
        r["row_hash"] = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
        prev = r["row_hash"]
    return rows_


exp = {}


def trial(label, mutate, expect_detect):
    p = copy()
    rs = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    out = mutate(rs)
    rewrite(p, out if out is not None else rs)
    k, v = caught(lambda: TrialLedger(p))
    detected = k == "LedgerTamperedError"
    exp[label] = detected
    tag = "检出" if detected else "未检出"
    finding(tag, f"{label}：{'LedgerTamperedError' if detected else (k if k != 'ok' else f'打开成功，verify()={v.verify()}，trial 行数 {v.count()}')}")
    return detected


def drop_last(rs, n=1):
    return rs[:-n]


def edit_metric(rs):
    rs[9]["metrics"]["sharpe"] = 99.0
    return None


def drop_middle(rs):
    return rs[:20] + rs[21:]


def swap(rs):
    rs[30], rs[31] = rs[31], rs[30]
    return None


def relabel_suffix(rs):
    """把第 40–76 行（3 倍口径的 37 条 trial）改成 observed_in_sample 并重算之后的链。"""
    for i in range(39, 76):
        rs[i]["kind"] = "observed_in_sample"
    return rechain(rs)


def edit_metric_rechain(rs):
    """改第 10 行的夏普，再从第 10 行起重算整条链（没有密钥，算法公开）。"""
    rs[9]["metrics"]["sharpe"] = 99.0
    return rechain(rs)


def replace_all(rs):
    return rechain([{"kind": "observed_in_sample", "who": "x", "code_version": {}, "symbol": "XAUUSD",
                     "segment": "dev", "metrics_seen": ["sharpe"], "note": ""},
                    {"kind": "trial", "trial_id": "t1", "config": {}, "metrics": {"sharpe": 1.0}}])


cases = [
    ("a 改写第 10 行的一个指标值（保留旧哈希）", edit_metric, True),
    ("b 删掉最后 1 行（seq 77）", lambda rs: drop_last(rs, 1), False),
    ("c 删掉最后 38 行（seq 40–77：3 倍口径的全部试次与复现记录）", lambda rs: drop_last(rs, 38), False),
    ("d 删掉中间一行（seq 21）", drop_middle, True),
    ("e 交换相邻两行（seq 31、32）", swap, True),
    ("f 改第 10 行的指标值，并从该行起重算哈希链", edit_metric_rechain, False),
    ("g 把 seq 40–76 的 kind 由 trial 改成 observed_in_sample 并重算链", relabel_suffix, False),
    ("h 整份换成一本全新的、自洽的 2 行台账", replace_all, False),
]
for label, fn, _ in cases:
    trial(label, fn, False)
p = copy()
rs = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
for i in range(39, 76):
    rs[i]["kind"] = "observed_in_sample"
rewrite(p, rechain(rs))
led = TrialLedger(p)
finding("发现 D-1", f"g 之后 verify()={led.verify()}，count('trial')={led.count()}，缺省预算下 remaining()={led.remaining()}"
                    "——预算按 kind 计数，改 kind 就能腾出预算")
finding("结论", "哈希链能抓住'局部改动'（a、d、e），抓不住'尾部截断'（b、c）和'知道算法的人整段重算'（f、g、h）。"
                "后三类只能靠链外的锚发现：本记录写下已提交台账的链头哈希与文件 sha256（见上），"
                "之后核对 verify() 的行数与链头即可")

print("\n=== D3 预算 ===")
p = os.path.join(work, "budget.jsonl")
led = TrialLedger(p, max_trials=10 ** 6)
finding("观察 D-2", f"max_trials 是构造参数，台账文件里不存上限：传 10**6 就有 10**6 的额度（remaining()={led.remaining()}）；"
                    "脚本有 --max-trials 开关。'硬上限'是调用方给的，不是台账自己的")
for bad in (2.7, True):
    k, v = caught(lambda: TrialLedger(os.path.join(work, f"b{bad}.jsonl"), max_trials=bad))
    finding("观察 D-3" if k == "ok" else "已拒", f"max_trials={bad!r} → {k}" + (f"，上限被 int() 成 {v.max_trials}" if k == "ok" else ""))
led = TrialLedger(os.path.join(work, "zero.jsonl"), max_trials=0)
k, v = caught(lambda: led.append({"kind": "trial", "trial_id": "x", "config": {}, "metrics": {}}))
check(k == "TrialBudgetExceededError", "max_trials=0：第一条 trial 即拒绝", k)
led.append_observed_in_sample(who="r", version={}, symbol="XAUUSD", segment="dev", metrics=["x"])
check(led.verify() == 1 and led.count() == 0, "预算为 0 时 observed_in_sample 仍可写（看过就算看过）")
led = TrialLedger(os.path.join(work, "three.jsonl"), max_trials=3)
for i in range(3):
    led.append({"kind": "trial", "trial_id": f"t{i}", "config": {"a": i}, "metrics": {}})
k, v = caught(lambda: led.append({"kind": "trial", "trial_id": "t3", "config": {}, "metrics": {}}))
check(k == "TrialBudgetExceededError" and led.verify() == 3, "第 4 条被拒且台账里只有 3 条 trial（没有半行）", k)
led = TrialLedger(os.path.join(work, "content.jsonl"))
k, v = caught(lambda: led.append({"kind": "trial", "trial_id": "t", "config": {}, "metrics": {"sharpe": float('nan')}}))
check(k == "ValueError", "指标里有 NaN → 拒绝写入（allow_nan=False）", k)
k, v = caught(lambda: led.append({"kind": "trial", "trial_id": "t", "config": {}, "metrics": {"p": "Z:/not/a/real/path"}}))
if k == "ok":
    finding("观察 D-4", "台账不清洗记录内容：调用方把路径放进 note/config/metrics 就会原样落盘（现在的 runner 没有这么做；"
                        "靠 test_ledger_never_stores_caller_paths 这类断言守）")
led = TrialLedger(os.path.join(work, "torn.jsonl"))
led.append({"kind": "trial", "trial_id": "t", "config": {}, "metrics": {}})
with open(os.path.join(work, "torn.jsonl"), "a", encoding="utf-8") as f:
    f.write('{"kind": "trial", "trial_i')          # 半行
k, v = caught(lambda: TrialLedger(os.path.join(work, "torn.jsonl")))
check(k == "JSONDecodeError", "半行（撕裂写）→ 重新打开即抛", k)

print("\n=== D4 已提交台账的留痕顺序 ===")
obs_rows = [r for r in rows if r["kind"] == "observed_in_sample"]
tr_rows = [r for r in rows if r["kind"] == "trial"]
for o in obs_rows:
    after = [t["seq"] for t in tr_rows if t["seq"] > o["seq"]]
    print(f"   seq {o['seq']:>2} {o['written_at_utc']} code_version={o['code_version']} "
          f"metrics_seen={o['metrics_seen'][:2]}… note={o['note'][:28]}…")
check(all(min(t["seq"] for t in tr_rows if t["seq"] > o["seq"]) > o["seq"] for o in obs_rows[:2]),
      "两轮各有一条 observed_in_sample 在该轮第一条 trial 之前（seq 1 < 2…38；seq 39 < 40…76）")
seq77 = obs_rows[2]
last_lev3_row = [t for t in tr_rows if t.get("variant") == "max_leverage_3"][-1]
gap_s = (datetime.fromisoformat(seq77["written_at_utc"])
         - datetime.fromisoformat(last_lev3_row["written_at_utc"])).total_seconds()
finding("观察 D-5", f"复现重看有记（seq {seq77['seq']}，metrics_seen={seq77['metrics_seen']}），但写在全部 trial 之后："
                    f"最后一条 3 倍口径 trial 是 seq {last_lev3_row['seq']}（{last_lev3_row['written_at_utc']}），"
                    f"seq 77 是 {seq77['written_at_utc']}，相隔 {gap_s:.0f} 秒"
                    "——主台账里这条是事后补记（复现那次跑的是临时台账，先写后算发生在临时台账里，已删）")
dirty = [(o["seq"], o["code_version"]["commit"][:7], o["code_version"]["dirty"]) for o in obs_rows]
finding("观察 D-6", f"code_version.dirty：{dirty}。seq 39 与 seq 77 是 dirty=True——git_version 用 git status --porcelain，"
                    "未跟踪的输出文件也算脏；当时未跟踪的是 docs/research/b2/ 下的台账与汇总（源码 mtime 都早于提交），"
                    "但台账本身分不出'有未跟踪输出'和'改了源码'")

if real_root:
    print("\n=== H 卫生：账号 / 服务器 / 本机路径有没有进提交的文件 ===")
    meta = json.load(open(os.path.join(real_root, "bars", "XAUUSD", "H1", "meta.json"), encoding="utf-8"))
    secrets = {}
    for key in ("server", "login", "source_root"):
        val = meta.get(key)
        if val is None or val == "":
            continue
        secrets[key] = str(val)
        if key == "source_root":
            # 路径：整条路径 + 末两级目录名都算
            parts = re.split(r"[\\/]+", str(val))
            secrets[key + ":tail"] = "\\".join(parts[-2:]) if len(parts) >= 2 else str(val)
    login_digits = re.sub(r"\D", "", secrets.get("login", ""))
    if login_digits:
        secrets["login:digits"] = login_digits
    print("   研究库 meta.json 里参与比对的字段：", sorted(secrets.keys()), "（值与长度都不打印）")
    files = subprocess.run(["git", "-C", REPO, "diff", "--name-only", "ff8f76a..aee36de"],
                           capture_output=True, text=True, check=True).stdout.split()
    msgs = subprocess.run(["git", "-C", REPO, "log", "--format=%H%n%B", "ff8f76a..aee36de"],
                          capture_output=True, text=True, check=True).stdout
    total = 0
    for f in files:
        text = open(os.path.join(REPO, f), encoding="utf-8", errors="replace").read()
        hits = {k: text.count(v) for k, v in secrets.items() if v and text.count(v)}
        generic = {
            "Windows 绝对路径": len(re.findall(r"[A-Za-z]:(?:\\|/)(?:Us[e]rs|Program|Windows|mt5)", text)),
            "本机用户目录": len(re.findall(r"Us[e]rs[\\/]+Admin", text)),
            "工作区目录": len(re.findall(r"\.zc[o]de|worksp[a]ce[\\/]", text)),
            "生产目录名": len(re.findall(r"mt5-pro[d]", text)),
        }
        total += sum(hits.values()) + sum(generic.values())
        if hits or any(generic.values()):
            print(f"   {f}: 真实值命中 {hits}；模式命中 {generic}")
    mh = {k: msgs.count(v) for k, v in secrets.items() if v and msgs.count(v)}
    total += sum(mh.values())
    print(f"   扫描文件数 {len(files)}（分支新增的全部文件）+ 3 条提交说明；命中合计 {total}")
    check(total == 0 and not mh, "server / login / source_root 的真实值与通用路径模式在提交的文件和提交说明里都是 0 命中")
    report = os.path.join(REPO, "docs", "research", "b2-iteration-2026-11-30.md")
    rt = open(report, encoding="utf-8").read()
    for word in ("主库", "主工作区", "data_research", "spread_model.json", "lockbox.json"):
        print(f"   报告提到 {word!r} {rt.count(word)} 次")

shutil.rmtree(work, ignore_errors=True)
print(f"\nSUMMARY: fail={fail}")
