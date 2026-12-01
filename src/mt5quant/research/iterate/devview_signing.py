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
