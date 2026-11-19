"""盘点单。

盘点开始时必须冻结账面数快照（book_qty）。盘点期间若发生出入库，以快照为准
计算差异，否则差异永远对不上。确认时按 diff_qty 生成 ADJUST 流水把库存调到
实盘数。
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base
from .base import DRAFT, QTY, TimestampMixin, to_qty


class Stocktake(Base, TimestampMixin):
    __tablename__ = "stocktake"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=DRAFT)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    confirmed_by: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    items: Mapped[list["StocktakeItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    warehouse: Mapped["Warehouse"] = relationship("Warehouse", lazy="joined")

    @property
    def warehouse_name(self) -> str:
        return self.warehouse.name if self.warehouse else ""

    @property
    def item_count(self) -> int:
        return len(self.items or [])

    @property
    def diff_count(self) -> int:
        """存在差异的行数，用于列表页直接展示。"""
        return len([i for i in (self.items or []) if to_qty(i.diff_qty) != 0])

    @property
    def total_diff(self) -> Decimal:
        return sum((to_qty(i.diff_qty) for i in self.items or []), Decimal("0.00"))


class StocktakeItem(Base, TimestampMixin):
    __tablename__ = "stocktake_item"
    __table_args__ = (UniqueConstraint("order_id", "material_id", name="uq_stocktake_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("stocktake.id"), nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("material.id"), nullable=False, index=True)
    book_qty: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    actual_qty: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    diff_qty: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    material: Mapped["Material"] = relationship("Material", lazy="joined")
    order: Mapped[Stocktake] = relationship(back_populates="items")

    @property
    def material_code(self) -> str:
        return self.material.code if self.material else ""

    @property
    def material_name(self) -> str:
        return self.material.name if self.material else ""

    @property
    def spec(self) -> str:
        return self.material.spec if self.material else ""

    @property
    def unit(self) -> str:
        return self.material.unit if self.material else ""
