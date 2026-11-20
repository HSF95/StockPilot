"""接口层总装。

所有路由统一挂在 /api 下，命名按「业务域复数」：/materials、/inbounds、/transfers。
一个业务对象只在一处维护路径，前端 api 目录按同一顺序分文件封装。
"""

from fastapi import APIRouter

from .routers import agent, agent_chat, auth, config, dashboard, inbound, inventory, material, outbound, project, stats, stocktake, transfer, warehouse

api_router = APIRouter()

api_router.include_router(agent.router)
api_router.include_router(agent_chat.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(inbound.router)
api_router.include_router(outbound.router)
api_router.include_router(transfer.router)
api_router.include_router(stocktake.router)
api_router.include_router(inventory.router)
api_router.include_router(material.router)
api_router.include_router(warehouse.router)
api_router.include_router(project.router)
api_router.include_router(config.router)
api_router.include_router(config.code_router)
api_router.include_router(stats.router)

__all__ = ["api_router"]
