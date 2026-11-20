"""智能体执行接口 —— Dify chatflow 的落点。

Dify 侧「用户确认」之后调用 `POST /api/agent/execute`，两种模式：

- `dry_run=true`：只做参数与可用量校验，不写库，用于演练、联调、以及导入后的连通性自检；
- `dry_run=false`：按 `plan` 走单据确认链路，与界面开单共用同一套校验、流水与冲正。

四条硬约定：

1. **不执行上游传来的 sql。** 写操作只认结构化 `plan`，`sql` 原样回显留作审计与人工复核。
   绕过 services.stock 就没有可用量校验、项目领用累计、作废冲正，失败方式不可控。
2. **查询语句在服务端再过一遍闸门。** 单条 SELECT、只读表白名单、强制 LIMIT，
   不因为"Dify 那边已经校验过"就免检——上游能改，收口只能在自己这里。
3. **业务失败一律 HTTP 200 + `ok=false`。** 让 Dify 的 HTTP 节点能把失败原因当数据读，
   而不是当传输错误降级成一句"请求失败"。
4. **接口默认无鉴权**（本期约定）。设了 `WMS_AGENT_TOKEN` 环境变量后，
   调用方必须带 `X-Agent-Token` 头，算是给内网开一道门栓。
"""

import logging
import re

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ...config import settings
from ...db import get_db
from ...models import (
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
from ...schemas import OrderItemIn
from ...services.code_rule import next_no
from ...services.stock import (
    InsufficientStock,
    StockError,
    StockService,
    confirm_inbound,
    confirm_outbound,
    confirm_transfer,
)
from ..errors import ApiError
from ..order_utils import build_items

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["智能体"])

INTENTS = ("inbound", "outbound", "transfer", "query")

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

INTENT_LABEL = {"inbound": "入库", "outbound": "出库", "transfer": "移库"}


# ---------------------------------------------------------------- 请求体


class AgentPlan(BaseModel):
    """结构化计划。字段与 dify/nodes/parse_router.py 产出的 plan_json 对齐。

    extra="ignore"：计划里还带着 material_name、summary 这类展示字段，
    后端只取自己认识的部分，不因为多几个键就 422。
    """

    model_config = ConfigDict(extra="ignore")

    intent: str = ""
    material_id: int | None = None
    qty: float | None = None
    unit_price: float | None = None
    remark: str = ""

    warehouse_id: int | None = None
    in_type: str = "purchase"
    supplier: str = ""

    out_type: str = "project"
    project_id: int | None = None

    from_warehouse_id: int | None = None
    to_warehouse_id: int | None = None
    reason: str = "allocate"

    question: str = ""


class AgentExecuteIn(BaseModel):
    dry_run: bool = True
    intent: str = ""
    operator: str = "智能助手"
    plan: AgentPlan | None = None
    sql: str | None = None


# ---------------------------------------------------------------- 响应


def _reply(body: dict) -> JSONResponse:
    return JSONResponse(status_code=200, content=jsonable_encoder(body))


def _ok(**kwargs) -> JSONResponse:
    payload = {"ok": True}
    payload.update(kwargs)
    return _reply(payload)


def _fail(message: str, error: str = "BAD_REQUEST", **kwargs) -> JSONResponse:
    payload = {"ok": False, "message": message, "error": error, "rows": None, "order_no": None}
    payload.update(kwargs)
    return _reply(payload)


def _check_token(token: str | None) -> None:
    expected = settings.agent_token
    if expected and token != expected:
        raise HTTPException(status_code=401, detail="智能体令牌不正确")


# ---------------------------------------------------------------- 计划到单据


def _need(value, message: str):
    if value in (None, "", 0):
        raise ApiError(message, code=40061)
    return value


def _item(plan: AgentPlan) -> OrderItemIn:
    material_id = _need(plan.material_id, "计划缺少材料")
    qty = _need(plan.qty, "计划缺少数量")
    if qty <= 0:
        raise ApiError("数量必须大于 0", code=40054)
    try:
        return OrderItemIn(
            material_id=material_id,
            qty=qty,
            unit_price=plan.unit_price or 0,
            remark=(plan.remark or "")[:255],
        )
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        raise ApiError(f"计划字段不合法：{first.get('msg', '')}", code=40061) from exc


