# -*- coding: utf-8 -*-
"""把已确认的计划渲染成 SQL。

写操作不走「让模型自由写 SQL」：模型只产出结构化计划，
SQL 由这里的固定模板生成。这样即使模型被诱导，也写不出 DROP/UPDATE 全表。
生成的语句同时作为审计留痕，实际落库由后端按 StockService 执行。
"""

import json


def _f(v):
    try:
        return "%.2f" % float(v or 0)
    except Exception:
        return "0.00"


def _s(v):
    return ("" if v is None else str(v)).replace("'", "''")


def _upsert(mid, wid, delta, op):
    """增加走 upsert，减少只走 UPDATE。

    扣减不能写成 INSERT ... VALUES (-5)：库存行不存在时这等于凭空建一行负库存。
    减少场景下若 UPDATE 影响 0 行，说明该仓本就没有这种材料，应当整单回滚。
    """
    if str(delta).strip().startswith("-"):
        return (
            "UPDATE inventory SET qty = qty + {d}, updated_at = datetime('now','localtime')\n"
            "WHERE material_id = {mid} AND warehouse_id = {wid};\n"
            "-- 若上一条影响 0 行，说明该仓没有这种材料，应整单回滚"
        ).format(mid=mid, wid=wid, d=delta)
    return (
        "INSERT INTO inventory (material_id, warehouse_id, qty) VALUES ({mid}, {wid}, {d})\n"
        "ON CONFLICT(material_id, warehouse_id) DO UPDATE SET\n"
        "    qty = qty + {d},\n"
        "    updated_at = datetime('now','localtime');"
    ).format(mid=mid, wid=wid, d=delta)


def _ledger(mid, wid, biz, no, delta, op, remark):
    return (
        "INSERT INTO stock_ledger\n"
        "    (material_id, warehouse_id, biz_type, biz_no, qty_change, qty_after, operator, remark, created_at)\n"
        "VALUES ({mid}, {wid}, '{biz}', '{no}', {d},\n"
        "        (SELECT qty FROM inventory WHERE material_id = {mid} AND warehouse_id = {wid}),\n"
        "        '{op}', '{rm}', datetime('now','localtime'));"
    ).format(mid=mid, wid=wid, biz=biz, no=_s(no), d=delta, op=_s(op), rm=_s(remark))


