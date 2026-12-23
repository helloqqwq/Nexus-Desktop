"""用量与计费插件：真实 usage 汇总、内置价格表与余额查询。

用量来自供应商在响应中回传的 usage（input / output / cache_read /
cache_write），不是本地字符估算。价格表为 2026-11-21 的官方公开价格，
随插件版本内置；厂商调价后以返回的 source 链接为准。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.core import providers

PRICE_VERSION = "2026-11-21"

VENDORS = {
    "mimo": "小米（中国）",
    "ark": "字节跳动 / 火山引擎（中国）",
    "deepseek": "深度求索（中国）",
    "siliconflow": "硅基流动（中国）",
    "kimi": "月之暗面 Moonshot AI（中国）",
    "glm": "智谱 AI（中国）",
    "minimax": "MiniMax（中国）",
    "qwen": "阿里巴巴 / 阿里云（中国）",
    "baseten": "Baseten（美国）",
    "openrouter": "OpenRouter（聚合）",
    "custom": "自定义接口",
}

BALANCE_SUPPORT = {
    "deepseek": "DeepSeek 余额接口",
    "kimi": "Kimi 余额接口",
    "siliconflow": "硅基流动用户信息接口",
    "minimax": "MiniMax Token Plan 余量接口（按量计费账户可能不适用）",
}


def _rates(input_price: float, cache_read: float, output_price: float,
           cache_write: float | None = None) -> dict:
    return {
        "input": float(input_price),
        "cache_read": float(cache_read),
        "cache_write": float(input_price if cache_write is None else cache_write),
        "output": float(output_price),
    }


def _tiers(*items: dict) -> dict:
    return {"tiers": list(items)}


def _tier(max_input: int, rates: dict, output_ge_200: bool | None = None) -> dict:
    item = {"max_input": int(max_input), "rates": rates}
    if output_ge_200 is not None:
        item["output_ge_200"] = bool(output_ge_200)
    return item


PRICING = {
    "mimo": {
        "currency": "CNY",
        "updated": "2026-11-18",
        "source": "https://mimo.mi.com/docs/pricing",
        "models": {
            "mimo-v2.6-pro": _rates(3.00, 0.025, 6.00),
            "mimo-v2.6-flash": _rates(1.00, 0.02, 2.00),
            "mimo-v2.6-pro-ultraspeed": _rates(30.00, 0.25, 60.00),
        },
    },
    "ark": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://docs.volcengine.com/docs/ark/model-pricing?lang=zh",
        "models": {
            "doubao-seed-evolving": _rates(6.00, 1.20, 30.00),
            "doubao-seed-2-1-pro": _rates(6.00, 1.20, 30.00),
            "doubao-seed-2-1-turbo": _rates(3.00, 0.60, 15.00),
            "doubao-seed-2-1-lite": _rates(0.80, 0.16, 2.70),
        },
    },
    "deepseek": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/",
        "peak_windows": {"weekdays": [0, 1, 2, 3, 4],
                         "hours": [[9, 12], [14, 18]]},
        "models": {
            "deepseek-flash": {
                "peak": _rates(2.00, 0.04, 8.00),
                "offpeak": _rates(1.00, 0.02, 4.00),
            },
            "deepseek-v4-pro": {
                "peak": _rates(9.00, 0.30, 27.00),
                "offpeak": _rates(4.50, 0.15, 13.50),
            },
        },
    },
    "siliconflow": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://www.siliconflow.cn/pricing",
        "peak_windows": {"weekdays": [0, 1, 2, 3, 4, 5, 6],
                         "hours": [[0, 2], [8, 24]]},
        "models": {
            "deepseek-ai/deepseek-v4.1-flash": {
                "peak": _rates(2.00, 0.04, 8.00),
                "offpeak": _rates(1.00, 0.02, 4.00),
            },
            "deepseek-ai/deepseek-v4-pro": _rates(12.00, 1.00, 24.00),
            "qwen/qwen3.8-27b": _rates(3.00, 0.00, 12.00),
            "zai-org/glm-5.3": _rates(8.00, 2.00, 28.00),
            "moonshotai/kimi-k2.6": _rates(6.50, 1.10, 27.00),
            "minimaxai/minimax-m2.5": _rates(2.10, 0.21, 8.40),
        },
    },
    "kimi": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://platform.kimi.com/docs/pricing/chat",
        "models": {
            "kimi-k3.1-pro": _rates(13.00, 1.30, 68.00),
            "kimi-k3.1-pro-highspeed": _rates(26.00, 1.30, 136.00),
            "kimi-k3": _rates(20.00, 2.00, 100.00),
        },
    },
    "glm": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://docs.bigmodel.cn/cn/guide/start/pricing",
        "models": {
            "glm-5.3": _rates(8.00, 2.00, 28.00),
            "glm-5.3-flash": _rates(0.80, 0.23, 2.80),
            "glm-5.3-flashx": _rates(2.00, 0.57, 7.00),
            "glm-4.7": _tiers(
                _tier(32768, _rates(2.00, 0.40, 8.00), False),
                _tier(32768, _rates(3.00, 0.60, 14.00), True),
                _tier(204800, _rates(4.00, 0.80, 16.00)),
            ),
            "glm-4.7-flashx": _rates(0.50, 0.10, 3.00),
        },
    },
    "minimax": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://platform.minimaxi.com/docs/guides/pricing-paygo",
        "models": {
            "minimax-m3": {
                "tiers": [
                    _tier(524288, _rates(2.10, 0.42, 8.40)),
                ],
                "fallback": _rates(4.20, 0.84, 16.80),
            },
            "minimax-m2.7": _rates(2.10, 0.42, 8.40, 2.625),
            "minimax-m2.7-highspeed": _rates(4.20, 0.42, 16.80, 2.625),
            "minimax-m2.5": _rates(2.10, 0.21, 8.40, 2.625),
        },
    },
    "qwen": {
        "currency": "CNY",
        "updated": "2026-11-21",
        "source": "https://docs.bailian.console.aliyun.com/zh/model-studio/model-pricing",
        "models": {
            "qwen3.8-max": _rates(12.00, 1.20, 36.00),
            "qwen3.8-flash": _rates(0.80, 0.10, 2.70),
            "qwen3.7-max": _rates(12.00, 1.20, 36.00),
            "qwen3.7-plus": {
                "tiers": [
                    _tier(262144, _rates(2.00, 0.20, 8.00)),
                ],
                "fallback": _rates(6.00, 0.60, 24.00),
            },
            "qwen3-coder-plus": _rates(6.00, 1.20, 24.00),
            "qwen-max": _rates(2.40, 0.24, 9.60),
            "deepseek-v4.1-flash-1017": _rates(2.00, 0.04, 8.00),
            "deepseek-v4.1-flash-1214": _rates(2.00, 0.04, 8.00),
        },
    },
    "baseten": {
        "currency": "USD",
        "updated": "2026-12-22",
        "source": "https://frontierharness.org/",
        "models": {
            "deepseek-ai/deepseek-v4.1-flash-1017": _rates(0.30, 0.007, 1.20),
        },
    },
    "openrouter": {
        "currency": "USD",
        "updated": "2026-12-22",
        "source": "https://openrouter.ai/deepseek/deepseek-v4.1-flash-1017",
        "models": {
            "deepseek/deepseek-v4.1-flash-1017": _rates(0.098, 0.00294, 0.294),
        },
    },
    "custom": {
        "currency": "CNY",
        "updated": PRICE_VERSION,
        "source": "",
        "models": {},
    },
}

MODEL_ALIASES = {
    "doubao-seed-2.1-pro": "doubao-seed-2-1-pro",
    "doubao-seed-2.1-turbo": "doubao-seed-2-1-turbo",
    "doubao-seed-2.1-lite": "doubao-seed-2-1-lite",
    "deepseek-v4.1-flash": "deepseek-flash",
    "minimax-m3.1": "minimax-m3",
}


def _currency_symbol(currency: str) -> str:
    return "$" if str(currency or "").upper() == "USD" else "¥"


def _model_key(model: str) -> str:
    raw = str(model or "").strip()
    key = raw.lower()
    return MODEL_ALIASES.get(key, key)


def _provider_meta(provider: str) -> dict:
    return providers.get(provider) or {}


def _provider_name(provider: str) -> str:
    return str(_provider_meta(provider).get("name") or provider or "未配置")


def _model_label(provider: str, model: str) -> str:
    label = providers.model_label(provider, model) if provider else ""
    return str(label or model or "未配置")


def _is_peak(provider: str, weekday: int, hour: int) -> bool:
    window = (PRICING.get(provider) or {}).get("peak_windows")
    if not window:
        return False
    if int(weekday) not in window.get("weekdays", []):
        return False
    return any(int(start) <= int(hour) < int(end)
               for start, end in window.get("hours", []))


def _now_peak(provider: str) -> bool:
    now = time.localtime()
    return _is_peak(provider, int(now.tm_wday), int(now.tm_hour))


def _custom_rates(config) -> tuple[dict | None, str]:
    currency = str(config.get("custom_currency", "CNY") or "CNY").upper()
    try:
        input_price = float(config.get("custom_input", 0) or 0)
        output_price = float(config.get("custom_output", 0) or 0)
        cache_read = float(config.get("custom_cache", 0) or 0)
    except (TypeError, ValueError):
        return None, currency
    if input_price <= 0 and output_price <= 0:
        return None, currency
    return _rates(input_price, cache_read, output_price), currency


def _select_rates(provider: str, model: str, group: dict,
                  custom: dict | None) -> dict | None:
    key = _model_key(model)
    if provider == "custom":
        return custom
    entry = ((PRICING.get(provider) or {}).get("models") or {}).get(key)
    if entry is None:
        for pid, table in PRICING.items():
            if pid == "custom":
                continue
            found = (table.get("models") or {}).get(key)
            if found is not None:
                entry = found
                provider = pid
                break
    if entry is None:
        return custom if provider == "custom" else None
    if "peak" in entry and "offpeak" in entry:
        peak = _is_peak(provider, int(group.get("weekday") or 0),
                        int(group.get("hour") or 0))
        return entry["peak"] if peak else entry["offpeak"]
    tiers = entry.get("tiers")
    if tiers:
        bucket = int(group.get("input_bucket") or 0)
        output_ge_200 = bool(group.get("output_ge_200"))
        for tier in tiers:
            max_input = int(tier.get("max_input") or 0)
            if max_input and bucket > max_input:
                continue
            if "output_ge_200" in tier and bool(tier["output_ge_200"]) != output_ge_200:
                continue
            return tier.get("rates")
        return entry.get("fallback") or (tiers[-1].get("rates") if tiers else None)
    if "input" in entry:
        return entry
    return None


def _cost_group(provider: str, model: str, group: dict,
                custom: dict | None) -> float | None:
    rates = _select_rates(provider, model, group, custom)
    if not isinstance(rates, dict):
        return None
    total = (float(group.get("input") or 0) * float(rates.get("input") or 0)
             + float(group.get("cache_read") or 0) * float(rates.get("cache_read") or 0)
             + float(group.get("cache_write") or 0) * float(rates.get("cache_write") or 0)
             + float(group.get("output") or 0) * float(rates.get("output") or 0))
    return total / 1_000_000.0


def _empty_tokens() -> dict:
    return {"input": 0, "output": 0, "cache_read": 0,
            "cache_write": 0, "total": 0}


def _add_tokens(bucket: dict, group: dict) -> None:
    for key in ("input", "output", "cache_read", "cache_write", "total"):
        bucket[key] = int(bucket.get(key) or 0) + int(group.get(key) or 0)


def _summarize(groups: list[dict], provider: str, model: str,
               custom: dict | None, currency: str) -> dict:
    tokens = _empty_tokens()
    cost = 0.0
    unknown_cost = 0
    estimated_tokens = 0
    estimated_cost = 0.0
    messages = 0
    for group in groups:
        _add_tokens(tokens, group)
        messages += int(group.get("messages") or 0)
        use_provider = str(group.get("provider") or provider)
        use_model = str(group.get("model") or model)
        estimated = not (group.get("provider") and group.get("model"))
        value = _cost_group(use_provider, use_model, group, custom)
        if value is None:
            unknown_cost += int(group.get("total") or 0)
            continue
        cost += value
        if estimated:
            estimated_tokens += int(group.get("total") or 0)
            estimated_cost += value
    return {
        "tokens": tokens,
        "cost": round(cost, 8),
        "currency": currency,
        "messages": messages,
        "unknown_cost_tokens": unknown_cost,
        "estimated_tokens": estimated_tokens,
        "estimated_cost": round(estimated_cost, 8),
    }


def _group_rows(groups: list[dict], provider: str, model: str,
                custom: dict | None) -> list[dict]:
    rows: dict[tuple, dict] = {}
    for group in groups:
        use_provider = str(group.get("provider") or provider)
        use_model = str(group.get("model") or model)
        estimated = not (group.get("provider") and group.get("model"))
        key = (use_provider, use_model, estimated)
        row = rows.get(key)
        if row is None:
            row = {
                "provider": use_provider,
                "provider_name": _provider_name(use_provider),
                "model": use_model,
                "model_label": _model_label(use_provider, use_model),
                "estimated": estimated,
                "input": 0, "output": 0, "cache_read": 0,
                "cache_write": 0, "total": 0,
                "messages": 0, "cost": 0.0, "unknown_cost": False,
            }
            rows[key] = row
        _add_tokens(row, group)
        row["messages"] += int(group.get("messages") or 0)
        value = _cost_group(use_provider, use_model, group, custom)
        if value is None:
            row["unknown_cost"] = True
        else:
            row["cost"] = round(float(row["cost"]) + value, 8)
    return sorted(rows.values(), key=lambda x: x["total"], reverse=True)


def _rates_text(rates: dict | None, currency: str, suffix: str = "") -> str:
    if not isinstance(rates, dict):
        return "未内置该模型价格"
    symbol = _currency_symbol(currency)
    return (f"输入 {symbol}{rates['input']:.2f} · "
            f"缓存命中 {symbol}{rates['cache_read']:.2f} · "
            f"缓存写入 {symbol}{rates['cache_write']:.2f} · "
            f"输出 {symbol}{rates['output']:.2f} / 百万 tokens{suffix}")


def _public_pricing(provider: str, model: str, custom: dict | None,
                    currency: str) -> dict:
    key = _model_key(model)
    entry = ((PRICING.get(provider) or {}).get("models") or {}).get(key)
    if provider == "custom":
        if not custom:
            return {"kind": "unknown", "text": "未设置自定义价格",
                    "current_peak": False}
        return {"kind": "custom", "text": _rates_text(custom, currency),
                "current_peak": False, "current": custom}
    if entry is None:
        return {"kind": "unknown", "text": "未内置该模型价格，费用显示为 —",
                "current_peak": False}
    if "peak" in entry and "offpeak" in entry:
        peak = _now_peak(provider)
        rates = entry["peak"] if peak else entry["offpeak"]
        return {
            "kind": "peak",
            "current_peak": peak,
            "current": rates,
            "peak": entry["peak"],
            "offpeak": entry["offpeak"],
            "peak_text": _rates_text(entry["peak"], currency, "（高峰）"),
            "offpeak_text": _rates_text(entry["offpeak"], currency, "（空闲）"),
            "text": _rates_text(rates, currency, "（当前高峰）" if peak else "（当前空闲）"),
        }
    tiers = entry.get("tiers")
    if tiers:
        selected = _select_rates(provider, model, {
            "weekday": time.localtime().tm_wday,
            "hour": time.localtime().tm_hour,
            "input_bucket": 32768, "output_ge_200": False,
        }, custom)
        return {
            "kind": "tiers",
            "current_peak": False,
            "current": selected,
            "tiers": [dict(item, text=_rates_text(item.get("rates"), currency))
                      for item in tiers],
            "text": _rates_text(selected, currency) + "（阶梯价）",
        }
    if "input" in entry:
        return {"kind": "flat", "current_peak": False, "current": entry,
                "text": _rates_text(entry, currency)}
    return {"kind": "unknown", "text": "未内置该模型价格", "current_peak": False}


def _http_json(url: str, key: str, timeout: float = 8.0) -> dict:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "Nexus-Usage/1.0",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(1024 * 1024)
    data = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    return data if isinstance(data, dict) else {"data": data}


def _prune(value, depth: int = 0):
    if depth > 2:
        return None
    if isinstance(value, dict):
        out = {}
        for key, item in list(value.items())[:20]:
            if isinstance(item, (dict, list)):
                if depth < 2:
                    out[str(key)] = _prune(item, depth + 1)
            elif isinstance(item, (str, int, float, bool)) or item is None:
                out[str(key)] = item
        return out
    if isinstance(value, list):
        return [_prune(item, depth + 1) for item in value[:10]]
    return value


def _balance(provider: str, config) -> dict:
    name = _provider_name(provider)
    if provider not in BALANCE_SUPPORT:
        return {
            "ok": True, "supported": False, "provider": provider,
            "provider_name": name,
            "note": "该厂商未提供可用模型 API Key 直接查询的公开余额接口，请到控制台查看。",
        }
    key = config.provider_key(provider)
    if not key:
        return {"ok": False, "supported": True, "provider": provider,
                "provider_name": name, "error": f"未配置 {name} 的 API Key"}
    try:
        if provider == "deepseek":
            url = "https://api.deepseek.com/user/balance"
            data = _http_json(url, key)
            infos = []
            for item in data.get("balance_infos") or []:
                if not isinstance(item, dict):
                    continue
                infos.append({
                    "currency": str(item.get("currency") or "CNY"),
                    "total": float(item.get("total_balance") or 0),
                    "granted": float(item.get("granted_balance") or 0),
                    "topped_up": float(item.get("topped_up_balance") or 0),
                })
            primary = next((x for x in infos if x["currency"] == "CNY"),
                           infos[0] if infos else None)
            return {
                "ok": True, "supported": True, "provider": provider,
                "provider_name": name, "endpoint": url,
                "currency": primary["currency"] if primary else "CNY",
                "available": primary["total"] if primary else 0.0,
                "details": infos,
                "is_available": bool(data.get("is_available")),
            }
        if provider == "kimi":
            url = "https://api.moonshot.cn/v1/users/me/balance"
            data = _http_json(url, key)
            body = data.get("data") if isinstance(data.get("data"), dict) else {}
            return {
                "ok": True, "supported": True, "provider": provider,
                "provider_name": name, "endpoint": url, "currency": "CNY",
                "available": float(body.get("available_balance") or 0),
                "details": {
                    "available_balance": body.get("available_balance"),
                    "voucher_balance": body.get("voucher_balance"),
                    "cash_balance": body.get("cash_balance"),
                },
            }
        if provider == "siliconflow":
            url = "https://api.siliconflow.cn/v1/user/info"
            data = _http_json(url, key)
            body = data.get("data") if isinstance(data.get("data"), dict) else data
            available = body.get("balance")
            if available is None:
                available = body.get("chargeBalance")
            if available is None:
                available = body.get("totalBalance")
            return {
                "ok": True, "supported": True, "provider": provider,
                "provider_name": name, "endpoint": url, "currency": "CNY",
                "available": float(available or 0),
                "details": {
                    "balance": body.get("balance"),
                    "charge_balance": body.get("chargeBalance"),
                    "total_balance": body.get("totalBalance"),
                    "status": body.get("status"),
                },
            }
        url = "https://www.minimaxi.com/v1/token_plan/remains"
        data = _http_json(url, key)
        return {
            "ok": True, "supported": True, "provider": provider,
            "provider_name": name, "endpoint": url, "currency": "CNY",
            "available": None, "token_plan": True,
            "details": _prune(data),
            "note": "返回的是 Token Plan 套餐余量；按量计费账户可能不适用。",
        }
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(2048).decode("utf-8", errors="replace")
        except Exception:
            pass
        return {
            "ok": False, "supported": True, "provider": provider,
            "provider_name": name, "error": f"HTTP {exc.code}",
            "detail": body[:500],
            "hint": "检查 Key 是否属于该厂商、是否有余额查询权限。",
        }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            "ok": False, "supported": True, "provider": provider,
            "provider_name": name, "error": f"网络请求失败：{exc}",
            "hint": "检查网络、代理或厂商接口地址。",
        }
    except (ValueError, json.JSONDecodeError) as exc:
        return {
            "ok": False, "supported": True, "provider": provider,
            "provider_name": name, "error": f"返回内容无法解析：{exc}",
        }


def setup(ctx) -> None:
    config = ctx.core.get("config")
    store = ctx.core.get("store")
    plugin_config = ctx.core.config
    if config is None or store is None:
        raise RuntimeError("用量插件需要 config 与 store 服务")

    def usage_report(args: dict) -> dict:
        provider = str(config.active_provider() or "")
        model = str(config.active_model() or "")
        custom, custom_currency = _custom_rates(plugin_config)
        summary = store.usage_summary()
        groups = summary.get("groups") or []
        session_id = int((args or {}).get("session_id") or 0)
        if not session_id:
            latest = store.list_sessions(1)
            session_id = int(latest[0]["id"]) if latest else 0
        session_groups = [g for g in groups if int(g.get("session_id") or 0) == session_id]
        today = time.strftime("%Y-%m-%d")
        today_groups = [g for g in groups if g.get("day") == today]
        currency = (PRICING.get(provider) or {}).get("currency") or "CNY"
        if provider == "custom" and custom:
            currency = custom_currency
        meta = _provider_meta(provider)
        price_meta = PRICING.get(provider) or {}
        pricing = _public_pricing(provider, model, custom, currency)
        return {
            "ok": True,
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "current": {
                "provider": provider,
                "provider_name": _provider_name(provider),
                "vendor": VENDORS.get(provider, ""),
                "model": model,
                "model_label": _model_label(provider, model),
                "base_url": config.provider_base_url(provider),
                "currency": currency,
                "currency_symbol": _currency_symbol(currency),
                "peak": _now_peak(provider),
                "rates": pricing,
                "rates_text": pricing["text"],
                "pricing_updated": price_meta.get("updated") or PRICE_VERSION,
                "pricing_source": price_meta.get("source") or "",
                "balance_supported": provider in BALANCE_SUPPORT,
                "custom": provider == "custom",
                "custom_currency": custom_currency,
                "docs_url": str(meta.get("docs_url") or ""),
            },
            "session": dict(_summarize(session_groups, provider, model,
                                       custom, currency),
                            session_id=session_id),
            "today": dict(_summarize(today_groups, provider, model,
                                     custom, currency), day=today),
            "overall": _summarize(groups, provider, model, custom, currency),
            "models": _group_rows(groups, provider, model, custom)[:12],
            "meta": {
                "scanned": int(summary.get("scanned") or 0),
                "truncated": False,
                "first_at": str(summary.get("first_at") or ""),
                "last_at": str(summary.get("last_at") or ""),
                "price_version": PRICE_VERSION,
                "limit": None,
            },
        }

    def provider_balance(args: dict) -> dict:
        provider = str((args or {}).get("provider") or config.active_provider() or "")
        return _balance(provider, config)

    def usage_command(args: dict) -> dict:
        report = usage_report({})
        current = report.get("current") or {}
        session = report.get("session") or {}
        today = report.get("today") or {}
        overall = report.get("overall") or {}

        def line(label: str, item: dict) -> str:
            tokens = item.get("tokens") or {}
            return (f"{label}：{tokens.get('total', 0):,} tokens · "
                    f"{_currency_symbol(item.get('currency') or 'CNY')}"
                    f"{float(item.get('cost') or 0):.6f}")

        lines = [
            f"{current.get('provider_name') or '未配置'} / "
            f"{current.get('model_label') or current.get('model') or '未配置'}",
            line("当前会话", session),
            line("今日", today),
            line("全部", overall),
            f"价格表：{current.get('pricing_updated') or PRICE_VERSION}",
        ]
        if overall.get("estimated_tokens"):
            lines.append(f"其中 {overall['estimated_tokens']:,} tokens 为历史未标注模型，按当前模型估算")
        if overall.get("unknown_cost_tokens"):
            lines.append(f"其中 {overall['unknown_cost_tokens']:,} tokens 无内置价格，未计入费用")
        lines.append("余额：打开 设置 → 插件 → 用量与计费 → 打开面板 查询")
        return {"ok": True, "output": "\n".join(lines)}

    ctx.tool(
        "usage_report",
        "统计真实 Token 用量：当前会话、今日与全部，按内置最新价格估算费用，"
        "并返回当前厂商、模型、供应商归属与价格版本。",
        {"type": "object", "properties": {
            "session_id": {"type": "integer",
                           "description": "可选；默认统计最近更新的会话"},
        }},
        usage_report,
        read_only=True,
        tag="usage",
    )
    ctx.tool(
        "provider_balance",
        "查询当前厂商账户余额。支持 DeepSeek、Kimi、硅基流动与 MiniMax "
        "Token Plan；其他厂商会明确说明不支持。只读，不会返回 API Key。",
        {"type": "object", "properties": {
            "provider": {"type": "string",
                         "description": "可选；默认当前厂商"},
        }},
        provider_balance,
        read_only=True,
        tag="usage",
        timeout=20,
    )
    ctx.command(
        "usage",
        "查看当前 Token 用量与估算费用（不经过模型）",
        {"type": "object", "properties": {}},
        usage_command,
    )