def _warehouse(db: Session, warehouse_id: int | None, label: str) -> Warehouse:
    row = db.get(Warehouse, _need(warehouse_id, f"计划缺少{label}"))
    if row is None:
        raise ApiError(f"{label} {warehouse_id} 不存在", code=40411, status_code=404)
    return row


def _write_inbound(db: Session, plan: AgentPlan, operator: str) -> InboundOrder:
    warehouse = _warehouse(db, plan.warehouse_id, "收货仓库")
    order = InboundOrder(
        order_no=next_no(db, "inbound"),
        warehouse_id=warehouse.id,
        in_type=(plan.in_type or "purchase").strip(),
        supplier=(plan.supplier or "")[:128],
        remark=(plan.remark or "")[:255],
        created_by=operator,
    )
    for data in build_items(db, [_item(plan)]):
        order.items.append(InboundItem(**data))
    db.add(order)
    db.flush()
    confirm_inbound(db, order, operator=operator)
    db.commit()
    db.refresh(order)
    return order


def _write_outbound(db: Session, plan: AgentPlan, operator: str) -> OutboundOrder:
    warehouse = _warehouse(db, plan.warehouse_id, "出库仓库")
    out_type = (plan.out_type or "project").strip()
    project_id = plan.project_id
    if out_type == "project":
        project_id = _need(project_id, "项目领用必须指定项目")
        if db.get(Project, project_id) is None:
            raise ApiError(f"项目 {project_id} 不存在", code=40431, status_code=404)
    else:
        project_id = None  # 非项目领用不挂项目，避免统计口径混淆

    order = OutboundOrder(
        order_no=next_no(db, "outbound"),
        warehouse_id=warehouse.id,
        out_type=out_type,
        project_id=project_id,
        remark=(plan.remark or "")[:255],
        created_by=operator,
    )
    for data in build_items(db, [_item(plan)]):
        order.items.append(OutboundItem(**data))
    db.add(order)
    db.flush()
    confirm_outbound(db, order, operator=operator)
    db.commit()
    db.refresh(order)
    return order


def _write_transfer(db: Session, plan: AgentPlan, operator: str) -> TransferOrder:
    source = _warehouse(db, plan.from_warehouse_id, "移出仓库")
    target = _warehouse(db, plan.to_warehouse_id, "移入仓库")
    if source.id == target.id:
        raise ApiError("移出仓库与移入仓库不能相同", code=40062)

    order = TransferOrder(
        order_no=next_no(db, "transfer"),
        from_warehouse_id=source.id,
        to_warehouse_id=target.id,
        reason=(plan.reason or "allocate").strip(),
        remark=(plan.remark or "")[:255],
        created_by=operator,
    )
    for data in build_items(db, [_item(plan)]):
        order.items.append(TransferItem(**data))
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


def _snapshot(db: Session, intent: str, plan: AgentPlan, material_id: int) -> list[dict]:
    """回显受影响的库存结存，让调用方当场就能核对"数变没变"。"""
    pairs: list[tuple[int, int]] = []
    if intent == "transfer":
        pairs = [(plan.from_warehouse_id, material_id), (plan.to_warehouse_id, material_id)]
    else:
        pairs = [(plan.warehouse_id, material_id)]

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


# ---------------------------------------------------------------- 预检（dry_run）


def _precheck(db: Session, intent: str, plan: AgentPlan) -> str:
    material_id = _need(plan.material_id, "计划缺少材料")
    qty = _need(plan.qty, "计划缺少数量")
    build_items(db, [_item(plan)])  # 复用材料存在性、停用、数量为正的校验

    if intent == "inbound":
        warehouse = _warehouse(db, plan.warehouse_id, "收货仓库")
        return f"校验通过：可向「{warehouse.name}」入库 {qty}"

    if intent == "outbound":
        warehouse = _warehouse(db, plan.warehouse_id, "出库仓库")
        available = StockService.balance(db, material_id, warehouse.id)
        if qty > available:
            raise InsufficientStock(material_id, warehouse.id, available, qty)
        return f"校验通过：「{warehouse.name}」可用 {available}，本次出库 {qty}"

    source = _warehouse(db, plan.from_warehouse_id, "移出仓库")
    target = _warehouse(db, plan.to_warehouse_id, "移入仓库")
    if source.id == target.id:
        raise ApiError("移出仓库与移入仓库不能相同", code=40062)
    available = StockService.balance(db, material_id, source.id)
    if qty > available:
        raise InsufficientStock(material_id, source.id, available, qty)
    return f"校验通过：「{source.name}」可用 {available}，本次移出 {qty} 至「{target.name}」"


