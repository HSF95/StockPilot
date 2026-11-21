from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from . import models  # noqa: F401  导入即注册全部模型，create_all 才能建齐表
from .api import api_router
from .api.errors import register_exception_handlers
from .config import settings
from .db import Base, engine

app = FastAPI(
    title="仓友 StockPilot API",
    version="0.2.0",
    description="材料入库、出库、移库、盘点与库存追溯的服务端接口。所有响应失败时返回 {code, message}。",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(api_router, prefix="/api")


@app.on_event("startup")
def init_schema() -> None:
    Base.metadata.create_all(bind=engine)


@app.get("/api/health", tags=["系统"], summary="环境自检")
def health() -> dict:
    """确认服务在线、数据库可读、建表数量正确。"""
    with engine.connect() as conn:
        value = conn.execute(text("select 1")).scalar()
    return {
        "status": "ok",
        "database": settings.database_url.split("://", 1)[0],
        "auth_enabled": settings.auth_enabled,
        "roundtrip": value,
        "tables": len(inspect(engine).get_table_names()),
    }


@app.get("/api/meta/tables", tags=["系统"], summary="表清单与行数")
def list_tables() -> dict:
    """列出所有表与行数，便于和外部客户端核对。"""
    names = [n for n in inspect(engine).get_table_names() if not n.startswith("sqlite_")]
    rows = []
    with engine.connect() as conn:
        for name in sorted(names):
            count = conn.execute(text(f'select count(*) from "{name}"')).scalar() or 0
            rows.append({"table": name, "rows": count})
    return {"count": len(rows), "items": rows}
