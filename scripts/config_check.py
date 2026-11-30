"""scripts/config_check.py（T52/R9-I2；T224 扩成启动器的唯一配置来源）：Demo 配置校验入口。

demo_run.ps1 不再自己从策略 TOML 的文本里取值（T224 之前三处正则：magic 唯一性、
报价检查取 symbol、起运行器再取一次 magic——合法 TOML `magic = 902_501` 被读成
902，单引号的 `symbol = 'XAUUSD'` 读不到）。现在两种模式都先对每个配置调用这里，
查重、查价、角色参数、登记、就绪核对共用解析结果。原来只给 demo_run.ps1 -Mode
Demo 的手数判定用：不再用 Select-String 文本行匹配（注释、合法多行字符串、表作用域
里的同名行都能骗过它——R9-I2 反例：顶层 0.02 + created_utc 多行字符串里藏一行
volume_lots = 0.01 曾被放行），改为对每个配置调用与运行器**完全相同**的
mt5live.config.load（LiveConfig 真解析器，src 布局自插 sys.path，与全仓 scripts
惯例一致），把实际加载的 TOML 值以单行 JSON 交给 ps1 判定。

输出契约（单行 JSON、**ASCII-only**——Windows 管道在系统代码页下转
中文必 mojibake，错误一律用 error_code 表达，绝不透传异常消息文本）：

    {"ok": true, "volume_lots": 0.01, "has_risk_fraction": false, "error_code": null,
     "magic": 902501, "symbol": "XAUUSD", "timeframe": "M15"}
    {"ok": false, "volume_lots": null, "has_risk_fraction": null, "error_code": "toml_syntax",
     "magic": null, "symbol": null, "timeframe": null}

magic、symbol、timeframe（T224）是 LiveConfig 实际加载的值，和运行器、风控、
对账读到的是同一份；失败时是 null，键的集合不变。品种里有非 ASCII 字符时照
ensure_ascii 转义，输出仍是 ASCII-only。

error_code 取值：
    usage           命令行参数不是恰好一个配置路径
    not_found       配置文件不存在
    read_error      文件不可读（权限等 OSError）
    toml_syntax     不是合法 TOML（含非 UTF-8 字节）
    invalid_config  TOML 合法但 LiveConfig 校验拒绝（缺必填/未知键/类型/取值）
    internal        解析器自身故障（依赖缺失等）——调用方 fail-closed

退出码：0 = ok=true；2 = ok=false（ps1 侧同时看 JSON 与退出码，双保险）。

用法：
    python scripts/config_check.py data/demo-configs/DEMO-MA-XAUUSD-M15.toml
"""
from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def _result(ok: bool, volume_lots=None, has_risk_fraction=None,
            error_code: str | None = None, magic=None, symbol=None,
            timeframe=None) -> dict:
    return {"ok": ok, "volume_lots": volume_lots,
            "has_risk_fraction": has_risk_fraction, "error_code": error_code,
            "magic": magic, "symbol": symbol, "timeframe": timeframe}


def check(path: str) -> dict:
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return _result(False, error_code="not_found")
    except OSError:
        return _result(False, error_code="read_error")
    try:
        tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return _result(False, error_code="toml_syntax")
    try:
        from mt5live.config import load
        cfg = load(path)
    except ValueError:                        # LiveConfig fail-fast 校验
        return _result(False, error_code="invalid_config")
    except Exception:                         # 依赖/解析器自身故障
        return _result(False, error_code="internal")
    return _result(True, volume_lots=cfg.volume_lots,
                   has_risk_fraction=cfg.risk_fraction is not None,
                   magic=cfg.magic, symbol=cfg.symbol, timeframe=cfg.timeframe)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(json.dumps(_result(False, error_code="usage"),
                         ensure_ascii=True))
        return 2
    result = check(argv[1])
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
