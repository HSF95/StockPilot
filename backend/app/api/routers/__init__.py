"""路由包。每个文件一个业务域，不互相导入。"""

from . import agent, auth, config, dashboard, inbound, inventory, material, outbound, project, stats, stocktake, transfer, warehouse

__all__ = [
    "agent",
    "auth",
    "config",
    "dashboard",
    "inbound",
    "inventory",
    "material",
    "outbound",
    "project",
    "stats",
    "stocktake",
    "transfer",
    "warehouse",
]
