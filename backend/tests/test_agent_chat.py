"""对话链路自测：/api/agent/chat 的解析、确认、执行与查询。

不需要真模型，也不需要 Dify 在线：脚本会起一个"假 Dify"（只按关键词回信封），
再起一个指向库副本的后端实例，验证的是**我们这一侧**的链路：

    前端 → /api/agent/chat → Dify(拉取) → 解析信封 → 本地建单/查询 → 库内变化

用法（backend 目录）：
    .venv\\Scripts\\python.exe tests\\test_agent_chat.py

真模型的行为由 dify/test_llm.py 覆盖，两者互补。
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
DB_SRC = BACKEND / "wms.db"
DB_TMP = BACKEND / "chat_test.db"
FAKE_PORT = 8899
APP_PORT = 8013

passed = 0
failed = []


def check(name, cond, detail=""):
    global passed
    if cond:
        passed += 1
        print("  [OK]   %s" % name)
    else:
        failed.append(name)
        print("  [FAIL] %s  %s" % (name, detail))


# ---------------------------------------------------------------- 假 Dify


def envelope(action, extra=None):
    body = {"action": action}
    body.update(extra or {})
    return "```wms\n%s\n```" % json.dumps(body, ensure_ascii=False)


TRANSFER_PLAN = {
    "intent": "transfer",
    "material_id": 1,
    "material_code": "CL010001",
    "material_name": "螺纹钢筋 HRB400 φ12",
    "unit": "t",
    "qty": 5,
    "unit_price": 4180,
    "amount": 20900,
    "from_warehouse_id": 1,
    "from_warehouse_name": "中心材料库",
    "to_warehouse_id": 2,
    "to_warehouse_name": "一号线现场库",
    "reason": "allocate",
    "summary": "移库 ｜ 5 吨 螺纹钢筋 HRB400 φ12 ｜ 中心材料库 → 一号线现场库",
}


class FakeDify(BaseHTTPRequestHandler):
    """按最后一句话决定回什么，够覆盖四条分支。"""

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or "{}")
        query = (body.get("query") or "").strip()
        conversation_id = body.get("conversation_id") or "fake-conv-1"

        if "确认" in query:
            text = "**已确认，正在后台执行**\n\n" + envelope("execute", {"plan": TRANSFER_PLAN})
        elif "多少" in query or "查询" in query:
            text = "**已生成查询语句**\n\n" + envelope(
                "query", {"sql": "select w.name, i.qty from inventory i join warehouse w on w.id=i.warehouse_id"}
            )
        elif "库存不足" in query:
            text = "**已确认**\n\n" + envelope(
                "execute",
                {
                    "plan": dict(
                        TRANSFER_PLAN,
                        qty=9999,
                        summary="移库 ｜ 9999 吨 螺纹钢筋 HRB400 φ12 ｜ 中心材料库 → 一号线现场库",
                    )
                },
            )
        else:
            text = (
                "【确认单】移库 ｜ 5 吨 螺纹钢筋 HRB400 φ12 ｜ 中心材料库 → 一号线现场库\n\n"
                + envelope("confirm", {"plan": TRANSFER_PLAN})
            )

        # 流式请求：按 SSE 分帧回，正文与信封分两片，用来验证"信封不外泄"
        if body.get("response_mode") == "streaming":
            cut = text.find("```wms")
            head = text[:cut] if cut >= 0 else text
            tail = text[cut:] if cut >= 0 else ""
            frames = [
                {"event": "workflow_started", "data": {}},
                {"event": "node_started", "data": {"title": "统一输入"}},
                {"event": "node_started", "data": {"title": "意图与要素解析"}},
            ]
            for piece in (head, tail):
                if piece:
                    frames.append({"event": "message", "answer": piece, "conversation_id": conversation_id})
            frames.append({"event": "message_end", "conversation_id": conversation_id})
            raw = "".join("data: %s\n\n" % json.dumps(f, ensure_ascii=False) for f in frames).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            self.wfile.flush()
            return

        payload = json.dumps(
            {
                "event": "message",
                "message_id": "fake-msg",
                "conversation_id": conversation_id,
                "answer": text,
            },
            ensure_ascii=False,
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):  # 静默
        pass


# ---------------------------------------------------------------- 帮助函数


def post(path, body, timeout=30):
    request = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (APP_PORT, path),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def post_stream(path, body, timeout=30):
    """读 SSE，返回 [(event, data), ...]。"""
    request = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (APP_PORT, path),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    events = []
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        buffer = ""
        for raw in resp:
            buffer += raw.decode("utf-8", "replace")
            while "\n\n" in buffer:
                block, buffer = buffer.split("\n\n", 1)
                event, data = "message", ""
                for line in block.split("\n"):
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data += line[5:].strip()
                if data:
                    events.append((event, json.loads(data)))
    return events


def q(sql, args=()):
    conn = sqlite3.connect("file:%s?mode=ro" % DB_TMP, uri=True)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def qty(warehouse_id, material_id):
    rows = q("select qty from inventory where warehouse_id=? and material_id=?", (warehouse_id, material_id))
    return float(rows[0][0]) if rows else 0.0


def wait_health(deadline=30):
    for _ in range(deadline * 2):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/health" % APP_PORT, timeout=1):
                return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    if not DB_SRC.exists():
        print("找不到 wms.db，先跑一次后端或 seed.py")
        return 2

    shutil.copyfile(DB_SRC, DB_TMP)
    for suffix in ("-wal", "-shm"):
        Path(str(DB_TMP) + suffix).unlink(missing_ok=True)

    fake = HTTPServer(("127.0.0.1", FAKE_PORT), FakeDify)
    threading.Thread(target=fake.serve_forever, daemon=True).start()

    env = dict(os.environ)
    env.update(
        DATABASE_URL="sqlite:///./chat_test.db",
        DIFY_BASE_URL="http://127.0.0.1:%d" % FAKE_PORT,
        DIFY_API_KEY="test-key",
    )
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(APP_PORT), "--log-level", "warning"],
        cwd=str(BACKEND),
        env=env,
    )

    try:
        if not wait_health():
            print("后端没起来，检查端口 %d 是否被占用" % APP_PORT)
            return 2

        # 为了让移库有货，先直接给中心材料库灌 10 吨（走接口，保持流水一致）
        post(
            "/api/agent/execute",
            {
                "dry_run": False,
                "intent": "inbound",
                "operator": "测试",
                "plan": {"intent": "inbound", "material_id": 1, "qty": 10, "warehouse_id": 1, "in_type": "purchase"},
            },
        )
        base_from = qty(1, 1)
        base_to = qty(2, 1)

        print("\n[1] 第一轮：出确认单，不动库")
        ledger_before = q("select count(*) from stock_ledger")[0][0]
        r = post("/api/agent/chat", {"message": "把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库"})
        check("ok", r.get("ok") is True, r)
        check("action=confirm", r.get("action") == "confirm", r.get("action"))
        check("带回计划", isinstance(r.get("plan"), dict) and r["plan"].get("material_id") == 1)
        check("回复里没有 wms 代码块", "```wms" not in (r.get("reply") or ""))
        check("库存未变", qty(1, 1) == base_from and qty(2, 1) == base_to)
        check("没写流水", q("select count(*) from stock_ledger")[0][0] == ledger_before)
        conversation = r.get("conversation_id")

        print("\n[2] 第二轮：确认后本地建单")
        r = post("/api/agent/chat", {"message": "确认", "conversation_id": conversation})
        check("ok", r.get("ok") is True, r)
        check("action=done", r.get("action") == "done", r.get("action"))
        order_no = r.get("order_no") or ""
        check("单号 YK 开头", order_no.startswith("YK"), order_no)
        check("移出仓 -5", qty(1, 1) == base_from - 5, qty(1, 1))
        check("移入仓 +5", qty(2, 1) == base_to + 5, qty(2, 1))
        check("两条流水", q("select count(*) from stock_ledger")[0][0] == ledger_before + 2)
        check("单据已确认", q("select status from transfer_order where order_no=?", (order_no,))[0][0] == "confirmed")
        check("回复带结存", "中心材料库" in (r.get("reply") or ""), r.get("reply"))

        print("\n[3] 查询分支：本地执行 SELECT")
        r = post("/api/agent/chat", {"message": "中心材料库现在有多少水泥？", "conversation_id": conversation})
        check("ok", r.get("ok") is True, r)
        check("action=answer", r.get("action") == "answer", r.get("action"))
        check("有 rows", isinstance(r.get("rows"), list) and len(r["rows"]) > 0)
        check("自动补 LIMIT", str(r.get("sql", "")).lower().endswith("limit 200"), r.get("sql"))

        print("\n[4] 失败要如实回话，且不留脏数据")
        ledger_before = q("select count(*) from stock_ledger")[0][0]
        draft_before = q("select count(*) from transfer_order where status='draft'")[0][0]
        r = post("/api/agent/chat", {"message": "库存不足也要试一下", "conversation_id": conversation})
        check("ok=false", r.get("ok") is False, r)
        check("错误码", r.get("error") == "INSUFFICIENT_STOCK", r.get("error"))
        check("提示带可用量", "可用量不足" in (r.get("reply") or ""), r.get("reply"))
        check("库存未变", qty(1, 1) == base_from - 5, qty(1, 1))
        check("没有新流水", q("select count(*) from stock_ledger")[0][0] == ledger_before)
        check("没有草稿残单", q("select count(*) from transfer_order where status='draft'")[0][0] == draft_before)

        print("\n[5] 空白消息直接拒掉，不打扰模型")
        r = post("/api/agent/chat", {"message": "   "})
        check("ok=false", r.get("ok") is False, r)
        check("action=error", r.get("action") == "error", r.get("action"))
        check("给出人话提示", "请输入" in (r.get("reply") or ""), r.get("reply"))

        print("\n[6] 流式：先出进度、再出正文、信封不外泄")
        events = post_stream("/api/agent/chat/stream", {"message": "把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库"})
        names = [name for name, _ in events]
        labels = [data.get("label") for name, data in events if name == "stage"]
        deltas = [data.get("text") or "" for name, data in events if name == "delta"]
        finals = [data for name, data in events if name == "final"]

        check("有 stage 事件", "stage" in names, names)
        check("stage 用节点名转人话", "正在理解你的意思" in labels, labels)
        check("有 delta 事件", len(deltas) >= 1, len(deltas))
        check("delta 不含 wms 信封", all("```wms" not in text for text in deltas), deltas)
        check("delta 不含信封里的 action 字段", all('"action"' not in text for text in deltas))
        check("以 final 收尾", names and names[-1] == "final", names[-3:])
        check("final 只有一条", len(finals) == 1, len(finals))

        final = finals[0] if finals else {}
        check("final ok=true", final.get("ok") is True, final)
        check("final action=confirm", final.get("action") == "confirm", final.get("action"))
        check("final 带回计划", isinstance(final.get("plan"), dict) and final["plan"].get("material_id") == 1)
        check("final 带回会话号", bool(final.get("conversation_id")), final.get("conversation_id"))
        check(
            "流出的正文与 final 正文一致",
            "".join(deltas).strip() == (final.get("reply") or "").strip(),
            (("".join(deltas))[:40], (final.get("reply") or "")[:40]),
        )
        check("确认单未动库存", q("select count(*) from transfer_order where status='draft'")[0][0] == draft_before)

        print("\n[7] 流式查询：final 带 rows 与可执行 SQL")
        events = post_stream("/api/agent/chat/stream", {"message": "中心材料库现在有多少水泥？"})
        final = [data for name, data in events if name == "final"][0]
        check("action=answer", final.get("action") == "answer", final.get("action"))
        check("带 rows", isinstance(final.get("rows"), list) and len(final["rows"]) > 0)
        check("正文非空", bool((final.get("reply") or "").strip()), (final.get("reply") or "")[:60])
        # SQL 属于信封内容，正文里不该出现；前端另用表格展示结果
        check("final 的 sql 字段可用", str(final.get("sql") or "").lower().startswith("select"), final.get("sql"))

    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()
        fake.shutdown()
        for path in (DB_TMP, Path(str(DB_TMP) + "-wal"), Path(str(DB_TMP) + "-shm")):
            path.unlink(missing_ok=True)

    print("\n" + "=" * 50)
    print("通过 %d 项，失败 %d 项" % (passed, len(failed)))
    for name in failed:
        print("  - " + name)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
