# -*- coding: utf-8 -*-
"""行为测试：直接跑 yml 里各代码节点的 main()。

被测代码从 wms-query-agent.yml 里取，而不是 dify/nodes 下的源文件，
这样测到的就是导入 Dify 后真正执行的那一份（catalog 已经注入）。

用法：
    backend\\.venv\\Scripts\\python.exe dify\\test_nodes.py
"""

import io
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
YML = HERE / "wms-query-agent.yml"

passed = 0
failed = []


def check(name, cond, detail=""):
    global passed
    if cond:
        passed += 1
        print("  [OK]   %s" % name)
    else:
        failed.append(name + ("  ←  " + detail if detail else ""))
        print("  [FAIL] %s  %s" % (name, detail))


def load_nodes():
    doc = yaml.safe_load(io.open(YML, encoding="utf-8"))
    out = {}
    for n in doc["workflow"]["graph"]["nodes"]:
        if n["data"]["type"] == "code":
            ns = {}
            exec(compile(n["data"]["code"], "<%s>" % n["data"]["title"], "exec"), ns)
            out[n["data"]["title"]] = ns["main"]
    return out


def rj(**kw):
    """造一段模型输出 JSON。"""
    base = {"action": "new", "intent": "unknown", "slots": {}, "normalized_query": "", "reply": ""}
    slots = kw.pop("slots", {})
    base.update(kw)
    base["slots"] = slots
    return json.dumps(base, ensure_ascii=False)


