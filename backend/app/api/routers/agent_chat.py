"""自然语言对话入口（拉取模式）。

链路：前端 → 本接口 → Dify chatflow（拿结构化输出）→ 本地执行 → 前端。

为什么是拉取而不是回调：Dify 部署在单位网段，本机在局域网，回连需要 VPN 回程、
防火墙放行、固定地址三件事同时成立；而"我们调它"只需要出向可达，已经在用。

协议：chatflow 的每条回复末尾附一个 ```wms 代码块，内容是
`{"action": "...", "plan": {...}, "sql": "..."}`。文本在前给人看，代码块在后给程序读。
四类动作：
- confirm  出确认单，前端渲染成表格等用户点确认
- execute  用户已确认，后端拿 plan 建单（写操作只此一条路径）
- query    已生成 SELECT，后端过闸门后执行
- ask / cancel / none / chat / blocked  纯回话，不需要执行
"""

import json
import logging
import re

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...config import settings
from ...db import get_db
from ...services import agent_plan, dify
from ...services.agent_plan import AgentError
from ..agent_http import check_token, ok, reply

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["智能体"])

# ```wms {json} ``` —— 语言标记用 wms 而不是 json，避免与回答里其他代码块混淆
ENVELOPE_RE = re.compile(r"```wms\s*(\{.*?\})\s*```", re.S)

MAX_MESSAGE = 500


class AgentChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)
    conversation_id: str | None = None


def split_envelope(answer: str) -> tuple[dict, str]:
    """取出最后一块 wms 信封，返回 (信封, 去掉信封后给人看的文本)。

    从后往前找，容忍模型在文本里顺手写了个同名代码块的情况。
    """
    blocks = list(ENVELOPE_RE.finditer(answer or ""))
    for match in reversed(blocks):
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("action"):
            human = (answer[: match.start()] + answer[match.end():]).strip()
            return data, human
    return {}, (answer or "").strip()


def _stock_lines(stock: list[dict]) -> str:
    lines = [
        "- %s：%s" % (row.get("warehouse_name") or "仓库 %s" % row.get("warehouse_id"), row.get("qty"))
        for row in stock or []
    ]
    return "\n".join(lines)


def _table_preview(rows: list[dict], limit: int = 10) -> str:
    """把查询结果压成一句人话，避免把整张表糊在对话里（前端另有表格展示）。"""
    if not rows:
        return ""
    keys = list(rows[0].keys())[:4]
    lines = ["- %s" % " ｜ ".join("%s=%s" % (k, rows[0][k]) for k in keys)]
    if len(rows) > limit:
        lines.append("- 共 %d 行，此处只列第一行，完整结果见下表" % len(rows))
    else:
        lines.append("- 共 %d 行" % len(rows))
    return "\n".join(lines)


@router.post("/chat", summary="自然语言对话：解析 → 确认 → 执行")
def chat(
    payload: AgentChatIn,
    db: Session = Depends(get_db),
    x_agent_token: str | None = Header(default=None),
):
    check_token(x_agent_token)

    text = payload.message.strip()
    if not text:
        return reply({"ok": False, "action": "error", "error": "BAD_REQUEST", "reply": "请输入一句完整的话"})

    try:
        answer = dify.chat(text, payload.conversation_id or "", user=settings.dify_user)
    except dify.DifyError as exc:
        logger.warning("调用 Dify 失败: %s", exc)
        return reply(
            {
                "ok": False,
                "action": "error",
                "error": "DIFY_ERROR",
                "reply": "对话服务暂时不可用：%s" % exc,
                "conversation_id": payload.conversation_id or "",
            }
        )

    envelope, human = split_envelope(answer.get("answer") or "")
    action = (envelope.get("action") or "chat").strip()
    conversation_id = answer.get("conversation_id") or payload.conversation_id or ""
    base = {
        "ok": True,
        "action": action,
        "reply": human,
        "conversation_id": conversation_id,
        "message_id": answer.get("message_id"),
    }

    # ---- 写操作：本地建单
    if action == "execute":
        plan = envelope.get("plan")
        if not isinstance(plan, dict):
            base.update(ok=False, action="error", error="BAD_PLAN", reply=human + "\n\n计划格式不对，请重新说一次需求。")
            return reply(base)
        intent = (plan.get("intent") or "").strip().lower()
        try:
            result = agent_plan.execute(db, intent, plan, settings.agent_operator)
        except AgentError as exc:
            base.update(
                ok=False,
                action="error",
                error=exc.code,
                reply="%s\n\n执行未成功：%s" % (human, exc.message),
                message=exc.message,
            )
            return reply(base)

        base.update(
            action="done",
            order_no=result["order_no"],
            stock=result["stock"],
            message=result["message"],
            reply="%s\n\n**%s**\n%s" % (human, result["message"], _stock_lines(result["stock"])),
        )
        return reply(base)

    # ---- 查询：本地执行（走同一套只读闸门）
    if action == "query":
        sql = envelope.get("sql") or ""
        try:
            result = agent_plan.query(db, sql)
        except AgentError as exc:
            base.update(ok=False, action="error", error=exc.code, reply="%s\n\n查询未执行：%s" % (human, exc.message))
            return reply(base)
        base.update(
            action="answer",
            rows=result["rows"],
            row_count=result["row_count"],
            sql=result["sql"],
            reply="%s\n\n%s" % (human, _table_preview(result["rows"]) if result["rows"] else "没有查到符合条件的记录。"),
        )
        return reply(base)

    # ---- 其余动作：确认单、追问、取消、闲聊、被拦截，都只是回话
    if action == "confirm" and isinstance(envelope.get("plan"), dict):
        base["plan"] = envelope["plan"]
    return reply(base)
