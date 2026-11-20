# -*- coding: utf-8 -*-
"""验证「模型生成的查询 SQL」真的能在本项目库里跑。

只读：复制一份 wms.db 到临时文件后执行，不碰线上库。
这一步专门用来抓模型编字段（no such column）、编表（no such table）、
以及聚合口径写错这类在 Dify 界面上看不出来的问题。
"""

import io
import json
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
YML = HERE / "wms-query-agent.yml"
DB = ROOT / "backend" / "wms.db"
URL = "http://192.1.80.111:36400/v1/chat/completions"
MODEL = "/model/Qwen38-27B-FP8"

passed = 0
failed = []

CASES = [
    ("单表+条件", "中心材料库的螺纹钢筋 HRB400 φ12 还有多少库存"),
    ("聚合+分组", "哪个仓库的库存金额最高，列出前三个"),
    ("多表关联", "一号线土建三标已经领了多少材料，按金额算"),
    ("材料级合计+阈值", "哪些材料低于安全库存，列出材料名和缺口"),
    ("时间范围+日汇总", "最近 7 天每天的入库金额是多少"),
    ("流水口径", "上周出库数量最多的三种材料"),
]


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
    sysmsg = guard = None
    for n in doc["workflow"]["graph"]["nodes"]:
        t = n["data"]["title"]
        if t == "生成查询 SQL":
            sysmsg = n["data"]["prompt_template"][0]["text"]
        if t == "只读闸门":
            ns = {}
            exec(compile(n["data"]["code"], "<guard>", "exec"), ns)
            guard = ns["main"]
    return sysmsg, guard


def gen(sysmsg, question):
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content": sysmsg},
                     {"role": "user", "content": "【用户问题】\n" + question}],
        "temperature": 0,
        "top_p": 0.8,
        "max_tokens": 600,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=150) as r:
        d = json.loads(r.read())
    return d["choices"][0]["message"].get("content") or "", time.time() - t0


def main():
    sysmsg, guard = load()
    tmpdir = tempfile.mkdtemp(prefix="wms-sql-")
    copy = Path(tmpdir) / "check.db"
    shutil.copy2(DB, copy)
    con = sqlite3.connect(str(copy))
    con.execute("PRAGMA query_only = ON")
    print("临时库：%s（只读）\n" % copy)

    for kind, q in CASES:
        print("-- [%s] %s" % (kind, q))
        try:
            raw, dt = gen(sysmsg, q)
        except Exception as ex:
            check("模型返回", False, repr(ex)[:200])
            continue
        g = guard(raw)
        sql_preview = (g["sql"] or raw).strip().replace("\n", " ")
        print("   模型 %.1fs｜%s" % (dt, sql_preview[:160]))
        check("通过只读闸门", g["sql_ok"] == "1", g["reason"])
        if g["sql_ok"] != "1":
            continue
        try:
            cur = con.execute(g["sql"])
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
            check("在真实库上执行成功", True)
            check("返回了列名", bool(cols), str(cols))
            print("   结果 %d 行｜列：%s" % (len(rows), ", ".join(cols)))
            if "还有多少" in q:
                check("问「有多少」时返回 0 而不是空集", len(rows) >= 1, "返回空集")
            if "出库数量最多" in q:
                nums = [r[-1] for r in rows]
                check("出库量以正数呈现", all(float(x) > 0 for x in nums), str(nums))
                check("按出库量降序", list(nums) == sorted(nums, reverse=True), str(nums))
            for r in rows[:3]:
                print("     %s" % (str(r)[:150],))
        except Exception as ex:
            check("在真实库上执行成功", False, str(ex)[:200])
        print()

    con.close()
    shutil.rmtree(tmpdir, ignore_errors=True)
    print("=" * 50)
    print("通过 %d 项，失败 %d 项" % (passed, len(failed)))
    for f in failed:
        print("  ✗ " + f)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
