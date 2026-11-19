"""基础配置：数据字典与编码规则。

字典采用「类型 + 项」两级，材料类别、计量单位、入库类型、出库类型、仓库类型
全部走这张表，避免在代码里写死枚举。编码规则决定各类业务单号的生成方式。
"""

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .base import ENABLED, TimestampMixin


class DictType(Base, TimestampMixin):
    __tablename__ = "dict_type"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    type_name: Mapped[str] = mapped_column(String(64), nullable=False)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=ENABLED)


class DictItem(Base, TimestampMixin):
    __tablename__ = "dict_item"
    __table_args__ = (UniqueConstraint("type_code", "item_code", name="uq_dict_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    item_code: Mapped[str] = mapped_column(String(32), nullable=False)
    item_name: Mapped[str] = mapped_column(String(64), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=ENABLED)


class CodeRule(Base, TimestampMixin):
    """单号规则。current_seq 由 service 层在事务内自增，保证同日不重号。"""

    __tablename__ = "code_rule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    biz_type: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    biz_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    date_format: Mapped[str] = mapped_column(String(16), nullable=False, default="yyyyMMdd")
    seq_length: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    current_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seq_date: Mapped[str] = mapped_column(String(16), nullable=False, default="")
