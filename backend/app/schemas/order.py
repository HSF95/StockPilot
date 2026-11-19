"""单据：入库、出库、移库。

三类单据的请求体结构相似（头 + 明细行），差异在头字段：
- 入库带 in_type + supplier
- 出库带 out_type + project_id（项目领用时必填）
- 移库带 from/to 两个仓库 + reason
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class OrderItemIn(BaseModel):
    material_id: int
    qty: float = Field(gt=0, description="数量，必须大于 0")
    unit_price: float = Field(default=0, ge=0, description="单价，留空取材料参考价")
    remark: str = Field(default="", max_length=255)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    qty: float
    unit_price: float
    amount: float
    remark: str


class OrderBaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    status: str
    remark: str
    created_by: str
    created_at: datetime
    confirmed_by: str
    confirmed_at: datetime | None
    voided_at: datetime | None
    item_count: int
    total_qty: float
    total_amount: float


# ---------------------------------------------------------------- 入库


class InboundIn(BaseModel):
    warehouse_id: int
    in_type: str = Field(default="purchase", description="取自字典 inbound_type")
    supplier: str = Field(default="", max_length=128)
    remark: str = Field(default="", max_length=255)
    items: list[OrderItemIn] = Field(min_length=1)
    confirm: bool = Field(default=False, description="true 表示保存后立即确认入库")


class InboundOut(OrderBaseOut):
    warehouse_id: int
    warehouse_name: str
    in_type: str
    supplier: str
    items: list[OrderItemOut]


# ---------------------------------------------------------------- 出库


class OutboundIn(BaseModel):
    warehouse_id: int
    out_type: str = Field(default="project", description="取自字典 outbound_type")
    project_id: int | None = Field(default=None, description="项目领用时必填")
    remark: str = Field(default="", max_length=255)
    items: list[OrderItemIn] = Field(min_length=1)
    confirm: bool = False


class OutboundOut(OrderBaseOut):
    warehouse_id: int
    warehouse_name: str
    out_type: str
    project_id: int | None
    project_name: str
    items: list[OrderItemOut]


# ---------------------------------------------------------------- 移库


class TransferIn(BaseModel):
    from_warehouse_id: int
    to_warehouse_id: int
    reason: str = Field(default="", max_length=32, description="取自字典 transfer_reason")
    remark: str = Field(default="", max_length=255)
    items: list[OrderItemIn] = Field(min_length=1)
    confirm: bool = False


class TransferOut(OrderBaseOut):
    from_warehouse_id: int
    from_warehouse_name: str
    to_warehouse_id: int
    to_warehouse_name: str
    reason: str
    items: list[OrderItemOut]


# ---------------------------------------------------------------- 通用


class OrderQuery(BaseModel):
    keyword: str | None = None
    warehouse_id: int | None = None
    status: str | None = None
    start: date | None = None
    end: date | None = None
