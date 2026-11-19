"""路由包。每个文件一个业务域，不互相导入。"""

from . import auth, config, dashboard, inbound, inventory, material, outbound, project, stats, stocktake, transfer, warehouse

__all__ = [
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