def main():
    fns = load_nodes()
    pre = fns["统一输入"]
    parse = fns["落库要素校验"]
    wsql = fns["生成写入 SQL"]
    guard = fns["只读闸门"]
    fmt = fns["整理执行结果"]

    print("\n== 统一输入 ==")
    r = pre("把５吨螺纹钢筋从＂中心材料库＂移到一号线现场库", "")
    check("全角转半角", "5吨" in r["q"] and '"' in r["q"], r["q"])
    check("无待确认时 has_pending=0", r["has_pending"] == "0")
    r = pre("确认", '{"intent":"transfer","summary":"移库 5 吨"}')
    check("有待确认时 has_pending=1 且带摘要",
          r["has_pending"] == "1" and "移库" in r["pending_summary"], str(r))
    r = pre("确认", "不是 JSON")
    check("会话变量损坏时不崩", r["has_pending"] == "0")

    print("\n== 落库要素：移库（完整） ==")
    t1 = rj(intent="transfer", slots={
        "material_text": "螺纹钢筋 HRB400 φ12", "qty": 5, "unit": "吨",
        "from_warehouse_text": "中心材料库", "to_warehouse_text": "一号线现场库"})
    r1 = parse(t1, "把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库", "")
    plan1 = json.loads(r1["plan_json"])
    check("路由到 fill_form", r1["route"] == "fill_form", r1["route"])
    check("材料匹配到 id=1", plan1.get("material_id") == 1, str(plan1.get("material_id")))
    check("移出仓 id=1", plan1.get("from_warehouse_id") == 1)
    check("移入仓 id=2", plan1.get("to_warehouse_id") == 2)
    check("单价取参考价 4180", abs(plan1.get("unit_price", 0) - 4180) < 0.01, str(plan1.get("unit_price")))
    check("金额 = 5×4180", abs(plan1.get("amount", 0) - 20900) < 0.01, str(plan1.get("amount")))
    check("表单含材料编码", "CL010001" in r1["form_md"])
    check("表单含两个仓库名",
          "中心材料库" in r1["form_md"] and "一号线现场库" in r1["form_md"])
    check("表单提示了确认方式", "确认" in r1["form_md"])

    print("\n== 落库要素：确认 / 取消 ==")
    rc = parse(rj(action="confirm"), "确认", r1["plan_json"])
    check("确认走 confirm", rc["route"] == "confirm", rc["route"])
    check("确认沿用原计划（材料仍为 1）",
          json.loads(rc["plan_json"]).get("material_id") == 1)
    check("确认时不再重新解析", json.loads(rc["plan_json"]).get("qty") == 5)
    rn = parse(rj(action="confirm"), "确认", "")
    check("无待确认时说清楚", rn["route"] == "no_pending", rn["route"])
    rx = parse(rj(action="cancel"), "取消", r1["plan_json"])
    check("取消走 cancel", rx["route"] == "cancel", rx["route"])
    check("取消文案说明未产生单据", "没有产生任何单据" in rx["reply_text"])

    print("\n== 落库要素：缺项与歧义 ==")
    ra = parse(rj(intent="transfer", slots={"material_text": "螺纹钢筋", "qty": 5,
                                            "from_warehouse_text": "中心材料库"}), "q", "")
    check("缺移入仓库走追问", ra["route"] == "ask_more", ra["route"])
    check("追问里点名缺的是移入仓库", "移入仓库" in ra["ask_text"], ra["ask_text"][:80])

    rb = parse(rj(intent="transfer", slots={"material_text": "螺纹钢筋", "qty": 5,
                                            "from_warehouse_text": "中心材料库",
                                            "to_warehouse_text": "周转材料库"}), "q", "")
    check("同名材料有歧义时追问", rb["route"] == "ask_more", rb["route"])
    check("追问里列出两种规格", "φ12" in rb["ask_text"] and "φ20" in rb["ask_text"], rb["ask_text"][:120])

    rq = parse(rj(intent="transfer", slots={"material_text": "螺纹钢筋 HRB400 φ20", "qty": "8.5",
                                            "from_warehouse_text": "中心材料库",
                                            "to_warehouse_text": "周转材料库"}), "q", "")
    check("用规格消歧后不再追问", rq["route"] == "fill_form", rq["route"])
    check("φ20 命中 id=2", json.loads(rq["plan_json"]).get("material_id") == 2)
    check("字符串数量 8.5 被正确转换", json.loads(rq["plan_json"]).get("qty") == 8.5)

    ru = parse(rj(intent="inbound", slots={"material_text": "中砂 细度模数 2.6", "qty": 5,
                                           "unit": "吨", "warehouse_text": "中心材料库"}), "q", "")
    check("单位与材料单位不符时追问", ru["route"] == "ask_more", ru["route"])
    check("追问里说明单位冲突", "计量单位" in ru["ask_text"], ru["ask_text"][:100])

    rz = parse(rj(intent="inbound", slots={"material_text": "中砂 细度模数 2.6", "qty": 0,
                                           "warehouse_text": "中心材料库"}), "q", "")
    check("数量为 0 视为缺失", rz["route"] == "ask_more", rz["route"])

    print("\n== 落库要素：出库带项目 ==")
    ro = parse(rj(intent="outbound", slots={
        "material_text": "盘圆钢筋 HPB300 φ8", "qty": 3, "unit": "吨",
        "warehouse_text": "中心材料库", "out_type": "project",
        "project_text": "一号线土建三标"}), "q", "")
    plan_o = json.loads(ro["plan_json"])
    check("项目领用路由到 fill_form", ro["route"] == "fill_form", ro["route"])
    check("项目匹配到 id=1", plan_o.get("project_id") == 1, str(plan_o.get("project_id")))
    check("出库数量为正（扣减在 SQL 里处理）", plan_o.get("qty") == 3)
    check("表单显示领用项目", "一号线土建三标" in ro["form_md"])

    ro2 = parse(rj(intent="outbound", slots={
        "material_text": "盘圆钢筋 HPB300 φ8", "qty": 3,
        "warehouse_text": "中心材料库", "out_type": "scrap"}), "q", "")
    check("非项目出库不要求项目", ro2["route"] == "fill_form", ro2["route"])

    ro3 = parse(rj(intent="outbound", slots={
        "material_text": "盘圆钢筋 HPB300 φ8", "qty": 3,
        "warehouse_text": "中心材料库", "out_type": "project"}), "q", "")
    check("项目领用缺项目时追问", ro3["route"] == "ask_more", ro3["route"])

    print("\n== 落库要素：查询与闲聊 ==")
    rqq = parse(rj(intent="query", normalized_query="中心材料库的螺纹钢筋 HRB400 φ12 还有多少库存"),
                "中心材料库还有多少螺纹钢筋", "")
    check("查询走 query", rqq["route"] == "query", rqq["route"])
    check("query_text 为补全后的问题", "中心材料库" in rqq["query_text"], rqq["query_text"])

    rch = parse(rj(intent="unknown", reply="我只管仓库的事。"), "今天天气怎么样", "")
    check("闲聊走 chat", rch["route"] == "chat", rch["route"])

    print("\n== 落库要素：模型输出不规整 ==")
    ri = parse('```json\n' + t1 + '\n```', "q", "")
    check("带 markdown 围栏能解析", ri["route"] == "fill_form", ri["route"])
    rj2 = parse("好的，结果如下：\n" + t1 + "\n以上。", "q", "")
    check("前后带说明文字能解析", rj2["route"] == "fill_form", rj2["route"])
    rb2 = parse("我完全不明白", "q", "")
    check("完全无法解析时降级为 chat", rb2["route"] == "chat", rb2["route"])
    rbad = parse('{"action":"hack","intent":"drop_table","slots":{}}', "q", "")
    check("非法枚举被归一", rbad["route"] == "chat", rbad["route"])

    print("\n== 生成写入 SQL ==")
    sw = wsql(r1["plan_json"], "智能助手")
    check("移库 SQL 生成成功", sw["sql_ok"] == "1")
    check("移入走 upsert（行不存在则新建）",
          sw["sql_text"].count("ON CONFLICT(material_id, warehouse_id)") == 1)
    check("移出只走 UPDATE（不会凭空建负库存行）",
          "UPDATE inventory SET qty = qty + -5.00" in sw["sql_text"]
          and "VALUES (1, 1, -5.00)" not in sw["sql_text"])
    check("移出为负（库存与流水各一处）", sw["sql_text"].count("-5.00") == 2,
          str(sw["sql_text"].count("-5.00")))
    check("移入为正", "qty + 5.00" in sw["sql_text"])
    check("两条流水类型正确",
          "TRANSFER_OUT" in sw["sql_text"] and "TRANSFER_IN" in sw["sql_text"])
    check("单号用占位符而非硬编码", ":order_no" in sw["sql_text"])
    check("风险等级为 medium", sw["risk_level"] == "medium")
    check("sql_json 是合法 JSON 字符串", json.loads(sw["sql_json"]) == sw["sql_text"])

    so = wsql(ro["plan_json"], "智能助手")
    check("出库库存为负", "-3.00" in so["sql_text"])
    check("出库回写项目已领用", "project_material" in so["sql_text"])

    si = wsql(json.dumps({"intent": "inbound", "material_id": 4, "qty": 10,
                          "unit_price": 430, "amount": 4300, "warehouse_id": 1,
                          "warehouse_name": "中心材料库", "in_type": "purchase"}),
              "智能助手")
    check("入库库存为正", "qty + 10.00" in si["sql_text"] and "-10.00" not in si["sql_text"])
    check("入库无项目回写", "project_material" not in si["sql_text"])

    sbad = wsql(json.dumps({"intent": "inbound", "material_id": 0, "qty": 0}), "x")
    check("缺材料/数量时拒绝生成", sbad["sql_ok"] == "0")

    print("\n== 只读闸门 ==")
    g1 = guard("SELECT m.name, i.qty FROM inventory i JOIN material m ON m.id = i.material_id")
    check("正常查询通过", g1["sql_ok"] == "1", g1["reason"])
    check("自动补 LIMIT", "LIMIT 200" in g1["sql"], g1["sql"][-30:])
    g2 = guard("```sql\nSELECT * FROM material WHERE status = 1 LIMIT 10\n```")
    check("带围栏能清洗", g2["sql_ok"] == "1" and "LIMIT 10" in g2["sql"])
    check("已有 LIMIT 不重复添加", g2["sql"].count("LIMIT") == 1)
    g3 = guard("DELETE FROM inventory")
    check("DELETE 被拦", g3["sql_ok"] == "0", g3["reason"])
    g4 = guard("SELECT * FROM inventory; DROP TABLE material;")
    check("多语句只保留第一段", g4["sql_ok"] == "1" and "DROP" not in g4["sql"], g4["reason"])
    g5 = guard("SELECT * FROM secret_table")
    check("未知表被拦", g5["sql_ok"] == "0" and "secret_table" in g5["reason"], g5["reason"])
    g6 = guard("UPDATE inventory SET qty = 0")
    check("无 SELECT 的写语句被拦", g6["sql_ok"] == "0")
    g7 = guard("WITH t AS (SELECT material_id, SUM(qty) q FROM inventory GROUP BY material_id) "
               "SELECT * FROM t")
    check("CTE 不被误判为未知表", g7["sql_ok"] == "1", g7["reason"])
    g8 = guard("SELECT name FROM material WHERE name LIKE '%钢筋%' -- 注释")
    check("行内注释被去掉", "--" not in g8["sql"], g8["sql"])

    print("\n== 结果整理 ==")
    f1 = fmt(json.dumps({"ok": True, "rows": [{"name": "螺纹钢筋", "qty": 12.5}], "row_count": 1}),
             "200", "")
    check("正常结果渲染成表格", "| name | qty |" in f1["md"] and "螺纹钢筋" in f1["md"], f1["md"][:80])
    f2 = fmt(json.dumps({"ok": False, "message": "可用量不足"}), "200", "SELECT 1")
    check("失败结果展示原因", "执行未成功" in f2["md"] and "可用量不足" in f2["md"])
    f3 = fmt("<html>502</html>", "502", "SELECT 1")
    check("非 JSON 返回降级展示", "不是预期的 JSON" in f3["md"] and "502" in f3["md"])
    f4 = fmt(json.dumps({"ok": True, "rows": [], "row_count": 0}), "200", "")
    check("空结果给出明确提示", "为空" in f4["md"], f4["md"][:40])

    print("\n%s" % ("=" * 50))
    print("通过 %d 项，失败 %d 项" % (passed, len(failed)))
    for f in failed:
        print("  ✗ " + f)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
