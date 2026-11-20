"""接口自测：/api/agent/execute 的行为与库内真实变化。

在**库副本**上跑，不碰线上库：

    cd backend
    cp wms.db smoke.db
    DATABASE_URL=sqlite:///./smoke.db .venv/Scripts/python.exe -m uvicorn app.main:app --port 8012
    .venv/Scripts/python.exe tests/test_agent_execute.py --base http://127.0.0.1:8012 --db smoke.db

覆盖：演练不落库、入库/移库/出库的真实写入、库存不足整单回滚、
只读闸门五类拦截、非法意图与非法计划、账实一致性（库存 = 流水累计）。
只验接口层，不覆盖界面与 Dify 流程。
"""

import argparse
import json
import sqlite3
import urllib.request

_ap = argparse.ArgumentParser()
_ap.add_argument("--base", default="http://127.0.0.1:8012")
_ap.add_argument("--db", default="smoke.db")
_args = _ap.parse_args()

BASE = _args.base
DB = _args.db
ok_count = 0
bad = []


def post(body):
    req = urllib.request.Request(
        BASE + "/api/agent/execute",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())


def check(name, cond, detail=""):
    global ok_count
    if cond:
        ok_count += 1
        print(f"  [OK]   {name}")
    else:
        bad.append(name)
        print(f"  [FAIL] {name}  {detail}")


def q(sql, args=()):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


def qty(wh, mat):
    rows = q("select qty from inventory where warehouse_id=? and material_id=?", (wh, mat))
    return float(rows[0][0]) if rows else 0.0


MAT, WH1, WH2, PROJ = 1, 1, 2, 1
print("初始：中心材料库 螺纹钢筋 =", qty(WH1, MAT))

print("\n[1] 演练模式不落库")
before_ledger = q("select count(*) from stock_ledger")[0][0]
r = post({"dry_run": True, "intent": "inbound", "operator": "智能助手",
          "plan": {"intent": "inbound", "material_id": MAT, "qty": 10,
                   "warehouse_id": WH1, "in_type": "purchase", "supplier": "测试供应商"}})
check("dry_run 返回 ok", r.get("ok") is True, r)
check("dry_run 标注演练", "演练" in str(r.get("message")), r)
check("dry_run 未写库存", qty(WH1, MAT) == 0.0, qty(WH1, MAT))
check("dry_run 未写流水", q("select count(*) from stock_ledger")[0][0] == before_ledger)

print("\n[2] 真实入库 10 吨")
r = post({"dry_run": False, "intent": "inbound", "operator": "智能助手",
          "plan": {"intent": "inbound", "material_id": MAT, "qty": 10,
                   "warehouse_id": WH1, "in_type": "purchase", "supplier": "测试供应商",
                   "unit_price": 4180}})
check("inbound ok", r.get("ok") is True, r)
order_no = r.get("order_no") or ""
check("单号以 RK 开头", order_no.startswith("RK"), order_no)
check("库存变为 10", qty(WH1, MAT) == 10.0, qty(WH1, MAT))
check("流水 +1", q("select count(*) from stock_ledger")[0][0] == before_ledger + 1)
check("单据已确认", q("select status from inbound_order where order_no=?", (order_no,))[0][0] == "confirmed")
check("回显结存", bool(r.get("stock")) and r["stock"][0]["qty"] == 10.0, r.get("stock"))
check("金额按单价算",
      q("select amount from inbound_item where material_id=? and qty=10", (MAT,))[0][0] == 41800.0)

print("\n[3] 真实移库 5 吨")
r = post({"dry_run": False, "intent": "transfer", "operator": "智能助手",
          "plan": {"intent": "transfer", "material_id": MAT, "qty": 5,
                   "from_warehouse_id": WH1, "to_warehouse_id": WH2, "reason": "allocate"}})
check("transfer ok", r.get("ok") is True, r)
check("移出仓 5", qty(WH1, MAT) == 5.0, qty(WH1, MAT))
check("移入仓 5", qty(WH2, MAT) == 5.0, qty(WH2, MAT))
check("两条流水（出、入各一）", q("select count(*) from stock_ledger")[0][0] == before_ledger + 3)
check("回显两侧结存", len(r.get("stock") or []) == 2, r.get("stock"))

print("\n[4] 真实出库 3 吨（项目领用）")
r = post({"dry_run": False, "intent": "outbound", "operator": "智能助手",
          "plan": {"intent": "outbound", "material_id": MAT, "qty": 3, "warehouse_id": WH1,
                   "out_type": "project", "project_id": PROJ}})
check("outbound ok", r.get("ok") is True, r)
check("出库后 2", qty(WH1, MAT) == 2.0, qty(WH1, MAT))
check("项目领用累计 +3",
      float(q("select used_qty from project_material where project_id=? and material_id=?",
              (PROJ, MAT))[0][0]) >= 3.0)

