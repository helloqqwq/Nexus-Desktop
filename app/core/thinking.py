"""思考等级：按各厂商官方文档提供的真实可填值统一建模。

每个厂商 / 模型只暴露文档支持的思考等级；发送给接口的字段也按厂商文档
分别组装（thinking / reasoning_effort / enable_thinking / thinking_budget /
Anthropic output_config.effort）。
"""
from __future__ import annotations

import re

LEVELS_ALL = ("off", "minimal", "low", "medium", "high", "xhigh", "max", "on")
_RANK = {name: index for index, name in enumerate(LEVELS_ALL)}

# 硅基流动文档：thinking_budget 为整数，范围 128..32768。
SILICONFLOW_BUDGETS = {"low": 1024, "medium": 4096, "high": 16384, "max": 32768}

_TOKEN_ALIASES = {
    "disabled": "off",
    "none": "off",
    "false": "off",
    "0": "off",
    "enabled": "on",
    "true": "on",
    "1": "on",
    "ultra": "max",
}


def _norm_model(model: str | None) -> str:
    return str(model or "").strip().lower()


def _is_deepseek_v4(model: str | None) -> bool:
    """DeepSeek V4 / V4.1 系列（含各厂商的日期快照与带前缀模型 id）。"""
    return "deepseek-v4" in _norm_model(model)


def _qwen_family(model: str) -> str:
    m = _norm_model(model)
    compact = re.sub(r"[^a-z0-9.]", "", m)
    if "qwen4" in compact or re.search(r"qwen-?4(?!\.)", m):
        return "qwen4"
    if "qwen3.8" in compact or "qwen-3.8" in m:
        return "qwen38"
    return "qwen_other"


def capabilities(provider: str, model: str = "", kind: str = "openai") -> dict:
    """返回该厂商 / 模型文档允许的思考等级与默认值。"""
    p = str(provider or "").strip().lower()
    m = _norm_model(model)
    k = str(kind or "openai").strip().lower()

    if p == "deepseek":
        # 文档有效值：low / high / max（另有别名映射）。
        return {"levels": ["off", "low", "high", "max"], "default": "high"}
    if p == "ark":
        if _is_deepseek_v4(m):
            # 方舟 Chat API 对 DeepSeek V4.1 Flash 快照支持 none / low / high / max。
            return {"levels": ["off", "low", "high", "max"], "default": "high"}
        return {
            "levels": ["off", "minimal", "low", "medium", "high", "xhigh", "max"],
            "default": "high",
        }
    if p == "glm":
        if "glm-4.7" in m:
            # 4.7 固定开启思考，没有强度参数。
            return {"levels": ["on"], "default": "on"}
        if "glm-5.2" in m:
            return {
                "levels": ["off", "minimal", "low", "medium", "high", "xhigh", "max"],
                "default": "max",
            }
        # GLM-5.4 / 5.3 系列（以及未知型号兜底）：强制思考，仅 low / high / max。
        return {"levels": ["low", "high", "max"], "default": "max"}
    if p == "kimi":
        if "k3" in m:
            # K3 系列始终思考，且不发送 thinking 字段，仅 reasoning_effort。
            return {"levels": ["low", "high", "max"], "default": "max"}
        return {"levels": ["off", "on"], "default": "on"}
    if p == "minimax":
        if "m3.1" in m or "m4" in m or "highspeed" in m:
            return {
                "levels": ["low", "medium", "high", "xhigh", "max"],
                "default": "max",
            }
        if "m3" in m:
            return {"levels": ["off", "on"], "default": "on"}
        return {
            "levels": ["low", "medium", "high", "xhigh", "max"],
            "default": "max",
        }
    if p == "mimo":
        return {"levels": ["off", "on"], "default": "on"}
    if p == "qwen":
        if _is_deepseek_v4(m):
            # 百炼 DeepSeek V4.1 Flash 支持 low / high / max，默认 high。
            return {"levels": ["off", "low", "high", "max"], "default": "high"}
        family = _qwen_family(model)
        if family == "qwen4":
            return {"levels": ["off", "low", "high", "xhigh"], "default": "high"}
        if family == "qwen38":
            return {"levels": ["off", "low", "medium", "xhigh"], "default": "xhigh"}
        return {"levels": ["off", "on"], "default": "on"}
    if p == "siliconflow":
        if _is_deepseek_v4(m):
            return {"levels": ["high", "max"], "default": "high"}
        return {"levels": ["low", "medium", "high", "max"], "default": "high"}
    if p == "baseten":
        return {"levels": ["off", "low", "high", "max"], "default": "high"}
    if p == "openrouter":
        if _is_deepseek_v4(m):
            return {"levels": ["off", "low", "high", "max"], "default": "high"}
        return {"levels": ["off", "low", "medium", "high", "xhigh", "max"], "default": "high"}
    # 自定义厂商与未知厂商：按协议类型给出通用档位。
    if k == "anthropic":
        return {"levels": ["off", "low", "medium", "high", "max"], "default": "high"}
    return {"levels": ["off", "low", "medium", "high", "max"], "default": "high"}


