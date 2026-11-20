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

两个入口，逻辑共用 `_dispatch`：
- `POST /api/agent/chat`        一次性返回，给脚本与测试用；
- `POST /api/agent/chat/stream` SSE 推送，页面在用：先逐段吐文字、中途报节点进度。
"""

import json
import logging
import re

from fastapi import APIRouter, Depends, Header
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...config import settings
from ...db import SessionLocal, get_db
from ...services import agent_plan, dify
from ...services.agent_plan import AgentError
from ..agent_http import check_token, reply

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["智能体"])

# ```wms {json} ``` —— 语言标记用 wms 而不是 json，避免与回答里其他代码块混淆
ENVELOPE_RE = re.compile(r"```wms\s*(\{.*?\})\s*```", re.S)
ENVELOPE_MARK = "```wms"

MAX_MESSAGE = 500

# 节点标题 → 给用户看的进度文案。只列用户能感知到"在等什么"的节点，
# 赋值、判断这类瞬时节点不报，否则小字会闪得让人眼晕。
STAGE_LABEL = {
    "统一输入": "正在整理你的问题",
    "意图与要素解析": "正在理解你的意思",
    "落库要素校验": "正在核对材料与仓库",
    "生成查询 SQL": "正在组织查询条件",
    "只读闸门": "正在做只读校验",
    "生成写入 SQL": "正在准备执行计划",
    "记录待确认计划": "正在生成确认单",
    "执行后清空待确认": "正在收尾",
}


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


def _dispatch(db: Session, answer: str) -> dict:
    """把 chatflow 的整段回复变成一条可返回的结果。

    流式与非流式共用：流式先把文本吐出去，收齐后再走这里执行真正的动作。
    写操作只在这里发生，且只有 action=execute 一条路径。
    """
    envelope, human = split_envelope(answer)
    action = (envelope.get("action") or "chat").strip()
    base = {"ok": True, "action": action, "reply": human}

    # ---- 写操作：本地建单
    if action == "execute":
        plan = envelope.get("plan")
        if not isinstance(plan, dict):
            base.update(ok=False, action="error", error="BAD_PLAN", reply=human + "\n\n计划格式不对，请重新说一次需求。")
            return base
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
            return base

        base.update(
            ok=True,
            action="done",
            order_no=result["order_no"],
            stock=result["stock"],
            message=result["message"],
            reply="%s\n\n**%s**\n%s" % (human, result["message"], _stock_lines(result["stock"])),
        )
        return base

    # ---- 查询：本地执行（走同一套只读闸门）
    if action == "query":
        sql = envelope.get("sql") or ""
        try:
            result = agent_plan.query(db, sql)
        except AgentError as exc:
            base.update(ok=False, action="error", error=exc.code, reply="%s\n\n查询未执行：%s" % (human, exc.message))
            return base
        base.update(
            action="answer",
            rows=result["rows"],
            row_count=result["row_count"],
            sql=result["sql"],
            reply="%s\n\n%s" % (human, _table_preview(result["rows"]) if result["rows"] else "没有查到符合条件的记录。"),
        )
        return base

    # ---- 其余动作：确认单、追问、取消、闲聊、被拦截，都只是回话
    if action == "confirm" and isinstance(envelope.get("plan"), dict):
        base["plan"] = envelope["plan"]
    return base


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

    result = _dispatch(db, answer.get("answer") or "")
    result["conversation_id"] = answer.get("conversation_id") or payload.conversation_id or ""
    result["message_id"] = answer.get("message_id")
    return reply(result)


def _sse(event: str, data: dict) -> str:
    """SSE 一帧。data 里可能有 Decimal / datetime，先过一遍 jsonable_encoder。"""
    return "event: %s\ndata: %s\n\n" % (event, json.dumps(jsonable_encoder(data), ensure_ascii=False))


@router.post("/chat/stream", summary="自然语言对话（SSE 流式）")
def chat_stream(payload: AgentChatIn, x_agent_token: str | None = Header(default=None)):
    """流式版：边收边推，收齐后再执行动作。

    事件依次可能是：
    - `stage`  当前节点在做什么（用于"正在理解你的意思"这类小字）
    - `delta`  回答正文的增量片段（```wms 信封之前的全部内容）
    - `final`  与非流式接口同样的结果体（含 plan / rows / order_no）
    - `error`  失败原因
    """
    check_token(x_agent_token)
    text = payload.message.strip()

    def gen():
        # 流式响应的生命周期长于依赖注入，这里自己开会话，避免用已回收的 session
        db = SessionLocal()
        raw = ""
        visible = 0
        conv = payload.conversation_id or ""
        try:
            if not text:
                yield _sse("error", {"message": "请输入一句完整的话"})
                return

            for event in dify.stream(text, conv, user=settings.dify_user):
                kind = event.get("event")
                data = event.get("data") or {}
                if kind == "node_started":
                    label = STAGE_LABEL.get((data.get("title") or "").strip())
                    if label:
                        yield _sse("stage", {"label": label})
                elif kind == "message":
                    conv = event.get("conversation_id") or conv
                    piece = event.get("answer") or ""
                    if not piece:
                        continue
                    raw += piece
                    # 信封是给程序读的，不能当正文吐给用户：一旦出现标记就停止外发
                    cut = raw.find(ENVELOPE_MARK)
                    target = cut if cut >= 0 else len(raw)
                    if target > visible:
                        yield _sse("delta", {"text": raw[visible:target]})
                        visible = target
                elif kind in ("message_end", "workflow_finished"):
                    conv = event.get("conversation_id") or conv
                elif kind == "error":
                    yield _sse("error", {"message": event.get("message") or "对话服务返回异常", "conversation_id": conv})
                    return

            result = _dispatch(db, raw)
            result["conversation_id"] = conv
            yield _sse("final", result)
        except dify.DifyError as exc:
            logger.warning("流式调用 Dify 失败: %s", exc)
            yield _sse("error", {"message": str(exc), "conversation_id": conv})
        except Exception as exc:  # 生成器里抛异常会直接断流，兜住并给出可读原因
            logger.exception("流式对话异常")
            yield _sse("error", {"message": "服务内部错误：%s" % exc, "conversation_id": conv})
        finally:
            db.close()

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # 反向代理（若有）不要缓冲，否则前端仍是一整块到达
            "X-Accel-Buffering": "no",
        },
    )
