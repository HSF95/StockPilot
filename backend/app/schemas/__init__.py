"""schemas 包：出入参模型统一从这里导出。"""

from .auth import LoginIn, LoginOut, UserOut
from .common import IdsIn, Page, StatusIn
from .config import CodeRuleIn, CodeRuleOut, DictItemIn, DictItemOut, DictTypeIn, DictTypeOut
from .inventory import (
    ConsumptionRow,
    InventoryOut,
    InventorySummary,
    LedgerOut,
    ProjectUsageRow,
    ReceiptIssueRow,
    StockAlertOut,
)
from .master import (
    MaterialIn,
    MaterialOut,
    ProjectIn,
    ProjectMaterialDetail,
    ProjectMaterialIn,
    ProjectMaterialOut,
    ProjectOut,
    ProjectUsageRecord,
    WarehouseIn,
    WarehouseOut,
)
from .order import (
    InboundIn,
    InboundOut,
    OrderItemIn,
    OrderItemOut,
    OutboundIn,
    OutboundOut,
    TransferIn,
    TransferOut,
)
from .stocktake import StocktakeIn, StocktakeItemOut, StocktakeItemUpdate, StocktakeOut

__all__ = [
    "LoginIn", "LoginOut", "UserOut",
    "IdsIn", "Page", "StatusIn",
    "CodeRuleIn", "CodeRuleOut", "DictItemIn", "DictItemOut", "DictTypeIn", "DictTypeOut",
    "ConsumptionRow", "InventoryOut", "InventorySummary", "LedgerOut", "ProjectUsageRow",
    "ReceiptIssueRow", "StockAlertOut",
    "MaterialIn", "MaterialOut", "ProjectIn", "ProjectMaterialDetail", "ProjectMaterialIn",
    "ProjectMaterialOut", "ProjectOut", "ProjectUsageRecord", "WarehouseIn", "WarehouseOut",
    "InboundIn", "InboundOut", "OrderItemIn", "OrderItemOut", "OutboundIn", "OutboundOut",
    "TransferIn", "TransferOut",
    "StocktakeIn", "StocktakeItemOut", "StocktakeItemUpdate", "StocktakeOut",
]