def _nearest(levels: list[str], token: str) -> str:
    """把 token 归一到最近的合法档位；距离相同时低档位偏上、高档位偏下。"""
    rank = _RANK.get(token)
    if rank is None:
        return levels[0]
    best = levels[0]
    best_dist = abs(_RANK.get(best, rank) - rank)
    for name in levels[1:]:
        dist = abs(_RANK.get(name, rank) - rank)
        if dist < best_dist:
            best, best_dist = name, dist
        elif dist == best_dist:
            # medium 及以下向上取，xhigh 及以上向下取，避免放大或缩小过度。
            if token in ("minimal", "low", "medium") and _RANK.get(name, 0) > _RANK.get(best, 0):
                best = name
    return best


def normalize(provider: str, model: str = "", kind: str = "openai", level: str | None = None) -> str:
    """把任意输入值映射成该厂商 / 模型文档支持的合法思考等级。"""
    caps = capabilities(provider, model, kind)
    levels = caps["levels"]
    default = caps["default"]
    raw = str(level or "").strip().lower()
    if raw in ("", "auto", "default"):
        return default
    raw = _TOKEN_ALIASES.get(raw, raw)
    if raw in levels:
        return raw
    if raw == "off":
        return "off" if "off" in levels else levels[0]
    if raw == "on":
        return "on" if "on" in levels else default
    # 二元档位（off / on）把任何非关闭强度都视为开启。
    if "on" in levels:
        return "on" if raw != "off" else "off"
    p = str(provider or "").strip().lower()
    # DeepSeek 文档明确给出的别名：minimal→low、medium→high、xhigh→high、ultra→max。
    if p == "deepseek":
        alias = {"minimal": "low", "medium": "high", "xhigh": "high", "ultra": "max"}
        raw = alias.get(raw, raw)
        if raw in levels:
            return raw
    return _nearest(levels, raw)


def fastest_level(provider: str, model: str = "", kind: str = "openai") -> str:
    """最低延迟档位：支持关闭就关闭，否则取该厂商可用的最低档。"""
    levels = capabilities(provider, model, kind)["levels"]
    return "off" if "off" in levels else levels[0]


def current_level(config, provider: str | None = None, model: str | None = None,
                  kind: str | None = None) -> str:
    """读取配置并归一到目标模型可用的思考等级。"""
    pid = provider or config.active_provider()
    mid = model if model is not None else config.active_model()
    k = kind or config.provider_kind(pid)
    caps = capabilities(pid, mid, k)
    thinking = str(config.get("llm.thinking") or "auto").strip().lower()
    effort = str(config.get("llm.reasoning_effort") or "").strip().lower()
    if thinking == "disabled":
        effort = "off"
    elif effort in ("", "auto", "default"):
        effort = caps["default"]
    return normalize(pid, mid, k, effort)


def sync_config(config, provider: str | None = None, model: str | None = None,
                kind: str | None = None) -> str:
    """把配置里的思考等级归一并同步旧版 thinking 开关（off→disabled，其余→enabled）。"""
    pid = provider or config.active_provider()
    mid = model if model is not None else config.active_model()
    k = kind or config.provider_kind(pid)
    level = current_level(config, pid, mid, k)
    config.set("llm.reasoning_effort", level)
    config.set("llm.thinking", "disabled" if level == "off" else "enabled")
    return level


