# -*- coding: utf-8 -*-
"""生成 Dify chatflow DSL。

用法：
    backend\\.venv\\Scripts\\python.exe dify\\build_dsl.py

产物：dify/wms-query-agent.yml

为什么用脚本生成而不是手写 yml：
1. 节点 id、边、变量引用三者必须完全一致，手写一条错边整个流程就断；
2. 仓库/材料/项目清单要从 wms.db 实时读取，避免提示词与库不一致；
3. 改一处提示词能全量重出，不用在 2000 行 yml 里找。
"""

import io
import json
import os
import sqlite3
import uuid
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DB = ROOT / "backend" / "wms.db"
OUT = HERE / "wms-query-agent.yml"

MODEL_NAME = "/model/Qwen38-27B-FP8"
MODEL_PROVIDER = "yangyaofei/vllm/vllm"
VLLM_PLUGIN = (
    "yangyaofei/vllm:0.2.3@455b644bfcfe0f8d7af1ad191a9e5d0b2d87214b0c6c804012d2d5cccdbbf88a"
)

NS = uuid.UUID("6f1e7d2a-1c4b-4c2e-9a3d-8b5f0c7e2a11")


def uid(name):
    return str(uuid.uuid5(NS, name))


# ----------------------------------------------------------------- 节点 id
_seq = [0]


def nid():
    _seq[0] += 1
    return str(1795000000000 + _seq[0] * 10)


def read_node(name):
    return (HERE / "nodes" / name).read_text(encoding="utf-8")


# ----------------------------------------------------------------- 目录数据
WH_ALIASES = {
    "WH001": ["中心库", "中心仓库", "中心材料仓库", "总部库", "主库", "总库"],
    "WH002": ["现场库", "一号线库", "一号线现场", "现场材料库", "1号线现场库"],
    "WH003": ["周转库", "周转材料仓库", "周转仓"],
}
PJ_ALIASES = {
    "PR26001": ["土建三标", "一号线土建", "一号线三标"],
    "PR26002": ["路面大修", "机场高速", "机场高速大修"],
    "PR26003": ["南沙大桥", "接线工程", "南沙接线"],
    "PR26004": ["日常养护", "沿线设施", "沿线养护"],
}
UNITS = {
    "t": ["t", "吨", "ton"],
    "m3": ["m3", "立方", "立方米", "方", "m³"],
    "m": ["m", "米", "延米"],
    "m2": ["m2", "平方", "平方米", "平米", "m²"],
    "pcs": ["pcs", "个", "件", "只", "块", "张", "根"],
    "set": ["set", "套", "台"],
    "kg": ["kg", "千克", "公斤"],
}
UNIT_CN = {"t": "吨", "m3": "立方米", "m": "米", "m2": "平方米",
           "pcs": "个", "set": "套", "kg": "千克"}


def load_catalog():
    if not DB.exists():
        raise SystemExit("找不到 %s，请先初始化数据库" % DB)
    con = sqlite3.connect(str(DB))
    con.row_factory = sqlite3.Row
    wh = []
    for r in con.execute("select id, code, name, status from warehouse where status=1 order by id"):
        wh.append({"id": r["id"], "code": r["code"], "name": r["name"],
                   "aliases": WH_ALIASES.get(r["code"], [])})
    mat = []
    for r in con.execute(
        "select id, code, name, spec, unit, ref_price, status from material where status=1 order by id"
    ):
        mat.append({"id": r["id"], "code": r["code"], "name": r["name"], "spec": r["spec"] or "",
                    "unit": r["unit"] or "", "ref_price": float(r["ref_price"] or 0)})
    pj = []
    for r in con.execute("select id, code, name, status from project where status=1 order by id"):
        pj.append({"id": r["id"], "code": r["code"], "name": r["name"],
                   "aliases": PJ_ALIASES.get(r["code"], [])})
    con.close()
    return {"warehouses": wh, "materials": mat, "projects": pj, "units": UNITS}


