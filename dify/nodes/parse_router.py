# -*- coding: utf-8 -*-
"""把路由模型的 JSON 输出转成确定性要素。

设计原则：模型只负责「听懂人话」，本节点负责「落到具体记录」。
名称到 id 的映射、数量校验、单位校验、缺项判定全部在代码里做，
模型说错一个字段不会写坏数据。

CATALOG_JSON 由 build_dsl.py 从 wms.db 注入，保持与当前库一致。
"""

import json
import re

CATALOG_JSON = r"""__CATALOG__"""


def _norm(text):
    if text is None:
        return ""
    s = str(text).lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】、,，.。;；:：'\"“”‘’]", "", s)
    s = s.replace("φ", "φ").replace("Φ", "φ").replace("ф", "φ")
    return s


def _tokens(spec):
    """从规格里取有区分度的片段，用于「用户只说 φ20」这类口语。"""
    s = _norm(spec)
    toks = re.findall(r"[a-zφ]{1,6}\d+(?:\.\d+)?", s)
    toks += re.findall(r"\d+\.\d+|\d{2,}", s)
    return [t for t in toks if len(t) >= 2]


def _spec_score(spec, t):
    """规格匹配度 0~100。

    不能只看「有没有命中」：HRB400 这种型号片段对 φ12 和 φ20 都会命中，
    于是两条材料同分、被判成歧义。改为按命中片段的长度占比计分，
    用户多说一个 φ12，命中率就明显高过另一条。
    """
    s = _norm(spec)
    if not s or not t:
        return 0
    if s in t:
        return 100
    toks = _tokens(spec)
    if not toks:
        return 0
    hit = sum(len(tok) for tok in toks if tok in t)
    if hit == 0:
        return 0
    total = sum(len(tok) for tok in toks)
    return int(50 + 40 * hit / total)


def _cat():
    try:
        return json.loads(CATALOG_JSON)
    except Exception:
        return {"warehouses": [], "materials": [], "projects": [], "units": {}}


def _pick_material(text):
    cat = _cat()
    t = _norm(text)
    if not t:
        return None, []
    scored = []
    for m in cat.get("materials", []):
        score = 0
        n = _norm(m.get("name"))
        if _norm(m.get("code")) and _norm(m.get("code")) in t:
            score = 1000
        else:
            name_hit = bool(n) and (n in t or (len(t) >= 2 and t in n))
            spec_s = _spec_score(m.get("spec"), t)
            if name_hit:
                score = 100 + spec_s
            elif spec_s:
                score = spec_s
        if score:
            scored.append((score, m))
    if not scored:
        return None, []
    top = max(s for s, _ in scored)
    best = [m for s, m in scored if s == top]
    if len(best) == 1:
        return best[0], []
    return None, best


def _pick_warehouse(text):
    cat = _cat()
    t = _norm(text)
    if not t:
        return None, []
    scored = []
    for w in cat.get("warehouses", []):
        score = 0
        if _norm(w.get("code")) and _norm(w.get("code")) in t:
            score = 100
        else:
            n = _norm(w.get("name"))
            if n and n == t:
                score = 95
            elif n and (n in t or t in n):
                score = 85
            else:
                for alias in w.get("aliases", []) or []:
                    a = _norm(alias)
                    if a and (a == t or a in t):
                        score = max(score, 88)
                        break
        if score:
            scored.append((score, w))
    if not scored:
        return None, []
    top = max(s for s, _ in scored)
    best = [w for s, w in scored if s == top]
    if len(best) == 1:
        return best[0], []
    return None, best


def _pick_project(text):
    cat = _cat()
    t = _norm(text)
    if not t:
        return None, []
    scored = []
    for p in cat.get("projects", []):
        score = 0
        if _norm(p.get("code")) and _norm(p.get("code")) in t:
            score = 100
        else:
            n = _norm(p.get("name"))
            if n and (n in t or (len(t) >= 3 and t in n)):
                score = 85
            else:
                for alias in p.get("aliases", []) or []:
                    if _norm(alias) and _norm(alias) in t:
                        score = max(score, 80)
                        break
        if score:
            scored.append((score, p))
    if not scored:
        return None, []
    top = max(s for s, _ in scored)
    best = [p for s, p in scored if s == top]
    if len(best) == 1:
        return best[0], []
    return None, best


