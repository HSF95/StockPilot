"""模型包。

main.py 与 seed.py 只需 import 本包，Base.metadata 就包含全部表。
"""

from .config import CodeRule, DictItem, DictType
from .inventory import Inventory, StockLedger
from .master import Material, Project, ProjectMaterial, Warehouse
from .order import (
    InboundItem,
    InboundOrder,
    OutboundItem,
    OutboundOrder,
    TransferItem,
    TransferOrder,
)
from .stocktake import Stocktake, StocktakeItem
from .user import User

__all__ = [
    "CodeRule",
    "DictItem",
    "DictType",
    "Inventory",
    "StockLedger",
    "Material",
    "Project",
    "ProjectMaterial",
    "Warehouse",
    "InboundOrder",
    "InboundItem",
    "OutboundOrder",
    "OutboundItem",
    "TransferOrder",
    "TransferItem",
    "Stocktake",
    "StocktakeItem",
    "User",
]