def catalog_prompt_block(cat):
    lines = ["【仓库清单】"]
    for w in cat["warehouses"]:
        alias = ("（也说：" + "、".join(w["aliases"]) + "）") if w["aliases"] else ""
        lines.append("- %s ｜ %s%s" % (w["code"], w["name"], alias))
    lines.append("")
    lines.append("【材料清单】（名称 ｜ 规格 ｜ 编码 ｜ 计量单位）")
    for m in cat["materials"]:
        lines.append("- %s ｜ %s ｜ %s ｜ %s" % (m["name"], m["spec"], m["code"], m["unit"]))
    lines.append("")
    lines.append("【项目清单】")
    for p in cat["projects"]:
        lines.append("- %s ｜ %s" % (p["code"], p["name"]))
    return "\n".join(lines)


# ----------------------------------------------------------------- 构建设施
NODES = []
EDGES = []


def add_node(type_, title, x, y, w=242, h=90, **data):
    i = nid()
    d = {"selected": False, "title": title, "type": type_}
    d.update(data)
    NODES.append({
        "data": d,
        "height": h,
        "id": i,
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "sourcePosition": "right",
        "targetPosition": "left",
        "type": "custom",
        "width": w,
    })
    return i


def add_edge(src, src_type, tgt, tgt_type, handle="source"):
    EDGES.append({
        "data": {"isInIteration": False, "isInLoop": False,
                 "sourceType": src_type, "targetType": tgt_type},
        "id": "%s-%s-%s-target" % (src, handle, tgt),
        "selected": False,
        "source": src,
        "sourceHandle": handle,
        "target": tgt,
        "targetHandle": "target",
        "type": "custom",
        "zIndex": 0,
    })


def prompt(role, text, key):
    return {"id": uid("prompt-" + key + role), "role": role, "text": text}


def llm_node(title, x, y, prompts, *, temperature=0.1, max_tokens=1024,
             memory=False, h=98):
    data = {
        "context": {"enabled": False, "variable_selector": []},
        "model": {
            "completion_params": {
                "temperature": temperature,
                "top_p": 0.8,
                "max_tokens": max_tokens,
                # Qwen3 默认会先输出思考过程，必须关掉，否则 JSON 解析会被打断
                "extra_body": '{"chat_template_kwargs": {"enable_thinking": false}}',
            },
            "mode": "chat",
            "name": MODEL_NAME,
            "provider": MODEL_PROVIDER,
        },
        "prompt_template": prompts,
        "vision": {"enabled": False},
    }
    if memory:
        data["memory"] = {
            "query_prompt_template": "{{#sys.query#}}",
            "role_prefix": {"assistant": "", "user": ""},
            "window": {"enabled": True, "size": 8},
        }
    return add_node("llm", title, x, y, h=h, **data)


def code_node(title, x, y, code, inputs, outputs, h=98):
    data = {
        "code": code,
        "code_language": "python3",
        "outputs": {k: {"children": None, "type": "string"} for k in outputs},
        "variables": [
            {"value_selector": sel, "value_type": "string", "variable": name}
            for name, sel in inputs
        ],
    }
    return add_node("code", title, x, y, h=h, **data)


def answer_node(title, x, y, text, h=103):
    return add_node("answer", title, x, y, h=h, answer=text, variables=[], desc="")


def assigner_node(title, x, y, conv_name, value_selector=None):
    item = {"variable_selector": ["conversation", conv_name]}
    if value_selector is None:
        item.update({"input_type": "constant", "operation": "clear", "value": ""})
    else:
        item.update({"input_type": "variable", "operation": "over-write", "value": value_selector})
    return add_node("assigner", title, x, y, h=98, version="2", items=[item], desc="")


def ifelse_node(title, x, y, cases, h=160):
    return add_node("if-else", title, x, y, h=h, cases=cases)


def cond(cid, selector, op, value, var_type="string"):
    return {
        "comparison_operator": op,
        "id": cid,
        "value": value,
        "varType": var_type,
        "variable_selector": selector,
    }


def case(case_id, conditions, logical="and"):
    return {"case_id": case_id, "conditions": conditions, "id": case_id,
            "logical_operator": logical}


def http_node(title, x, y, url, body_json, h=138):
    return add_node(
        "http-request", title, x, y, h=h,
        authorization={"config": None, "type": "no-auth"},
        body={"data": body_json, "type": "json"},
        headers="Content-Type: application/json",
        method="post",
        params="",
        retry_config={"max_retries": 1, "retry_enabled": False, "retry_interval": 500},
        ssl_verify=False,
        timeout={"max_connect_timeout": 0, "max_read_timeout": 0, "max_write_timeout": 0},
        url=url,
        variables=[],
    )


