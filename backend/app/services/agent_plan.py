"""智能体计划的执行服务。

两处入口共用：
- `routers/agent.py`  —— POST /api/agent/execute（Dify 主动回调，本机联调/其他调用方）
- `routers/agent_chat.py` —— POST /api/agent/chat（后端拉取 Dify 输出后本地执行，正式链路）

约定与界面开单一致：写操作只按结构化 plan 走 `services.stock` 的单据确认链路，
SQL 只做留痕；查询在服务端再过一遍只读闸门，不依赖上游校验。
"""

import logging
import re
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import (
    InboundItem,
    InboundOrder,
    Inventory,
    OutboundItem,
    OutboundOrder,
    Project,
    TransferItem,
    TransferOrder,
    Warehouse,
)
from .code_rule import next_no
from .stock import (
    StockError,
    StockService,
    confirm_inbound,
    confirm_outbound,
    confirm_transfer,
)
from .order_items import ItemError, normalize_item

logger = logging.getLogger(__name__)

INTENTS = ("inbound", "outbound", "transfer", "query")
WRITE_INTENTS = ("inbound", "outbound", "transfer")
INTENT_LABEL = {"inbound": "入库", "outbound": "出库", "transfer": "移库"}

# 查询允许触达的表。刻意不含 sys_user / code_rule：智能体没有理由读账号与单号规则
READONLY_TABLES = {
    "material", "warehouse", "project", "project_material",
    "inventory", "stock_ledger",
    "inbound_order", "inbound_item",
    "outbound_order", "outbound_item",
    "transfer_order", "transfer_item",
    "stocktake", "stocktake_item",
    "dict_type", "dict_item",
}

FORBIDDEN_WORDS = (
    "insert", "update", "delete", "drop", "alter", "create", "replace",
    "attach", "detach", "pragma", "vacuum", "truncate", "grant", "reindex",
)


class AgentError(Exception):
    """计划不合法或执行被业务规则拒绝。code 直接回给调用方。"""

    def __init__(self, message: str, code: str = "BAD_PLAN", extra: dict | None = None):
        self.message = message
        self.code = code
        self.extra = extra or {}
        super().__init__(message)


# ---------------------------------------------------------------- plan 取值


def _need(plan: dict, key: str, label: str):
    value = plan.get(key)
    if value in (None, "", 0):
        raise AgentError("计划缺少%s" % label, "BAD_PLAN")
    return value


def _build_item(db: Session, plan: dict) -> dict:
    """单行明细。规则与界面开单同源（services/order_items），只是错误码换成本层的。"""
    try:
        return normalize_item(
            db,
            material_id=_need(plan, "material_id", "材料"),
            qty=_need(plan, "qty", "数量"),
            unit_price=plan.get("unit_price") or 0,
            remark=(plan.get("remark") or "")[:255],
        )
    except ItemError as exc:
        raise AgentError(exc.message, "BAD_PLAN") from exc


def _warehouse(db: Session, plan: dict, key: str, label: str) -> Warehouse:
    warehouse_id = _need(plan, key, label)
    row = db.get(Warehouse, warehouse_id)
    if row is None:
        raise AgentError("%s %s 不存在" % (label, warehouse_id), "BAD_PLAN")
    return row


# ---------------------------------------------------------------- 写操作


def _write_inbound(db: Session, plan: dict, operator: str) -> InboundOrder:
    warehouse = _warehouse(db, plan, "warehouse_id", "收货仓库")
    order = InboundOrder(
        order_no=next_no(db, "inbound"),
        warehouse_id=warehouse.id,
        in_type=(plan.get("in_type") or "purchase").strip(),
        supplier=(plan.get("supplier") or "")[:128],
        remark=(plan.get("remark") or "")[:255],
        created_by=operator,
    )
    order.items.append(InboundItem(**_build_item(db, plan)))
    db.add(order)
    db.flush()
    confirm_inbound(db, order, operator=operator)
    db.commit()
    db.refresh(order)
    return order


