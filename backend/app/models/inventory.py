"""库存账本与流水。

inventory 是唯一账本，(material_id, warehouse_id) 唯一，任何时点的库存真相只有它。
stock_ledger 只增不改，是审计维度。两者必须始终平衡：库存数量恒等于该材料该仓库
全部流水的 qty_change 累计值。

工程约束：所有影响数量的操作只能走 services/stock.py::StockService.change()，
业务代码不得直接修改 inventory 表。
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base
from .base import QTY, TimestampMixin


class Inventory(Base, TimestampMixin):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("material_id", "warehouse_id", name="uq_inventory_material_wh"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("material.id"), nullable=False, index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False, index=True)
    qty: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))

    material = relationship("Material", lazy="joined")
    warehouse = relationship("Warehouse", lazy="joined")


class StockLedger(Base):
    """流水只增不改不删。同单据的多条流水用 biz_no 串起来。"""

    __tablename__ = "stock_ledger"
    __table_args__ = (
        Index("ix_ledger_material_wh", "material_id", "warehouse_id"),
        Index("ix_ledger_biz_no", "biz_no"),
        Index("ix_ledger_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("material.id"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False)
    biz_type: Mapped[str] = mapped_column(String(16), nullable=False)  # IN/OUT/TRANSFER_OUT/TRANSFER_IN/ADJUST
    biz_no: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    qty_change: Mapped[Decimal] = mapped_column(QTY, nullable=False)
    qty_after: Mapped[Decimal] = mapped_column(QTY, nullable=False)
    operator: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    material = relationship("Material", lazy="joined")
    warehouse = relationship("Warehouse", lazy="joined")
