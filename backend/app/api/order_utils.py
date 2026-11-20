"""单据公共逻辑：明细行构造、查询条件拼装。

明细行的规范化实现在 services/order_items.py，这里只做接口层的形状适配：
把明细行列表转成可写入的字典，并把服务层的 ItemError 翻成统一的 ApiError。
"""

from datetime import date, datetime, time

from sqlalchemy.orm import Session

from ..schemas import OrderItemIn
from ..services.order_items import ItemError, normalize_item, q2  # noqa: F401  q2 供统计类接口复用
from .errors import ApiError


def build_items(db: Session, rows: list[OrderItemIn]) -> list[dict]:
    """把请求里的明细行落成可写入的字典：补齐单价、算出金额、校验材料有效性。"""
    if not rows:
        raise ApiError("单据至少需要一行明细", code=40051)

    seen: set[int] = set()
    result: list[dict] = []
    for row in rows:
        if row.material_id in seen:
            raise ApiError("同一材料在一张单据中只能出现一行，请合并数量", code=40052)
        seen.add(row.material_id)

        try:
            result.append(
                normalize_item(
                    db,
                    material_id=row.material_id,
                    qty=row.qty,
                    unit_price=row.unit_price,
                    remark=row.remark,
                )
            )
        except ItemError as exc:
            raise ApiError(exc.message, code=exc.code, status_code=exc.status_code) from exc
    return result


def day_range(start: date | None, end: date | None):
    """把日期区间转成时间戳区间，含首尾两天。"""
    begin = datetime.combine(start, time.min) if start else None
    finish = datetime.combine(end, time.max) if end else None
    return begin, finish
