from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import settings
from .db import Base, engine

app = FastAPI(title="材料仓库管理系统", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def init_schema() -> None:
    Base.metadata.create_all(bind=engine)


@app.get("/api/health")
def health() -> dict:
    """环境自检：确认服务在线、数据库可读。"""
    with engine.connect() as conn:
        value = conn.execute(text("select 1")).scalar()
    return {
        "status": "ok",
        "database": settings.database_url.split("://", 1)[0],
        "roundtrip": value,
    }