def _write_outbound(db: Session, plan: dict, operator: str) -> OutboundOrder:
    warehouse = _warehouse(db, plan, "warehouse_id", "出库仓库")
    out_type = (plan.get("out_type") or "project").strip()
    project_id = plan.get("project_id")
    if out_type == "project":
        if not project_id:
            raise AgentError("项目领用必须指定项目", "BAD_PLAN")
        if db.get(Project, project_id) is None:
            raise AgentError("项目 %s 不存在" % project_id, "BAD_PLAN")
    else:
        project_id = None  # 非项目领用不挂项目，避免统计口径混淆

    order = OutboundOrder(
        order_no=next_no(db, "outbound"),
        warehouse_id=warehouse.id,
        out_type=out_type,
        project_id=project_id,
        remark=(plan.get("remark") or "")[:255],
        created_by=operator,
    )
    order.items.append(OutboundItem(**_build_item(db, plan)))
    db.add(order)
    db.flush()
    confirm_outbound(db, order, operator=operator)
    db.commit()
    db.refresh(order)
    return order


def _write_transfer(db: Session, plan: dict, operator: str) -> TransferOrder:
    source = _warehouse(db, plan, "from_warehouse_id", "移出仓库")
    target = _warehouse(db, plan, "to_warehouse_id", "移入仓库")
    if source.id == target.id:
        raise AgentError("移出仓库与移入仓库不能相同", "BAD_PLAN")

    order = TransferOrder(
        order_no=next_no(db, "transfer"),
        from_warehouse_id=source.id,
        to_warehouse_id=target.id,
        reason=(plan.get("reason") or "allocate").strip(),
        remark=(plan.get("remark") or "")[:255],
        created_by=operator,
    )
    order.items.append(TransferItem(**_build_item(db, plan)))
    db.add(order)
    db.flush()
    confirm_transfer(db, order, operator=operator)
    db.commit()
    db.refresh(order)
    return order


WRITERS = {
    "inbound": _write_inbound,
    "outbound": _write_outbound,
    "transfer": _write_transfer,
}


def snapshot(db: Session, intent: str, plan: dict, material_id: int) -> list[dict]:
    """回显受影响的库存结存，让调用方当场就能核对"数变没变"。"""
    if intent == "transfer":
        pairs = [
            (plan.get("from_warehouse_id"), material_id),
            (plan.get("to_warehouse_id"), material_id),
        ]
    else:
        pairs = [(plan.get("warehouse_id"), material_id)]

    out = []
    for warehouse_id, mat_id in pairs:
        if not warehouse_id or not mat_id:
            continue
        row = db.execute(
            select(Inventory).where(
                Inventory.material_id == mat_id, Inventory.warehouse_id == warehouse_id
            )
        ).scalar_one_or_none()
        warehouse = db.get(Warehouse, warehouse_id)
        out.append(
            {
                "warehouse_id": warehouse_id,
                "warehouse_name": warehouse.name if warehouse else "",
                "material_id": mat_id,
                "qty": float(row.qty) if row else 0.0,
            }
        )
    return out


def execute(db: Session, intent: str, plan: dict, operator: str = "智能助手") -> dict:
    """执行写操作。失败抛 AgentError，事务已回滚。"""
    if intent not in WRITE_INTENTS:
        raise AgentError("不支持的操作类型：%s" % (intent or "空"), "BAD_INTENT")

    plan = dict(plan or {})
    plan.setdefault("intent", intent)

    try:
        order = WRITERS[intent](db, plan, operator)
    except StockError as exc:
        db.rollback()
        available = getattr(exc, "available", None)
        required = getattr(exc, "required", None)
        if available is not None:
            raise AgentError(
                "可用量不足：当前 %s，需要 %s" % (available, required),
                "INSUFFICIENT_STOCK",
                {"available": float(available), "required": float(required)},
            ) from exc
        raise AgentError(str(exc), "STOCK_ERROR") from exc
    except Exception:
        db.rollback()
        logger.exception("智能体写操作失败")
        raise

    material_id = order.items[0].material_id if order.items else None
    return {
        "intent": intent,
        "order_no": order.order_no,
        "message": "%s单 %s 已确认，库存已更新" % (INTENT_LABEL.get(intent, intent), order.order_no),
        "stock": snapshot(db, intent, plan, material_id),
    }


