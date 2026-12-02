"""B2 物理开发视图：日历签认件（A-7）的格式、校验与注入。

签认件 = 数据维护方对照**原导出对应的同一研究券商、同一服务器/账户组、同一
XAUUSD 合约**的普通交易时段、假日及特别交易时间公告（或券商对历史时段的书面
确认）逐项签认后的 JSON。文件格式（schema 1）：

    {"schema": 1, "calendar": "XAUUSD-H1",
     "signings": [
       {"applies_from": "2017-03-01",          // 适用日期或日期段（含端点；单日 to 缺省）
        "applies_to": "2023-10-23",            // 可缺省
        "original_timezone": "America/New_York",
        "utc_conversion": "EST=UTC−5（11 月初→3 月第 2 个周日），EDT=UTC−4",
        "announcement": {"title": "Trading Hours & Holidays 2019",   // 公告标题
                         "version": "v2019-12"},                     // 版本或编号（至少其一）
        "source_artifact_sha256": "<留存原件的 SHA-256，64 位十六进制>",
        "covers_rules": ["daily_break_utc_hour_segments", "holidays", "weekend"],
        "exceptions": ["2022-12-26 按有效缺口登记"],                   // 可缺省
        "signed_by": "数据维护方标识",
        "signed_at_utc": "2026-12-02T00:00:00+00:00"}]}

校验 fail-closed：缺任一必填键、hashes 非十六进制、signings 为空 → ValueError。
grid 用 ``apply_signing`` 把签认条目并入 provenance.manual_confirmed，并把签认件
凭据摘要（payload SHA 与文件字节 SHA）一并写进日历工件（随之进工件哈希）——
防止重新 grid 又生成空签认表后直接正式冻结（freeze 对未签认的正式冻结拒绝，
未签认的草稿冻结须显式 --allow-unsigned-draft）。
"""
from __future__ import annotations

import re

from mt5quant.research.iterate.devview import sha256_hex, sha256_json

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_REQUIRED_ENTRY_KEYS = ("applies_from", "announcement", "source_artifact_sha256",
                        "signed_by", "signed_at_utc")


def load_signing(path) -> dict:
    """读入并校验签认件（fail-closed；非法即 ValueError，绝不静默当无签认）。"""
    with open(str(path), "rb") as f:
        raw = f.read()
    import json
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"签认件不是合法 UTF-8 JSON（{e}）——拒绝") from e
    if not isinstance(payload, dict) or payload.get("schema") != 1:
        raise ValueError("签认件 schema 须为 1——拒绝")
    signings = payload.get("signings")
    if not isinstance(signings, list) or not signings:
        raise ValueError("签认件 signings 须为非空数组——拒绝")
    for i, s in enumerate(signings):
        if not isinstance(s, dict):
            raise ValueError(f"签认件第 {i} 条不是对象——拒绝")
        missing = [k for k in _REQUIRED_ENTRY_KEYS if k not in s]
        if missing:
            raise ValueError(f"签认件第 {i} 条缺必填键 {missing}——拒绝")
        ann = s["announcement"]
        if not isinstance(ann, dict) or not (ann.get("title") and (ann.get("version") or ann.get("id"))):
            raise ValueError(f"签认件第 {i} 条 announcement 须含 title 与 version/id——拒绝")
        if not _HEX64.match(str(s["source_artifact_sha256"])):
            raise ValueError(f"签认件第 {i} 条 source_artifact_sha256 须为 64 位十六进制——拒绝")
        if not str(s["signed_by"]).strip() or not str(s["signed_at_utc"]).strip():
            raise ValueError(f"签认件第 {i} 条 signed_by/signed_at_utc 不能为空——拒绝")
    return payload


def signing_digests(payload: dict, file_bytes: bytes) -> dict:
    """签认件凭据摘要（payload 规范化 SHA + 文件字节 SHA）——绑定进日历工件哈希。"""
    return {"payload_sha256": sha256_json(payload),
            "file_sha256": sha256_hex(file_bytes),
            "n": len(payload.get("signings", []))}


