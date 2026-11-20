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


def ensure_can_recall(order, user) -> None:
    """撤回已确认单据的权限：管理员不限，其他人限本人当天确认的单据。

    撤回会冲正已写入的库存，等于改历史账。普通仓管只放行“当场发现录错”的
    场景——单据是本人做的、且当天确认的；隔天的或别人的单据一律找管理员，
    避免事后翻改期初库存导致账实无法解释。
    """
    if getattr(user, "role", "") == "admin":
        return
    name = getattr(user, "display_name", "") or getattr(user, "username", "")
    if order.created_by != name:
        raise ApiError("只能撤回自己制作的单据，他人的单据请联系管理员", code=40301, status_code=403)
    if order.confirmed_at and order.confirmed_at.date() != date.today():
        raise ApiError("非管理员只能撤回当天确认的单据，历史单据请联系管理员", code=40302, status_code=403)