def precheck(db: Session, intent: str, plan: dict) -> str:
    """演练：只校验参数与可用量，不写库。"""
    if intent not in WRITE_INTENTS:
        raise AgentError("不支持的操作类型：%s" % (intent or "空"), "BAD_INTENT")

    plan = dict(plan or {})
    material_id = _need(plan, "material_id", "材料")
    qty = _need(plan, "qty", "数量")
    _build_item(db, plan)  # 复用材料存在性、停用、数量为正的校验

    if intent == "inbound":
        warehouse = _warehouse(db, plan, "warehouse_id", "收货仓库")
        return "校验通过：可向「%s」入库 %s" % (warehouse.name, qty)

    if intent == "outbound":
        warehouse = _warehouse(db, plan, "warehouse_id", "出库仓库")
        available = StockService.balance(db, material_id, warehouse.id)
        if Decimal(str(qty)) > available:
            raise AgentError(
                "可用量不足：当前 %s，需要 %s" % (available, qty),
                "INSUFFICIENT_STOCK",
                {"available": float(available), "required": float(qty)},
            )
        return "校验通过：「%s」可用 %s，本次出库 %s" % (warehouse.name, available, qty)

    source = _warehouse(db, plan, "from_warehouse_id", "移出仓库")
    target = _warehouse(db, plan, "to_warehouse_id", "移入仓库")
    if source.id == target.id:
        raise AgentError("移出仓库与移入仓库不能相同", "BAD_PLAN")
    available = StockService.balance(db, material_id, source.id)
    if Decimal(str(qty)) > available:
        raise AgentError(
            "可用量不足：当前 %s，需要 %s" % (available, qty),
            "INSUFFICIENT_STOCK",
            {"available": float(available), "required": float(qty)},
        )
    return "校验通过：「%s」可用 %s，本次移出 %s 至「%s」" % (source.name, available, qty, target.name)


# ---------------------------------------------------------------- 只读查询


def guard(sql: str) -> tuple[str, str]:
    """返回 (错误, 可执行语句)。任何一条不满足就终止，不"先执行看看"。"""
    raw = (sql or "").strip()
    if not raw:
        return "查询语句为空", ""
    if "--" in raw or "/*" in raw:
        return "语句里不能带注释", ""

    statement = raw.rstrip(";").strip()
    if ";" in statement:
        return "只允许单条语句", ""

    low = " " + " ".join(statement.lower().split()) + " "
    if not low.strip().startswith("select"):
        return "只允许 SELECT 查询", ""
    for word in FORBIDDEN_WORDS:
        if " %s " % word in low:
            return "语句含禁止的关键字 %s" % word.upper(), ""

    tables = set(re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", statement.lower()))
    unknown = tables - READONLY_TABLES
    if unknown:
        return "表 %s 不在只读白名单内" % "、".join(sorted(unknown)), ""

    if not re.search(r"\blimit\b", statement.lower()):
        statement += " LIMIT 200"
    return "", statement


def query(db: Session, sql: str) -> dict:
    """执行只读查询。被闸门拦下抛 AgentError(SQL_REJECTED)。"""
    error, statement = guard(sql)
    if error:
        raise AgentError(error, "SQL_REJECTED")

    try:
        rows = [dict(r) for r in db.execute(text(statement)).mappings().all()]
    except Exception as exc:
        logger.warning("智能体查询执行失败: %s", exc)
        raise AgentError("查询执行失败：%s" % exc, "SQL_ERROR") from exc

    return {"rows": rows[:200], "row_count": len(rows), "sql": statement}
