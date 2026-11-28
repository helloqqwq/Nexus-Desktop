"""插件系统：清单、进程内上下文、子进程宿主与生命周期管理。"""
from __future__ import annotations

from .manager import PluginManager, PluginRecord
from .manifest import PluginError, PluginManifest, load_manifest

__all__ = ["PluginManager", "PluginRecord", "PluginError", "PluginManifest",
           "load_manifest"]
