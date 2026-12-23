"""模型厂商目录：内置 10 家常用服务商 + 自定义（OpenAI / Anthropic 兼容）。

模型名称以各厂商 2026 年 12 月官方文档站为准；厂商调整型号后，
用户也可在设置里点「刷新可用模型」直接从接口读取，不必等应用更新。
"""
from __future__ import annotations

import copy

BUILTIN_PROVIDERS: list[dict] = [
    {
        "id": "mimo",
        "name": "小米 MiMo",
        "short": "MiMo",
        "mark": "Mi",
        "icon": "providers/mimo.png",
        "color": "#ff6900",
        "kind": "openai",
        "base_url": "https://api.xiaomimimo.com/v1",
        "key_url": "https://platform.xiaomimimo.com/#/console/api-keys",
        "docs_url": "https://mimo.mi.com/docs/zh-CN/quick-start/summary/model",
        "note": "V2.6 Pro / Flash / UltraSpeed",
        "models": [
            {"id": "mimo-v2.6-pro", "label": "MiMo V2.6 Pro", "desc": "旗舰推理，全模态，1M 上下文"},
            {"id": "mimo-v2.6-flash", "label": "MiMo V2.6 Flash", "desc": "高性价比，全模态，1M 上下文"},
            {"id": "mimo-v2.6-pro-ultraspeed", "label": "MiMo V2.6 Pro UltraSpeed", "desc": "旗舰性能，最高 20 倍输出（Token Plan）"},
        ],
    },
    {
        "id": "ark",
        "name": "火山方舟",
        "short": "方舟",
        "mark": "方",
        "icon": "providers/ark.png",
        "color": "#1664ff",
        "kind": "openai",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "key_url": "https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey",
        "docs_url": "https://docs.volcengine.com/docs/ark/model-list?lang=zh",
        "note": "豆包 Seed / DeepSeek V4.1 快照",
        "models": [
            {"id": "doubao-seed-evolving", "label": "Doubao Seed Evolving", "desc": "周级迭代，Coding 与 Agent，1M 上下文"},
            {"id": "doubao-seed-2-1-pro-260915", "label": "Doubao Seed 2.1 Pro", "desc": "旗舰，1M 上下文，256K 输出"},
            {"id": "doubao-seed-2-1-turbo-260628", "label": "Doubao Seed 2.1 Turbo", "desc": "均衡速度与成本，256K 上下文"},
            {"id": "doubao-seed-2-1-lite-260915", "label": "Doubao Seed 2.1 Lite", "desc": "轻量高并发，1M 上下文"},
            {"id": "deepseek-v4-1-flash-261017", "label": "DeepSeek V4.1 Flash 1017", "desc": "1017 旧版快照，对齐 Frontier Harness 榜单"},
            {"id": "deepseek-v4-1-flash-261214", "label": "DeepSeek V4.1 Flash 1214", "desc": "1214 新版快照，增强 Agent 与并行工具调用"},
        ],
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "short": "DeepSeek",
        "mark": "DS",
        "icon": "providers/deepseek.png",
        "color": "#4d6bfe",
        "kind": "openai",
        "base_url": "https://api.deepseek.com",
        "key_url": "https://platform.deepseek.com/api_keys",
        "docs_url": "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/?tool=deepseek",
        "note": "V4.1 Flash / V4 Pro",
        "models": [
            {"id": "deepseek-flash", "label": "DeepSeek V4.1 Flash", "desc": "日常主力，1M 上下文，384K 输出"},
            {"id": "deepseek-v4-pro", "label": "DeepSeek V4 Pro", "desc": "旗舰推理，1M 上下文，384K 输出"},
        ],
    },
    {
        "id": "siliconflow",
        "name": "硅基流动",
        "short": "硅基流动",
        "mark": "硅",
        "icon": "providers/siliconflow.png",
        "color": "#7c3aed",
        "kind": "openai",
        "base_url": "https://api.siliconflow.cn/v1",
        "key_url": "https://cloud.siliconflow.cn/account/ak",
        "docs_url": "https://www.siliconflow.cn/models?type=text",
        "note": "DeepSeek 快照 / 聚合开源模型",
        "models": [
            {"id": "deepseek-ai/DeepSeek-V4.1-Flash-1017", "label": "DeepSeek V4.1 Flash 1017", "desc": "1017 快照，对齐 Frontier Harness 榜单"},
            {"id": "deepseek-ai/DeepSeek-V4.1-Flash-1214", "label": "DeepSeek V4.1 Flash 1214", "desc": "1214 快照"},
            {"id": "deepseek-ai/DeepSeek-V4.1-Flash", "label": "DeepSeek V4.1 Flash"},
            {"id": "deepseek-ai/DeepSeek-V4-Pro", "label": "DeepSeek V4 Pro"},
            {"id": "deepseek-ai/DeepSeek-V4-Flash", "label": "DeepSeek V4 Flash"},
            {"id": "Qwen/Qwen3.8-27B", "label": "Qwen3.8 27B"},
            {"id": "Qwen/Qwen3.6-35B-A3B", "label": "Qwen3.6 35B A3B"},
            {"id": "zai-org/GLM-5.3", "label": "GLM-5.3"},
            {"id": "zai-org/GLM-5.3-Flash", "label": "GLM-5.3 Flash"},
            {"id": "moonshotai/Kimi-K2.7-Code", "label": "Kimi K2.7 Code"},
            {"id": "MiniMaxAI/MiniMax-M3.1-Flash", "label": "MiniMax M3.1 Flash"},
        ],
    },
    {
        "id": "kimi",
        "name": "Kimi",
        "short": "Kimi",
        "mark": "K",
        "icon": "providers/kimi.png",
        "color": "#111827",
        "kind": "openai",
        "base_url": "https://api.moonshot.cn/v1",
        "key_url": "https://platform.kimi.com/console/api-keys",
        "docs_url": "https://platform.kimi.com/docs/models",
        "note": "K3.1 百万上下文",
        "models": [
            {"id": "kimi-k3.1-pro", "label": "Kimi K3.1 Pro", "desc": "旗舰，1M 上下文"},
            {"id": "kimi-k3.1-pro-highspeed", "label": "Kimi K3.1 Pro 高速版", "desc": "2-3 倍速度"},
            {"id": "kimi-k3", "label": "Kimi K3", "desc": "上一代旗舰，1M 上下文"},
        ],
    },
    {
        "id": "glm",
        "name": "智谱 GLM",
        "short": "GLM",
        "mark": "G",
        "icon": "providers/glm.png",
        "color": "#0e7490",
        "kind": "openai",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "docs_url": "https://docs.bigmodel.cn/cn/guide/start/model-overview",
        "note": "GLM-5.4 旗舰",
        "models": [
            {"id": "glm-5.4", "label": "GLM-5.4", "desc": "旗舰，原生视觉理解，1M 上下文"},
            {"id": "glm-5.3", "label": "GLM-5.3", "desc": "编程与智能体，1M 上下文"},
            {"id": "glm-5.3-flash", "label": "GLM-5.3 Flash", "desc": "多模态普惠，1M 上下文"},
            {"id": "glm-5.3-flashx", "label": "GLM-5.3 FlashX", "desc": "更快更流畅，200 tokens/s"},
            {"id": "glm-5.2", "label": "GLM-5.2", "desc": "长程任务稳定执行，1M 上下文"},
            {"id": "glm-4.7", "label": "GLM-4.7", "desc": "通用对话与智能体，200K 上下文"},
        ],
    },
    {
        "id": "minimax",
        "name": "MiniMax",
        "short": "MiniMax",
        "mark": "M",
        "icon": "providers/minimax.png",
        "color": "#e11d48",
        "kind": "openai",
        "base_url": "https://api.minimax.cn/v1",
        "key_url": "https://platform.minimaxi.com/user-center/basic-information/interface-key",
        "docs_url": "https://platform.minimaxi.com/docs/guides/text-generation",
        "note": "M4 / M3.1 系列",
        "models": [
            {"id": "MiniMax-M4", "label": "MiniMax M4", "desc": "最新旗舰，1M 上下文，256K 输出，原生多模态"},
            {"id": "MiniMax-M3.1-Flash", "label": "MiniMax M3.1 Flash", "desc": "高效多模态，1M 上下文（M Plan）"},
            {"id": "MiniMax-M3", "label": "MiniMax M3", "desc": "上一代旗舰，1M 上下文"},
        ],
    },
    {
        "id": "qwen",
        "name": "通义千问",
        "short": "千问",
        "mark": "Q",
        "icon": "providers/qwen.png",
        "color": "#2563eb",
        "kind": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_url": "https://bailian.console.aliyun.com/?apiKey=1",
        "docs_url": "https://help.aliyun.com/zh/model-studio/text-generation-model/",
        "note": "Qwen / 百炼平台模型",
        "models": [
            {"id": "qwen4-max", "label": "Qwen4 Max", "desc": "旗舰，1M 上下文，视觉与视频理解"},
            {"id": "qwen4-35b-a3b", "label": "Qwen4 35B A3B", "desc": "高效 MoE，1M 上下文"},
            {"id": "qwen3.8-flash", "label": "Qwen3.8 Flash", "desc": "成本优先，1M 上下文"},
            {"id": "qwen3.7-plus", "label": "Qwen3.7 Plus", "desc": "均衡之选，1M 上下文"},
            {"id": "qwen3-coder-flash", "label": "Qwen3 Coder Flash", "desc": "代码与智能体，1M 上下文"},
            {"id": "deepseek-v4.1-flash-1017", "label": "DeepSeek V4.1 Flash 1017（百炼）", "desc": "1017 快照，对齐 Frontier Harness 榜单"},
            {"id": "deepseek-v4.1-flash-1214", "label": "DeepSeek V4.1 Flash 1214（百炼）", "desc": "1214 快照"},
        ],
    },
    {
        "id": "baseten",
        "name": "Baseten",
        "short": "Baseten",
        "mark": "B",
        "icon": "",
        "color": "#0f766e",
        "kind": "openai",
        "base_url": "https://inference.baseten.co/v1",
        "key_url": "https://app.baseten.co/settings/api_keys",
        "docs_url": "https://docs.baseten.co/inference/model-apis/overview",
        "note": "DeepSeek V4.1 Flash 1017 官方评测同款",
        "models": [
            {"id": "deepseek-ai/DeepSeek-V4.1-Flash-1017", "label": "DeepSeek V4.1 Flash 1017", "desc": "1017 快照，Frontier Harness 同款模型与端点"},
            {"id": "deepseek-ai/DeepSeek-V4.1-Flash-1214", "label": "DeepSeek V4.1 Flash 1214", "desc": "1214 快照"},
        ],
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "short": "OpenRouter",
        "mark": "OR",
        "icon": "",
        "color": "#6366f1",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "key_url": "https://openrouter.ai/keys",
        "docs_url": "https://openrouter.ai/deepseek/deepseek-v4.1-flash-1017",
        "note": "聚合 40 家推理商",
        "models": [
            {"id": "deepseek/deepseek-v4.1-flash-1017", "label": "DeepSeek V4.1 Flash 1017", "desc": "1017 快照，可路由到 Baseten 等推理商"},
            {"id": "deepseek/deepseek-v4.1-flash-1214", "label": "DeepSeek V4.1 Flash 1214", "desc": "1214 快照"},
        ],
    },
]

