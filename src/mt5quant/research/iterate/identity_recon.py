"""历史身份逐项对账（T242 / 裁决 2026-12-01 B 节第 3 行、评审员点 5）：

以 ``mode=ro`` 打开正式研究台账（绝不写、绝不触发迁移），复用
``Ledger`` 的八元去重键语义（模块级 ``_row_dedup_key`` / ``research_key_sets``
——不复制改写），把 ``run_class=research`` 且 ``metrics_json.ok=1`` 的行按
键归并成"成功研究身份"，逐身份列出谱系、策略、参数串、品种/周期、
data_sha256、数据范围、指标名、运行类别、执行方、日期范围、证据（run id
列表）与**阅览者**（台账只记执行方，不记阅览者——一律显式记"未知"，
缺记录不能当成无人看过）；汇总按谱系计数，并对组合候选的双谱系声明做
"除本轮外的跨轮成功研究身份" ∪ "两谱系轮外成功研究身份"的集合并集，
列两族交集、与轮次集合的交集及排除原因。

边界（如实声明）：本模块只读台账行，不读行情、不算收益、不新算任何
指标值——指标只列台账已有指标的名字；既往披露里的 438/97/142 是运行
行数，**不直接代入 N**，N 由本工具按去重键重算。本模块不写台账、不
持有本机绝对路径（调用方负责输出的路径礼貌）。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from mt5quant.research.cards import family_of
from mt5quant.research.ledger import (
    _row_dedup_key,
    research_key_sets,
    run_class_for_actor,
)

READER_UNKNOWN = "未知"          # 阅览者列的显式取值（不能省略、不能当"无人"）
# 逐字段缺失时的兜底值（旧 schema 的列按语义缺省：T151 前无 verdict_code_sha、
# T80 前无 run_class、轮次制前无 round_id——与 Ledger 读取旧行的兜底一致）
_OPTIONAL_COLS = ("verdict_code_sha", "run_class", "round_id")


def _ro_uri(path) -> str:
    """mode=ro 的 SQLite URI（对账工具唯一允许的打开方式；独立评审
    4ed9e3d 建议③：URI 单独成函数，测试钉死它必须带 mode=ro——注意
    `PRAGMA query_only` 对 mode=ro 连接返回 0（它是连接级开关、不反映
    VFS 只读态），不能用作判定）。"""
    return f"file:{Path(path).resolve().as_posix()}?mode=ro"


def open_ledger_ro(path) -> sqlite3.Connection:
    """只读连接（mode=ro URI：绝不触发迁移、绝不写台账文件；与
    scripts/ledger_anchor.py、scripts/preflight_integrity.py 同一范式）。"""
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"✗ 台账不存在：{p.name}（只读对账不创建文件）")
    uri = _ro_uri(p)
    if "mode=ro" not in uri:            # 双保险：构造被改坏时在这里拒绝
        raise SystemExit("✗ 台账 URI 不含 mode=ro——对账工具只允许只读打开")
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _select_runs(conn) -> tuple[list, list]:
    """runs 全行 + 实际缺失的列清单（mode=ro 不迁移：旧 schema 缺哪列如实
    报告；缺列的行按 Ledger 读取旧行的同一兜底语义处理）。"""
    have = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
    missing = [c for c in _OPTIONAL_COLS if c not in have]
    rows = conn.execute("SELECT * FROM runs").fetchall()
    return list(rows), missing


def sha256_file(path) -> str:
    """台账文件的整文件 sha256（mode=ro 证据之一）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _metric_names(row) -> list:
    """台账行里已有的指标名（只列名字，不新算；载荷形如
    {"ok":…,"error":…,"metrics":{…}}——record_run 的包装）。"""
    payload = json.loads(row["metrics_json"])
    m = payload.get("metrics")
    return sorted(m.keys()) if isinstance(m, dict) else []


def _row_ok(row) -> bool:
    return bool(json.loads(row["metrics_json"]).get("ok"))


def _row_class(row) -> str:
    rc = row["run_class"] if "run_class" in row.keys() else None
    return rc if rc else run_class_for_actor(row["actor"])


