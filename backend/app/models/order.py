"""业务单据：入库、出库、移库。

三种单据结构一致（头 + 行），差异在语义：
- 入库：材料进入某仓库，绑定入库类型与供应商
- 出库：材料离开仓库，绑定出库类型；项目领用时必须带 project_id
- 移库：材料从一个仓库转到另一个仓库，双仓库结构，不改变全系统总量

单据在确认前为 draft，确认时由 StockService 一次性写入库存与流水，作废时冲正。
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from ..db import Base
from .base import DRAFT, QTY, TimestampMixin, to_qty


class OrderMixin(TimestampMixin):
    """单据头的公共字段。"""

    order_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=DRAFT)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    confirmed_by: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # 以下为只读属性，供接口层直接序列化，不落库
    @property
    def item_count(self) -> int:
        return len(self.items or [])

    @property
    def total_qty(self) -> Decimal:
        return sum((to_qty(i.qty) for i in self.items or []), Decimal("0.00"))

    @property
    def total_amount(self) -> Decimal:
        return sum((to_qty(i.amount) for i in self.items or []), Decimal("0.00"))


class ItemMixin(TimestampMixin):
    """单据行的公共字段。金额入库时不容许为空，出库与移库按材料单价带出。"""

    material_id: Mapped[int] = mapped_column(ForeignKey("material.id"), nullable=False, index=True)
    qty: Mapped[Decimal] = mapped_column(QTY, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    amount: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    material: Mapped["Material"] = declared_attr(
        lambda cls: relationship("Material", lazy="joined")
    )

    # 明细行的冗余展示字段，避免前端为每一行再查一次材料档案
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


# ---------------------------------------------------------------- 入库


class InboundOrder(Base, OrderMixin):
    __tablename__ = "inbound_order"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False, index=True)
    in_type: Mapped[str] = mapped_column(String(32), nullable=False, default="purchase")  # 取自字典 inbound_type
    supplier: Mapped[str] = mapped_column(String(128), nullable=False, default="")

    items: Mapped[list["InboundItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    warehouse: Mapped["Warehouse"] = relationship("Warehouse", lazy="joined")

    @property
    def warehouse_name(self) -> str:
        return self.warehouse.name if self.warehouse else ""


class InboundItem(Base, ItemMixin):
    __tablename__ = "inbound_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("inbound_order.id"), nullable=False, index=True)
    order: Mapped[InboundOrder] = relationship(back_populates="items")


# ---------------------------------------------------------------- 出库


class OutboundOrder(Base, OrderMixin):
    __tablename__ = "outbound_order"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False, index=True)
    out_type: Mapped[str] = mapped_column(String(32), nullable=False, default="project")  # 取自字典 outbound_type
    project_id: Mapped[int | None] = mapped_column(ForeignKey("project.id"), nullable=True, index=True)

    items: Mapped[list["OutboundItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    warehouse: Mapped["Warehouse"] = relationship("Warehouse", lazy="joined")
    project: Mapped["Project | None"] = relationship("Project", lazy="joined")

    @property
    def warehouse_name(self) -> str:
        return self.warehouse.name if self.warehouse else ""

    @property
    def project_name(self) -> str:
        return self.project.name if self.project else ""


class OutboundItem(Base, ItemMixin):
    __tablename__ = "outbound_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("outbound_order.id"), nullable=False, index=True)
    order: Mapped[OutboundOrder] = relationship(back_populates="items")


# ---------------------------------------------------------------- 移库


class TransferOrder(Base, OrderMixin):
    """双仓库结构是移库单区别于其他单据的标志。"""

    __tablename__ = "transfer_order"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False, index=True)
    to_warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouse.id"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(32), nullable=False, default="")  # 取自字典 transfer_reason

    items: Mapped[list["TransferItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    from_warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse", foreign_keys=[from_warehouse_id], lazy="joined"
    )
    to_warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse", foreign_keys=[to_warehouse_id], lazy="joined"
    )

    @property
    def from_warehouse_name(self) -> str:
        return self.from_warehouse.name if self.from_warehouse else ""

    @property
    def to_warehouse_name(self) -> str:
        return self.to_warehouse.name if self.to_warehouse else ""


class TransferItem(Base, ItemMixin):
    __tablename__ = "transfer_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("transfer_order.id"), nullable=False, index=True)
    order: Mapped[TransferOrder] = relationship(back_populates="items")