CUSTOM_PROVIDER: dict = {
    "id": "custom",
    "name": "自定义",
    "short": "自定义",
    "mark": "+",
    "icon": "",
    "color": "#64748b",
    "kind": "openai",
    "base_url": "",
    "key_url": "",
    "docs_url": "",
    "note": "OpenAI / Anthropic 兼容接口",
    "models": [],
}

BUILTIN_IDS = tuple(item["id"] for item in BUILTIN_PROVIDERS)
_INDEX = {item["id"]: item for item in BUILTIN_PROVIDERS}
_INDEX[CUSTOM_PROVIDER["id"]] = CUSTOM_PROVIDER


def catalog() -> list[dict]:
    """返回完整目录（含自定义槽位），供前端渲染厂商选择网格。"""
    items = copy.deepcopy(BUILTIN_PROVIDERS)
    items.append(copy.deepcopy(CUSTOM_PROVIDER))
    return items


def get(provider_id: str) -> dict | None:
    item = _INDEX.get(str(provider_id or ""))
    return copy.deepcopy(item) if item else None


def is_builtin(provider_id: str) -> bool:
    return str(provider_id or "") in BUILTIN_IDS


def default_model(provider_id: str) -> str:
    item = _INDEX.get(str(provider_id or ""))
    if not item or not item.get("models"):
        return ""
    return str(item["models"][0]["id"])


def model_label(provider_id: str, model_id: str) -> str:
    item = _INDEX.get(str(provider_id or ""))
    for model in (item or {}).get("models") or []:
        if model.get("id") == model_id:
            return str(model.get("label") or model_id)
    return str(model_id or "")


def default_base_url(provider_id: str) -> str:
    item = _INDEX.get(str(provider_id or ""))
    return str((item or {}).get("base_url") or "")