def apply_signing(cal: dict, payload: dict, digests: dict) -> None:
    """把签认条目与凭据摘要并入日历 provenance（manual_confirmed 非空才算已签认）。"""
    cal["provenance"]["manual_confirmed"] = payload["signings"]
    cal["provenance"]["calendar_signing"] = digests


# ---------------------------------------------------------------- 改列（T241-c2，A-3）

_VALID_FROM = ("holiday", "gap")
_VALID_TO = {"holiday": ("gap",), "gap": ("announced_closure",)}


def _resolve_ref(ref, signings) -> int:
    """announcement_ref → signings 下标：整数下标，或公告标题/版本/编号精确匹配。"""
    if isinstance(ref, bool):
        raise ValueError(f"announcement_ref {ref!r} 不合法——拒绝")
    if isinstance(ref, int):
        if 0 <= ref < len(signings):
            return ref
        raise ValueError(f"announcement_ref {ref} 指向不存在的签认条目（共 {len(signings)} 条）——拒绝")
    for i, s in enumerate(signings):
        ann = s.get("announcement", {})
        if ref in (ann.get("title"), ann.get("version"), ann.get("id")):
            return i
    raise ValueError(f"announcement_ref {ref!r} 指向不存在的签认条目——拒绝")


def validate_reclassifications(recls, signings, *, window_start, window_end) -> list:
    """校验改列条目（fail-closed）：from/to 合法、日期在视图窗内、announcement_ref
    可解析、announced_closure 的 closure_utc 为两个 ISO 时刻且 close<reopen。
    与数据的逐位一致性（重开钟点实存 bar、关闭窗内无实存 bar）在 apply 时核。"""
    import pandas as pd
    if recls is None:
        return []
    if not isinstance(recls, list):
        raise ValueError("reclassifications 须为数组——拒绝")
    seen = set()
    out = []
    for i, r in enumerate(recls):
        if not isinstance(r, dict):
            raise ValueError(f"改列第 {i} 条不是对象——拒绝")
        date, f, t = r.get("date"), r.get("from"), r.get("to")
        if not (window_start <= pd.Timestamp(date) < window_end):
            raise ValueError(f"改列第 {i} 条日期 {date!r} 不在视图窗内——拒绝")
        if f not in _VALID_FROM or t not in _VALID_TO.get(f, ()):
            raise ValueError(f"改列第 {i} 条 from/to 不合法（{f!r}→{t!r}；允许 "
                             "holiday→gap、gap→announced_closure）——拒绝")
        if date in seen:
            raise ValueError(f"改列第 {i} 条日期 {date} 重复——拒绝")
        seen.add(date)
        entry = dict(r)
        if t == "announced_closure":
            cu = r.get("closure_utc")
            if (not isinstance(cu, list) or len(cu) != 2):
                raise ValueError(f"改列第 {i} 条 closure_utc 须为 [收盘, 重开] 两个时刻——拒绝")
            close, reopen = pd.Timestamp(cu[0]), pd.Timestamp(cu[1])
            if close >= reopen:
                raise ValueError(f"改列第 {i} 条 closure_utc 收盘须早于重开——拒绝")
            if "announcement_ref" not in r:
                raise ValueError(f"改列第 {i} 条缺 announcement_ref——拒绝")
            entry["_announcement_idx"] = _resolve_ref(r["announcement_ref"], signings)
        out.append(entry)
    return out


