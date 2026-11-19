"""库存、流水与统计的出入参。"""

from datetime import datetime

from pydantic import BaseModel


class InventoryOut(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    category_code: str
    warehouse_id: int
    warehouse_name: str
    qty: float
    safety_stock: float
    amount: float
    is_low: bool


class InventorySummary(BaseModel):
    """二维表的合计行，前端直接放在表尾。"""

    total_qty: float
    total_amount: float
    row_count: int


class StockAlertOut(BaseModel):
    """预警按材料汇总判定：安全库存字段挂在材料上，不是挂在「材料×仓库」上。"""

    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    category_code: str
    qty: float
    safety_stock: float
    gap: float


class LedgerOut(BaseModel):
    id: int
    created_at: datetime
    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    warehouse_id: int
    warehouse_name: str
    biz_type: str
    biz_no: str
    qty_change: float
    qty_after: float
    operator: str
    remark: str


class ReceiptIssueRow(BaseModel):
    """收发存汇总行：期初 + 入库 − 出库 ± 调整 = 期末，移库单列不计消耗。"""

    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    opening: float
    in_qty: float
    out_qty: float
    transfer_out: float
    transfer_in: float
    adjust_qty: float
    closing: float


class ConsumptionRow(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    spec: str
    unit: str
    qty: float
    amount: float


class ProjectUsageRow(BaseModel):
    project_id: int
    project_code: str
    project_name: str
    material_kinds: int
    used_qty: float
    used_amount: float
    plan_qty: float
    progress: float