print("\n[5] 库存不足必须整单回滚")
ledger_before = q("select count(*) from stock_ledger")[0][0]
draft_before = q("select count(*) from outbound_order where status='draft'")[0][0]
order_before = q("select count(*) from outbound_order")[0][0]
r = post({"dry_run": False, "intent": "outbound", "operator": "智能助手",
          "plan": {"intent": "outbound", "material_id": MAT, "qty": 999, "warehouse_id": WH1,
                   "out_type": "other"}})
check("返回 ok=false", r.get("ok") is False, r)
check("错误码 INSUFFICIENT_STOCK", r.get("error") == "INSUFFICIENT_STOCK", r)
check("库存未变", qty(WH1, MAT) == 2.0, qty(WH1, MAT))
check("没留下流水", q("select count(*) from stock_ledger")[0][0] == ledger_before)
check("没多出单据", q("select count(*) from outbound_order")[0][0] == order_before)
check("草稿数不变", q("select count(*) from outbound_order where status='draft'")[0][0] == draft_before)

print("\n[6] 只读查询")
r = post({"dry_run": False, "intent": "query", "operator": "智能助手",
          "sql": "select m.name, i.qty from inventory i join material m on m.id=i.material_id "
                 "where m.id=1 order by i.qty desc"})
check("query ok", r.get("ok") is True, r)
check("返回 2 行", r.get("row_count") == 2, r)
check("自动补 LIMIT 200", str(r.get("sql", "")).lower().endswith("limit 200"), r.get("sql"))

print("\n[7] 闸门拦截")
cases = [
    ("delete from inventory", "SQL_REJECTED"),
    ("select * from inventory; drop table inventory", "SQL_REJECTED"),
    ("select * from sys_user", "SQL_REJECTED"),
    ("select * from inventory -- 注释", "SQL_REJECTED"),
    ("update inventory set qty=0", "SQL_REJECTED"),
]
for sql, code in cases:
    r = post({"dry_run": False, "intent": "query", "operator": "智能助手", "sql": sql})
    check(f"拒绝 {sql[:34]}", r.get("ok") is False and r.get("error") == code, r)
check("表还在", q("select count(*) from inventory")[0][0] > 0)

print("\n[8] 非法请求")
r = post({"dry_run": False, "intent": "stocktake", "operator": "x", "plan": {}})
check("不支持的意图", r.get("ok") is False and r.get("error") == "BAD_INTENT", r)
r = post({"dry_run": False, "intent": "inbound", "operator": "x",
          "plan": {"intent": "inbound", "qty": 1, "warehouse_id": WH1}})
check("缺材料 → BAD_PLAN", r.get("ok") is False and r.get("error") == "BAD_PLAN", r)
r = post({"dry_run": False, "intent": "inbound", "operator": "x",
          "plan": {"intent": "inbound", "material_id": 99999, "qty": 1, "warehouse_id": WH1}})
check("材料不存在 → BAD_PLAN", r.get("ok") is False and r.get("error") == "BAD_PLAN", r)
r = post({"dry_run": False, "intent": "transfer", "operator": "x",
          "plan": {"intent": "transfer", "material_id": MAT, "qty": 1,
                   "from_warehouse_id": WH1, "to_warehouse_id": WH1}})
check("同仓移库被拒", r.get("ok") is False and r.get("error") == "BAD_PLAN", r)
r = post({"dry_run": False, "intent": "inbound", "operator": "x",
          "plan": {"intent": "inbound", "material_id": MAT, "qty": 0, "warehouse_id": WH1}})
check("数量为 0 → BAD_PLAN", r.get("ok") is False and r.get("error") == "BAD_PLAN", r)
r = post({"dry_run": False, "intent": "outbound", "operator": "x",
          "plan": {"intent": "outbound", "material_id": MAT, "qty": 1, "warehouse_id": WH1,
                   "out_type": "project", "project_id": 99999}})
check("项目不存在 → BAD_PLAN", r.get("ok") is False and r.get("error") == "BAD_PLAN", r)

print("\n[9] 账实校验：库存 = 流水累计")
diff = q("""
select count(*) from (
  select i.material_id, i.warehouse_id, i.qty,
         coalesce((select sum(qty_change) from stock_ledger l
                   where l.material_id=i.material_id and l.warehouse_id=i.warehouse_id), 0) as led
  from inventory i
) where abs(qty - led) > 0.001""")[0][0]
check("无账实不符行", diff == 0, f"diff={diff}")

print("\n" + "=" * 50)
print(f"通过 {ok_count} 项，失败 {len(bad)} 项")
if bad:
    for b in bad:
        print("  -", b)
    raise SystemExit(1)
