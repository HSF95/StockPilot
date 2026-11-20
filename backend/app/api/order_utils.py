"""单据公共逻辑：明细行构造、金额计算、查询条件拼装。"""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy.orm import Session

from ..models import Material
from ..schemas import OrderItemIn
from .errors import ApiError


def q2(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def build_items(db: Session, rows: list[OrderItemIn]) -> list[dict]:
    """把请求里的明细行落成可写入的字典：补齐单价、算出金额、校验材料有效性。

    单价留空（0）时取材料档案的参考价，避免前端不填价就出现零金额单据。
    """
    if not rows:
        raise ApiError("单据至少需要一行明细", code=40051)

    seen: set[int] = set()
    result: list[dict] = []
    for row in rows:
        if row.material_id in seen:
            raise ApiError("同一材料在一张单据中只能出现一行，请合并数量", code=40052)
        seen.add(row.material_id)

        material = db.get(Material, row.material_id)
        if material is None:
            raise ApiError(f"材料 {row.material_id} 不存在", code=40421, status_code=404)
        if material.status != 1:
            raise ApiError(f"材料「{material.name} {material.spec}」已停用，不能开单", code=40053)

        qty = q2(row.qty)
        if qty <= 0:
            raise ApiError(f"材料「{material.name}」的数量必须大于 0", code=40054)
        price = q2(row.unit_price) if row.unit_price else q2(material.ref_price)

        result.append(
            {
                "material_id": material.id,
                "qty": qty,
                "unit_price": price,
                "amount": q2(qty * price),
                "remark": row.remark,
            }
        )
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
