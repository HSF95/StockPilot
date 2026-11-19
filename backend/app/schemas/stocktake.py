"""盘点单。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StocktakeIn(BaseModel):
    warehouse_id: int
    material_ids: list[int] | None = Field(
        default=None,
        description="盘点范围；留空表示该仓库全部有库存的材料，传入则只盘这些材料",
    )
    remark: str = Field(default="", max_length=255)


class StocktakeItemIn(BaseModel):
    material_id: int
    actual_qty: float = Field(ge=0)


class StocktakeItemUpdate(BaseModel):
    items: list[StocktakeItemIn] = Field(min_length=1)


class StocktakeItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    book_qty: float
    actual_qty: float
    diff_qty: float
    remark: str


class StocktakeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    warehouse_id: int
    warehouse_name: str
    status: str
    remark: str
    created_by: str
    created_at: datetime
    confirmed_by: str
    confirmed_at: datetime | None
    voided_at: datetime | None
    item_count: int
    diff_count: int
    total_diff: float
    items: list[StocktakeItemOut]