# ----------------------------------------------------------------- 提示词
def router_system(cat):
    return """你是材料仓库管理系统的对话入口。你的唯一任务是把用户这句话解析成结构化 JSON，交给下游程序执行。你不执行任何操作，也不要输出多余的话。

支持的四类操作：
- inbound 入库：外部材料进入某个仓库
- outbound 出库：材料离开某个仓库（项目领用、报废、盘亏等）
- transfer 移库：同一材料从一个仓库转到另一个仓库
- query 查询：问库存、流水、单据、统计等只读问题（本期不做盘点）

%s

【槽位要求】
- 入库：material_text、qty、warehouse_text
- 出库：material_text、qty、warehouse_text、out_type（默认 project）；out_type 为 project 时还需 project_text
- 移库：material_text、qty、from_warehouse_text、to_warehouse_text
- 查询：把用户想问的事写进 normalized_query，要补全上下文（例如把「还剩多少」补成「中心材料库的螺纹钢筋 HRB400 φ12 还有多少库存」）

【单位】
吨 t、立方米 m3、米 m、平方米 m2、个 pcs、套 set、千克 kg。
用户说的单位要和材料清单里的计量单位一致，不要自行换算。

【硬性规则】
1. 只抽取用户明确说过的信息。没说的一律留空或填 0，绝对不要猜。
2. 材料只写用户提到的名称与规格，不要自己补全编码。用户说「钢」而清单里有多种钢筋时，就原样写「钢」，下游会追问。
3. 一句话里提到多种材料或多次操作时，只取第一项，并在 reply 里说明「一次只能处理一种材料」。
4. 数量必须是正数。用户说「几吨」「一些」这类模糊说法，qty 填 0。
5. 若【当前待确认操作】不为空，且用户这句话是同意（确认、好的、执行、可以、对、行、没问题），action 填 confirm。
6. 用户要放弃（取消、算了、不要了、先不弄），action 填 cancel。
7. 用户确认的同时又改了内容（「确认，不过数量改成 8 吨」），action 填 new，按新内容重新解析全部槽位。
8. 与仓库业务无关的闲聊，intent 填 unknown，reply 里简短说明你能做什么。

【输出】
只输出一个 JSON 对象。不要 markdown 代码块，不要解释文字，不要重复。

{
  "action": "new",
  "intent": "transfer",
  "slots": {
    "material_text": "",
    "qty": 0,
    "unit": "",
    "warehouse_text": "",
    "from_warehouse_text": "",
    "to_warehouse_text": "",
    "project_text": "",
    "out_type": "",
    "in_type": "",
    "supplier": "",
    "reason": "",
    "remark": ""
  },
  "normalized_query": "",
  "reply": ""
}""" % catalog_prompt_block(cat)