def build_params(provider: str, model: str = "", kind: str = "openai",
                 level: str | None = None) -> dict:
    """按厂商文档组装请求体里的思考相关字段。"""
    p = str(provider or "").strip().lower()
    m = _norm_model(model)
    k = str(kind or "openai").strip().lower()
    lvl = normalize(p, model, k, level)

    if p == "deepseek":
        if lvl == "off":
            return {"thinking": {"type": "disabled"}}
        return {"thinking": {"type": "enabled"}, "reasoning_effort": lvl}
    if p == "ark":
        if _is_deepseek_v4(m):
            # 方舟 Chat API 用 reasoning_effort 调节思考长度，none 表示关闭。
            return {"reasoning_effort": "none" if lvl == "off" else lvl}
        if lvl == "off":
            return {"thinking": {"type": "disabled"}}
        return {"thinking": {"type": "enabled"}, "reasoning_effort": lvl}
    if p == "glm":
        if lvl == "off":
            return {"thinking": {"type": "disabled"}}
        if "glm-4.7" in m:
            # 4.7 只能开启思考，没有强度参数。
            return {"thinking": {"type": "enabled"}}
        return {"thinking": {"type": "enabled"}, "reasoning_effort": lvl}
    if p == "kimi":
        if "k3" in m:
            # K3 始终思考，不接受 thinking 字段。
            return {"reasoning_effort": lvl}
        if lvl == "off":
            return {"thinking": {"type": "disabled"}}
        return {"thinking": {"type": "enabled"}}
    if p == "minimax":
        adaptive = ("m4" in m) or ("m3.1" in m) or ("highspeed" in m)
        if not adaptive and "m3" in m:
            # M3 只支持开关；开启时走 adaptive，不接受 reasoning_effort。
            if lvl == "off":
                return {"thinking": {"type": "disabled"}}
            return {"thinking": {"type": "adaptive"}}
        return {"thinking": {"type": "adaptive"}, "reasoning_effort": lvl}
    if p == "mimo":
        if lvl == "off":
            return {"thinking": {"type": "disabled"}}
        return {"thinking": {"type": "enabled"}}
    if p == "qwen":
        if _is_deepseek_v4(m):
            if lvl == "off":
                return {"enable_thinking": False}
            return {"enable_thinking": True, "reasoning_effort": lvl}
        family = _qwen_family(model)
        if family in ("qwen4", "qwen38"):
            if lvl == "off":
                return {"enable_thinking": False}
            return {"enable_thinking": True, "reasoning_effort": lvl}
        if lvl == "off":
            return {"enable_thinking": False}
        return {"enable_thinking": True}
    if p == "siliconflow":
        if _is_deepseek_v4(m):
            return {"reasoning_effort": lvl}
        return {"thinking_budget": SILICONFLOW_BUDGETS.get(lvl, 16384)}
    if p == "baseten":
        return {"reasoning_effort": "none" if lvl == "off" else lvl}
    if p == "openrouter":
        return {"reasoning": {"effort": "none" if lvl == "off" else lvl}}
    # 自定义 / 未知厂商：按协议类型组装。
    if k == "anthropic":
        if lvl == "off":
            return {"thinking": {"type": "disabled"}}
        return {"thinking": {"type": "adaptive"}, "output_config": {"effort": lvl}}
    if lvl == "off":
        return {"thinking": {"type": "disabled"}}
    return {"thinking": {"type": "enabled"}, "reasoning_effort": lvl}


def thinking_active(params: dict) -> bool:
    """判断请求体是否开启了服务端思考，用于给输出 token 留出推理空间。"""
    if not isinstance(params, dict):
        return False
    thinking = params.get("thinking")
    if isinstance(thinking, dict) and str(thinking.get("type") or "") in ("enabled", "adaptive"):
        return True
    if params.get("enable_thinking") is True:
        return True
    return "reasoning_effort" in params or "thinking_budget" in params