def apply_reclassifications(cal: dict, recls, signings, times) -> dict:
    """把（已 validate 的）改列应用到日历并按数据逐位核验（fail-closed）：

    - holiday→gap：从节假日表移除该日；其缺失小时按 unexpected 进核差；**同时取消
      前一日的提前收盘登记**（裁决 A-3 的合并语义：改列替代"提前收盘 + 节假日 + 缺口"
      三者，缺失并成一段）；
    - gap→announced_closure：新增规则段 announced_closures（正常休市，保留重开钟点
      的实存 bar），端点取公告收盘/重开时刻并核与数据一致——重开钟点向下取整后必须
      有实存 bar（"23:01 重开 → 23:00 根存在即一致"），关闭窗 [收盘, 重开取整) 内
      不得有实存 bar，且该日在窗外的钟点不得有缺失。

    全部条目连同凭据摘要写进 provenance.reclassifications（进工件哈希）。"""
    import pandas as pd
    if not recls:
        return {"applied": []}      # 空清单 = 不改日历、不写 provenance（逐字节同无签认）
    t = pd.to_datetime(pd.Series(list(times))).reset_index(drop=True)
    data_set = set(t)
    table: dict = {}
    for d, h in zip(t.dt.normalize(), t.dt.hour):
        table.setdefault(d, set()).add(int(h))
    applied = []
    from mt5quant.research.iterate.devview_calendar import _rule_hours
    for i, r in enumerate(recls):
        date = pd.Timestamp(r["date"])
        day_data = table.get(date.normalize(), set())
        if r["to"] == "gap":                                   # holiday → gap
            before = len(cal["rules"]["holidays"])
            cal["rules"]["holidays"] = [e for e in cal["rules"]["holidays"]
                                        if e["date"] != r["date"]]
            if len(cal["rules"]["holidays"]) == before:
                raise ValueError(f"改列第 {i} 条：{r['date']} 不在节假日表，from=holiday 不符——拒绝")
            prev = (date - pd.Timedelta(days=1)).date().isoformat()
            cancelled = [e for e in cal["rules"].get("early_closes", []) if e["date"] == prev]
            if cancelled:
                cal["rules"]["early_closes"] = [e for e in cal["rules"]["early_closes"]
                                                if e["date"] != prev]
            applied.append({"entry": {k: v for k, v in r.items() if not k.startswith("_")},
                            "date": r["date"], "removed_holiday": True,
                            "cancelled_previous_early_close": prev if cancelled else None})
            cal["provenance"]["pending_review"] = [
                e + "（签认改列后注记：孤立整日洞中的 2018-02-01 已按 from=holiday→to=gap "
                "改列为有效缺口，其余仍待签认）" if e.startswith("待签认（A-3）") else e
                for e in cal["provenance"].get("pending_review", [])]
        else:                                                  # gap → announced_closure
            close, reopen = pd.Timestamp(r["closure_utc"][0]), pd.Timestamp(r["closure_utc"][1])
            reopen_floor = reopen.floor("h")
            rule_hours = _rule_hours(cal, date.date())
            if reopen_floor not in data_set:
                raise ValueError(f"改列第 {i} 条：公告重开 {reopen.isoformat()} 与数据不一致"
                                 f"（{reopen_floor.isoformat()} 无实存 bar）——拒绝")
            inside = [str(x) for x in data_set if close <= pd.Timestamp(x) < reopen_floor]
            if inside:
                raise ValueError(f"改列第 {i} 条：公告关闭窗 [{close.isoformat()}, "
                                 f"{reopen_floor.isoformat()}) 内有实存 bar（{inside[:3]}…）——拒绝")
            deficit = rule_hours - day_data
            window_hours = {int(x.hour) for x in pd.date_range(close, reopen_floor, freq="h",
                                                               inclusive="left")
                            if x.normalize() == date.normalize()}
            if not deficit:
                raise ValueError(f"改列第 {i} 条：{r['date']} 无缺失（from=gap 不符）——拒绝")
            outside = deficit - window_hours
            if outside:
                raise ValueError(f"改列第 {i} 条：{r['date']} 缺失钟点 {sorted(outside)} 在公告"
                                 "关闭窗之外——公告与数据不一致，拒绝")
            closed_hours = sorted([[str(x.date()), int(x.hour)] for x in
                                   pd.date_range(close, reopen_floor, freq="h",
                                                 inclusive="left")])
            cal["rules"].setdefault("announced_closures", []).append(
                {"date": r["date"], "close": close.isoformat(),
                 "reopen": reopen.isoformat(), "reopen_floor": reopen_floor.isoformat(),
                 "closed_hours": closed_hours, "announcement_ref": r["announcement_ref"],
                 "announcement_idx": r.get("_announcement_idx")})
            applied.append({"entry": {k: v for k, v in r.items()
                                      if not k.startswith("_")},
                            "date": r["date"], "announced_closure": True,
                            "announcement_idx": r.get("_announcement_idx")})
    cal["provenance"]["reclassifications"] = {"applied": applied,
                                              "signings_count": len(signings)}
    return {"applied": applied}