# ---------------------------------------------------------------- 查询闸门


def _guard(sql: str) -> tuple[str, str]:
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
        if f" {word} " in low:
            return f"语句含禁止的关键字 {word.upper()}", ""

    tables = set(re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", statement.lower()))
    unknown = tables - READONLY_TABLES
    if unknown:
        return "表 %s 不在只读白名单内" % "、".join(sorted(unknown)), ""

    if not re.search(r"\blimit\b", statement.lower()):
        statement += " LIMIT 200"
    return "", statement


def _run_query(db: Session, payload: AgentExecuteIn) -> JSONResponse:
    error, statement = _guard(payload.sql or "")
    if error:
        return _fail(error, "SQL_REJECTED", intent="query")

    try:
        rows = [dict(r) for r in db.execute(text(statement)).mappings().all()]
    except Exception as exc:  # 语法错、字段不存在等，交回给模型复述
        logger.warning("agent 查询执行失败: %s", exc)
        return _fail(f"查询执行失败：{exc}", "SQL_ERROR", intent="query")

    return _ok(
        dry_run=payload.dry_run,
        intent="query",
        rows=rows[:200],
        row_count=len(rows),
        sql=statement,
        message="" if rows else "没有查到符合条件的记录",
    )


# ---------------------------------------------------------------- 主入口


@router.post("/execute", summary="智能体执行：按结构化计划落库或只读查询")
def execute(
    payload: AgentExecuteIn,
    db: Session = Depends(get_db),
    x_agent_token: str | None = Header(default=None),
):
    _check_token(x_agent_token)

    plan = payload.plan or AgentPlan()
    intent = (payload.intent or plan.intent or "").strip().lower()
    if intent not in INTENTS:
        return _fail(f"不支持的操作类型：{intent or '空'}", "BAD_INTENT")

    if intent == "query":
        # 查询只读，dry_run 不改变行为：不写库这件事对它天然成立
        return _run_query(db, payload)

    operator = (payload.operator or "智能助手").strip()[:32]

    if payload.dry_run:
        try:
            message = _precheck(db, intent, plan)
        except InsufficientStock as exc:
            return _fail(
                f"可用量不足：当前 {exc.available}，需要 {exc.required}",
                "INSUFFICIENT_STOCK",
                intent=intent,
            )
        except (ApiError, StockError) as exc:
            return _fail(getattr(exc, "message", str(exc)), "BAD_PLAN", intent=intent)
        return _ok(dry_run=True, intent=intent, message=f"演练模式 · {message}", order_no=None, rows=None)

    try:
        order = WRITERS[intent](db, plan, operator)
    except InsufficientStock as exc:
        db.rollback()
        return _fail(
            f"可用量不足：当前 {exc.available}，需要 {exc.required}",
            "INSUFFICIENT_STOCK",
            intent=intent,
        )
    except (ApiError, StockError) as exc:
        db.rollback()
        return _fail(getattr(exc, "message", str(exc)), "BAD_PLAN", intent=intent)
    except Exception as exc:
        db.rollback()
        logger.exception("agent 写操作失败")
        return _fail(f"执行失败：{exc}", "BACKEND_ERROR", intent=intent)

    label = INTENT_LABEL.get(intent, intent)
    stock = _snapshot(db, intent, plan, order.items[0].material_id)
    return _ok(
        dry_run=False,
        intent=intent,
        order_no=order.order_no,
        message=f"{label}单 {order.order_no} 已确认，库存已更新",
        rows=None,
        stock=stock,
    )