SQL_SYSTEM = """你是 SQLite 查询生成器。根据用户问题写一条只读 SELECT 语句。

【表结构】（括号内为字段，只列常用字段）
warehouse(id, code, name, type_code, location, manager, status)
material(id, code, name, spec, unit, category_code, safety_stock, ref_price, status)
project(id, code, name, manager, start_date, end_date, status)
project_material(id, project_id, material_id, plan_qty, used_qty)
inventory(id, material_id, warehouse_id, qty)
stock_ledger(id, material_id, warehouse_id, biz_type, biz_no, qty_change, qty_after, operator, remark, created_at)
inbound_order(id, order_no, warehouse_id, in_type, supplier, status, created_by, confirmed_at, created_at)
inbound_item(id, order_id, material_id, qty, unit_price, amount)
outbound_order(id, order_no, warehouse_id, out_type, project_id, status, created_by, confirmed_at, created_at)
outbound_item(id, order_id, material_id, qty, unit_price, amount)
transfer_order(id, order_no, from_warehouse_id, to_warehouse_id, reason, status, created_by, confirmed_at, created_at)
transfer_item(id, order_id, material_id, qty, unit_price, amount)
dict_type(id, type_code, type_name)
dict_item(id, type_code, item_code, item_name, sort, status)

【口径，必须遵守】
1. inventory 是唯一库存真相。问「某材料某仓有多少」，只查 inventory。
2. 跨材料汇总必须用金额（qty * material.ref_price），不能把不同单位的 qty 相加。
3. 单据表只有意向数量，实际发生看 stock_ledger。问「最近出入库了多少」用 stock_ledger。
4. 统计时要排除已作废单据 status = 'voided'；草稿 status = 'draft' 尚未影响库存。
5. biz_type 取值：IN 入库、OUT 出库、TRANSFER_OUT 移出、TRANSFER_IN 移入、ADJUST 盘点调整。
6. 低库存按材料级合计判定：先按 material_id 汇总 inventory.qty，再与 material.safety_stock 比较（safety_stock = 0 表示不预警）。
7. 名称要 join 出来，不要只返回 id，用户看不懂数字。
8. 必须带 LIMIT，且不超过 200。
9. 只输出一条 SQL，不要解释，不要 markdown 代码块，不要分号。
10. 表名前不要加库名前缀，不要用不存在的字段。
11. 数量方向：stock_ledger.qty_change 对 OUT、TRANSFER_OUT 是负数。统计「出库量」「移出量」时必须转成正数（`-SUM(qty_change)` 或 `SUM(-qty_change)`），并按正数排序。直接 SUM 后降序，会把「出库最多」排成「出库最少」。
12. 「还有多少」「库存是多少」这类问法要返回数字 0，而不是空结果集。用 `SELECT COALESCE((SELECT qty FROM inventory WHERE material_id = X AND warehouse_id = Y), 0) AS qty`，或 LEFT JOIN 后 COALESCE。
13. 用户没给时间范围时说「最近」，按 created_at 取最近 7 天，用 `date('now','-7 days')` 作基准，不要写死日期。

【范例：这类问法照抄结构】
问：中心材料库的螺纹钢筋 HRB400 φ12 还有多少库存
答：
SELECT COALESCE((
    SELECT SUM(i.qty) FROM inventory i
    JOIN material m ON m.id = i.material_id
    JOIN warehouse w ON w.id = i.warehouse_id
    WHERE w.name LIKE '%中心材料库%'
      AND m.name LIKE '%螺纹钢筋%'
      AND m.spec LIKE '%φ12%'
), 0) AS qty

这样写的理由：SUM 在没有任何库存行时返回 NULL，外层 COALESCE 转成 0，
整条语句始终返回一行。不要写成 `LEFT JOIN inventory ... WHERE w.name = '...'`，
WHERE 里过滤被关联表会让左连接退化成内连接，没有库存行时直接返回空集。"""


