"""单据明细行的规范化：补齐单价、算金额、校验材料。

放在服务层，是因为它不只服务接口层：智能体按计划建单时也要用同一套规则。
若两边各写一份，迟早出现"界面开单拦得住、助手开单拦不住"的缺口。
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from ..models import Material


class ItemError(Exception):
    """明细行不合法。code 沿用接口层原有的业务码，便于前端提示不变。"""

    def __init__(self, message: str, code: int = 40051, status_code: int = 400):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


def q2(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def normalize_item(
    db: Session,
    *,
    material_id: int,
    qty,
    unit_price=None,
    remark: str = "",
) -> dict:
    """单行明细 → 可直接写入的字典。

    单价留空（0）时取材料档案的参考价，避免前端不填价就出现零金额单据。
    """
    material = db.get(Material, material_id)
    if material is None:
        raise ItemError("材料 %s 不存在" % material_id, code=40421, status_code=404)
    if material.status != 1:
        raise ItemError("材料「%s %s」已停用，不能开单" % (material.name, material.spec), code=40053)

    quantity = q2(qty)
    if quantity <= 0:
        raise ItemError("材料「%s」的数量必须大于 0" % material.name, code=40054)
    price = q2(unit_price) if unit_price else q2(material.ref_price)

    return {
        "material_id": material.id,
        "qty": quantity,
        "unit_price": price,
        "amount": q2(quantity * price),
        "remark": remark,
    }