def main(plan_json: str, operator: str) -> dict:
    try:
        p = json.loads(plan_json or "{}")
    except Exception:
        p = {}
    op = (operator or "智能助手").strip()[:32]

    intent = p.get("intent")
    mid = int(p.get("material_id") or 0)
    qty = float(p.get("qty") or 0)
    price = float(p.get("unit_price") or 0)
    amount = float(p.get("amount") or 0)
    remark = _s(p.get("remark") or "")
    q = "%.2f" % qty

    if not mid or qty <= 0:
        return {"sql_text": "", "sql_json": '""', "sql_ok": "0", "risk_level": "unknown",
                "summary": "计划不完整，缺少材料或数量，未生成 SQL。"}

    parts = []
    summary = ""
    risk = "low"

    if intent == "inbound":
        wid = int(p.get("warehouse_id") or 0)
        no = ":order_no"
        parts.append("-- ① 入库单头（draft，未确认前不动库存）")
        parts.append(
            "INSERT INTO inbound_order (order_no, warehouse_id, in_type, supplier, status, remark, created_by)\n"
            "VALUES ('{no}', {wid}, '{t}', '{sup}', 'draft', '{rm}', '{op}');".format(
                no=no, wid=wid, t=_s(p.get("in_type") or "purchase"),
                sup=_s(p.get("supplier") or ""), rm=remark, op=op)
        )
        parts.append("")
        parts.append("-- ② 入库单行")
        parts.append(
            "INSERT INTO inbound_item (order_id, material_id, qty, unit_price, amount, remark)\n"
            "VALUES (last_insert_rowid(), {mid}, {q}, {pr}, {am}, '');".format(
                mid=mid, q=q, pr=_f(price), am=_f(amount))
        )
        parts.append("")
        parts.append("-- ③ 确认入库：库存增加（系统内由 StockService.change 执行，效果等价）")
        parts.append(_upsert(mid, wid, q, op))
        parts.append("")
        parts.append("-- ④ 库存流水（只增不改）")
        parts.append(_ledger(mid, wid, "IN", no, q, op, "智能助手确认入库"))
        summary = "在「%s」入库 %s %s，金额 ¥%s" % (
            p.get("warehouse_name") or wid, q, p.get("unit") or "", _f(amount))
        risk = "low"

    elif intent == "outbound":
        wid = int(p.get("warehouse_id") or 0)
        no = ":order_no"
        parts.append("-- ⓪ 可用量前置检查：结果小于 0 时整单回滚")
        parts.append(
            "SELECT qty AS available FROM inventory WHERE material_id = {mid} AND warehouse_id = {wid};".format(
                mid=mid, wid=wid)
        )
        parts.append("")
        parts.append("-- ① 出库单头（draft）")
        parts.append(
            "INSERT INTO outbound_order (order_no, warehouse_id, out_type, project_id, status, remark, created_by)\n"
            "VALUES ('{no}', {wid}, '{t}', {pj}, 'draft', '{rm}', '{op}');".format(
                no=no, wid=wid, t=_s(p.get("out_type") or "project"),
                pj=(int(p.get("project_id")) if p.get("project_id") else "NULL"),
                rm=remark, op=op)
        )
        parts.append("")
        parts.append("-- ② 出库单行")
        parts.append(
            "INSERT INTO outbound_item (order_id, material_id, qty, unit_price, amount, remark)\n"
            "VALUES (last_insert_rowid(), {mid}, {q}, {pr}, {am}, '');".format(
                mid=mid, q=q, pr=_f(price), am=_f(amount))
        )
        parts.append("")
        parts.append("-- ③ 确认出库：库存扣减")
        parts.append(_upsert(mid, wid, "-" + q, op))
        parts.append("")
        parts.append("-- ④ 库存流水")
        parts.append(_ledger(mid, wid, "OUT", no, "-" + q, op, "智能助手确认出库"))
        if p.get("project_id"):
            parts.append("")
            parts.append("-- ⑤ 回写项目已领用量")
            parts.append(
                "UPDATE project_material SET used_qty = used_qty + {q}, updated_at = datetime('now','localtime')\n"
                "WHERE project_id = {pj} AND material_id = {mid};".format(
                    q=q, pj=int(p.get("project_id")), mid=mid)
            )
        summary = "从「%s」出库 %s %s 至项目「%s」，金额 ¥%s" % (
            p.get("warehouse_name") or wid, q, p.get("unit") or "",
            p.get("project_name") or "—", _f(amount))
        risk = "medium"

    elif intent == "transfer":
        fw = int(p.get("from_warehouse_id") or 0)
        tw = int(p.get("to_warehouse_id") or 0)
        no = ":order_no"
        parts.append("-- ⓪ 移出仓可用量前置检查")
        parts.append(
            "SELECT qty AS available FROM inventory WHERE material_id = {mid} AND warehouse_id = {fw};".format(
                mid=mid, fw=fw)
        )
        parts.append("")
        parts.append("-- ① 移库单头（双仓结构，两仓不得相同）")
        parts.append(
            "INSERT INTO transfer_order (order_no, from_warehouse_id, to_warehouse_id, reason, status, remark, created_by)\n"
            "VALUES ('{no}', {fw}, {tw}, '{rs}', 'draft', '{rm}', '{op}');".format(
                no=no, fw=fw, tw=tw, rs=_s(p.get("reason") or "allocate"), rm=remark, op=op)
        )
        parts.append("")
        parts.append("-- ② 移库单行")
        parts.append(
            "INSERT INTO transfer_item (order_id, material_id, qty, unit_price, amount, remark)\n"
            "VALUES (last_insert_rowid(), {mid}, {q}, {pr}, {am}, '');".format(
                mid=mid, q=q, pr=_f(price), am=_f(amount))
        )
        parts.append("")
        parts.append("-- ③ 确认：移出仓扣减、移入仓增加，同一事务，不出现单边")
        parts.append(_upsert(mid, fw, "-" + q, op))
        parts.append(_upsert(mid, tw, q, op))
        parts.append("")
        parts.append("-- ④ 两条流水，biz_no 相同，便于串联核对")
        parts.append(_ledger(mid, fw, "TRANSFER_OUT", no, "-" + q, op, "智能助手移库移出"))
        parts.append(_ledger(mid, tw, "TRANSFER_IN", no, q, op, "智能助手移库移入"))
        summary = "把 %s %s 从「%s」移到「%s」" % (
            q, p.get("unit") or "", p.get("from_warehouse_name") or fw, p.get("to_warehouse_name") or tw)
        risk = "medium"

    else:
        return {"sql_text": "", "sql_json": '""', "sql_ok": "0", "risk_level": "unknown",
                "summary": "未知的操作类型，未生成 SQL。"}

    sql_text = "\n".join(parts)
    return {
        "sql_text": sql_text,
        "sql_json": json.dumps(sql_text, ensure_ascii=False),
        "sql_ok": "1",
        "risk_level": risk,
        "summary": summary,
    }
