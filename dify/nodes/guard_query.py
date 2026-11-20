# -*- coding: utf-8 -*-
"""只读 SQL 闸门。

模型生成的查询语句在交给后端执行前必须过这一关：
单语句、只读、只碰白名单表、强制带 LIMIT。
任何一条不满足就拒绝，并把原因回给用户，而不是「先执行再看看」。
"""

import json
import re

ALLOWED_TABLES = {
    "warehouse", "material", "project", "project_material",
    "inventory", "stock_ledger",
    "inbound_order", "inbound_item",
    "outbound_order", "outbound_item",
    "transfer_order", "transfer_item",
    "stocktake", "stocktake_item",
    "dict_type", "dict_item", "code_rule", "sys_user",
}

FORBIDDEN = (
    "insert", "update", "delete", "drop", "alter", "create",
    "attach", "detach", "pragma", "vacuum", "reindex", "replace",
    "trigger", "load_extension", "into",
)

MAX_ROWS = 200


def _strip_noise(s):
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    s = re.sub(r"--[^\n]*", " ", s)
    return s.strip()


def main(sql_raw: str) -> dict:
    s = _strip_noise(str(sql_raw or ""))

    m = re.search(r"\b(select|with)\b", s, flags=re.I)
    if not m:
        return {"sql_ok": "0", "sql": "", "sql_json": '""',
                "reason": "没有找到 SELECT 语句，已拦截。"}
    s = s[m.start():]

    # 只取第一段，多语句一律截断
    cut = s.find(";")
    multi = cut >= 0 and s[cut + 1:].strip() != ""
    if cut >= 0:
        s = s[:cut]
    s = s.strip()
    if not s:
        return {"sql_ok": "0", "sql": "", "sql_json": '""', "reason": "SQL 为空，已拦截。"}

    low = " " + re.sub(r"\s+", " ", s.lower()) + " "
    for kw in FORBIDDEN:
        if re.search(r"\b" + kw + r"\b", low):
            return {
                "sql_ok": "0", "sql": "", "sql_json": '""',
                "reason": "语句包含写操作或危险关键字 `%s`，查询只允许 SELECT。" % kw,
            }

    tables = re.findall(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", s, flags=re.I)
    # WITH x AS (...) 里的 x 是临时结果集，不是真实表，不能当未知表拦掉
    ctes = {c.lower() for c in re.findall(r"(?:\bwith|,)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+as\s*\(", s, flags=re.I)}
    unknown = sorted({t.lower() for t in tables} - ALLOWED_TABLES - ctes)
    if unknown:
        return {
            "sql_ok": "0", "sql": "", "sql_json": '""',
            "reason": "语句引用了白名单之外的表：%s。" % "、".join(unknown),
        }

    if not re.search(r"\blimit\b", low):
        s = s + "\nLIMIT %d" % MAX_ROWS
        note = "未写 LIMIT，已自动补 %d 行上限。" % MAX_ROWS
    else:
        note = ""
    if multi:
        note = (note + " " if note else "") + "原语句含多段 SQL，只保留了第一段。"

    return {
        "sql_ok": "1",
        "sql": s,
        "sql_json": json.dumps(s, ensure_ascii=False),
        "reason": note or "通过只读校验。",
    }
