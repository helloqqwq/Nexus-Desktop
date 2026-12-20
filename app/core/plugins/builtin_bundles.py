"""内置插件 bundle 的装配函数。

内置插件与第三方插件走同一套 `plugin.json` + `setup(ctx)` 协议，区别只是
`runtime=inproc`：直接调用原有工具实现，不额外起进程。
"""
from __future__ import annotations


def _deps(ctx):
    return ctx.core.get("config"), ctx.core.get("safety"), ctx.core.get("store")


def setup_fs(ctx):
    from ..tools import fs_tools
    config, safety, _ = _deps(ctx)
    fs_tools.register(ctx.registry_adapter(), config, safety)


def setup_shell(ctx):
    from ..tools import shell_tool
    config, safety, _ = _deps(ctx)
    shell_tool.register(ctx.registry_adapter(), config, safety)


def setup_diag(ctx):
    from ..tools import diag_tools
    config, safety, _ = _deps(ctx)
    diag_tools.register(ctx.registry_adapter(), config, safety)


def setup_app(ctx):
    from ..tools import app_tools
    config, safety, _ = _deps(ctx)
    app_tools.register(ctx.registry_adapter(), config, safety)


def setup_sandbox(ctx):
    from ..tools import sandbox_tools
    config, safety, _ = _deps(ctx)
    sandbox_tools.register(ctx.registry_adapter(), config, safety)


def setup_desktop(ctx):
    from ..tools import desktop_tools
    config, safety, _ = _deps(ctx)
    desktop_tools.register(ctx.registry_adapter(), config, safety)


def setup_web(ctx):
    from ..tools import web_tools
    config, safety, _ = _deps(ctx)
    web_tools.register(ctx.registry_adapter(), config, safety)


def setup_interaction(ctx):
    from ..tools import interaction_tools
    config, safety, _ = _deps(ctx)
    interaction_tools.register(ctx.registry_adapter(), config, safety)


def setup_office(ctx):
    from ..tools import office_tools
    config, safety, _ = _deps(ctx)
    office_tools.register(ctx.registry_adapter(), config, safety)


def setup_skills(ctx):
    from ..tools import skill_tools
    from ..tool_results import register as register_result_reader
    config, safety, store = _deps(ctx)
    skill_tools.register(ctx.registry_adapter(), config, safety, store,
                         plugins=ctx.manager)
    if store is not None:
        register_result_reader(ctx.registry_adapter(), store)


def setup_schedule(ctx):
    scheduler = ctx.core.get("scheduler")
    if scheduler is None:
        raise RuntimeError("scheduler 服务未就绪")
    from ..scheduler import register_tools
    register_tools(ctx.registry_adapter(), scheduler)


def setup_plugin_creator(ctx):
    """插件创作插件：列表、创建、热加载。"""
    from .dev_tools import register
    register(ctx.registry_adapter(), ctx.manager)


def setup_agent(ctx):
    """Agent 级工具：V3 调研子代理；V4 额外支持并行派发与独立审查角色。"""
    from ..tools import agent_tools
    config, safety, store = _deps(ctx)
    agent_tools.register(ctx.registry_adapter(), config, safety,
                         ctx.manager.registry, store=store)
    from ..loop_v4 import enabled as v4_enabled
    if v4_enabled(config):
        from ..loop_v4 import agents as v4_agents
        v4_agents.register(ctx.registry_adapter(), config, safety,
                           ctx.manager.registry, store=store)
    from ..agent_team import register_tools as register_team_tools
    register_team_tools(ctx.registry_adapter(), config, safety,
                        ctx.manager.registry, store=store)


def setup_default(ctx):
    """除桌面操作外的全部内置能力，合成一个受保护的默认插件。"""
    setup_fs(ctx)
    setup_shell(ctx)
    setup_diag(ctx)
    setup_app(ctx)
    setup_sandbox(ctx)
    setup_web(ctx)
    setup_interaction(ctx)
    setup_office(ctx)
    setup_skills(ctx)
    setup_agent(ctx)

    def attach_scheduler(scheduler):
        from ..scheduler import register_tools
        register_tools(ctx.registry_adapter(), scheduler)

    ctx.when_service("scheduler", attach_scheduler)