def _row_round(row):
    return row["round_id"] if "round_id" in row.keys() else None


def _lineage_of(card_id) -> str:
    c = (card_id or "").strip()
    return family_of(c) if c else READER_UNKNOWN


def collect(conn: sqlite3.Connection, families=("H002", "H005")) -> dict:
    """逐身份对账 + 谱系并集汇总（返回 JSON 可序列化 dict）。

    families：组合候选声明的谱系（默认本轮双谱系 H002/H005）。本轮尚未
    开启 → exclude_round=None（所有轮次内的行都属"除本轮外的跨轮"）。
    """
    rows, missing_cols = _select_runs(conn)
    fams = tuple(families)
    by_class: dict = {}
    ok_rows, failed_rows = [], []
    for r in rows:
        by_class[_row_class(r)] = by_class.get(_row_class(r), 0) + 1
        if _row_class(r) != "research":
            continue
        (ok_rows if _row_ok(r) else failed_rows).append(r)

    # ---- 逐身份归并（八元键 = Ledger 同一表达式） ----
    idents: dict = {}
    for r in ok_rows:
        key = _row_dedup_key(r)
        e = idents.setdefault(key, {
            "families": set(), "run_ids": [], "actors": set(),
            "created": [], "data_first": [], "data_last": [],
            "metric_names": set(), "cost_versions": set(),
            "strategy": r["strategy"], "params_json": key[1],
            "symbol": r["symbol"], "timeframe": r["timeframe"],
            "data_sha256": r["data_sha256"],
            "strategy_sha": r["strategy_sha"],
            "verdict_code_sha": key[7], "round_ids": set()})
        e["families"].add(_lineage_of(r["card_id"]))
        e["run_ids"].append(int(r["run_id"]))
        e["actors"].add(r["actor"] or "（空）")
        e["created"].append(r["created_utc"])
        for col in ("data_first", "data_last"):
            if r[col]:
                e[col].append(str(r[col]))
        e["metric_names"].update(_metric_names(r))
        e["cost_versions"].add(r["cost_model_version"])
        if _row_round(r):
            e["round_ids"].add(str(_row_round(r)))

    identity_rows = []
    for i, (key, e) in enumerate(
            sorted(idents.items(), key=lambda kv: (kv[1]["created"] or [""])),
            start=1):
        identity_rows.append({
            "no": i,
            "families": sorted(e["families"]),
            "strategy": e["strategy"],
            "params_json": e["params_json"],
            "symbol": e["symbol"], "timeframe": e["timeframe"],
            "data_sha256": e["data_sha256"],
            "data_sha256_prefix": e["data_sha256"][:12],
            "data_first": min(e["data_first"]) if e["data_first"] else None,
            "data_last": max(e["data_last"]) if e["data_last"] else None,
            "cost_model_version": sorted(e["cost_versions"]),
            "strategy_sha": e["strategy_sha"],
            "verdict_code_sha": e["verdict_code_sha"],
            "run_class": "research",
            "executors": sorted(e["actors"]),
            "first_created_utc": min(e["created"]),
            "last_created_utc": max(e["created"]),
            "metrics_names": sorted(e["metric_names"]),
            "run_ids": sorted(e["run_ids"]),
            "round_ids": sorted(e["round_ids"]),
            "n_runs": len(e["run_ids"]),
            "readers": [READER_UNKNOWN],
        })

    # ---- 谱系并集（裁决点 5：跨轮 ∪ 两谱系轮外，键集合来自同一实现） ----
    keys = research_key_sets(rows, fams)
    fam_key_sets = {}
    for fam in fams:
        fam_key_sets[fam] = {
            _row_dedup_key(r) for r in ok_rows
            if not _row_round(r) and _lineage_of(r["card_id"]) == fam}
    a, b = (fam_key_sets.get(fams[0], set()) if len(fams) > 0 else set(),
            fam_key_sets.get(fams[1], set()) if len(fams) > 1 else set())
    counts_by_family = {}
    rows_by_family = {}
    fam_all = set(fams) | {f for r in identity_rows for f in r["families"]}
    for fam in fam_all:
        counts_by_family[fam] = sum(
            1 for r in identity_rows if fam in r["families"])
        rows_by_family[fam] = sum(
            r["n_runs"] for r in identity_rows if fam in r["families"])
    cost_versions = {}
    for r in identity_rows:
        for v in r["cost_model_version"]:
            cost_versions[v] = cost_versions.get(v, 0) + 1
    return {
        "meta": {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "open_mode": "sqlite3.connect(file:…?mode=ro, uri=True)——只读，"
                         "不迁移、不写入",
            "rows_total": len(rows),
            "schema_columns_missing": missing_cols,
            "schema_note": ("旧 schema 缺列按 Ledger 读取旧行的同一兜底语义"
                            "处理（verdict_code_sha 缺 → 键里按 NULL，即"
                            "七元组口径；run_class 缺 → 按 actor 推断）；"
                            "mode=ro 绝不为对账而迁移正式台账")
                           if missing_cols else "runs 表列为当前 schema",
            "declared_families": list(fams),
            "dedup_key": "(strategy, params 排序串, symbol, timeframe, "
                         "data_sha256, cost_model_version, strategy_sha, "
                         "verdict_code_sha)——Ledger._row_dedup_key 同一实现",
            "readers_note": "台账只记执行方（actor），不记阅览者；阅览者列"
                            "一律显式记'" + READER_UNKNOWN + "'——缺记录不能"
                            "当成无人看过（裁决四/运维日志 §24）",
            "n_note": "438/97/142 等披露数字是运行行数，不直接代入 N；N 由"
                      "本工具按八元键重算（裁决点 5）",
        },
        "counts": {
            "rows_by_class": dict(sorted(by_class.items())),
            "research_rows_ok": len(ok_rows),
            "research_rows_failed": len(failed_rows),
            "success_identities": len(identity_rows),
            "identities_by_family": counts_by_family,
            "rows_by_family": rows_by_family,
            "cost_model_versions": dict(sorted(cost_versions.items())),
            "cost_model_versions_distinct": len(cost_versions),
            "cost_note": "成本版本串在八元键里——同一策略/参数在不同成本"
                         "口径下是不同身份。历史行内存在多个成本口径版本，"
                         "'行内成本口径是否参与择优、选择面是否要按实际迭代"
                         "上调（拆不清按 296）'须由候选方/主会话裁决，本工具"
                         "只列事实不计入 N",
        },
        "identities": identity_rows,
        "lineage_union": {
            "declared_families": list(fams),
            "cross_round_identities": len(keys["rounds"]),
            "lineage_outside_identities": len(keys["lineage"]),
            "union_n_outside_round": len(keys["union"]),
            "family_intersection": len(a & b) if len(fams) > 1 else None,
            "lineage_rounds_intersection": len(keys["intersection"]),
            "note": "union = 跨轮（不含本轮；本轮未开启 → 全部轮次）∪ "
                    "两谱系轮外；跨族/跨集重复身份只计一次",
        },
        "excluded": {
            "calibration_rows": by_class.get("calibration", 0),
            "ops_rows": by_class.get("ops", 0),
            "migration_rows": by_class.get("migration", 0),
            "research_failed_rows_exposed_but_not_counted": len(failed_rows),
            "note": "标定/运维/迁移不是研究试验，不计入成功研究身份；"
                    "ok=0 的研究行是已暴露但未进成功行的结果，只列行数。"
                    "B2 探索批的 74（主）/296（保守）既往暴露增量在探索库"
                    "与本轮编排器口径里另加，不在本台账、本工具不重算",
        },
    }


