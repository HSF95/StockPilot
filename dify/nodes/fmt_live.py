# -*- coding: utf-8 -*-
"""把后端执行结果整理成可读的 Markdown。

后端契约（下一步实现）：
    POST /api/agent/execute
    请求：{"dry_run": bool, "intent": str, "plan": {...}, "sql": str, "operator": str}
    响应：{"ok": bool, "message": str, "row_count": int, "rows": [{...}],
           "order_no": str, "doc_url": str}
本节点不假设响应一定合规，任何结构异常都降级为原文展示，不抛错。
"""

import json

MAX_PREVIEW_ROWS = 30
MAX_PREVIEW_COLS = 8


def _table(rows):
    if not rows or not isinstance(rows, list):
        return ""
    head = list(rows[0].keys())[:MAX_PREVIEW_COLS] if isinstance(rows[0], dict) else []
    if not head:
        return ""
    out = ["| " + " | ".join(head) + " |", "|" + "|".join([" --- "] * len(head)) + "|"]
    for r in rows[:MAX_PREVIEW_ROWS]:
        cells = []
        for k in head:
            v = r.get(k, "")
            v = "" if v is None else str(v)
            cells.append(v.replace("|", "\\|")[:60])
        out.append("| " + " | ".join(cells) + " |")
    if len(rows) > MAX_PREVIEW_ROWS:
        out.append("")
        out.append("> 共 %d 行，此处只显示前 %d 行。" % (len(rows), MAX_PREVIEW_ROWS))
    return "\n".join(out)


def main(body: str, status_code: str, fallback_sql: str) -> dict:
    raw = str(body or "").strip()
    code = str(status_code or "")

    data = None
    try:
        data = json.loads(raw) if raw else None
    except Exception:
        data = None

    if data is None:
        md = ["**已提交执行，但返回内容不是预期的 JSON。**", ""]
        if code:
            md.append("- HTTP 状态：`%s`" % code)
        if raw:
            md.append("- 原始返回（截断）：")
            md.append("")
            md.append("```")
            md.append(raw[:800])
            md.append("```")
        else:
            md.append("- 返回为空，请检查后端 `%s` 是否可用。" % "/api/agent/execute")
        return {"md": "\n".join(md)}

    ok = data.get("ok")
    msg = data.get("message") or ""
    rows = data.get("rows")
    row_count = data.get("row_count")
    order_no = data.get("order_no")

    md = []
    if ok is False:
        md.append("**执行未成功**")
        md.append("")
        if msg:
            md.append(msg)
        err = data.get("error") or data.get("detail")
        if err:
            md.append("")
            md.append("```")
            md.append(str(err)[:600])
            md.append("```")
        if fallback_sql:
            md += ["", "<details><summary>本次提交的 SQL</summary>", "", "```sql",
                   str(fallback_sql)[:2000], "```", "", "</details>"]
        return {"md": "\n".join(md)}

    if rows is not None:
        t = _table(rows)
        if t:
            md.append("**查询结果**")
            md.append("")
            md.append(t)
        else:
            md.append("**查询结果为空。**")
        if row_count is not None:
            md += ["", "> 共 %s 行。" % row_count]
        if msg:
            md += ["", msg]
        return {"md": "\n".join(md)}

    md.append("**已执行**")
    md.append("")
    if msg:
        md.append(msg)
    if order_no:
        md.append("")
        md.append("- 单据号：`%s`" % order_no)
    if fallback_sql:
        md += ["", "<details><summary>执行依据的 SQL</summary>", "", "```sql",
               str(fallback_sql)[:2000], "```", "", "</details>"]
    return {"md": "\n".join(md)}
