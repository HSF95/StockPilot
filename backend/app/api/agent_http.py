"""智能体接口的公共响应与鉴权。

两个入口共用：`/api/agent/execute`（外部回调）与 `/api/agent/chat`（后端拉取）。
约定：业务失败一律 HTTP 200 + `ok=false`，让调用方把失败原因当数据读，
而不是当传输错误降级成一句"请求失败"。
"""

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from ..config import settings


def reply(body: dict) -> JSONResponse:
    return JSONResponse(status_code=200, content=jsonable_encoder(body))


def ok(**kwargs) -> JSONResponse:
    payload = {"ok": True}
    payload.update(kwargs)
    return reply(payload)


def fail(message: str, error: str = "BAD_REQUEST", **kwargs) -> JSONResponse:
    payload = {"ok": False, "message": message, "error": error, "rows": None, "order_no": None}
    payload.update(kwargs)
    return reply(payload)


def check_token(token: str | None) -> None:
    """设了 WMS_AGENT_TOKEN 才校验，留空表示内网联调期放行。"""
    expected = settings.agent_token
    if expected and token != expected:
        raise HTTPException(status_code=401, detail="智能体令牌不正确")