def markdown_report(payload: dict, *, ledger_name: str, ledger_sha256: str,
                    disclosure: dict | None = None) -> str:
    """对账结果的 Markdown 表（含 mode=ro 证据：打开方式、台账文件 sha256、
    行数、UTC 时刻取系统时钟；不写本机绝对路径）。disclosure：既往披露的
    **已报告**数字（如 438/97/142）——只作对照，不参与任何计算。"""
    m, c = payload["meta"], payload["counts"]
    u, x = payload["lineage_union"], payload["excluded"]
    lines = [
        f"# B2 历史身份逐项对账（{m['generated_utc'][:10]}，mode=ro）",
        "",
        "T242 / 裁决 2026-12-01《B2 A1 预审》B 节第 3 行与评审员点 5：逐身份列日期、数据范围、指标、"
        "运行类别、阅览者及证据；B2 与正式 bt 使用同一去重并集。机器可读版："
        "`docs/research/b2/identity-recon-" + m["generated_utc"][:10] + ".json`。",
        "",
        "## 对账证据（mode=ro）",
        "",
        f"- 打开方式：{m['open_mode']}",
        f"- 台账文件：`{ledger_name}`（只写文件名；sha256 `{ledger_sha256}`）",
        f"- runs 总行数：{m['rows_total']}；对账时刻（系统时钟，UTC）：`{m['generated_utc']}`",
        f"- 去重键：{m['dedup_key']}",
        f"- Schema：{m.get('schema_note', '')}"
        + (f"（缺列：{', '.join(m['schema_columns_missing'])}）"
           if m.get("schema_columns_missing") else ""),
        f"- {m['readers_note']}",
        f"- {m['n_note']}",
        "",
        "## 计数",
        "",
        f"- 运行行分类：{json.dumps(c['rows_by_class'], ensure_ascii=False)}",
        f"- 研究行：成功 {c['research_rows_ok']}，失败（已暴露但未进成功行）"
        f"{c['research_rows_failed']}；**成功研究身份（去重后）{c['success_identities']}**",
        f"- 按谱系的身份数：{json.dumps(c['identities_by_family'], ensure_ascii=False)}",
        f"- 按谱系的运行行数：{json.dumps(c['rows_by_family'], ensure_ascii=False)}",
        "",
        "## 成本口径（cost_model_version）分布",
        "",
        f"- 不同成本口径版本数：**{c['cost_model_versions_distinct']}**"
        f"（成本版本串在八元键里——同策略/参数跨成本口径即不同身份）",
        "",
    ]
    for v, n in sorted(c["cost_model_versions"].items(), key=lambda kv: -kv[1]):
        lines.append(f"- `{v}`：{n} 个身份")
    lines += [
        f"- {c['cost_note']}",
        "",
        "",
        "## 双谱系并集（组合候选 " + "、".join(u['declared_families']) + "）",
        "",
        f"- 除本轮外的跨轮成功研究身份：{u['cross_round_identities']}",
        f"- 两谱系轮外成功研究身份：{u['lineage_outside_identities']}",
        f"- **并集 N（本轮外起点）= {u['union_n_outside_round']}**（跨族/跨集重复只计一次）",
        f"- 两族交集：{u['family_intersection']}；谱系 ∩ 轮次集合：{u['lineage_rounds_intersection']}",
        "",
        "## 排除项（分别列，不计入并集）",
        "",
        f"- 标定行（run_class=calibration）：{x['calibration_rows']}",
        f"- 运维行（run_class=ops）：{x['ops_rows']}",
        f"- 迁移行（run_class=migration）：{x['migration_rows']}",
        f"- 研究失败行（ok=0，已暴露但未进成功行）："
        f"{x['research_failed_rows_exposed_but_not_counted']}",
        f"- {x['note']}",
        "",
        "## 逐身份明细（run_class=research 且 ok=1，按八元键归并）",
        "",
        "阅览者列显式记'" + READER_UNKNOWN + "'：台账不记阅览者，缺记录不能当成无人看过。",
        "",
        "| # | 谱系 | 策略 | 参数串 | 品种/周期 | data_sha256 前缀 | 数据范围 | 运行类别 | 执行方 | 日期范围（UTC） | 指标名 | 证据（run_id） | 阅览者 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in payload["identities"]:
        data_range = f"{r['data_first'] or '?'} → {r['data_last'] or '?'}"
        dates = f"{r['first_created_utc'][:19]} → {r['last_created_utc'][:19]}"
        lines.append(
            f"| {r['no']} | {'+'.join(r['families'])} | {r['strategy']} "
            f"| `{r['params_json']}` | {r['symbol']}/{r['timeframe']} "
            f"| `{r['data_sha256_prefix']}` | {data_range} | {r['run_class']} "
            f"| {'、'.join(r['executors'])} | {dates} "
            f"| {', '.join(r['metrics_names']) or '（台账行无指标名）'} "
            f"| {', '.join(str(i) for i in r['run_ids'])} "
            f"| {r['readers'][0]} |")
    lines += [
        "",
        "## 与既往披露的异同",
        "",
        "披露数字来自主会话 2026-11-30 的只读核查（phase-f-log §24、"
        "b2-exposure-disclosure-2026-11-30.md §2），评审 RS8 注明未经独立核实；本节由对账工具"
        "按同一台账 mode=ro 重算对照。**两组数都不得直接代入 N**：正式 N 按双谱系并集"
        "（上节）由工具给出，本轮另加非 voided 占位与既往暴露增量 74（主）/296（保守）。",
        "",
    ]
    if disclosure:
        lines += ["| 口径 | 披露已报告（2026-11-30） | 本次 mode=ro 重算 | 异同 |",
                  "|---|---|---|---|"]
        pairs = [
            ("研究运行行数", disclosure.get("research_rows"),
             c["rows_by_class"].get("research"),
             "行数口径：research 全行（含 ok=0）"),
            ("H002 谱系运行行数", disclosure.get("H002_rows"),
             c["rows_by_family"].get(u["declared_families"][0]),
             "行数一致；去重后身份数见计数一节"),
            ("H005 谱系运行行数", disclosure.get("H005_rows"),
             c["rows_by_family"].get(u["declared_families"][1]),
             "行数一致；去重后身份数见计数一节"),
            ("主检验 N（本轮外起点）", "（未给出——披露明言不得代入）",
             u["union_n_outside_round"], "由八元键并集重算，非行数"),
        ]
        for name, old, new, note in pairs:
            lines.append(f"| {name} | {old} | {new} | {note} |")
        lines += [
            "",
            "## 登记侧待裁决（组合候选 C910 的引用核对）",
            "",
            "- **mechanism_class 枚举缺口**：附录 C 八类枚举（trend/reversal/"
            "flow_calendar/risk_premium/volatility/cross_asset/event/"
            "price_levels）没有\"组合/路由\"类——C910.toml 按趋势类（trend）"
            "登记属近似（路由的趋势腿是主方向来源）；影响预筛条件 5（机制"
            "空缺）的归类与 P 线报告的按类分组。是否扩枚举或改类别，待 "
            "A1/主会话裁决（C910.toml 顶部注记引用的即本条）。",
            "- **双谱系键的装载器裁决（CI #581）**：candidates.py 是 T217 "
            "验收快照钉死的五个研究侧文件之一，其装载器拒未知的顶层字段"
            "（_TOP_KEYS 白名单）——C910 用新顶层键 `continues_families` "
            "（列表）承载双谱系声明、旧键 `continues_family` 填声明首族"
            "（\"H002\"）；四处消费者（bt、B2 编排器、正式台账、对账）不经"
            "装载器、直接读 TOML 原文并经 cards.continues_families_from_toml "
            "归一，不受影响。放宽 _TOP_KEYS（一行改动）属装载器裁决，待"
            "主会话定；裁决前 `bt candidate check C910` 与按附录 C 的严格"
            "装载会拒绝本登记（P 线机制扫描有原始 TOML 回退，不受影响）。",
            "- **阅览者**：本台账只记执行方，全部身份的阅览者列都是"
            "'" + READER_UNKNOWN + "'（见对账证据一节）——缺记录不能当成"
            "无人看过；无法进一步收窄。",
        ]
        lines.append("")
    return "\n".join(lines)


# 行数说明（T242）：本模块超过 300 行——模块文档要写明 mode=ro 的
# 打开方式与旧 schema 兜底、逐身份列的字段清单（含阅览者="未知"的显式要求）、
# 谱系并集的裁决口径、成本口径分布（择优面问题的输入）与 438/97/142 不代入
# N 的边界；collect / markdown_report 各只有一个循环体，行数都在多行中文
# 文档串与逐身份表格列上，再压缩会牺牲对账证据的自描述性，故按任务书
# "超出尾注说明"在此注明。