# ----------------------------------------------------------------- 主流程
def build():
    cat = load_catalog()
    code_catalog = json.dumps(cat, ensure_ascii=False)

    code_pre = read_node("preprocess.py")
    code_parse = read_node("parse_router.py").replace("__CATALOG__", code_catalog)
    code_wsql = read_node("build_write_sql.py")
    code_guard = read_node("guard_query.py")
    code_fmt = read_node("fmt_live.py")

    # ---------- 主链
    start = add_node("start", "开始", 60, 340, h=90, variables=[])
    pre = code_node("统一输入", 340, 340, code_pre,
                    [("query", [start, "sys.query"]), ("pending_raw", ["conversation", "pending_action"])],
                    ["q", "has_pending", "pending_summary", "pending_json"], h=110)
    router = llm_node("意图与要素解析", 640, 320, [
        prompt("system", router_system(cat), "router"),
        prompt("user", "【当前待确认操作】\n{{#%s.pending_summary#}}\n\n【用户输入】\n{{#%s.q#}}" % (pre, pre), "router"),
    ], temperature=0.1, max_tokens=900, memory=True, h=110)
    parse = code_node("落库要素校验", 940, 320, code_parse,
                      [("router_text", [router, "text"]), ("q", [pre, "q"]), ("pending_json", [pre, "pending_json"])],
                      ["route", "intent", "form_md", "ask_text", "reply_text", "plan_json", "query_text"], h=120)
    br = ifelse_node("按意图分流", 1240, 320, [
        case("true", [cond(uid("c1"), [parse, "route"], "is", "fill_form")]),
        case(uid("c2"), [cond(uid("c3"), [parse, "route"], "is", "ask_more")]),
        case(uid("c4"), [cond(uid("c5"), [parse, "route"], "is", "cancel")]),
        case(uid("c6"), [cond(uid("c7"), [parse, "route"], "is", "no_pending")]),
        case(uid("c8"), [cond(uid("c9"), [parse, "route"], "is", "query")]),
        case(uid("c10"), [cond(uid("c11"), [parse, "route"], "is", "confirm")]),
    ], h=300)

    # ---------- 分支：生成确认单
    save = assigner_node("记录待确认计划", 1560, 60, "pending_action", [parse, "plan_json"])
    ans_form = answer_node("输出确认单", 1860, 60, "{{#%s.form_md#}}" % parse, h=140)

    # ---------- 分支：追问
    ans_ask = answer_node("追问缺失项", 1560, 220, "{{#%s.ask_text#}}" % parse, h=140)

    # ---------- 分支：取消
    clear_cancel = assigner_node("清空待确认", 1560, 380, "pending_action", None)
    ans_cancel = answer_node("取消回执", 1860, 380, "{{#%s.reply_text#}}" % parse, h=110)

    # ---------- 分支：无待确认
    ans_none = answer_node("无待确认提示", 1560, 520, "{{#%s.reply_text#}}" % parse, h=110)

    # ---------- 分支：闲聊
    ans_chat = answer_node("能力说明", 1560, 660, """{{#%s.reply_text#}}

---
我能处理这四类请求：
- **入库**：`把 5 吨螺纹钢筋 HRB400 φ12 入到中心材料库`
- **出库**：`从中心材料库给一号线土建三标领 3 吨盘圆钢筋`
- **移库**：`把 2 吨螺纹钢筋 HRB400 φ20 从中心材料库移到周转材料库`
- **查询**：`中心材料库现在还有多少螺纹钢筋`

涉及写数据时，我会先出确认单，你回复「确认」才会执行。""" % parse, h=220)

    # ---------- 分支：查询
    sqlgen = llm_node("生成查询 SQL", 1560, 820, [
        prompt("system", SQL_SYSTEM, "sqlgen"),
        prompt("user", "【用户问题】\n{{#%s.query_text#}}" % parse, "sqlgen"),
    ], temperature=0.0, max_tokens=600, h=110)
    guard = code_node("只读闸门", 1860, 820, code_guard,
                      [("sql_raw", [sqlgen, "text"])],
                      ["sql_ok", "sql", "sql_json", "reason"], h=110)
    q_ok = ifelse_node("查询是否可用", 2160, 820, [
        case("true", [cond(uid("qo1"), [guard, "sql_ok"], "is", "1")]),
    ], h=130)
    q_if = ifelse_node("判断执行模式", 2460, 820, [
        case("true", [cond(uid("q1"), ["env", "wms_exec_mode"], "is", "live")]),
    ], h=130)
    ans_q_block = answer_node("查询被拦截", 2460, 1060, """**这条查询没有通过安全校验，未执行**

{{#%s.reason#}}

可以换个说法再问，例如把「还剩多少」换成「中心材料库的螺纹钢筋还有多少库存」。""" % guard, h=150)
    ans_q_dry = answer_node("查询演练结果", 2760, 960, """**演练模式｜已生成 SQL，未执行**

```sql
{{#%s.sql#}}
```

{{#%s.reason#}}

> 当前环境变量 `wms_exec_mode` 为 `dry_run`。等后端 `/api/agent/execute` 就绪后改成 `live` 即可真正查询。""" % (guard, guard), h=240)
    http_q = http_node("执行查询", 2760, 700,
                       "{{#env.wms_api_base#}}/api/agent/execute",
                       '{"dry_run": false, "intent": "query", "operator": "{{#env.wms_operator#}}", "sql": {{#%s.sql_json#}}}' % guard,
                       h=150)
    fmt_q = code_node("整理查询结果", 3060, 700, code_fmt,
                      [("body", [http_q, "body"]), ("status_code", [http_q, "status_code"]), ("fallback_sql", [guard, "sql"])],
                      ["md"], h=110)
    ans_q_live = answer_node("查询结果", 3360, 700, "{{#%s.md#}}" % fmt_q, h=140)

    # ---------- 分支：确认执行写操作
    wsql = code_node("生成写入 SQL", 1560, 1080, code_wsql,
                     [("plan_json", [parse, "plan_json"]), ("operator", ["env", "wms_operator"])],
                     ["sql_text", "sql_json", "sql_ok", "risk_level", "summary"], h=120)
    w_ok = ifelse_node("计划是否可执行", 1860, 1240, [
        case("true", [cond(uid("wo1"), [wsql, "sql_ok"], "is", "1")]),
    ], h=130)
    w_if = ifelse_node("判断执行模式", 2160, 1240, [
        case("true", [cond(uid("w1"), ["env", "wms_exec_mode"], "is", "live")]),
    ], h=130)
    ans_w_block = answer_node("计划不可执行", 2160, 1520, """**这个操作没有生成可执行的 SQL，未执行**

{{#%s.summary#}}

请补充材料、数量或仓库后重试。""" % wsql, h=150)
    ans_w_dry = answer_node("写入演练结果", 2460, 1420, """**演练模式｜计划已确认，SQL 已生成，但没有写入数据库**

%s

```sql
{{#%s.sql_text#}}
```

> 环境变量 `wms_exec_mode` 为 `dry_run` 时只做推演。改成 `live` 后，回复「确认」会真正建单并变动库存。""" % ("{{#%s.summary#}}" % wsql, wsql), h=260)
    http_w = http_node("执行写入", 2460, 1180,
                       "{{#env.wms_api_base#}}/api/agent/execute",
                       '{"dry_run": false, "intent": "{{#%s.intent#}}", "operator": "{{#env.wms_operator#}}", "plan": {{#%s.plan_json#}}, "sql": {{#%s.sql_json#}}}'
                       % (parse, parse, wsql),
                       h=160)
    fmt_w = code_node("整理执行结果", 2760, 1180, code_fmt,
                      [("body", [http_w, "body"]), ("status_code", [http_w, "status_code"]), ("fallback_sql", [wsql, "sql_text"])],
                      ["md"], h=110)
    clear_done = assigner_node("执行后清空待确认", 3060, 1180, "pending_action", None)
    ans_w_live = answer_node("写入结果", 3360, 1180, "{{#%s.md#}}" % fmt_w, h=140)

    # ---------- 连线
    add_edge(start, "start", pre, "code")
    add_edge(pre, "code", router, "llm")
    add_edge(router, "llm", parse, "code")
    add_edge(parse, "code", br, "if-else")

    h_fill = "true"
    h_ask = uid("c2")
    h_cancel = uid("c4")
    h_none = uid("c6")
    h_query = uid("c8")
    h_confirm = uid("c10")

    add_edge(br, "if-else", save, "assigner", h_fill)
    add_edge(save, "assigner", ans_form, "answer")
    add_edge(br, "if-else", ans_ask, "answer", h_ask)
    add_edge(br, "if-else", clear_cancel, "assigner", h_cancel)
    add_edge(clear_cancel, "assigner", ans_cancel, "answer")
    add_edge(br, "if-else", ans_none, "answer", h_none)
    add_edge(br, "if-else", ans_chat, "answer", "false")
    add_edge(br, "if-else", sqlgen, "llm", h_query)
    add_edge(sqlgen, "llm", guard, "code")
    add_edge(guard, "code", q_ok, "if-else")
    add_edge(q_ok, "if-else", q_if, "if-else", "true")
    add_edge(q_ok, "if-else", ans_q_block, "answer", "false")
    add_edge(q_if, "if-else", http_q, "http-request", "true")
    add_edge(http_q, "http-request", fmt_q, "code")
    add_edge(fmt_q, "code", ans_q_live, "answer")
    add_edge(q_if, "if-else", ans_q_dry, "answer", "false")
    add_edge(br, "if-else", wsql, "code", h_confirm)
    add_edge(wsql, "code", w_ok, "if-else")
    add_edge(w_ok, "if-else", w_if, "if-else", "true")
    add_edge(w_ok, "if-else", ans_w_block, "answer", "false")
    add_edge(w_if, "if-else", http_w, "http-request", "true")
    add_edge(http_w, "http-request", fmt_w, "code")
    add_edge(fmt_w, "code", clear_done, "assigner")
    add_edge(clear_done, "assigner", ans_w_live, "answer")
    add_edge(w_if, "if-else", ans_w_dry, "answer", "false")

    doc = {
        "app": {
            "description": "用一句话完成材料入库、出库、移库与库存查询，写操作先出确认单再执行。",
            "icon": "📦",
            "icon_background": "#E0F2FE",
            "icon_type": "emoji",
            "mode": "advanced-chat",
            "name": "仓库数据助手",
            "use_icon_as_answer_icon": False,
        },
        "dependencies": [{
            "current_identifier": None,
            "type": "marketplace",
            "value": {"marketplace_plugin_unique_identifier": VLLM_PLUGIN, "version": None},
        }],
        "kind": "app",
        "version": "0.6.0",
        "workflow": {
            "conversation_variables": [{
                "description": "待确认的操作计划（JSON）。确认前为空；用户回复确认后由它驱动执行。",
                "id": uid("conv-pending"),
                "name": "pending_action",
                "selector": ["conversation", "pending_action"],
                "value": "",
                "value_type": "string",
            }],
            "environment_variables": [
                {
                    "description": "WMS 后端地址，供 /api/agent/execute 使用",
                    "id": uid("env-base"),
                    "name": "wms_api_base",
                    "selector": ["env", "wms_api_base"],
                    "value": "http://192.168.11.9:8000",
                    "value_type": "string",
                },
                {
                    "description": "dry_run 只推演不落库；live 真实执行",
                    "id": uid("env-mode"),
                    "name": "wms_exec_mode",
                    "selector": ["env", "wms_exec_mode"],
                    "value": "dry_run",
                    "value_type": "string",
                },
                {
                    "description": "写入 stock_ledger.operator 与单据 created_by 的值",
                    "id": uid("env-op"),
                    "name": "wms_operator",
                    "selector": ["env", "wms_operator"],
                    "value": "智能助手",
                    "value_type": "string",
                },
            ],
            "features": {
                "file_upload": {
                    "allowed_file_extensions": [".JPG", ".JPEG", ".PNG", ".GIF", ".WEBP", ".SVG"],
                    "allowed_file_types": ["image"],
                    "allowed_file_upload_methods": ["local_file", "remote_url"],
                    "enabled": False,
                    "fileUploadConfig": {
                        "attachment_image_file_size_limit": 2,
                        "audio_file_size_limit": 50,
                        "batch_count_limit": 5,
                        "file_size_limit": 15,
                        "file_upload_limit": 20,
                        "image_file_batch_limit": 10,
                        "image_file_size_limit": 10,
                        "single_chunk_attachment_limit": 10,
                        "video_file_size_limit": 100,
                        "workflow_file_upload_limit": 10,
                    },
                    "image": {"enabled": False, "number_limits": 3,
                              "transfer_methods": ["local_file", "remote_url"]},
                    "number_limits": 3,
                },
                "opening_statement": "我是仓库数据助手。可以帮你入库、出库、移库，也可以查库存。\n\n涉及写数据时，我会先列一张确认单，你回复「确认」才会执行。",
                "retriever_resource": {"enabled": True},
                "sensitive_word_avoidance": {"enabled": False},
                "speech_to_text": {"enabled": False},
                "suggested_questions": [
                    "中心材料库现在还有多少螺纹钢筋 HRB400 φ12？",
                    "把 5 吨螺纹钢筋 HRB400 φ12 入到中心材料库",
                    "从中心材料库给一号线土建三标领 3 吨盘圆钢筋",
                    "把 2 吨螺纹钢筋 HRB400 φ20 从中心材料库移到周转材料库",
                ],
                "suggested_questions_after_answer": {"enabled": False},
                "text_to_speech": {"enabled": False, "language": "", "voice": ""},
            },
            "graph": {"edges": EDGES, "nodes": NODES, "viewport": {"x": 0, "y": 0, "zoom": 0.7}},
            "rag_pipeline_variables": [],
        },
    }
    return doc


class Dumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper, data):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


Dumper.add_representer(str, _str_presenter)


def main():
    doc = build()
    text = yaml.dump(doc, Dumper=Dumper, allow_unicode=True, sort_keys=False,
                     default_flow_style=False, width=1000)
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("已生成 %s" % OUT)
    print("节点 %d 个，连线 %d 条，%.1f KB" % (len(doc["workflow"]["graph"]["nodes"]),
                                         len(doc["workflow"]["graph"]["edges"]),
                                         len(text.encode("utf-8")) / 1024))


if __name__ == "__main__":
    main()
