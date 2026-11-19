"""公共字段与类型约定。

数量与金额统一用 Numeric(14, 2)，不使用 float。SQLite 下 Numeric 由 SQLAlchemy
做 Decimal 转换，写入前在 service 层统一 quantize 到两位小数，避免出现
0.30000000000000004 这类浮点尾数。
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

# 数量 / 金额：14 位整数 + 2 位小数
QTY = Numeric(14, 2)

# 单据状态
DRAFT = "draft"
CONFIRMED = "confirmed"
VOIDED = "voided"

# 流水业务类型
BIZ_IN = "IN"
BIZ_OUT = "OUT"
BIZ_TRANSFER_OUT = "TRANSFER_OUT"
BIZ_TRANSFER_IN = "TRANSFER_IN"
BIZ_ADJUST = "ADJUST"

# 通用启用状态
ENABLED = 1
DISABLED = 0


class TimestampMixin:
    """创建时间与更新时间，业务代码不需要手工赋值。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


def to_qty(value) -> Decimal:
    """把外部传入的数量规整为两位小数的 Decimal。"""
    return Decimal(str(value)).quantize(Decimal("0.01"))


__all__ = [
    "QTY",
    "DRAFT",
    "CONFIRMED",
    "VOIDED",
    "BIZ_IN",
    "BIZ_OUT",
    "BIZ_TRANSFER_OUT",
    "BIZ_TRANSFER_IN",
    "BIZ_ADJUST",
    "ENABLED",
    "DISABLED",
    "TimestampMixin",
    "to_qty",
]
