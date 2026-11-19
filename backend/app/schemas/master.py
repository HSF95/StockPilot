"""主数据：仓库、材料、项目。"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class WarehouseIn(BaseModel):
    code: str | None = Field(default=None, max_length=32, description="留空则按编码规则自动生成")
    name: str = Field(min_length=1, max_length=64)
    type_code: str = Field(default="center", max_length=32)
    location: str = Field(default="", max_length=128)
    manager: str = Field(default="", max_length=32)
    remark: str = Field(default="", max_length=255)


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    type_code: str
    location: str
    manager: str
    status: int
    remark: str
    created_at: datetime | None = None


class MaterialIn(BaseModel):
    code: str | None = Field(default=None, max_length=32, description="留空则按「CL+类别序号+流水」生成")
    name: str = Field(min_length=1, max_length=100)
    spec: str = Field(default="", max_length=100)
    unit: str = Field(min_length=1, max_length=16)
    category_code: str = Field(min_length=1, max_length=32)
    safety_stock: float = Field(default=0, ge=0)
    ref_price: float = Field(default=0, ge=0)
    remark: str = Field(default="", max_length=255)


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    spec: str
    unit: str
    category_code: str
    safety_stock: float
    ref_price: float
    status: int
    remark: str


class ProjectIn(BaseModel):
    code: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=100)
    manager: str = Field(default="", max_length=32)
    start_date: date | None = None
    end_date: date | None = None
    remark: str = Field(default="", max_length=255)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    manager: str
    start_date: date | None
    end_date: date | None
    status: int
    remark: str


class ProjectMaterialIn(BaseModel):
    material_id: int
    plan_qty: float = Field(default=0, ge=0)


class ProjectMaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    material_id: int
    plan_qty: float
    used_qty: float


class ProjectMaterialDetail(BaseModel):
    """项目材料清单 + 材料档案冗余字段 + 用量进度。"""

    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    plan_qty: float
    used_qty: float
    remain_qty: float
    progress: float


class ProjectUsageRecord(BaseModel):
    order_no: str
    confirmed_at: str | None
    material_name: str
    qty: float
    amount: float
