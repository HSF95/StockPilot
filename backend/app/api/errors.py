"""统一错误响应。

约定：成功直接返回数据本体（列表返回 {items,total,page,page_size}），失败一律返回
{"code": 业务码, "message": 中文提示, "detail": 可选的定位信息}。前端 Axios 拦截器
只需读 message 即可提示，不必逐接口判断。
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..services.stock import InsufficientStock, StockError


class ApiError(Exception):
    """业务校验失败，接口层主动抛出。"""

    def __init__(self, message: str, code: int = 40000, status_code: int = 400, detail=None):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.detail = detail
        super().__init__(message)


def error_body(code: int, message: str, detail=None) -> dict:
    body = {"code": code, "message": message}
    if detail is not None:
        body["detail"] = detail
    return body


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.detail))

    @app.exception_handler(InsufficientStock)
    async def _insufficient(_: Request, exc: InsufficientStock):
        # 库存不足是最高频的业务拒绝，单独给出可用量/需求量，前端可直接拼提示
        return JSONResponse(
            status_code=400,
            content=error_body(
                40010,
                f"库存不足：可用 {exc.available}，需要 {exc.required}",
                {"material_id": exc.material_id, "warehouse_id": exc.warehouse_id},
            ),
        )

    @app.exception_handler(StockError)
    async def _stock_error(_: Request, exc: StockError):
        return JSONResponse(status_code=400, content=error_body(40011, str(exc)))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        return JSONResponse(
            status_code=422,
            content=error_body(42200, f"参数校验失败：{loc} {first.get('msg', '')}".strip(), exc.errors()),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.status_code * 100, str(exc.detail)))
