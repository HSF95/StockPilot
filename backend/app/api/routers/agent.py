"""智能体执行接口（回调模式）。

Dify 侧的 chatflow 若主动回调本机，用这个入口；正常链路走 `/api/agent/chat`
（后端拉取 Dify 输出后本地执行），两处共用 services/agent_plan 的逻辑。

写操作只按 plan 走服务层，`sql` 字段原样回显、不解释；查询在服务端再过一遍闸门。
"""

import logging

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ...db import get_db
from ...services import agent_plan
from ...services.agent_plan import AgentError
from ..agent_http import check_token, fail, ok

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["智能体"])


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


@router.post("/execute", summary="智能体执行：按结构化计划落库或只读查询")
def execute(
    payload: AgentExecuteIn,
    db: Session = Depends(get_db),
    x_agent_token: str | None = Header(default=None),
):
    check_token(x_agent_token)

    plan = payload.plan.model_dump() if payload.plan else {}
    intent = (payload.intent or plan.get("intent") or "").strip().lower()
    if intent not in agent_plan.INTENTS:
        return fail("不支持的操作类型：%s" % (intent or "空"), "BAD_INTENT")

    operator = (payload.operator or "智能助手").strip()[:32]

    if intent == "query":
        try:
            result = agent_plan.query(db, payload.sql or "")
        except AgentError as exc:
            return fail(exc.message, exc.code, intent="query")
        return ok(
            dry_run=payload.dry_run,
            intent="query",
            rows=result["rows"],
            row_count=result["row_count"],
            sql=result["sql"],
            message="" if result["rows"] else "没有查到符合条件的记录",
        )

    if payload.dry_run:
        try:
            message = agent_plan.precheck(db, intent, plan)
        except AgentError as exc:
            return fail(exc.message, exc.code, intent=intent, **exc.extra)
        return ok(dry_run=True, intent=intent, message="演练模式 · %s" % message, order_no=None, rows=None)

    try:
        result = agent_plan.execute(db, intent, plan, operator)
    except AgentError as exc:
        return fail(exc.message, exc.code, intent=intent, **exc.extra)
    except Exception as exc:  # 兜底：服务层已回滚，这里只负责把原因说清楚
        logger.exception("agent 写操作失败")
        return fail("执行失败：%s" % exc, "BACKEND_ERROR", intent=intent)

    return ok(
        dry_run=False,
        intent=intent,
        order_no=result["order_no"],
        message=result["message"],
        rows=None,
        stock=result["stock"],
    )
