"""主数据：仓库、材料、项目，以及项目材料清单。

材料是系统的管理主体；仓库是空间维度；项目是消耗维度。project_material 是
两者之间的桥，记录计划用量与累计领用量，用于回答「这个项目用了多少料」。
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base
from .base import ENABLED, QTY, TimestampMixin


class Warehouse(Base, TimestampMixin):
    __tablename__ = "warehouse"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    type_code: Mapped[str] = mapped_column(String(32), nullable=False, default="")  # 取自字典 warehouse_type
    location: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    manager: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=ENABLED)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class Material(Base, TimestampMixin):
    """材料只停用不删除，保证历史流水始终有可关联对象。"""

    __tablename__ = "material"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    spec: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="")  # 取自字典 unit
    category_code: Mapped[str] = mapped_column(String(32), nullable=False, default="")  # 取自字典 material_category
    safety_stock: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    ref_price: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))  # 参考单价，出库/移库带价用
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=ENABLED)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class Project(Base, TimestampMixin):
    __tablename__ = "project"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    manager: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=ENABLED)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    materials: Mapped[list["ProjectMaterial"]] = relationship(back_populates="project")


class ProjectMaterial(Base, TimestampMixin):
    """项目材料清单：计划用量与累计领用量，出库绑项目时自动累计。"""

    __tablename__ = "project_material"
    __table_args__ = (UniqueConstraint("project_id", "material_id", name="uq_project_material"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"), nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("material.id"), nullable=False, index=True)
    plan_qty: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))
    used_qty: Mapped[Decimal] = mapped_column(QTY, nullable=False, default=Decimal("0"))

    project: Mapped[Project] = relationship(back_populates="materials")
