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
