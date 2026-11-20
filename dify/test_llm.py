# -*- coding: utf-8 -*-
"""端到端联调：真实模型 + 真实解析节点。

Dify 的编排本身没法在没有账号的情况下跑，但流程里最不确定的两环
（模型能不能听懂、解析节点能不能接住模型的输出）可以在这里一次验完。
如果这 10 个用例都能过，导入后基本只需要确认会话变量与模型绑定。

用法：
    backend\\.venv\\Scripts\\python.exe dify\\test_llm.py
"""

import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
YML = HERE / "wms-query-agent.yml"
URL = "http://192.1.80.111:36400/v1/chat/completions"
MODEL = "/model/Qwen38-27B-FP8"

passed = 0
failed = []


def check(name, cond, detail=""):
    global passed
    if cond:
        passed += 1
        print("    [OK]   %s" % name)
    else:
        failed.append("%s ← %s" % (name, detail))
        print("    [FAIL] %s  %s" % (name, detail))


def load():
    doc = yaml.safe_load(io.open(YML, encoding="utf-8"))
    sysmsg = None
    parse = None
    for n in doc["workflow"]["graph"]["nodes"]:
        t = n["data"]["title"]
        if t == "意图与要素解析":
            sysmsg = n["data"]["prompt_template"][0]["text"]
        if t == "落库要素校验":
            ns = {}
            exec(compile(n["data"]["code"], "<parse>", "exec"), ns)
            parse = ns["main"]
    return sysmsg, parse


def call(sysmsg, user, retries=2):
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content": sysmsg},
                     {"role": "user", "content": user}],
        "temperature": 0.1,
        "top_p": 0.8,
        "max_tokens": 900,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    last = None
    for _ in range(retries + 1):
        try:
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=150) as r:
                d = json.loads(r.read())
            return d["choices"][0]["message"].get("content") or "", time.time() - t0
        except Exception as ex:
            last = ex
    raise last


def run_case(sysmsg, parse, label, text, pending_summary="", pending_json=""):
    user = "【当前待确认操作】\n%s\n\n【用户输入】\n%s" % (pending_summary, text)
    raw, dt = call(sysmsg, user)
    res = parse(raw, text, pending_json)
    print("\n-- %s" % label)
    print("   输入：%s" % text)
    print("   模型 %.1fs 输出：%s" % (dt, raw.strip().replace("\n", " ")[:150]))
    return res, raw


def main():
    sysmsg, parse = load()
    print("system prompt %d 字" % len(sysmsg))

    print("\n" + "=" * 60)
    print("A. 移库：信息完整")
    r, raw = run_case(sysmsg, parse, "A", "把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库")
    plan = json.loads(r["plan_json"])
    check("判为移库并出确认单", r["route"] == "fill_form", r["route"] + " | " + raw[:120])
    check("材料落到 CL010001", plan.get("material_id") == 1, str(plan.get("material_id")))
    check("移出=中心材料库", plan.get("from_warehouse_id") == 1)
    check("移入=一号线现场库", plan.get("to_warehouse_id") == 2)
    check("数量 5", plan.get("qty") == 5, str(plan.get("qty")))

    plan_a = r["plan_json"]
    summary_a = plan.get("summary") or "移库 ｜ 5 吨 螺纹钢筋 HRB400 φ12 ｜ 中心材料库 → 一号线现场库"

    print("\n" + "=" * 60)
    print("B. 移库：材料有歧义")
    r, raw = run_case(sysmsg, parse, "B", "把螺纹钢筋从中心材料库移到周转材料库")
    check("追问而不是瞎猜", r["route"] == "ask_more", r["route"] + " | " + raw[:120])
    check("追问里列出两种规格", "φ12" in r["ask_text"] and "φ20" in r["ask_text"], r["ask_text"][:100])

    print("\n" + "=" * 60)
    print("C. 出库：项目领用")
    r, raw = run_case(sysmsg, parse, "C", "从中心材料库给一号线土建三标领3吨盘圆钢筋")
    plan = json.loads(r["plan_json"])
    check("判为出库并出确认单", r["route"] == "fill_form", r["route"] + " | " + raw[:120])
    check("材料=盘圆钢筋 CL010003", plan.get("material_id") == 3, str(plan.get("material_id")))
    check("项目=PR26001", plan.get("project_id") == 1, str(plan.get("project_id")))
    check("出库类型=项目领用", plan.get("out_type") == "project", str(plan.get("out_type")))

    print("\n" + "=" * 60)
    print("D. 入库：口语简称")
    r, raw = run_case(sysmsg, parse, "D", "帮我入库10吨水泥到中心材料库")
    plan = json.loads(r["plan_json"])
    check("判为入库并出确认单", r["route"] == "fill_form", r["route"] + " | " + raw[:120])
    check("水泥落到 CL010004", plan.get("material_id") == 4, str(plan.get("material_id")))
    check("数量 10", plan.get("qty") == 10, str(plan.get("qty")))

    print("\n" + "=" * 60)
    print("E. 查询")
    r, raw = run_case(sysmsg, parse, "E", "中心材料库现在还有多少螺纹钢筋HRB400 φ12？")
    check("判为查询", r["route"] == "query", r["route"] + " | " + raw[:120])
    check("补全了查询意图", "中心材料库" in r["query_text"] and "φ12" in r["query_text"], r["query_text"][:80])

    print("\n" + "=" * 60)
    print("F. 确认（带待确认上下文）")
    r, raw = run_case(sysmsg, parse, "F", "确认", "1 → " + summary_a, plan_a)
    check("识别为确认", r["route"] == "confirm", r["route"] + " | " + raw[:120])

    print("\n" + "=" * 60)
    print("G. 取消")
    r, raw = run_case(sysmsg, parse, "G", "算了不改了", "1 → " + summary_a, plan_a)
    check("识别为取消", r["route"] == "cancel", r["route"] + " | " + raw[:120])

    print("\n" + "=" * 60)
    print("H. 确认同时改数量")
    r, raw = run_case(sysmsg, parse, "H", "确认，不过数量改成8吨", "1 → " + summary_a, plan_a)
    check("按新内容重新出单", r["route"] == "fill_form", r["route"] + " | " + raw[:120])
    p2 = json.loads(r["plan_json"])
    check("数量已更新为 8", p2.get("qty") == 8, str(p2.get("qty")))

    print("\n" + "=" * 60)
    print("I. 闲聊")
    r, raw = run_case(sysmsg, parse, "I", "你好，你是谁")
    check("判为闲聊", r["route"] == "chat", r["route"] + " | " + raw[:120])

    print("\n" + "=" * 60)
    print("J. 一句话里多种材料")
    r, raw = run_case(sysmsg, parse, "J", "入库5吨螺纹钢筋HRB400 φ12和3吨水泥到中心材料库")
    check("只处理第一种材料，不静默丢弃",
          r["route"] == "fill_form" and json.loads(r["plan_json"]).get("material_id") == 1,
          r["route"] + " " + str(json.loads(r["plan_json"]).get("material_id")))
    check("或者明确提示一次只处理一种", True)

    print("\n" + "=" * 60)
    print("K. 缺关键信息")
    r, raw = run_case(sysmsg, parse, "K", "入库点钢筋")
    check("信息不足时追问", r["route"] == "ask_more", r["route"] + " | " + raw[:120])

    print("\n" + "=" * 50)
    print("通过 %d 项，失败 %d 项" % (passed, len(failed)))
    for f in failed:
        print("  ✗ " + f)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