def _to_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s)
    except Exception:
        return None


def _unit_of(text):
    """把用户口语单位归一到字典单位。"""
    cat = _cat()
    t = _norm(text)
    if not t:
        return ""
    table = cat.get("units", {}) or {}
    for code, aliases in table.items():
        for a in aliases:
            if _norm(a) and _norm(a) in t:
                return code
    return ""


def _fmt_qty(qty, unit):
    u = {"t": "吨", "m3": "立方米", "m": "米", "m2": "平方米",
         "pcs": "个", "set": "套", "kg": "千克"}.get(unit, unit or "")
    return "%s %s" % (("%.2f" % qty), u)


def _extract_json(text):
    if not text:
        return None
    s = str(text).strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(s[start:end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            return None
    return None


_CONFIRM_WORDS = {
    "确认", "确认吧", "确认执行", "确认无误", "就这么办", "照此执行",
    "执行", "执行吧", "确定", "好的", "好", "行", "可以", "同意",
    "没问题", "对", "是", "是的", "嗯", "ok", "yes", "y",
}
_CANCEL_WORDS = {
    "取消", "取消吧", "算了", "不用了", "不要了", "不确认", "放弃", "停止",
    "否", "不", "no", "n",
}


def _command(q):
    """把「确认 / 取消」这类固定指令从模型判断里摘出来。

    实测：模型偶尔会把孤零零一个「确认」判成闲聊（route=chat），尤其是在
    max_tokens 被思考内容吃掉、JSON 尾巴被截断的时候。这两句是二值、措辞固定的
    高频操作，用词表兜住比调提示词可靠得多。长句不参与匹配，避免
    「确认一下中心材料库有多少水泥」被误判。
    """
    s = re.sub(r"[\s，。！？、,.!?~～…：:；;\"'（）()]+", "", str(q or "")).lower()
    if not s or len(s) > 8:
        return None
    if s in _CONFIRM_WORDS:
        return "confirm"
    if s in _CANCEL_WORDS:
        return "cancel"
    return None


def _missing_ask(items):
    lines = ["还需要你补充这几项，补充后我会生成确认单："]
    for it in items:
        lines.append("- " + it)
    lines.append("")
    lines.append("例如：`把螺纹钢筋 HRB400 φ12 从中心材料库移 5 吨到一号线现场库`")
    return "\n".join(lines)


def main(router_text: str, q: str, pending_json: str) -> dict:
    intent = "unknown"
    action = "new"
    slots = {}
    reply = ""
    normalized_query = ""

    obj = _extract_json(router_text)
    if isinstance(obj, dict):
        intent = str(obj.get("intent") or "unknown").strip().lower()
        action = str(obj.get("action") or "new").strip().lower()
        s = obj.get("slots")
        slots = s if isinstance(s, dict) else {}
        reply = str(obj.get("reply") or "").strip()
        normalized_query = str(obj.get("normalized_query") or "").strip()

    if intent not in ("inbound", "outbound", "transfer", "query"):
        intent = "unknown"
    if action not in ("new", "confirm", "cancel"):
        action = "new"

    # 规则优先：命中「确认 / 取消」词表就不要模型的判断结果
    cmd = _command(q)
    if cmd:
        action = cmd

    pending = {}
    try:
        if pending_json and str(pending_json).strip():
            p = json.loads(pending_json)
            if isinstance(p, dict) and p.get("intent"):
                pending = p
    except Exception:
        pending = {}

    def out(route, plan=None, form="", ask="", text=""):
        return {
            "route": route,
            "intent": intent,
            "form_md": form,
            "ask_text": ask,
            "reply_text": text or reply or "我没太理解你的意思，可以说清楚一点吗？",
            "plan_json": json.dumps(plan or {}, ensure_ascii=False),
            "query_text": "",
            # 恒为空串，供「清空待确认」赋值节点做 over-write 的取值来源。
            # Dify 的 clear 只收变量来源、set 又不允许空常量，用它绕开这两条限制。
            "empty": "",
        }

    # ---- 确认 / 取消：不回看当前这句话，直接沿用已确认过的计划
    if action == "confirm":
        if pending:
            return out("confirm", plan=pending)
        return out("no_pending", text="现在没有待确认的操作。你可以直接说要做的事，例如「把螺纹钢筋 HRB400 φ12 从中心材料库移 5 吨到一号线现场库」。")

    if action == "cancel":
        if pending:
            return out("cancel", text="已取消，没有产生任何单据。")
        return out("no_pending", text="现在没有待确认的操作，没有需要取消的内容。")

    if intent == "unknown":
        return out("chat")

    # ---- 查询类：不需要表单，直接交给下游生成 SQL
    if intent == "query":
        plan = {"intent": "query", "question": normalized_query or q}
        res = out("query", plan=plan)
        res["query_text"] = plan["question"]
        return res

    # ---- 写操作：逐项落到具体记录
    missing = []

    material_text = slots.get("material_text") or ""
    mat, cand_m = _pick_material(material_text)
    if mat is None:
        if cand_m:
            opts = "；".join("%s %s（%s）" % (m.get("name"), m.get("spec"), m.get("code")) for m in cand_m[:6])
            missing.append("材料有 %d 条同名记录，请指定规格或编码：%s" % (len(cand_m), opts))
        else:
            missing.append("材料（名称或编码，例如「螺纹钢筋 HRB400 φ12」）")

    qty = _to_float(slots.get("qty"))
    if qty is None or qty <= 0:
        missing.append("数量（大于 0 的数字）")
        qty = None

    if mat is not None and qty is not None:
        said_unit = _unit_of(slots.get("unit") or "") or _unit_of(str(slots.get("qty")) + " " + material_text)
        if said_unit and said_unit != mat.get("unit"):
            missing.append(
                "单位对不上：你说的是「%s」，而材料「%s %s」的计量单位是「%s」，请按后者给数量"
                % (said_unit, mat.get("name"), mat.get("spec"), mat.get("unit"))
            )

    warehouse_text = slots.get("warehouse_text") or ""
    from_text = slots.get("from_warehouse_text") or ""
    to_text = slots.get("to_warehouse_text") or ""

    wh = fw = tw = None
    if intent in ("inbound", "outbound"):
        wh, cand_w = _pick_warehouse(warehouse_text)
        if wh is None:
            if cand_w:
                missing.append("仓库有歧义，请指定：%s" % "；".join(w.get("name") for w in cand_w))
            else:
                missing.append("仓库（例如「中心材料库」）")
    else:
        fw, cand_fw = _pick_warehouse(from_text)
        if fw is None:
            if cand_fw:
                missing.append("移出仓库有歧义，请指定：%s" % "；".join(w.get("name") for w in cand_fw))
            else:
                missing.append("移出仓库")
        tw, cand_tw = _pick_warehouse(to_text)
        if tw is None:
            if cand_tw:
                missing.append("移入仓库有歧义，请指定：%s" % "；".join(w.get("name") for w in cand_tw))
            else:
                missing.append("移入仓库")
        if fw is not None and tw is not None and fw.get("id") == tw.get("id"):
            missing.append("移出与移入是同一个仓库，请换一个目标仓库")

    project = None
    out_type = str(slots.get("out_type") or "").strip() or "project"
    if intent == "outbound":
        if out_type == "project":
            project, cand_p = _pick_project(slots.get("project_text") or "")
            if project is None and cand_p:
                missing.append("项目有歧义，请指定：%s" % "；".join(p.get("name") for p in cand_p))
            elif project is None:
                missing.append("项目（项目领用必须指定项目，例如「一号线土建三标」）")

    if missing:
        return out("ask_more", ask=_missing_ask(missing))

    # ---- 组装待确认计划
    unit_price = _to_float(slots.get("unit_price"))
    if unit_price is None or unit_price <= 0:
        unit_price = float(mat.get("ref_price") or 0)
        price_note = "未指定，按参考价"
    else:
        price_note = "用户指定"

    amount = round(qty * unit_price, 2)

    plan = {
        "intent": intent,
        "material_id": mat.get("id"),
        "material_code": mat.get("code"),
        "material_name": "%s %s" % (mat.get("name"), mat.get("spec") or ""),
        "unit": mat.get("unit"),
        "qty": qty,
        "unit_price": unit_price,
        "amount": amount,
        "remark": str(slots.get("remark") or "")[:120],
    }
    if intent == "inbound":
        plan.update({
            "warehouse_id": wh.get("id"),
            "warehouse_name": wh.get("name"),
            "in_type": str(slots.get("in_type") or "purchase").strip() or "purchase",
            "supplier": str(slots.get("supplier") or "")[:60],
        })
        title = "入库"
    elif intent == "outbound":
        plan.update({
            "warehouse_id": wh.get("id"),
            "warehouse_name": wh.get("name"),
            "out_type": out_type,
            "project_id": project.get("id") if project else None,
            "project_name": project.get("name") if project else "",
        })
        title = "出库"
    else:
        plan.update({
            "from_warehouse_id": fw.get("id"),
            "from_warehouse_name": fw.get("name"),
            "to_warehouse_id": tw.get("id"),
            "to_warehouse_name": tw.get("name"),
            "reason": str(slots.get("reason") or "allocate").strip() or "allocate",
        })
        title = "移库"

    type_label = {
        "purchase": "采购入库", "return": "退料入库", "surplus": "盘盈入库", "other": "其他入库",
        "project": "项目领用", "scrap": "报废出库", "loss": "盘亏出库",
        "allocate": "调拨", "borrow": "借用", "centralize": "集中管理",
    }

    rows = [
        ("材料", "%s ｜ %s ｜ 计量单位 %s" % (plan["material_name"].strip(), plan["material_code"], plan["unit"])),
        ("数量", _fmt_qty(qty, plan["unit"])),
    ]
    if intent == "inbound":
        rows.append(("收货仓库", "%s（%s）" % (plan["warehouse_name"], "WH%03d" % plan["warehouse_id"])))
        rows.append(("入库类型", type_label.get(plan["in_type"], plan["in_type"])))
        if plan["supplier"]:
            rows.append(("供应商", plan["supplier"]))
    elif intent == "outbound":
        rows.append(("出库仓库", "%s（%s）" % (plan["warehouse_name"], "WH%03d" % plan["warehouse_id"])))
        rows.append(("出库类型", type_label.get(plan["out_type"], plan["out_type"])))
        if plan.get("project_name"):
            rows.append(("领用项目", plan["project_name"]))
    else:
        rows.append(("移出仓库", "%s（%s）" % (plan["from_warehouse_name"], "WH%03d" % plan["from_warehouse_id"])))
        rows.append(("移入仓库", "%s（%s）" % (plan["to_warehouse_name"], "WH%03d" % plan["to_warehouse_id"])))
        rows.append(("移库原因", type_label.get(plan["reason"], plan["reason"])))
    rows.append(("单价", "¥%.2f（%s）" % (unit_price, price_note)))
    rows.append(("金额", "¥%.2f" % amount))

    plan["summary"] = "%s ｜ %s %s ｜ %s → %s" % (
        title,
        _fmt_qty(qty, plan["unit"]),
        plan["material_name"].strip(),
        plan.get("warehouse_name") or plan.get("from_warehouse_name") or "",
        plan.get("project_name") or plan.get("to_warehouse_name") or "",
    )

    form = ["**待确认｜%s**" % title, "", "| 字段 | 内容 |", "| --- | --- |"]
    for k, v in rows:
        form.append("| %s | %s |" % (k, v))
    form += ["", "确认无误请回复 **确认**，要放弃请回复 **取消**。", ""]
    form.append("> 只有回复确认后才会写入数据库；确认前不会产生任何单据与库存变动。")

    return out("fill_form", plan=plan, form="\n".join(form))
