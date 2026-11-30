"""T228 离线探针：从 data/ 重算执行质量评审的各张表。

评审文档：docs/reviews/2026-11-30-t228-execution-quality.md
用法（数据根目录以参数传入；本脚本不含任何本机路径）：

    python -I -B docs/reviews/probes/2026-11-30-t228-probes.py <数据根目录> \\
        [--out docs/reviews/probes/2026-11-30-t228-output.txt]

只读。除第 7 节用仓库 requirements.txt 里声明的 pyarrow 和 numpy 读一个月的 tick 之外，只依赖标准库。
不联网、不连终端、不 import MetaTrader5、不写数据根目录。

读哪些文件（只这几类）：
- orders-<magic>.jsonl、deals-<magic>.jsonl、execution-journal-<magic>.jsonl、alerts.log
  （数据根目录下的全部副本；按内容的规范 JSON 去重，再按 decision_id 聚合）；
- runner-<magic>-*.log 与 .log.err（按文件名归组，取最长副本，其余副本核对是否为前缀）；
- costs/spread_model.json（滑点模型用的点差 p90 表，只读 XAUUSD 的小时分位和口径标注）；
- specs/latest.json 与 specs/history/*.json（只读 XAUUSD 的合约规模、点值、成交方式位）；
- ticks/XAUUSD/2026/ 里按文件名排序的最后一个月（只读 time_msc、bid、ask 三列，算暴露量代理）。
不打开载体输出、登记、网关配置、进程表等可能含账号、服务器名、本机路径的文件。
输出只有 data/... 相对路径和解析后的字段，不回显原始日志行；写出前再自查一次。

哪些数字不是本探针算的：裁决方用终端日志核对过的逐笔发送次数、逐发耗时、往返时延、撮合方式，
以及归档截止之后的一笔成交，原样写在 RULING_SENDS、RULING_TIMING、RULING_FACTS、RULING_SUPPLEMENT、
RULING_CONCLUSIONS 里（出处见 RULING）。终端日志不在数据根目录里，本探针读不到，也算不出来；这些数字
在表里都单独注明来源，本探针只把它们和归档逐笔对上，并用给出的价格做折算。

口径（与评审文档一致，已按 2026-11-30 第三份裁决 C5 更正）：
- "请求" = 一条开仓或平仓腿（市价单）至少发出过一次。执行日志的 pending 行给出 decision_id、request_uuid
  和计划腿；订单行是"已返回"的腿；成交行给出成交价；ORDER_REJECTED 告警给出确定态拒绝和 retcode。
  请求数已经含有没有决策号的维护全平腿（全平指令路径），不另加；按策略决策计数时把它们分出来。
- 执行器层重试：网关一次调用最多 3 发，第 4 发起才经过执行器层。原归档只能做到三件事——所在日志的 .err
  没有重试告警的，没有执行器层重试；基线期 retcode=10004 的终态拒绝按代码是 6 发全部被重新报价；
  日志里有告警而只有一轮有请求的，用排除法。其余的 .err 告警没有时间戳，原归档无法归因。
  本探针不按整轮耗时归因（第三份裁决 C5：固定 4 × 330 ms 不适合作归因门槛）。
  所以成交腿分两类："按原归档未识别到执行器层重试"和"执行器层重试后成交"。前者不能读成"第一次发送就成交"，
  网关内部的 1–2 次重新报价不留任何记录。
- 价差 = 成交价 − 决策时同向报价（买看卖价 ask，卖看买价 bid），正数是不利方向。"首次报价"只能用运行器
  日志里决策行的实时报价近似；参考报价取在决策行，网格点到决策之间的那几秒不在价差里。
- 整轮耗时 = 该轮 loop_completed 时刻 − 决策行时刻。它包含本地落盘和成交后修正止损止盈的那次服务器往返，
  是一次请求总耗时的上界，不是单次发送的往返，也不用来说明发送了几次。旧版日志没有 loop_completed 行，
  这些轮次标"缺"。
- 错过网格的成本：把"同一意图连续被拒"当作一串，从串首决策时的报价跟踪到结局——补做（按实际成交价）、
  止损止盈出场（按出场价）、信号改变或直到数据末尾都没做（反事实算不出来，标"缺"）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

BASELINE_MAGICS = (902501, 902610)          # demo-configs 里的两条基线
CONSOLIDATION_UTC = "2026-11-17T06:07:00"   # 两条基线第一次合并部署的时刻（此前为影子期）
SPREAD_FRACTION = 0.1                       # 回测入口的缺省值（scripts/bt.py、run_backtest.py）
RTT_S = 0.33                                # 裁决方从 11-29 终端日志核实的往返时延中位（333.09 毫秒）；暴露量代理的一个窗口
REQUOTE_SENDS_FULL = 6                      # 网关 3 次 + 执行器再调网关 3 次（读码）
RETCODE_TEXT = {
    10004: "重新报价", 10021: "无报价（No prices）", 10027: "终端未开自动交易",
    10031: "与交易服务器无连接", 10030: "不支持的成交方式", 10006: "请求被拒绝",
    10018: "市场关闭", 10019: "资金不足",
}
LEGS = ("open", "close")
LEG_NAME = {"open": "开仓腿", "close": "平仓腿"}
OUTCOME_NAME = {"filled": "成交", "rejected": "拒绝", "unknown": "未知"}
ATTEMPTED = ("filled", "rejected", "unknown")

RULING = "2026-11-30 第三份裁决，docs/reviews/2026-11-30-t222-expiry-codex-ruling.md 的 C 节"
# 下面几项是裁决方读终端日志核对出来的事实，本探针未能读取终端日志，只是原样带入。
# 键是 (magic, 网格点)。requotes 一律取 sends − 1：按读码，只有重新报价才会再发一次。
RULING_SENDS = {
    (902610, "2026-11-30T00:15"): {"sends": 6, "requotes": 6, "result": "六发、六次重新报价、零成交"},
    (902610, "2026-11-20T15:00"): {"sends": 6, "requotes": 6, "result": "六发、六次重新报价"},
    (902610, "2026-11-26T01:00"): {"sends": 4, "requotes": 3, "result": "三次重新报价，第四发成交于 3561.073"},
    (902610, "2026-11-25T17:00"): {"sends": 4, "requotes": 3, "result": "三次重新报价，第四发成交于 3469.642"},
    (902610, "2026-11-25T12:00"): {"sends": 2, "requotes": 1, "result": "第二发成交于 3491.082"},
    (902501, "2026-11-19T15:00"): {"sends": 4, "requotes": 3, "result": "第四发成交"},
    (902610, "2026-11-20T05:30"): {"sends": 2, "requotes": 1, "result": "一次重新报价后 [No prices]"},
    (902610, "2026-11-25T13:45"): {"sends": 3, "requotes": 2, "result": "两次重新报价后 [No prices]"},
}
# 裁决写明七个 10021 的时点都查到 [No prices]，只有上面两笔在此之前有过重新报价。
for _grid in ("2026-11-20T15:30", "2026-11-20T18:45", "2026-11-20T19:00", "2026-11-20T19:15", "2026-11-25T17:15"):
    RULING_SENDS[(902610, _grid)] = {"sends": 1, "requotes": 0, "result": "[No prices]"}

RULING_TIMING = {
    "spans": {
        "2026-11-30T00:15": {"span": "00:15:06.027 → 00:15:08.223",
                             "note": "六发、六次重新报价；每发从请求行到重新报价约 0.35–0.36 秒",
                             "asks": [3683.115, 3682.777, 3682.151, 3682.430, 3682.257, 3682.009]},
        "2026-11-26T01:00": {"span": "01:00:06.153 → 01:00:06.624",
                             "note": "三次重新报价，第四发成交；末发终端记 111.488 ms"},
    },
    "ping_ms": {"n": 12, "min": 325.00, "median": 333.09, "max": 448.08, "where": "11-29 留存的终端日志",
                "note": "11-23 至 11-28 的留存日志没有这类样本"},
}
# 归档截至 00:32 UTC 之后的补证：11-30 01:00 的 902501 开仓。第一次被重新报价，第二发成交。
RULING_SUPPLEMENT = [
    {"magic": 902501, "grid": "2026-11-30T01:00", "kind": "open", "side": "buy",
     "bid": 3693.396, "ask": 3693.535, "fill": 3694.211, "sends": 2, "requotes": 1},
]
RULING_FACTS = [
    ("11-30 00:15（902610 开仓）", "六发、六次重新报价、零成交。终端从 00:15:06.027 到 00:15:08.223，六次返回的 ask 依次是 "
                                 "3683.115、3682.777、3682.151、3682.430、3682.257、3682.009；每发从请求行到重新报价约 0.35–0.36 秒。"),
    ("11-20 15:00（902610 反手里的平仓腿）", "另一笔终态 10004，也直接数到六发、六次重新报价。"),
    ("11-26 01:00（902610 平仓）", "三次重新报价，第四发成交于 3561.073。终端请求至最终完成为 01:00:06.153–06.624，"
                               "末发终端记 111.488 ms。这与运行器整轮 0.66 秒相容，原先的待核项关闭。"),
    ("11-25 12:00（902610 开仓）", "第二发成交于 3491.082。"),
    ("11-25 17:00（902610 开仓）", "三次重新报价，第四发成交于 3469.642。"),
    ("11-19 15:00（902501 开仓）", "第四发成交。"),
    ("重试归因", "裁决方把同一运行器日志的 29 个有请求分钟与终端日志核对：17:00 才是三次重新报价的那一轮。"
               "本评审原先按最长整轮耗时把 .err 的告警归到 12:00，归错了。.err 里的告警没有时间戳，"
               "固定 4 × 330 ms 不适合作归因门槛。"),
    ("七次 10021", "七个时点都查到 [No prices]。11-20 05:30 和 11-25 13:45 两笔在此之前分别已有一、两次重新报价。"
                "服务器内部原因要向券商核对，不阻塞部署。"),
    ("往返时延的来源", "11-29 留存日志有 12 个登录授权 ping，最小／中位／最大为 325.00／333.09／448.08 ms。"
                   "11-23 至 11-28 的留存日志没有这类样本。"),
    ("11-30 01:00（902501 开仓）", "决策 bid=3693.396、ask=3693.535，第一次被重新报价，第二发成交于 3694.211。"
                              "相对决策 ask 的不利价差是 0.676 美元/盎司。作为归档截至 00:32 之后的补证单列。"),
    ("撮合方式", "本账户 XAUUSD 的实际请求写作 instant buy/sell。18 份合约快照均为 filling_mode=1，客户端选择 FOK。"
               "撮合方式与填充政策是两个字段。"),
]
RULING_CONCLUSIONS = [
    "本候选维持 deviation=20 点、现有重试和三连拒保护；将来若要改变执行策略，另立任务，不阻塞这次部署。",
    "排期时可以优先让新候选的第一根 H1 避开纽约 8–10 点和 20 点；不增加硬性禁入时段，也不给首单成功率报数。",
    "撮合方式：让用户知情，是否换市价撮合的模拟账户由用户决定；本候选按现账户继续。",
]

TS = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?"
TSG = r"(?P<ts>" + TS + r")"
RE_DECISION = re.compile(
    r"^\[" + TSG + r"\] 决策 (?P<did>\S+?)：signal=(?P<sig>-?\d+) target=(?P<tgt>-?\d+) "
    r"volume=(?P<vol>\S+) bid=(?P<bid>\S+) ask=(?P<ask>\S+)"
    r"(?: atr=(?P<atr>\S+))?(?: sl=(?P<sl>\S+))?(?: tp=(?P<tp>\S+))?\s*$")
RE_EXEC = re.compile(
    r"^    执行 (?P<action>[A-Za-z_]+)：net (?P<nb>-?[\d.eE+]+) → (?P<na>-?[\d.eE+]+?)，"
    r"(?P<n>\d+) 笔请求(?:（(?P<err>.*)）)?\s*$")
RE_ORDER = re.compile(
    r"^      (?P<kind>[A-Za-z_]+) ticket=(?P<ticket>\S+) vol=(?P<filled>\S+?)/(?P<req>\S+?) "
    r"price=(?P<price>\S+?)(?: \[部分成交\])?\s*$")
RE_LOOP = re.compile(r"^\[" + TSG + r"\] loop_completed magic=(?P<magic>\d+)\s*$")
RE_TS_LINE = re.compile(r"^\[" + TSG + r"\] (?P<rest>.*)$")
RE_ALERT = re.compile(r"^(?P<ts>\S+)\t(?P<kind>[A-Z_0-9]+)\t(?P<msg>.*)$")
RE_REJECT = re.compile(
    r"^magic (?P<magic>\d+) (?:(?P<did>\S+) )?订单被服务器确定拒绝：retcode=(?P<rc>\d+) "
    r"(?P<desc>.*)（(?P<comment>.*)）——(?P<tail>.*)$")
RE_JSONL_NAME = re.compile(r"^(orders|deals|execution-journal)(?:-(\d+))?\.jsonl$")
RE_RUNNER_NAME = re.compile(r"^runner-(\d+)-.*\.log$")
OTHER_EVENT_WORDS = (
    ("确定态拒单", "拒单兜底行"), ("断线", "断线"), ("决策异常", "决策异常"),
    ("gateway_reconnected", "网关重连"), ("休市跳过", "休市跳过"), ("[paper]", "纸面行"),
)


# ---------------------------------------------------------------- 基础工具
def parse_ts(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = (dt - dt.utcoffset()).replace(tzinfo=None)
    return dt


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def describe(xs, fmt="%.3f"):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return "缺（0 个）"
    n = len(xs)

    def q(p):
        pos = (n - 1) * p
        lo, hi = int(pos), min(int(pos) + 1, n - 1)
        return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)

    return "n=%d 最小 %s 中位 %s p90 %s 最大 %s 均值 %s" % (
        n, fmt % xs[0], fmt % q(0.5), fmt % q(0.9), fmt % xs[-1], fmt % (sum(xs) / n))


def decode(raw):
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8(replace)"


def rel(root, p):
    return "data/" + os.path.relpath(p, root).replace(os.sep, "/")


def nth_sunday(year, month, n):
    first = datetime(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (n - 1))


def ny_offset(dt):
    """纽约相对 UTC 的小时偏移：夏令时 −4，冬令时 −5（美国规则；3 月第二个周日 02:00 EST 起，11 月第一个周日 02:00 EDT 止）。"""
    naive = (dt.replace(tzinfo=None) if hasattr(dt, "hour") else dt)
    dst_start = nth_sunday(naive.year, 3, 2) + timedelta(hours=7)    # 本地 02:00 EST = 07:00 UTC
    dst_end = nth_sunday(naive.year, 11, 1) + timedelta(hours=6)     # 本地 02:00 EDT = 06:00 UTC
    return 4 if dst_start <= naive < dst_end else 5


def ny_hour(dt_utc):
    """UTC → 纽约本地小时（与点差模型的 America/New_York 分桶同口径）。"""
    return (dt_utc - timedelta(hours=ny_offset(dt_utc))).hour


TF_SECONDS = {"M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}


def did_parts(did):
    """decision_id = {symbol}|{TF}|{bar_close_iso} → (tf, bar_close)；解析不了返回 (None, None)。"""
    parts = str(did or "").split("|")
    if len(parts) != 3:
        return None, None
    return parts[1].upper(), parse_ts(parts[2])


def era_of(ts_text):
    return "合并前" if str(ts_text or "")[:19] < CONSOLIDATION_UTC else "基线期"


def grids_between(did_a, did_b):
    tfa, ba = did_parts(did_a)
    tfb, bb = did_parts(did_b)
    if not (ba and bb and tfa and tfa == tfb and tfa in TF_SECONDS):
        return None
    return int(round((bb - ba).total_seconds() / TF_SECONDS[tfa]))


def sign_of(side):
    return {"buy": 1, "sell": -1}.get(side)


# ---------------------------------------------------------------- 数据结构
@dataclass
class Leg:
    kind: str                              # open / close
    side: str | None = None                # buy / sell
    volume: float | None = None
    ts: str | None = None
    ticket: object = None
    price: float | None = None             # 成交价
    outcome: str = ""                      # filled / rejected / unknown / not_attempted
    evidence: str = ""                     # 证据来源
    retry: str = "na"                      # 原归档：none / exclusion / code / unattributed / na
    verified: dict | None = None           # 裁决方读终端日志核对的事实（RULING_SENDS），不是探针算的


@dataclass
class Decision:
    magic: int
    did: str | None
    key: str
    journal_pending: dict | None = None
    journal_rows: list = field(default_factory=list)
    legs: list = field(default_factory=list)      # 订单行（已返回的腿）
    rejected_alerts: list = field(default_factory=list)
    rounds: list = field(default_factory=list)    # 含该决策行的运行器轮次
    status: str = ""                              # confirmed / rejected / unfinalized / unknown / none
    retcode: int | None = None
    evidence: str = ""
    planned: list = field(default_factory=list)   # [(kind, side)]
    out_legs: list = field(default_factory=list)  # 归因后的腿
    round: dict | None = None                     # 生效的那一轮

    @property
    def ts(self):
        if self.journal_pending and self.journal_pending.get("ts"):
            return self.journal_pending["ts"]
        if self.legs and self.legs[0].ts:
            return self.legs[0].ts
        if self.rejected_alerts:
            return self.rejected_alerts[0]["ts"]
        if self.round and self.round.get("decision"):
            return self.round["decision"]["ts_text"]
        return ""

    def attempted(self):
        return [l for l in self.out_legs if l.outcome in ATTEMPTED]

    def missed(self):
        return [l for l in self.out_legs if l.outcome in ("rejected", "not_attempted", "unknown")]

    def filled(self, kind=None, side=None):
        return [l for l in self.out_legs if l.outcome == "filled"
                and (kind is None or l.kind == kind) and (side is None or l.side == side)]


@dataclass
class LogInfo:
    magic: int
    name: str
    rel: str = ""
    copies: list = field(default_factory=list)
    prefix_ok: int = 0
    size: int = 0
    enc: str = ""
    rounds: list = field(default_factory=list)    # 有决策、或有请求、或带事件的轮次
    idle_rounds: int = 0                          # 只有"执行 none"的空转轮
    other_lines: int = 0
    first_ts: str = ""
    last_ts: str = ""
    err_bytes: int = 0
    err_lines: int = 0
    err_requote_retry: int = 0
    err_other: int = 0
    unparsed_decision_lines: int = 0


class Ctx:
    def __init__(self, root):
        self.root = root
        self.jsonl, self.jsonl_stats = {}, {}
        self.alerts, self.alert_stats = [], {}
        self.logs = {}
        self.decs = []
        self.nodec_rounds = []
        self.external_exits = []
        self.reject_alerts = []
        self.unparsed_reject_alerts = []
        self.model = None
        self.specs = {"latest": None, "history": []}


# ---------------------------------------------------------------- 读取与去重
def inventory(root):
    found = defaultdict(list)
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            m = RE_JSONL_NAME.match(f)
            if m:
                found[("jsonl", m.group(1), m.group(2) or "-")].append(p)
            elif f.startswith("alerts.log"):
                found[("alerts", "alerts", "-")].append(p)
            else:
                m = RE_RUNNER_NAME.match(f)
                if m:
                    found[("runner", f, m.group(1))].append(p)
    return found


def sort_key(key):
    """盘点结果的稳定排序：magic（文件名不带 magic 的排最前）→ 种类 → 名字。"""
    return (0 if key[2] == "-" else int(key[2]), key[0], key[1])


def load_jsonl_group(copies):
    parsed = []
    for p in copies:
        rows, torn, dup, seen = [], 0, 0, set()
        with open(p, "rb") as fh:
            for raw in fh:
                s = raw.decode("utf-8", "replace").strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                except ValueError:
                    torn += 1
                    continue
                k = json.dumps(obj, sort_keys=True, ensure_ascii=False)
                dup += k in seen
                seen.add(k)
                rows.append((k, obj))
        parsed.append({"path": p, "rows": rows, "torn": torn, "dup": dup})
    parsed.sort(key=lambda d: (len(d["rows"]), os.path.getsize(d["path"])), reverse=True)
    seen, merged = set(), []
    for k, obj in parsed[0]["rows"]:
        if k not in seen:
            seen.add(k)
            merged.append(obj)
    nonprefix, extra = 0, 0
    for d in parsed[1:]:
        miss = 0
        for k, obj in d["rows"]:
            if k not in seen:
                seen.add(k)
                merged.append(obj)
                miss += 1
        nonprefix += miss > 0
        extra += miss
    return merged, {"copies": len(parsed), "longest_rows": len(parsed[0]["rows"]),
                    "unique": len(merged), "nonprefix": nonprefix, "extra": extra,
                    "torn": sum(d["torn"] for d in parsed),
                    "dup": sum(d["dup"] for d in parsed)}


def load_alerts(root, copies):
    seen, merged, torn, dup, kinds = set(), [], 0, 0, Counter()
    per_copy = []
    for p in sorted(copies):
        text, _ = decode(open(p, "rb").read())
        n = 0
        for ln in text.splitlines():
            if not ln.strip():
                continue
            if ln in seen:
                dup += 1
                continue
            seen.add(ln)
            m = RE_ALERT.match(ln)
            if not m:
                torn += 1
                continue
            merged.append({"ts": m.group("ts"), "kind": m.group("kind"), "msg": m.group("msg")})
            kinds[m.group("kind")] += 1
            n += m.group("kind") == "ORDER_REJECTED"
        per_copy.append((rel(root, p), n))
    return merged, {"copies": len(copies), "torn": torn, "dup": dup, "kinds": kinds,
                    "per_copy": per_copy}


def load_runner_group(root, name, magic, copies):
    info = LogInfo(magic=int(magic), name=name)
    copies = sorted(copies, key=lambda p: (os.path.getsize(p), p), reverse=True)
    canon_raw = open(copies[0], "rb").read()
    info.rel, info.size = rel(root, copies[0]), len(canon_raw)
    for p in copies:
        info.copies.append(rel(root, p))
    for p in copies[1:]:
        info.prefix_ok += canon_raw.startswith(open(p, "rb").read())
    text, info.enc = decode(canon_raw)
    cur = {"orders": [], "events": []}
    has = False

    def flush():
        nonlocal cur, has
        if has:
            info.rounds.append(cur)
        elif cur.get("end") is not None:
            info.idle_rounds += 1
        cur, has = {"orders": [], "events": []}, False

    for ln in text.splitlines():
        m = RE_DECISION.match(ln)
        if m:
            if cur.get("exec") is not None:
                flush()                      # 上一轮之后没有 loop_completed（旧版日志）
            cur["decision"] = {"ts": parse_ts(m.group("ts")), "ts_text": m.group("ts"),
                               "did": m.group("did"), "signal": int(m.group("sig")),
                               "target": int(m.group("tgt")), "volume": fnum(m.group("vol")),
                               "bid": fnum(m.group("bid")), "ask": fnum(m.group("ask"))}
            has = True
            info.first_ts = info.first_ts or m.group("ts")
            info.last_ts = m.group("ts")
            continue
        if "] 决策 " in ln:
            info.unparsed_decision_lines += 1
        m = RE_EXEC.match(ln)
        if m:
            if cur.get("exec") is not None:
                flush()                      # 同一轮里出现第二条执行行：按新的一轮算
            cur["exec"] = {"action": m.group("action"), "n_requests": int(m.group("n")),
                           "net_before": fnum(m.group("nb")), "error": m.group("err") or ""}
            has = has or m.group("action") != "none" or int(m.group("n")) > 0
            continue
        m = RE_ORDER.match(ln)
        if m:
            cur["orders"].append({"kind": m.group("kind"), "ticket": m.group("ticket"),
                                  "filled": fnum(m.group("filled")),
                                  "requested": fnum(m.group("req")), "price": fnum(m.group("price"))})
            has = True
            continue
        m = RE_LOOP.match(ln)
        if m:
            cur["end"] = parse_ts(m.group("ts"))
            info.last_ts = m.group("ts")
            flush()
            continue
        m = RE_TS_LINE.match(ln)
        if m:
            rest = m.group("rest")
            cur["events"].append(next((label for word, label in OTHER_EVENT_WORDS
                                       if rest.startswith(word)), "其它带时间戳行"))
            has = True
            info.first_ts = info.first_ts or m.group("ts")
            info.last_ts = m.group("ts")
            continue
        if ln.strip():
            info.other_lines += 1
    flush()
    err_path = copies[0] + ".err"
    if os.path.exists(err_path):
        raw = open(err_path, "rb").read()
        info.err_bytes = len(raw)
        text_err, _ = decode(raw)
        for ln in text_err.splitlines():
            if not ln.strip():
                continue
            info.err_lines += 1
            if "Requote(10004)" in ln:
                info.err_requote_retry += 1
            else:
                info.err_other += 1
    return info


def load_model(root):
    p = os.path.join(root, "costs", "spread_model.json")
    if not os.path.exists(p):
        return None
    try:
        d = json.load(open(p, encoding="utf-8"))
        sym = d["model"]["per_symbol"]["XAUUSD"]
        return {"mode": d["model"].get("mode"), "sampling": d["model"].get("sampling"),
                "bucket_tz": d["model"].get("bucket_tz"), "version": d.get("version"),
                "hours": {int(h): {"p90": v.get("p90"), "median": v.get("median"),
                                   "n": v.get("n"), "n_days": v.get("n_days")}
                          for h, v in sym.items() if str(h).isdigit()}}
    except (KeyError, ValueError, TypeError, OSError):
        return None


def load_specs(root):
    """只取 XAUUSD 的白名单字段。"""
    allow = ("captured_at_utc", "contract_size", "digits", "point", "tick_size", "tick_value",
             "filling_mode", "spread", "volume_min", "volume_step", "trade_mode", "currency_profit")
    out = {"latest": None, "history": []}
    latest = os.path.join(root, "specs", "latest.json")
    if os.path.exists(latest):
        try:
            out["latest"] = {k: v for k, v in json.load(open(latest, encoding="utf-8"))["XAUUSD"].items()
                             if k in allow}
        except (KeyError, ValueError, OSError):
            out["latest"] = None
    hist = os.path.join(root, "specs", "history")
    if os.path.isdir(hist):
        for f in sorted(os.listdir(hist)):
            if not f.endswith(".json"):
                continue
            try:
                d = json.load(open(os.path.join(hist, f), encoding="utf-8"))["XAUUSD"]
            except (KeyError, ValueError, OSError):
                continue
            out["history"].append({k: d.get(k) for k in ("captured_at_utc", "contract_size",
                                                        "point", "digits", "filling_mode")})
    return out


def load_all(ctx):
    found = inventory(ctx.root)
    for key, copies in sorted(found.items(), key=lambda kv: sort_key(kv[0])):
        if key[0] == "jsonl":
            rows, st = load_jsonl_group(copies)
            ctx.jsonl[(key[1], key[2])], ctx.jsonl_stats[(key[1], key[2])] = rows, st
        elif key[0] == "alerts":
            ctx.alerts, ctx.alert_stats = load_alerts(ctx.root, copies)
    for key, copies in sorted(found.items(), key=lambda kv: (sort_key(kv[0]), kv[0][1])):
        if key[0] == "runner":
            ctx.logs[key[1]] = load_runner_group(ctx.root, key[1], key[2], copies)
    ctx.model = load_model(ctx.root)
    ctx.specs = load_specs(ctx.root)


# ---------------------------------------------------------------- 聚合
def round_legs(r):
    """该轮日志订单子行里的开/平腿。"""
    return [o for o in r.get("orders", []) if o["kind"] in LEGS]


def round_attempted(r):
    """该轮至少发出过一次的开/平腿数；“执行 rejected”行不计笔数，按至少 1 条腿算。"""
    ex = r.get("exec")
    if not ex:
        return 0
    if ex["action"] == "rejected" or "order_rejected:" in ex["error"]:
        return max(1, len(round_legs(r)))
    return len(round_legs(r))


def round_duration(r):
    d, e = r.get("decision"), r.get("end")
    return (e - d["ts"]).total_seconds() if d and e else None


def planned_legs(dec):
    jp = dec.journal_pending or {}
    act, side = jp.get("action"), jp.get("side")
    opp = {"buy": "sell", "sell": "buy"}
    net = dec.round.get("exec", {}).get("net_before") if dec.round and dec.round.get("exec") else None
    held = None if net in (None, 0.0) else ("buy" if net > 0 else "sell")
    if act in ("open", "add"):
        return [("open", side)]
    if act == "reverse":
        return [("close", opp.get(held) or opp.get(side)), ("open", side)]
    if act in ("close", "reduce"):
        return [("close", opp.get(held) or opp.get(side))]
    if dec.legs:
        return [(l.kind, l.side) for l in dec.legs]
    if dec.key.startswith("alert:"):
        return [("close", None)]      # 无决策号的拒单只来自全平/只平仓路径（executor.poll 兜底）
    return [("open", None)]


def attribute(dec):
    """把决策的结局归到每一条腿上（out_legs）。"""
    if dec.status == "none":
        dec.planned, dec.out_legs = [], []      # 零请求的决策轮：没有任何腿
        return
    dec.planned = planned_legs(dec)
    rejected = dec.status == "rejected"
    unfinal = dec.status in ("unfinalized", "unknown")
    li, out, used = 0, [], False
    for kind, side in dec.planned:
        if li < len(dec.legs) and dec.legs[li].kind == kind:
            leg = dec.legs[li]
            li += 1
            leg.outcome = "filled" if leg.price is not None else "unknown"
            leg.evidence = "订单行+成交行" if leg.price is not None else "订单行（无成交量）"
        elif rejected and not used:
            leg, used = Leg(kind=kind, side=side, outcome="rejected", evidence=dec.evidence), True
        elif rejected:
            leg = Leg(kind=kind, side=side, outcome="not_attempted", evidence="读码：前一腿被拒即中断")
        elif unfinal:
            leg = Leg(kind=kind, side=side, outcome="unknown", evidence=dec.evidence)
        else:
            leg = Leg(kind=kind, side=side, outcome="unknown", evidence="缺订单行")
        out.append(leg)
    for leg in dec.legs[li:]:
        leg.outcome = "filled" if leg.price is not None else "unknown"
        leg.evidence = "订单行+成交行" if leg.price is not None else "订单行（无成交量）"
        out.append(leg)
    dec.out_legs = out


def assemble(ctx):
    decs = {}

    def get_dec(magic, did, key=None):
        k = key or did
        d = decs.get((magic, k))
        if d is None:
            d = Decision(magic=magic, did=None if did in (None, "-", "") else did, key=k)
            decs[(magic, k)] = d
        elif did and did != "-" and d.did is None:
            d.did = did
        return d

    def magic_fn(mg):
        """文件名带 magic 就用它；旧的单文件 orders.jsonl 用每行自己的 magic。"""
        return (lambda row: int(row.get("magic", 0))) if mg == "-" else (lambda row: int(mg))

    for (kind, mg), rows in sorted(ctx.jsonl.items()):
        if kind == "execution-journal":
            for r in rows:
                did = r.get("decision_id")
                d = get_dec(magic_fn(mg)(r), did, None if did else "uuid:" + str(r.get("request_uuid")))
                if r.get("status") == "pending":
                    d.journal_pending = d.journal_pending or r
                else:
                    d.journal_rows.append(r)
        elif kind == "orders":
            for o in rows:
                did = o.get("decision_id")
                key = did if did and did != "-" else "ts:" + str(o.get("ts"))
                d = get_dec(magic_fn(mg)(o), did, key)
                d.legs.append(Leg(kind=o.get("kind"), side=o.get("side"), volume=o.get("lots"),
                                  ts=o.get("ts"), evidence="订单行"))
    for (kind, mg), rows in sorted(ctx.jsonl.items()):
        if kind != "deals":
            continue
        for x in rows:
            ev = x.get("event")
            if ev not in ("fill_open", "fill_close"):
                if ev == "external_exit":
                    ctx.external_exits.append((magic_fn(mg)(x), x))
                continue
            want = "open" if ev == "fill_open" else "close"
            for d in decs.values():
                if d.magic != magic_fn(mg)(x):
                    continue
                hit = next((l for l in d.legs if l.ts == x.get("ts") and l.kind == want
                            and l.price is None), None)
                if hit is not None:
                    hit.price, hit.ticket, hit.volume = x.get("price"), x.get("ticket"), x.get("volume")
                    break
    for a in ctx.alerts:
        if a["kind"] != "ORDER_REJECTED":
            continue
        m = RE_REJECT.match(a["msg"])
        if not m:
            ctx.unparsed_reject_alerts.append(a["ts"])
            continue
        rec = {"ts": a["ts"], "retcode": int(m.group("rc")), "comment": m.group("comment").strip(),
               "tail": m.group("tail")}
        did = m.group("did")
        d = get_dec(int(m.group("magic")), did, None if did else "alert:" + a["ts"])
        d.rejected_alerts.append(rec)
        ctx.reject_alerts.append((int(m.group("magic")), did, rec))
    for name in sorted(ctx.logs, key=lambda n: (ctx.logs[n].magic, n)):
        info = ctx.logs[name]
        for r in info.rounds:
            r["log"], r["magic"] = name, info.magic
            if r.get("decision"):
                get_dec(info.magic, r["decision"]["did"]).rounds.append(r)
            elif round_attempted(r) > 0 or "拒单兜底行" in r["events"]:
                ctx.nodec_rounds.append(r)
    for d in decs.values():
        final = next((r for r in reversed(d.journal_rows) if r.get("status") in ("confirmed", "rejected")), None)
        if final is not None:
            d.status, d.retcode, d.evidence = final["status"], final.get("retcode"), "执行日志"
        elif d.journal_rows:
            d.status, d.evidence = "unfinalized", "执行日志（无终态）"
        elif d.rejected_alerts:
            d.status, d.evidence = "rejected", "告警（无执行日志行）"
        elif d.legs and all(l.price is not None for l in d.legs):
            d.status, d.evidence = "confirmed", "订单行+成交行（无执行日志行）"
        elif d.legs:
            d.status, d.evidence = "unknown", "订单行（无成交行）"
        else:
            d.status, d.evidence = "none", "运行器日志（零请求）"
        if d.status == "rejected" and d.retcode is None and d.rejected_alerts:
            d.retcode = d.rejected_alerts[-1]["retcode"]
        cand = [r for r in d.rounds if r.get("exec") and r["exec"]["action"] != "duplicate"]
        d.round = (cand or d.rounds or [None])[0]
        if d.round is None and d.key.startswith("ts:"):
            ts = parse_ts(d.key[3:])
            d.round = next((r for r in ctx.nodec_rounds if r["magic"] == d.magic and r.get("end")
                            and ts and abs((r["end"] - ts).total_seconds()) <= 3), None)
        attribute(d)
    ctx.decs = sorted(decs.values(), key=lambda d: (d.magic, d.ts, d.key))
    flag_retries(ctx)


def grid_key(d):
    """裁决方核对表用的键：(magic, 网格点)。没有网格点（全平指令路径）返回 None。"""
    _tf, bar = did_parts(d.did)
    return (d.magic, bar.strftime("%Y-%m-%dT%H:%M")) if bar else None


def verified_price(v):
    """裁决给出的“成交于 X”里的 X；没给价格返回 None。"""
    m = re.search(r"成交于 (\d+(?:\.\d+)?)", (v or {}).get("result", ""))
    return float(m.group(1)) if m else None


def flag_retries(ctx):
    """原归档对“执行器层重试”能说到什么程度。不按整轮耗时归因（第三份裁决 C5：固定门槛不可靠）。

    - none：所在日志的 .err 没有重试告警，或告警都已归给同一日志里按代码必然重试的 10004 终态拒绝。
    - code：基线期 retcode=10004 的终态拒绝，按代码是 6 次发送全部被重新报价。
    - exclusion：所在日志有没能归给 10004 的告警，而该日志只有这一轮有请求——告警只能来自这一轮。
    - unattributed：所在日志有没能归给 10004 的告警，又有多轮有请求。.err 的告警没有时间戳，原归档分不出是哪一轮。
    - na：缺运行器日志，或合并前的旧代码。
    裁决方用终端日志核对过的逐笔事实在 RULING_SENDS 里，挂在 leg.verified 上，单列，不冒充探针算出来的。
    """
    by_log = defaultdict(list)
    for d in ctx.decs:
        key = grid_key(d)
        for leg in d.attempted():
            leg.retry, leg.verified = "na", None
            if d.magic in BASELINE_MAGICS and key in RULING_SENDS:
                leg.verified = RULING_SENDS[key]
        if d.attempted() and d.round:
            by_log[d.round["log"]].append(d)
    for name, ds in by_log.items():
        info = ctx.logs[name]
        if info.magic not in BASELINE_MAGICS:
            continue
        certain = [d for d in ds if d.status == "rejected" and d.retcode == 10004 and era_of(d.ts) == "基线期"]
        left = info.err_requote_retry - len(certain)
        for d in ds:
            for leg in d.attempted():
                if d in certain:
                    leg.retry = "code"
                elif left <= 0:
                    leg.retry = "none"
                elif len(ds) == 1:
                    leg.retry = "exclusion"
                else:
                    leg.retry = "unattributed"


RETRY_TEXT = {"none": "未识别到", "exclusion": "识别到（排除法）", "code": "识别到（读码：10004 终态）",
              "unattributed": "无法归因", "na": "缺"}


def sends_text(leg):
    """发送次数：裁决方核对过的用核对的，其次读码，再其次只能写 ≥1。"""
    if leg.verified:
        return "%d（裁决方核对）" % leg.verified["sends"]
    if leg.retry == "code":
        return "%d（读码）" % REQUOTE_SENDS_FULL
    return "≥1"


def executor_retry(leg):
    """成交腿是不是执行器层重试后成交：返回 (是否, 依据)。网关一次调用最多 3 发，第 4 发起才经过执行器层。"""
    if leg.outcome != "filled":
        return False, ""
    by_archive = leg.retry == "exclusion"
    by_ruling = bool(leg.verified) and leg.verified["sends"] >= 4
    if by_archive and by_ruling:
        return True, "原归档排除法；裁决方核对为第 %d 发成交" % leg.verified["sends"]
    if by_archive:
        return True, "原归档排除法"
    if by_ruling:
        return True, "原归档无法归因；裁决方核对为第 %d 发成交" % leg.verified["sends"]
    return False, ""


def dec_of_round(ctx, rnd):
    """含这一轮（按对象身份）的决策。"""
    if not rnd or not rnd.get("decision"):
        return None
    return next((y for y in ctx.decs if y.magic == rnd["magic"] and y.did == rnd["decision"]["did"]
                 and any(rr is rnd for rr in y.rounds)), None)


def quote(dec, side):
    """决策时同向报价：买取 ask，卖取 bid。"""
    q = dec.round.get("decision") if dec.round else None
    if not q or q["bid"] is None or q["ask"] is None:
        return None
    return q["ask"] if side == "buy" else q["bid"] if side == "sell" else None


def slip_of(dec, leg):
    """(同向价差, 含点差的成本)；正数是不利方向；没有决策时报价返回 (None, None)。"""
    if leg.price is None or leg.side not in ("buy", "sell"):
        return None, None
    q = dec.round.get("decision") if dec.round else None
    if not q or q["bid"] is None or q["ask"] is None:
        return None, None
    if leg.side == "buy":
        return leg.price - q["ask"], leg.price - q["bid"]
    return q["bid"] - leg.price, q["ask"] - leg.price


def leg_rows(ctx, magic=None):
    for d in ctx.decs:
        if magic is not None and d.magic != magic:
            continue
        for leg in d.attempted():
            yield d, leg


def magics_with(ctx, pred):
    return sorted({d.magic for d in ctx.decs if any(pred(d, l) for l in d.attempted())})


def paper_magics(ctx):
    """只有订单行、没有执行日志和成交行的 magic（纸面模式的归档）。"""
    return {int(mg) for (_k, mg) in ctx.jsonl if ("orders", mg) in ctx.jsonl
            and ("execution-journal", mg) not in ctx.jsonl and ("deals", mg) not in ctx.jsonl}


def magic_label(magic):
    return "%d（基线）" % magic if magic in BASELINE_MAGICS else "%d（非基线）" % magic


def exec_text(d):
    """决策的信号、执行动作和各腿结局，如“signal=1 执行 open（开仓腿:成交）”。"""
    if d is None or not d.round or not d.round.get("decision"):
        return "缺"
    txt = "signal=%d" % d.round["decision"]["signal"]
    ex = d.round.get("exec")
    if ex:
        outs = "/".join("%s:%s" % (LEG_NAME.get(l.kind, l.kind), OUTCOME_NAME[l.outcome])
                        for l in d.attempted())
        txt += " 执行 %s%s" % (ex["action"], ("（" + outs + "）") if outs else "")
    return txt


# ---------------------------------------------------------------- 各节
def sec_inventory(ctx, emit):
    emit("## 0. 数据盘点与去重")
    emit()
    emit("数据根目录以参数传入；下表路径一律写成 data/... 相对路径。")
    emit()
    emit("| 文件种类 | magic | 副本数 | 最长副本行数 | 去重后行数 | 非前缀副本 | 只在短副本里的行 | 撕裂行 | 文件内重复行 |")
    emit("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for (_kind, _mg), _rows in sorted(ctx.jsonl.items(), key=lambda kv: sort_key(("jsonl", kv[0][0], kv[0][1]))):
        st = ctx.jsonl_stats[(_kind, _mg)]
        emit("| %s | %s | %d | %d | %d | %d | %d | %d | %d |" % (
            _kind, _mg, st["copies"], st["longest_rows"], st["unique"], st["nonprefix"], st["extra"],
            st["torn"], st["dup"]))
    a = ctx.alert_stats
    emit("| alerts.log（全部告警行） | - | %d | - | %d | - | - | %d | %d |" % (
        a["copies"], len(ctx.alerts), a["torn"], a["dup"]))
    emit()
    emit("去重口径：同一（文件, magic）的全部副本按规范 JSON（键排序）逐行合并，保留最长副本的行序，")
    emit("只出现在别的副本里的行追加在后。alerts.log 按整行文字去重。各 alerts.log 副本里的 ORDER_REJECTED 条数：")
    emit("；".join("%s=%d" % (p, n) for p, n in a["per_copy"]) + "。")
    emit()
    emit("alerts.log 去重后共 %d 行；ORDER_REJECTED %d 行，其余类别里行数最多的三类：%s。" % (
        len(ctx.alerts), a["kinds"]["ORDER_REJECTED"],
        "、".join("%s=%d" % (k, n) for k, n in sorted(a["kinds"].items(), key=lambda kv: -kv[1])[:3])))
    emit()
    emit("运行器日志（按文件名归组，取最长副本；其余副本核对是否为最长副本的字节前缀）。文件名里的时间是本机时间，")
    emit("表里另列日志内第一个和最后一个带时间戳的行（UTC）：")
    emit()
    emit("| magic | 最长副本 | 副本 | 是前缀 | 字节 | 首行时刻 UTC | 末行时刻 UTC | 有内容的轮次 | 空转轮 | .err 行 | 其中 Requote 重试告警 |")
    emit("|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|")
    encs, unparsed = Counter(), 0
    for name in sorted(ctx.logs, key=lambda n: (ctx.logs[n].magic, n)):
        i = ctx.logs[name]
        encs[i.enc] += 1
        unparsed += i.unparsed_decision_lines
        emit("| %d | %s | %d | %d | %d | %s | %s | %d | %d | %d | %d |" % (
            i.magic, i.rel, len(i.copies), i.prefix_ok, i.size, i.first_ts[:19], i.last_ts[:19],
            len(i.rounds), i.idle_rounds, i.err_lines, i.err_requote_retry))
    emit()
    emit("合计 %d 个运行器日志，解码方式：%s；没能按现行格式解析的决策行 %d 行。" % (
        len(ctx.logs), "、".join("%s=%d" % kv for kv in sorted(encs.items())), unparsed))


def stamp(d):
    """决策时刻的短写法：11-25 17:00。"""
    return d.ts[5:16].replace("T", " ")


def sec_outcomes(ctx, emit):
    emit("## 1. 请求聚合（按 magic × 开平腿）")
    emit()
    emit("“请求”= 至少发出过一次的开仓或平仓腿。基线两条策略的表。83 条是两个 magic、多个部署期的历史样本，不能当作新候选的成交率。")
    emit()
    emit("| magic | 期间 | 腿 | 请求数 | 按原归档未识别到执行器层重试（成交） | 其中原归档无法归因 | 执行器层重试后成交 | 全部拒绝 | 结果未知 | 拒绝按 retcode |")
    emit("|---|---|---|---:|---:|---:|---:|---:|---:|---|")
    tot = Counter()
    for magic in BASELINE_MAGICS:
        for era in ("合并前", "基线期"):
            for kind in LEGS:
                rows = [(d, l) for d, l in leg_rows(ctx, magic) if l.kind == kind and era_of(d.ts) == era]
                if not rows:
                    continue
                c = Counter(l.outcome for _d, l in rows)
                rc = Counter(d.retcode for d, l in rows if l.outcome == "rejected")
                yes = [l for _d, l in rows if executor_retry(l)[0]]
                no = [l for _d, l in rows if l.outcome == "filled" and not executor_retry(l)[0]]
                unatt = [l for l in no if l.retry == "unattributed"]
                emit("| %d | %s | %s | %d | %d | %d | %d | %d | %d | %s |" % (
                    magic, era, LEG_NAME[kind], len(rows), len(no), len(unatt), len(yes), c["rejected"], c["unknown"],
                    "、".join("%d×%d" % (n, r) for r, n in sorted(rc.items())) or "-"))
                tot["req"] += len(rows)
                tot["no"] += len(no)
                tot["unatt"] += len(unatt)
                tot["yes"] += len(yes)
                tot["rej"] += c["rejected"]
                tot["unk"] += c["unknown"]
    emit("| **两条基线合计** | 全部 | 开+平 | **%d** | **%d** | **%d** | **%d** | **%d** | **%d** | |" % (
        tot["req"], tot["no"], tot["unatt"], tot["yes"], tot["rej"], tot["unk"]))
    emit()
    yes_rows = [(d, l) for d, l in leg_rows(ctx) if d.magic in BASELINE_MAGICS and executor_retry(l)[0]]
    emit("执行器层重试后成交 %d 条：%s。" % (len(yes_rows), "；".join(
        "%s magic %d %s %s（%s）" % (stamp(d), d.magic, LEG_NAME[l.kind], l.side, executor_retry(l)[1])
        for d, l in sorted(yes_rows, key=lambda t: t[0].ts)) or "无"))
    emit("“按原归档未识别到执行器层重试”只表示原归档里找不到执行器层重试的痕迹，不能读成“第一次发送就成交”：网关一次调用内部的")
    emit("1–2 次重新报价不留任何记录。“其中原归档无法归因”是所在日志的 .err 有重试告警但没有时间戳、又有多轮有请求的那些；")
    gw = [(d, l) for d, l in leg_rows(ctx) if l.verified and l.verified["sends"] <= 3 and l.outcome == "filled"]
    emit("裁决方逐分钟核对终端日志后，这一类告警归 %s；%s。" % (
        "、".join(sorted({"%s magic %d" % (stamp(d), d.magic) for d, l in yes_rows if l.retry == "unattributed"})) or "（无）",
        "、".join("%s 是第 %d 发成交（网关内部重新报价，没有到执行器层）" % (stamp(d), l.verified["sends"]) for d, l in gw)
        or "没有网关内部重新报价后被点名的成交"))
    emit("本探针不按整轮耗时归因（第三份裁决 C5：固定 4 × 330 ms 不适合作归因门槛）；裁决方核对的事实单列在第 3、11 节。")
    emit()
    only_orders = sorted(mg for mg in {k[1] for k in ctx.jsonl if k[0] == "orders"}
                         if ("execution-journal", mg) not in ctx.jsonl and ("deals", mg) not in ctx.jsonl)
    if only_orders:
        emit("只有订单行、没有执行日志和成交行的 magic：%s——是纸面模式的归档（路径里带 archive-paper），不是账户成交，不计入任何表。" % (
            "、".join("%s（%d 行订单）" % (m, len(ctx.jsonl[("orders", m)])) for m in only_orders)))
        emit()
    emit("非基线 magic（合并前的运行，代码版本不同，只作背景，不并入上表）：")
    emit()
    emit("| magic | 腿 | 请求数 | 成交 | 全部拒绝 | 结果未知 | 拒绝按 retcode | 有运行器决策轮 | 期间 |")
    emit("|---|---|---:|---:|---:|---:|---|---:|---|")
    others = [m for m in magics_with(ctx, lambda d, l: True)
              if m not in BASELINE_MAGICS and str(m) not in only_orders]
    for magic in others:
        for kind in LEGS:
            rows = [(d, l) for d, l in leg_rows(ctx, magic) if l.kind == kind]
            if not rows:
                continue
            c = Counter(l.outcome for _d, l in rows)
            rc = Counter(d.retcode for d, l in rows if l.outcome == "rejected")
            ts = sorted(d.ts for d, _l in rows if d.ts)
            emit("| %d | %s | %d | %d | %d | %d | %s | %d | %s → %s |" % (
                magic, LEG_NAME[kind], len(rows), c["filled"], c["rejected"], c["unknown"],
                "、".join("%d×%d" % (n, r) for r, n in sorted(rc.items())) or "-",
                sum(1 for d, _l in rows if d.rounds), ts[0][:16] if ts else "-", ts[-1][:16] if ts else "-"))
    emit()
    emit("按策略决策计（一个决策可能含平仓+开仓两条腿；没有决策号的全平腿不计入决策数）：")
    emit()
    emit("| magic | 期间 | 有请求的策略决策数 | 全部成交 | 全部拒绝 | 部分成交后被拒 | 未决/未知 |")
    emit("|---|---|---:|---:|---:|---:|---:|")
    for magic in BASELINE_MAGICS:
        for era in ("合并前", "基线期"):
            ds = [d for d in ctx.decs if d.magic == magic and d.attempted() and era_of(d.ts) == era
                  and not d.key.startswith("ts:") and not d.key.startswith("alert:")]
            if not ds:
                continue
            c = Counter()
            for d in ds:
                outs = {l.outcome for l in d.attempted()}
                if outs == {"filled"}:
                    c["all_filled"] += 1
                elif outs == {"rejected"} or (outs <= {"rejected", "unknown"} and d.status == "rejected"):
                    c["all_rejected"] += 1
                elif "rejected" in outs:
                    c["part"] += 1
                else:
                    c["other"] += 1
            emit("| %d | %s | %d | %d | %d | %d | %d |" % (
                magic, era, len(ds), c["all_filled"], c["all_rejected"], c["part"], c["other"]))
    emit()
    flat = sorted(((d, l) for d, l in leg_rows(ctx) if d.magic in BASELINE_MAGICS and d.key.startswith("ts:")),
                  key=lambda t: t[0].ts)
    emit("没有决策号的维护全平腿（全平指令路径，不经风控闸门、不入执行日志）：%d 条，已经计入上面的请求数，不另加：%s。它们没有决策行，"
         "也就没有决策时报价和耗时。" % (len(flat), "、".join(
             "%s magic %d %s，%s" % (d.ts[:19], d.magic, LEG_NAME[l.kind], OUTCOME_NAME[l.outcome]) for d, l in flat) or "无"))
    emit()
    emit("零请求的决策轮（没有发出任何市价单，不属于券商执行质量，单列作分母的旁证）：")
    emit()
    emit("| magic | 执行行动作 | 原因（取自执行行） | 轮数 | 日期范围 |")
    emit("|---|---|---|---:|---|")
    c = Counter()
    span = {}
    for d in ctx.decs:
        if d.attempted() or not d.round or not d.round.get("exec") or not d.round.get("decision"):
            continue
        ex = d.round["exec"]
        parts = ex["error"].split(":")
        reason = parts[1].strip() if len(parts) == 2 else (parts[-1].strip() if len(parts) >= 2 else "")
        reason = re.split(r"[（(;；]", reason)[0].strip()[:30] or "-"
        k = (d.magic, ex["action"], reason)
        c[k] += 1
        s = span.setdefault(k, [d.ts[:10], d.ts[:10]])
        s[0], s[1] = min(s[0], d.ts[:10]), max(s[1], d.ts[:10])
    for (magic, act, reason), n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])):
        emit("| %s | %s | %s | %d | %s → %s |" % (magic_label(magic), act, reason, n, span[(magic, act, reason)][0],
                                                 span[(magic, act, reason)][1]))


def sec_rejections(ctx, emit):
    emit("## 2. 全部拒绝的明细（按 retcode）")
    emit()
    emit("发送次数一栏：裁决方用终端日志核对过的写“裁决方核对”（事实见第 11 节）；基线期的 10004 终态按读码是 6 发；其余只能写 ≥1。")
    emit()
    emit("| 时刻(UTC) | magic | 网格点 | 被拒的腿 | retcode | 发送次数及来源 | 终端日志（裁决方核对） | 本轮耗时 s | 告警附注 |")
    emit("|---|---|---|---|---:|---|---|---:|---|")
    rows = [(d, l) for d, l in leg_rows(ctx) if l.outcome == "rejected"]
    rows.sort(key=lambda t: (t[0].ts, t[0].magic))
    for d, leg in rows:
        _tf, bar = did_parts(d.did)
        alert = d.rejected_alerts[-1] if d.rejected_alerts else {}
        tail = alert.get("tail", "")
        note = "连拒第 3 个 bar，已写 pause" if "连续第" in tail else ""
        sends = sends_text(leg)
        src = ""
        if leg.verified:
            src = leg.verified["result"]
        elif leg.retry == "code":
            src = "本评审未能读取"
        dur = round_duration(d.round) if d.round else None
        emit("| %s | %d | %s | %s %s | %d %s | %s | %s | %s | %s |" % (
            d.ts[:19], d.magic, bar.strftime("%m-%d %H:%M") if bar else "无决策号",
            LEG_NAME.get(leg.kind, leg.kind), leg.side or "?", d.retcode or 0, RETCODE_TEXT.get(d.retcode, ""),
            sends, src or "未核对",
            "%.2f" % dur if dur is not None else "缺", note))
    emit()
    c = Counter((d.magic, d.retcode) for d, _l in rows)
    emit("按 magic × retcode：%s。" % "、".join(
        "magic %d retcode %d=%d" % (m, r, n) for (m, r), n in sorted(c.items())))
    base = Counter(d.retcode for d, _l in rows if d.magic in BASELINE_MAGICS)
    emit("两条基线合计：%s。" % "、".join(
        "retcode %d（%s）=%d" % (r, RETCODE_TEXT.get(r, "未标注"), n) for r, n in sorted(base.items())))
    emit("被拒后没有发出的腿（反手里平仓腿被拒即中断）：%d 条，不计入请求数。" % sum(
        1 for d in ctx.decs for l in d.out_legs if l.outcome == "not_attempted"))
    dur = defaultdict(list)
    for d, _l in rows:
        if d.retcode in (10004, 10021, 10027) and d.magic in BASELINE_MAGICS and round_duration(d.round) is not None:
            dur[d.retcode].append(round_duration(d.round))
    emit("基线里被拒轮次的整轮耗时（决策行 → loop_completed）：%s。整轮耗时不能用来数发送次数，见第 3 节。" % "；".join(
        "retcode %d：%s" % (r, describe(v, "%.2f")) for r, v in sorted(dur.items())))


def sec_retries(ctx, emit):
    emit("## 3. 重试痕迹")
    emit()
    emit("### 3.1 原归档能归因到什么程度")
    emit()
    emit("本地没有逐次发送的记录。retcode=10004 的终态拒绝按代码必然是 %d 次发送全部被重新报价；执行器层的重试只在 .err 留一行不带" % REQUOTE_SENDS_FULL)
    emit("时间戳的告警。所以原归档只能做到：日志里没有告警的，确定没有执行器层重试；日志里有告警而只有一轮有请求的，用排除法；")
    emit("其余分不出是哪一轮。本探针不按整轮耗时归因。")
    emit()
    emit("| 日志（最长副本） | .err 重试告警 | 该日志有请求的轮数 | 原归档的归因 | 裁决方核对终端日志的结果 |")
    emit("|---|---:|---:|---|---|")
    for name in sorted(ctx.logs, key=lambda n: (ctx.logs[n].magic, n)):
        i = ctx.logs[name]
        if i.err_requote_retry <= 0 or i.magic not in BASELINE_MAGICS:
            continue
        ds = sorted((d for d in ctx.decs if d.attempted() and d.round and d.round["log"] == name), key=lambda d: d.ts)
        arch = "、".join("%s %s" % (stamp(d), LEG_NAME[d.attempted()[0].kind]) for d in ds
                        if d.attempted()[0].retry in ("code", "exclusion")) or "无法归因"
        checked = [(d, l) for d in ds for l in d.attempted() if l.verified]
        plain = sum(1 for _d, l in checked if l.verified["sends"] == 1)
        parts = ["%s %s" % (stamp(d), l.verified["result"]) for d, l in checked if l.verified["sends"] > 1]
        verdict = "、".join(parts + (["另有 %d 笔只查到一次 [No prices]" % plain] if plain else []))
        emit("| %s | %d | %d | %s | %s |" % (i.rel, i.err_requote_retry, len(ds), arch, verdict or "未核对"))
    emit()
    n_warn = sum(i.err_requote_retry for i in ctx.logs.values() if i.magic in BASELINE_MAGICS)
    n_arch = sum(1 for d in ctx.decs for l in d.attempted() if d.magic in BASELINE_MAGICS and l.retry in ("code", "exclusion"))
    n_all = sum(1 for d in ctx.decs for l in d.attempted() if executor_retry(l)[0] or l.retry == "code")
    emit("基线各日志的 .err 里一共 %d 条重试告警。只凭原归档（读码加排除法）能归到 %d 条腿；加上裁决方的核对是 %d 条腿"
         "（含终态被拒的 2 条），和告警条数%s。" % (
             n_warn, n_arch, n_all, "相等，每条告警都有了归属" if n_all == n_warn else "不相等"))
    emit()
    emit("### 3.2 裁决方用终端日志核对过的逐笔事实（原样带入，本探针未能读取终端日志）")
    emit()
    emit("| 时刻(UTC) | magic | 腿 | 结局 | 发送 / 重新报价 | 成交价（裁决给出） | 归档里的成交价 | 整轮耗时 s |")
    emit("|---|---|---|---|---|---:|---:|---:|")
    vr = sorted(((d, l) for d, l in leg_rows(ctx) if l.verified), key=lambda t: t[0].ts)
    for d, leg in vr:
        _tf, bar = did_parts(d.did)
        v = leg.verified
        rp = verified_price(v)
        dur = round_duration(d.round) if d.round else None
        emit("| %s | %d | %s %s | %s | %d / %d | %s | %s | %s |" % (
            d.ts[:19], d.magic, LEG_NAME.get(leg.kind, leg.kind), leg.side or "?", OUTCOME_NAME.get(leg.outcome, leg.outcome),
            v["sends"], v["requotes"], "%.3f" % rp if rp is not None else "未给",
            "%.3f" % leg.price if leg.price is not None else "-", "%.2f" % dur if dur is not None else "缺"))
    emit()
    bad = [(d, l) for d, l in vr if verified_price(l.verified) is not None and l.price is not None
           and abs(verified_price(l.verified) - l.price) > 5e-4]
    emit("裁决给出成交价的 %d 笔，和归档成交行逐笔%s。" % (
        sum(1 for _d, l in vr if verified_price(l.verified) is not None),
        "都对得上" if not bad else "有 %d 笔对不上" % len(bad)))
    emit()
    emit("### 3.3 为什么不能按整轮耗时归因")
    emit()
    emit("整轮耗时（决策行 → loop_completed）含本地落盘、取价和成交后修正止损止盈的那次往返；往返时延本身起伏很大。裁决方核对后，")
    emit("整轮耗时和发送次数的次序对不上，固定 4 × 330 ms 不适合作归因门槛：")
    emit()
    emit("| 时刻(UTC) | 整轮耗时 s | 发送次数（裁决方核对） |")
    emit("|---|---:|---:|")
    for d, leg in sorted(((d, l) for d, l in leg_rows(ctx) if l.verified and round_duration(d.round) is not None),
                         key=lambda t: -(round_duration(t[0].round) or 0.0)):
        emit("| %s | %.2f | %d |" % (d.ts[:19], round_duration(d.round), leg.verified["sends"]))
    emit()
    emit("本评审原先按最长整轮耗时把 11-25 所在日志的 .err 告警归到了 12:00，归错了：12:00 是第二发成交，17:00 才是三次重新报价、第四发成交。")
    emit()
    emit("### 3.4 单腿成交轮次的整轮耗时（只作描述，不用来数发送次数）")
    emit()
    emit("| magic | 腿 | 条件 | 轮数 | 整轮耗时 s |")
    emit("|---|---|---|---:|---|")
    conds = [("同向价差为 0（按读码不会补发修正请求）", lambda d, l: abs(slip_of(d, l)[0] or 0) < 5e-4),
             ("同向价差不为 0", lambda d, l: abs(slip_of(d, l)[0] or 0) >= 5e-4)]
    for magic in BASELINE_MAGICS:
        for kind in LEGS:
            for label, pred in conds:
                ds = [d for d in ctx.decs if d.magic == magic and len(d.attempted()) == 1
                      and d.attempted()[0].kind == kind and d.attempted()[0].outcome == "filled"
                      and slip_of(d, d.attempted()[0])[0] is not None and pred(d, d.attempted()[0])]
                dur = [round_duration(d.round) for d in ds if round_duration(d.round) is not None]
                if ds:
                    emit("| %d | %s | %s | %d | %s |" % (magic, LEG_NAME[kind], label, len(ds), describe(dur, "%.2f")))


def slip_stats(ctx, magic, kind):
    """某一 magic、某一类腿的成交价差样本：返回 (行, 同向价差列表, 含点差列表, 决策时点差列表, 缺报价数)。"""
    rows = [(d, l) for d, l in leg_rows(ctx, magic) if l.kind == kind and l.outcome == "filled"]
    s, w, sp, miss = [], [], [], 0
    for d, leg in rows:
        a, b = slip_of(d, leg)
        if a is None:
            miss += 1
            continue
        s.append(a)
        w.append(b)
        sp.append(d.round["decision"]["ask"] - d.round["decision"]["bid"])
    return rows, s, w, sp, miss


def emit_slip_row(emit, label, kind, rows, s, w, sp, miss):
    emit("| %s | %s | %d | %d | %d | %s | %s | %s | %d | %d | %d | %d | %d |" % (
        label, LEG_NAME[kind], len(rows), len(s), miss, describe(s), describe(w), describe(sp),
        sum(1 for x in s if abs(x) <= 0.0205), sum(1 for x in s if abs(x) < 5e-4),
        sum(1 for x in s if x < -5e-4), sum(1 for x in s if x > 0.0205), sum(1 for x in s if x > 0.1005)))


def sec_slippage(ctx, emit):
    emit("## 4. 价差：决策时报价 → 成交价")
    emit()
    emit("首次报价只能用运行器日志决策行的实时报价近似（决策后约 0.1–0.3 秒才发送）。同向价差 = 成交价 − 决策时 ask（买）")
    emit("或 决策时 bid − 成交价（卖），正数是不利方向，单位美元/盎司；0.001 = 1 点，0.020 = 20 点偏差上限。“含点差”是相对")
    emit("决策时另一侧报价的差，和回测“多头按 ask 入场”的口径可比。参考报价取在决策行，所以网格点到决策之间的那几秒不在价差里。")
    emit()
    emit("| magic | 期间 | 腿 | 成交数 | 有决策时报价 | 缺报价 | 同向价差（美元/盎司） | 含点差（美元/盎司） | 决策时点差 ask−bid | \\|价差\\| ≤ 0.020 | 价差为 0 | 为负（有利） | > 0.020 | > 0.100 |")
    emit("|---|---|---|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|")
    open_all, open_parts = [], []
    for magic in BASELINE_MAGICS:
        for kind in LEGS:
            rows, s, w, sp, miss = slip_stats(ctx, magic, kind)
            if not rows:
                continue
            ts = sorted(d.ts for d, _l in rows if d.ts)
            emit_slip_row(emit, "%d | %s → %s" % (magic, ts[0][:10], ts[-1][:10]), kind, rows, s, w, sp, miss)
            if kind == "open":
                open_all += s
                open_parts.append("magic %d 开仓 %d 条均值 %s" % (magic, len(s), "%.3f" % (sum(s) / len(s))))
    emit()
    emit("两条基线合计的开仓腿 %d 条：同向价差 %s（美元/盎司）。分开是：%s。这是对照滑点模型时的分母。" % (
        len(open_all), describe(open_all), "；".join(open_parts)))
    emit()
    emit("非基线 magic（背景）：")
    emit()
    emit("| magic | 腿 | 成交数 | 有决策时报价 | 同向价差（美元/盎司） | 含点差（美元/盎司） |")
    emit("|---|---|---:|---:|---|---|")
    for magic in [m for m in magics_with(ctx, lambda d, l: l.outcome == "filled") if m not in BASELINE_MAGICS]:
        for kind in LEGS:
            vals = [slip_of(d, l) for d, l in leg_rows(ctx, magic) if l.kind == kind and l.outcome == "filled"]
            if vals:
                emit("| %d | %s | %d | %d | %s | %s |" % (
                    magic, LEG_NAME[kind], len(vals), sum(a is not None for a, _b in vals),
                    describe([a for a, _b in vals]), describe([b for _a, b in vals])))
    emit()
    emit("逐次报价（券商每次重新报价的价格和时刻）不在归档内，本评审标“缺”；本表只有“决策时报价 → 最终成交价”一个口径。")
    emit("全平指令路径的平仓腿没有决策行，也就没有决策时报价。")
    emit()
    emit("归档之外的补证（裁决方从终端日志和原始记录核对，见第 11 节；本探针只做折算，不并入上表）：")
    emit()
    emit("| 时刻(UTC) | magic | 腿 | 决策时 bid / ask | 成交价 | 同向价差 | 含点差 | 发送 / 重新报价 |")
    emit("|---|---|---|---:|---:|---:|---:|---|")
    for s in RULING_SUPPLEMENT:
        emit("| %s | %d | %s %s | %.3f / %.3f | %.3f | %+.3f | %+.3f | %d / %d |" % (
            s["grid"].replace("T", " "), s["magic"], LEG_NAME[s["kind"]], s["side"], s["bid"], s["ask"], s["fill"],
            s["fill"] - s["ask"], s["fill"] - s["bid"], s["sends"], s["requotes"]))


def sec_timing(ctx, emit):
    emit("## 5. 耗时")
    emit()
    emit("整轮耗时 = 该轮 loop_completed − 决策行时刻（秒）。它包含本地落盘、取价，以及成交价偏离参考价时修正止损止盈的那次")
    emit("服务器往返，是一次请求总耗时的上界，不是单次发送的往返。参考报价取在决策行，所以网格点到决策之间的那几秒既不在")
    emit("价差里（第 4 节），也不在这个耗时里。执行日志里同一轮的 pending/sent/终态三行时间戳相同（都是轮次开始的时刻），")
    emit("所以执行日志量不出耗时。")
    emit()
    emit("| magic | 轮的类型 | 轮数 | 有耗时 | 整轮耗时 s |")
    emit("|---|---|---:|---:|---|")
    groups = [("全部成交，单腿", lambda d: len(d.attempted()) == 1 and d.attempted()[0].outcome == "filled"),
              ("全部成交，反手两腿", lambda d: len(d.attempted()) == 2 and all(l.outcome == "filled" for l in d.attempted())),
              ("全部被拒·10004 重新报价", lambda d: d.status == "rejected" and d.retcode == 10004),
              ("全部被拒·10021 无报价", lambda d: d.status == "rejected" and d.retcode == 10021),
              ("全部被拒·10027 终端未开自动交易", lambda d: d.status == "rejected" and d.retcode == 10027)]
    for magic in BASELINE_MAGICS:
        for label, pred in groups:
            ds = [d for d in ctx.decs if d.magic == magic and d.attempted() and pred(d)]
            if not ds:
                continue
            dur = [round_duration(d.round) for d in ds if round_duration(d.round) is not None]
            emit("| %d | %s | %d | %d | %s |" % (magic, label, len(ds), len(dur), describe(dur, "%.2f")))
    emit()
    ds = [d for d in ctx.decs if d.attempted() and d.magic in BASELINE_MAGICS and round_duration(d.round) is not None]
    allv = [round_duration(d.round) for d in ds]
    emit("两条基线里有请求且有整轮耗时的轮次合计 %d 轮：超过 1.0 秒的 %d 轮，超过 1.5 秒的 %d 轮，超过 2.0 秒的 %d 轮。" % (
        len(ds), sum(x > 1.0 for x in allv), sum(x > 1.5 for x in allv), sum(x > 2.0 for x in allv)))
    lag = []
    for d in ds:
        _tf, bar = did_parts(d.did)
        if bar:
            lag.append((d.round["decision"]["ts"] - bar).total_seconds())
    emit("决策时刻相对网格点（bar 收盘）的滞后：%s。这段时间发生在参考报价之前。" % describe(lag, "%.2f"))
    emit("有请求但缺整轮耗时的轮次（没有决策行，或日志没有 loop_completed）：%d 轮。单次发送的往返时延，归档量不出来。" % sum(
        1 for d in ctx.decs if d.attempted() and d.magic in BASELINE_MAGICS and round_duration(d.round) is None))
    emit()
    emit("裁决方从终端日志核实的逐发耗时和往返时延（本探针未能读取终端日志，原样带入）：")
    emit()
    emit("| 时点 | 终端记录（UTC） | 数值 |")
    emit("|---|---|---|")
    for k in sorted(RULING_TIMING["spans"]):
        v = RULING_TIMING["spans"][k]
        emit("| %s | %s | %s |" % (k.replace("T", " "), v["span"], v["note"]))
    p = RULING_TIMING["ping_ms"]
    emit("| 往返时延的来源 | %s | %d 个登录授权 ping，最小 / 中位 / 最大 %.2f / %.2f / %.2f ms；%s |" % (
        p["where"], p["n"], p["min"], p["median"], p["max"], p["note"]))


def intent_of(d):
    """被拒决策的意图：+1 目标多、−1 目标空、0 归零、None 不明。"""
    jp = d.journal_pending or {}
    if jp.get("action") in ("open", "add", "reverse") and sign_of(jp.get("side")):
        return sign_of(jp["side"])
    if jp.get("action") in ("close", "reduce"):
        return 0
    if d.round and d.round.get("decision"):
        return d.round["decision"]["signal"]
    return None


def sec_missed(ctx, emit):
    emit("## 6. 错过网格的成本（被拒的决策，晚到后面的网格才重新决策）")
    emit()
    cs = ctx.specs["latest"].get("contract_size") if ctx.specs["latest"] else None
    emit("口径：把“同一意图连续被拒”当作一串，从串首决策时的同向报价 P0 跟踪到结局。可计的延迟成本按实际价格算——")
    emit("补做的按成交价、止损止盈出场的按出场价，方向（买 +1 / 卖 −1）× 价差 × 合约规模 × 手数，正数 = 错过亏了钱。")
    emit("信号改变或直到数据末尾都没做的，反事实算不出来，标“缺”。另给每条被拒腿“到下一格为止”的参考变动。")
    emit("合约规模取自 specs/latest.json 的 XAUUSD.contract_size = %s（0.01 手 = %s 盎司）。" % (
        cs, "缺" if cs is None else "%.4g" % (cs * 0.01)))
    emit()
    emit("| 时刻(UTC) | magic | retcode | 串 | 计划腿及 P0 | 下一格：信号/执行 | 到下一格的参考变动 美元 | 结局 | 可计的延迟成本 美元 |")
    emit("|---|---|---:|---|---|---|---:|---|---|")
    seq = defaultdict(list)
    for name in ctx.logs:
        info = ctx.logs[name]
        for r in info.rounds:
            if r.get("decision"):
                seq[info.magic].append(r)
    total, chains = Counter(), Counter()
    unpriced, unpriced_cost, n_rej = 0, 0, 0
    for magic in sorted(seq):
        rnds = sorted(seq[magic], key=lambda r: r["decision"]["ts"])
        decs = [dec_of_round(ctx, r) for r in rnds]
        is_rej = [d is not None and d.status == "rejected" and bool(d.attempted()) for d in decs]
        used = set()
        for i, d in enumerate(decs):
            if not is_rej[i]:
                continue
            n_rej += 1
            _tf, bar = did_parts(d.did)
            intent = intent_of(d)
            side = {1: "buy", -1: "sell"}.get(intent)
            vol = (d.journal_pending or {}).get("volume") or 0.01
            # 每条被拒腿到下一格为止的参考变动
            ref, legs_txt = 0.0, []
            nxt_i = next((k for k in range(i + 1, len(decs)) if quote(decs[k], "buy") is not None), None)
            for leg in d.missed():
                p0 = quote(d, leg.side)
                p1 = quote(decs[nxt_i], leg.side) if nxt_i is not None else None
                legs_txt.append("%s %s%s@%s" % (
                    LEG_NAME.get(leg.kind, leg.kind), leg.side or "?",
                    "（未发出）" if leg.outcome == "not_attempted" else "", "%.3f" % p0 if p0 is not None else "缺"))
                if p0 is None or p1 is None or cs is None:
                    unpriced += 1
                else:
                    ref += (p1 - p0) * sign_of(leg.side or "") * cs * vol
            # 串：同一意图连续被拒（中间没有被风控拦下、也没有执行过）
            def is_block(k):
                ex = decs[k].round.get("exec") if decs[k] is not None else None
                return bool(ex) and not decs[k].attempted() and ex["action"] not in ("hold", "duplicate", "none")

            cont = i > 0 and any(
                is_rej[j] and j not in used and intent_of(decs[j]) == intent
                and all(decs[k] is not None and decs[k].round["decision"]["signal"] == intent for k in range(j + 1, i + 1))
                and not any(is_block(k) for k in range(j + 1, i))
                and not any(decs[k].filled("open", side) if intent else decs[k].filled("close") for k in range(j + 1, i))
                for j in range(i))
            if cont:
                emit("| %s | %d | %d | 续 | %s | %s | %s | 同一串，成本只计在串首 | - |" % (
                    d.ts[:19], magic, d.retcode or 0, "；".join(legs_txt),
                    exec_text(decs[i + 1]) if i + 1 < len(decs) else "缺",
                    "%+.2f" % ref if legs_txt else "缺"))
                used.add(i)
                continue
            # 串首：向后找结局——信号一变、被风控拦下、补做、或已是目标仓位，就停
            outcome, end_i, more = "", None, 0
            for k in range(i + 1, len(decs)):
                x = decs[k]
                if x is None:
                    continue
                g = grids_between(d.did, x.did)
                when = "第 %d 格" % g if g is not None else "之后"
                sig = x.round["decision"]["signal"]
                if sig != intent:
                    outcome, end_i = "%s信号改变为 %d，未补做" % (when, sig), k
                    break
                if x.filled("open", side) if intent else x.filled("close"):
                    outcome, end_i = "%s补做%s" % (when, "（途中再被拒 %d 次）" % more if more else ""), k
                    break
                if x.round.get("exec") and x.round["exec"]["action"] == "hold":
                    outcome, end_i = "%s已是目标仓位（hold）" % when, k
                    break
                if x.status == "rejected":
                    more += 1
                    used.add(k)
                elif is_block(k):
                    outcome, end_i = "%s起被风控拦下，未再发出%s" % (when, "（此前再被拒 %d 次）" % more if more else ""), k
                    break
            if not outcome:
                outcome = "到数据末尾未补做"
            kind_out = next((w for w in ("信号改变", "风控", "hold", "末尾") if w in outcome),
                             "补做" if "补做" in outcome and "未补做" not in outcome else "其它")
            chains[(d.magic, kind_out)] += 1
            costs = []
            for leg in d.missed():
                p0 = quote(d, leg.side)
                if p0 is None or cs is None or leg.side not in ("buy", "sell"):
                    costs.append("%s 缺" % LEG_NAME.get(leg.kind, leg.kind))
                    unpriced_cost += 1
                    continue
                px, how = None, ""
                if end_i is not None and "补做" in outcome:
                    hit = decs[end_i].filled(leg.kind, leg.side)
                    if hit and hit[0].price is not None:
                        px, how = hit[0].price, "成交价"
                if px is None and leg.kind == "close":
                    ev = first_exit_event(ctx, magic, d, leg, decs[i + 1:])
                    if ev is not None:
                        px, how = ev[1], ev[2]
                if px is None:
                    costs.append("%s 缺（反事实不可估）" % LEG_NAME.get(leg.kind, leg.kind))
                    unpriced_cost += 1
                    continue
                c = (px - p0) * sign_of(leg.side) * cs * vol
                key = "requote" if d.retcode == 10004 else "other"
                total[key + "_usd"] += c
                total[key + "_n"] += 1
                costs.append("%s %+.2f（%s）" % (LEG_NAME.get(leg.kind, leg.kind), c, how))
            emit("| %s | %d | %d | 首 | %s | %s | %s | %s | %s |" % (
                d.ts[:19], magic, d.retcode or 0, "；".join(legs_txt),
                exec_text(decs[i + 1]) if i + 1 < len(decs) else "缺",
                "%+.2f" % ref if legs_txt else "缺", outcome, "；".join(costs)))
    emit()
    base_chains = Counter()
    for (m, w), n in chains.items():
        base_chains["基线" if m in BASELINE_MAGICS else "其它"] += n
        base_chains[w] += n
    emit("被拒的决策 %d 个，归成 %d 串（其中两条基线 %d 串）。结局（全部 magic）：补做 %d 串、被风控拦下 %d 串、信号改变 %d 串、"
         "到数据末尾 %d 串。" % (n_rej, sum(v for k, v in chains.items() if k[1] not in ("基线", "其它")),
                              base_chains["基线"], base_chains["补做"], base_chains["风控"],
                              base_chains["信号改变"], base_chains["末尾"]))
    emit("可计的延迟成本（折 0.01 手，只计串首，按实际成交价或止损止盈出场价）：重新报价 10004 %d 条腿合计 %+.2f 美元；"
         "其它 retcode %d 条腿合计 %+.2f 美元。无法计价的腿 %d 条（信号改变或被风控拦下后那笔交易没有做成，反事实不可估）。" % (
             total["requote_n"], total["requote_usd"], total["other_n"], total["other_usd"], unpriced_cost))
    emit("“到下一格的参考变动”只是下一格决策时报价相对被拒时报价的变动，正数表示价格朝不利方向走了；它不是已实现的盈亏。")
    emit("数据根目录里的 K 线和 tick 不覆盖这些日期，所以只能用决策行的稀疏报价和成交、出场记录；没有整段行情，估不出反事实。")


def first_exit_event(ctx, magic, d, leg, later):
    """被拒的平仓腿之后，这张持仓实际怎么了的：时间上先到的那一站——止损/止盈出场，或之后成交的同向平仓腿。"""
    t0 = parse_ts(d.ts)
    best = None
    for m, e in ctx.external_exits:
        t = parse_ts(e.get("ts"))
        if m == magic and e.get("side") == leg.side and t and t0 and t > t0 and (best is None or t < best[0]):
            best = (t, e.get("price"), "%s 出场价" % e.get("reason"))
    for x in later:
        g = grids_between(d.did, x.did)
        for l in x.filled("close", leg.side):
            t = parse_ts(x.ts)
            if l.price is not None and t and t0 and t > t0 and (best is None or t < best[0]):
                best = (t, l.price, "成交价（%s）" % ("第 %d 格" % g if g is not None else "之后"))
    return best


def sec_exposure(ctx, emit):
    """暴露量代理：随机时刻之后的一个往返时间里，报价变动超过偏差上限（20 点 = 0.020 美元）的频率。

    只读数据根目录里最后一个月的 XAUUSD tick（控制在几百万行以内），用 pyarrow 和 numpy
    （仓库 requirements.txt 里声明的依赖）；缺了就标“缺”。tick 数据期与执行样本期不重叠。
    口径是时间加权：在随机时刻 t 取之前最新一个 tick 的买价，和 t+窗口 时刻之前最新一个 tick 的买价比较。
    """
    emit("## 7. 暴露量代理：一个往返时间内报价变动超过 20 点的频率")
    emit()
    emit("偏差上限约束的是每次请求相对它自己的参考价：发送到成交之间报价变动超过 0.020 美元，这次请求就会被重新报价。")
    emit("这里用 tick 数“随机时刻之后一个窗口两端买价之差超过 0.020 美元”的占比，作为每次发送被重新报价的暴露量代理。")
    emit("注意：数据根目录里的 tick 不覆盖执行样本的日期，这只是另一个时期的行情特征，不是实际的重新报价率。")
    emit()
    try:
        import numpy as np
        import pyarrow.parquet as pq
    except ImportError:
        emit("环境里没有 pyarrow 或 numpy：标“缺”。")
        return
    tdir = os.path.join(ctx.root, "ticks", "XAUUSD", "2026")
    files = sorted(f for f in os.listdir(tdir)) if os.path.isdir(tdir) else []
    files = [f for f in files if f.endswith(".parquet")]
    if not files:
        emit("数据根目录下没有 ticks/XAUUSD/2026/*.parquet：标“缺”。")
        return
    tbl = pq.read_table(os.path.join(tdir, files[-1]), columns=["time_msc", "bid", "ask"])
    t = tbl.column("time_msc").to_numpy()
    bid = tbl.column("bid").to_numpy()
    ask = tbl.column("ask").to_numpy()
    n = len(t)
    gap = np.diff(t)
    spread = ask - bid
    emit("数据：data/ticks/XAUUSD/2026/%s，%d 个 tick，%s → %s（UTC）。平均每秒 %.1f 个 tick，相邻 tick 间隔中位 %.0f 毫秒，"
         "报价成串到达；相邻两个 tick 买价的变动中位 %.3f 美元；点差的 p10 / 中位 / p90 是 %.3f / %.3f / %.3f 美元。" % (
             files[-1], n, datetime.fromtimestamp(t[0] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M"),
             datetime.fromtimestamp(t[-1] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M"),
             n / ((t[-1] - t[0]) / 1000.0), float(np.median(gap)), float(np.median(np.abs(np.diff(bid)))),
             float(np.quantile(spread, 0.1)), float(np.median(spread)), float(np.quantile(spread, 0.9))))
    rng = np.random.default_rng(20261130)          # 固定种子：输出可复现
    tt = np.sort(rng.integers(int(t[0]), int(t[-1]) - 1000, size=2_000_000))
    i = np.searchsorted(t, tt, side="right") - 1
    live = (tt - t[i]) < 300_000                    # 之前 5 分钟内有过报价，排除休市时段
    tt, i = tt[live], i[live]
    days = (tt // 86_400_000).astype("int64")
    offset = np.empty(len(tt), dtype=np.int16)
    for day in np.unique(days):
        offset[days == day] = ny_offset(datetime(1970, 1, 1) + timedelta(days=int(day)))
    hours = (((tt // 3_600_000) % 24).astype(np.int16) - offset) % 24    # 先取模再转 int16，避免溢出
    emit()
    emit("| 窗口 | 样本 | 窗口内有过新报价 | 变动 > 0.020 美元 | 变动中位（美元） | 变动 p90（美元） | 变动 p99（美元） | 占比最高的纽约小时 | 占比最低的纽约小时 |")
    emit("|---|---:|---:|---:|---:|---:|---:|---|---|")
    shares = None
    for ms in (150, 330, 410, 1000):
        j = np.searchsorted(t, tt + ms, side="right") - 1
        d = np.abs(bid[j] - bid[i])
        over = d > 0.0205
        fresh = j > i
        by_hour, quiet = {}, set()
        for h in np.unique(hours):
            sel = hours == h
            by_hour[int(h)] = float(over[sel].mean())
            if float(fresh[sel].mean()) < 0.05:
                quiet.add(int(h))          # 这个小时基本没有新报价（休市），不参与高低比较
        if ms == 330:
            shares = by_hour
        hi = max(by_hour, key=lambda h: (by_hour[h], -h))
        lo = min((h for h in by_hour if h not in quiet), key=by_hour.get)
        emit("| %.2f 秒 | %d | %.1f%% | %.1f%% | %.3f | %.3f | %.3f | %d 点（%.1f%%） | %d 点（%.1f%%） |" % (
            ms / 1000.0, len(tt), 100.0 * float((j > i).mean()), 100.0 * float(over.mean()),
            float(np.median(d)), float(np.quantile(d, 0.9)), float(np.quantile(d, 0.99)),
            hi, 100.0 * by_hour[hi], lo, 100.0 * by_hour[lo]))
    emit()
    emit("按纽约小时的占比（0.33 秒窗口）：%s。" % "、".join(
        "%d 点 %s" % (h, "休市" if h in quiet else "%.0f%%" % (100.0 * shares[h])) for h in sorted(shares)))
    same = [d for d in ctx.decs if d.magic == 902610 and len(d.attempted()) == 1 and d.attempted()[0].kind == "open"
            and d.attempted()[0].outcome == "filled" and slip_of(d, d.attempted()[0])[0] is not None]
    zero = sum(1 for d in same if abs(slip_of(d, d.attempted()[0])[0]) < 5e-4)
    emit("一致性检查（推断）：执行样本里 902610 单腿开仓成交 %d 笔，成交价恰好等于决策时报价的 %d 笔（%.0f%%）；决策到成交约 0.5–0.6 秒，"
         "比这里 0.33 秒的窗口更长，报价不变的机会应当更少，量级上相符。" % (len(same), zero, 100.0 * zero / max(len(same), 1)))
    emit("读法：这是每一次发送被重新报价的暴露量，同一条腿最多发送 6 次，各次之间不独立（行情快的时候会连着被拒）。")
    emit("它不等于被拒率，也不等于重新报价后成交价变差多少；这两个只能由执行记录回答。0.33 秒这个窗口取的是裁决方从 11-29")
    emit("终端日志核实的往返时延中位（12 个登录授权 ping，333.09 毫秒）；0.15 秒往短里估，0.41 秒是两次 6 发全被拒的轮次里折算的每发耗时。")


def quantile(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    pos = (len(xs) - 1) * p
    lo, hi = int(pos), min(int(pos) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def sec_model(ctx, emit):
    emit("## 8. 滑点模型的估计值对照")
    emit()
    emit("模型（src/mt5quant/costs/slippage.py）：每侧滑点 = (spread_fraction × 该纽约小时点差 p90 + fixed_price) × 事件小时乘数；")
    emit("回测入口的缺省是 spread_fraction=%s、fixed_price=0、事件小时为空（乘数不起作用）。点差 p90 来自数据根目录的" % SPREAD_FRACTION)
    emit("costs/spread_model.json（相对口径，乘以价格）。下表只用两条基线里有决策时报价的成交腿。")
    emit()
    if ctx.model is None:
        emit("数据根目录下没有可读的 costs/spread_model.json：模型的数值估计标“缺”。")
        return
    m = ctx.model
    emit("点差模型文件：version=%s，mode=%s，sampling=%s，bucket_tz=%s。" % (
        m["version"], m["mode"], m["sampling"], m["bucket_tz"]))
    emit()
    samples = []                                  # (magic, 腿的种类, 模型每侧滑点, 实测同向价差, 纽约小时)
    for d, leg in leg_rows(ctx):
        if leg.outcome != "filled" or d.magic not in BASELINE_MAGICS or slip_of(d, leg)[0] is None:
            continue
        q = d.round["decision"]
        p90 = m["hours"].get(ny_hour(q["ts"]), {}).get("p90")
        if p90 is None:
            continue
        samples.append((d.magic, leg.kind, SPREAD_FRACTION * p90 * (q["ask"] if leg.side == "buy" else q["bid"]),
                        slip_of(d, leg)[0], ny_hour(q["ts"])))
    emit("| 纽约小时 | 成交腿数 | 模型每侧滑点（美元/盎司） | 实测同向价差 中位 | 实测 p90 | 实测最大 | 实测超过模型的腿 |")
    emit("|---|---:|---|---:|---:|---:|---:|")
    for h in sorted({s[4] for s in samples}):
        mod = [s[2] for s in samples if s[4] == h]
        obs = [s[3] for s in samples if s[4] == h]
        emit("| %d | %d | %s | %.3f | %.3f | %.3f | %d |" % (
            h, len(obs), describe(mod), quantile(obs, 0.5), quantile(obs, 0.9), max(obs),
            sum(o > mm for mm, o in zip(mod, obs))))
    emit()
    emit("按分母分开（第三份裁决 C5：对照滑点模型时，开仓腿要用两条策略合计的数，不能只拿 902610 的）：")
    emit()
    emit("| 分母 | 腿数 | 模型每侧滑点均值 | 实测均值 | 实测中位 | 实测 p90 | 实测最大 | 实测超过模型的腿 |")
    emit("|---|---:|---:|---:|---:|---:|---:|---:|")
    for label, pick in (("开仓腿，两条基线合计", lambda s: s[1] == "open"),
                        ("其中 902610 的开仓腿", lambda s: s[1] == "open" and s[0] == 902610),
                        ("其中 902501 的开仓腿", lambda s: s[1] == "open" and s[0] == 902501),
                        ("平仓腿，两条基线合计", lambda s: s[1] == "close"),
                        ("全部成交腿", lambda s: True)):
        sel = [s for s in samples if pick(s)]
        if not sel:
            continue
        mod, obs = [s[2] for s in sel], [s[3] for s in sel]
        emit("| %s | %d | %.3f | %+.3f | %+.3f | %+.3f | %+.3f | %d |" % (
            label, len(obs), sum(mod) / len(mod), sum(obs) / len(obs), quantile(obs, 0.5), quantile(obs, 0.9),
            max(obs), sum(o > mm for mm, o in zip(mod, obs))))
    emit()
    emit("模型里没有的量：重新报价消耗的时间、被拒后晚一格执行的价差、信号消失后整笔不做的损失、20 点偏差这个约束本身。")


def sec_detail(ctx, emit):
    emit("## 9. 基线 magic 的逐笔明细（有请求的腿）")
    emit()
    emit("“执行器层重试（原归档）”是本探针只凭归档能说的：未识别到 / 识别到（排除法）/ 识别到（读码：10004 终态）/ 无法归因。")
    emit("“发送次数（裁决方核对）”是裁决方读终端日志得到的，本探针未能读取；没有核对的写“-”。")
    emit()
    emit("| 时刻(UTC) | magic | 网格点 | 腿 | 结局 | retcode | 决策时 bid/ask | 成交价 | 同向价差 | 整轮耗时 s | 执行器层重试（原归档） | 发送次数（裁决方核对） | 证据 |")
    emit("|---|---|---|---|---|---:|---|---:|---:|---|---|---:|---|")
    for d in ctx.decs:
        if d.magic not in BASELINE_MAGICS:
            continue
        for leg in d.attempted():
            a, _b = slip_of(d, leg)
            q = d.round.get("decision") if d.round else None
            _tf, bar = did_parts(d.did)
            dur = round_duration(d.round) if d.round else None
            emit("| %s | %d | %s | %s %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                d.ts[:19], d.magic, bar.strftime("%m-%d %H:%M") if bar else "全平指令",
                LEG_NAME.get(leg.kind, leg.kind), leg.side or "-", OUTCOME_NAME.get(leg.outcome, leg.outcome),
                d.retcode if leg.outcome == "rejected" else "-",
                "%.3f/%.3f" % (q["bid"], q["ask"]) if q and q["bid"] is not None and q["ask"] is not None else "缺",
                "%.3f" % leg.price if leg.price is not None else "-",
                "%+.3f" % a if a is not None else "缺",
                "%.2f" % dur if dur is not None else "缺",
                RETRY_TEXT.get(leg.retry, leg.retry),
                ("%d（%d 次重新报价）" % (leg.verified["sends"], leg.verified["requotes"])) if leg.verified else "-",
                leg.evidence))


def sec_cross(ctx, emit):
    emit("## 10. 交叉核对")
    emit()
    alerts_rc = Counter(rec["retcode"] for _m, _d, rec in ctx.reject_alerts)
    journal_rc = Counter(d.retcode for d in ctx.decs if d.status == "rejected" and d.journal_pending)
    emit("- ORDER_REJECTED 告警去重后 %d 条，按 retcode：%s。" % (len(ctx.reject_alerts), "、".join(
        "%d=%d" % kv for kv in sorted(alerts_rc.items()))))
    emit("- 执行日志里终态 rejected 的决策 %d 个，按 retcode：%s。" % (sum(journal_rc.values()), "、".join(
        "%d=%d" % kv for kv in sorted(journal_rc.items()))))
    old = [rec["retcode"] for _m, _d, rec in ctx.reject_alerts if rec["ts"][:10] < "2026-11-30"]
    new = [rec["retcode"] for _m, _d, rec in ctx.reject_alerts if rec["ts"][:10] >= "2026-11-30"]
    emit("- 2026-11-30 之前的 ORDER_REJECTED %d 条（%s）；11-30 当天 %d 条（%s）。" % (
        len(old), "、".join("%d=%d" % kv for kv in sorted(Counter(old).items())),
        len(new), "、".join("%d=%d" % kv for kv in sorted(Counter(new).items()))))
    live_decs = [d for d in ctx.decs if d.magic not in paper_magics(ctx)]
    no_round = [d for d in live_decs if d.attempted() and not d.rounds]
    emit("- 有请求但找不到运行器决策轮的决策：%d 个（magic：%s）。" % (
        len(no_round), "、".join("%d×%d" % kv for kv in sorted(Counter(d.magic for d in no_round).items())) or "无"))
    no_journal = [d for d in live_decs if d.attempted() and not d.journal_pending and not d.key.startswith("ts:")
                  and not d.key.startswith("alert:")]
    emit("- 有请求但没有执行日志 pending 行的决策：%d 个（magic：%s）。" % (
        len(no_journal), "、".join("%d×%d" % kv for kv in sorted(Counter(d.magic for d in no_journal).items())) or "无"))
    orders_no_fill = sum(1 for d in live_decs for l in d.legs if l.price is None)
    deals_total = sum(1 for (k, _mg), rows in ctx.jsonl.items() if k == "deals" for x in rows
                      if x.get("event") in ("fill_open", "fill_close"))
    emit("- 订单行没有对应成交行的腿：%d 条（magic：%s）；成交行（fill_open/fill_close）去重后 %d 条，全部挂在订单行上；"
         "外部/保护性出场行 %d 条。" % (
             orders_no_fill, "、".join("%d" % m for m in sorted({d.magic for d in live_decs for l in d.legs
                                                                 if l.price is None})) or "无",
             deals_total, len(ctx.external_exits)))
    emit("- 执行日志未决（没有终态）的决策：%d 个；没能解析的 ORDER_REJECTED 告警：%d 条。" % (
        sum(1 for d in ctx.decs if d.status == "unfinalized"), len(ctx.unparsed_reject_alerts)))
    base_legs = [(d, l) for d, l in leg_rows(ctx) if d.magic in BASELINE_MAGICS]
    emit("- 两条基线请求数的构成（第三份裁决 C5：83 条已含三条无决策号的维护全平腿，不可再加成 86）：策略决策的腿 %d 条，加维护全平腿 %d 条，合计 %d 条。" % (
        sum(1 for d, l in base_legs if not d.key.startswith("ts:")),
        sum(1 for d, l in base_legs if d.key.startswith("ts:")), len(base_legs)))
    emit("- 裁决方核对的事实和归档对不对得上（本探针能做的只有对账，核实不了终端日志）：")
    vr = [(d, l) for d, l in base_legs if l.verified]
    priced = [(d, l) for d, l in vr if verified_price(l.verified) is not None and l.price is not None]
    emit("  - 裁决方给出过发送次数的 %d 条腿，在归档里都找得到对应的那一轮。" % len(vr))
    emit("  - 裁决给出成交价的 %d 条（%s），和归档成交行%s。" % (
        len(priced), "、".join(d.ts[5:16].replace("T", " ") for d, _l in priced) or "无",
        "逐笔相等" if all(abs(verified_price(l.verified) - l.price) <= 5e-4 for _d, l in priced)
        else "有 %d 条不等" % sum(abs(verified_price(l.verified) - l.price) > 5e-4 for _d, l in priced)))
    n185113 = sum(1 for d in ctx.decs if d.attempted() and d.round and d.round["log"].endswith("runner-902610-20261123-185113.log"))
    emit("  - 裁决方说 11-25 那两笔所在的运行器日志有 29 个有请求分钟；本探针数出来是 %d 个。" % n185113)
    warns = sum(i.err_requote_retry for i in ctx.logs.values() if i.magic in BASELINE_MAGICS)
    rounds = {id(d) for d, l in base_legs if l.retry in ("code", "exclusion") or (l.verified and l.verified["sends"] >= 4)}
    emit("  - 基线各日志的 .err 里一共 %d 条重试告警；按读码、排除法和裁决方的核对，执行器层重试共 %d 轮。" % (warns, len(rounds)))
    sp = ctx.specs
    if sp["latest"]:
        emit("- 品种快照 specs/latest.json 的 XAUUSD：%s。" % "、".join(
            "%s=%s" % (k, sp["latest"].get(k)) for k in ("captured_at_utc", "contract_size", "digits", "point",
                                                        "tick_size", "filling_mode", "spread", "volume_min")))
        combos = Counter((h["contract_size"], h["point"], h["digits"], h["filling_mode"]) for h in sp["history"])
        caps = sorted(h["captured_at_utc"] for h in sp["history"] if h["captured_at_utc"])
        emit("- specs/history 里 %d 份快照（%s → %s）的（contract_size, point, digits, filling_mode）取值：%s。" % (
            len(sp["history"]), caps[0][:10] if caps else "-", caps[-1][:10] if caps else "-",
            "、".join("%s×%d" % (k, n) for k, n in combos.items())))
        emit("  filling_mode 是终端报告的品种成交方式位（1=FOK，2=IOC；pick_filling 按位选，缺省 RETURN）。快照没有记录品种的撮合方式；")
        emit("  撮合方式这一项见第 11 节（裁决方读终端日志核实）。")
    else:
        emit("- 品种快照 specs/latest.json 不可读：合约规模、点值、成交方式位标“缺”。")


def sec_ruling(ctx, emit):
    emit("## 11. 第三份裁决核对的事实（原样带入；终端日志由裁决方读取，本探针未能读取）")
    emit()
    emit("来源：%s。裁决方按 SHA-256 定位并只读了本机的终端日志文件，没有连接终端；时刻已由裁决方从本机时间换算成 UTC。" % RULING)
    emit("下面这些数字不是本探针算出来的。本探针只做两件事：把它们和归档逐笔对上（第 10 节），以及用给出的价格折算。")
    emit()
    emit("| 项 | 裁决方核对的事实 |")
    emit("|---|---|")
    for item in RULING_FACTS:
        emit("| %s | %s |" % (item[0], item[1]))
    emit()
    emit("用上面的价格折算（这部分是本探针算的）：")
    emit()
    for s in RULING_SUPPLEMENT:
        emit("- %s magic %d %s %s：成交价 %.3f − 决策时 ask %.3f = 同向价差 %+.3f 美元/盎司；加上点差 %.3f，相对决策时 bid 的含点差价差是 %+.3f；"
             "第一次被重新报价，第 %d 发成交。" % (
                 s["grid"].replace("T", " "), s["magic"], LEG_NAME[s["kind"]], s["side"], s["fill"], s["ask"],
                 s["fill"] - s["ask"], s["ask"] - s["bid"], s["fill"] - s["bid"], s["sends"]))
    asks = RULING_TIMING["spans"]["2026-11-30T00:15"]["asks"]
    dec = next((d for d in ctx.decs if grid_key(d) == (902610, "2026-11-30T00:15")), None)
    ref = quote(dec, "buy") if dec else None
    steps = [asks[i + 1] - asks[i] for i in range(len(asks) - 1)]
    emit("- 11-30 00:15 那一轮：归档决策行的 ask 是 %s；终端六次返回的 ask 依次 %s。" % (
        "%.3f" % ref if ref is not None else "缺", "、".join("%.3f" % a for a in asks)))
    if ref is not None:
        emit("  第一次返回的 ask 比决策行的 ask 低 %.3f 美元；相邻两次返回的 ask 之差是 %s（美元/盎司），每一次都超过 0.020 的偏差上限。" % (
            ref - asks[0], "、".join("%+.3f" % x for x in steps)))
    emit()
    emit("裁决的结论（%s）：" % RULING)
    emit()
    for line in RULING_CONCLUSIONS:
        emit("- " + line)


# ---------------------------------------------------------------- 主流程
def guard(lines):
    text = "\n".join(lines)
    for pat in (r"[A-Za-z]:[\\/]", r"[\\/]Users[\\/]", r"[\\/]home[\\/]"):
        if re.search(pat, text):
            raise RuntimeError("输出疑似含本机路径，已拒绝写出")


def main(argv=None):
    ap = argparse.ArgumentParser(description="T228 离线探针：从 data/ 重算执行质量评审的各张表")
    ap.add_argument("data_root", help="数据根目录（只读）")
    ap.add_argument("--out", default=None, help="输出文件（缺省写到标准输出）")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.data_root)
    if not os.path.isdir(root):
        sys.exit("数据根目录不存在或不是目录")
    ctx = Ctx(root)
    load_all(ctx)
    assemble(ctx)
    lines = []

    def emit(s=""):
        lines.append(s)

    emit("T228 执行质量离线探针的输出（由 2026-11-30-t228-probes.py 生成；数据根目录以参数传入，本文件不含本机路径；已按 2026-11-30 第三份裁决 C5 更正口径）")
    emit()
    for sec in (sec_inventory, sec_outcomes, sec_rejections, sec_retries, sec_slippage, sec_timing,
                sec_missed, sec_exposure, sec_model, sec_detail, sec_cross, sec_ruling):
        sec(ctx, emit)
        emit()
    guard(lines)
    text = "\n".join(lines).rstrip("\n") + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("已写出（%d 行）" % text.count("\n"))
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
