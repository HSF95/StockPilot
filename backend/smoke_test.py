"""接口层冒烟测试。

用法（在 backend 目录下，先启动服务）：
    python smoke_test.py                    # 默认 http://127.0.0.1:8000
    python smoke_test.py http://127.0.0.1:8001

只用标准库 urllib，不依赖 requests / httpx，离线环境也能跑。
覆盖：登录鉴权、档案查询、入库确认、超量出库拦截、移库守恒、盘点调整、作废冲正，
最后直接读库校验「库存 = 流水累计」这一条账实恒等式。
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from decimal import Decimal

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = f"{BASE}/api"
DB_FILE = os.environ.get("SMOKE_DB", "wms_smoke.db")

_token = ""
_passed = 0
_failed: list[str] = []


def call(method: str, path: str, body=None, *, expect: int = 200, auth: bool = True):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if auth and _token:
        req.add_header("Authorization", f"Bearer {_token}")
    try:
        with urllib.request.urlopen(req) as resp:
            status, payload = resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as err:
        status, payload = err.code, json.loads(err.read() or b"{}")

    if status != expect:
        raise AssertionError(f"{method} {path} 期望 {expect} 实际 {status}：{payload}")
    return payload


def check(name: str, cond: bool, extra: str = "") -> None:
    global _passed
    if cond:
        _passed += 1
        print(f"  [ok] {name}")
    else:
        _failed.append(name)
        print(f"  [FAIL] {name} {extra}")


def stock(warehouse_id: int, material_id: int) -> Decimal:
    rows = call("GET", f"/inventory?warehouse_id={warehouse_id}&page_size=200")["items"]
    for row in rows:
        if row["material_id"] == material_id:
            return Decimal(str(row["qty"]))
    return Decimal("0")


def total_stock(material_id: int) -> Decimal:
    rows = call("GET", f"/inventory/{material_id}/by-warehouse")
    return sum((Decimal(str(r["qty"])) for r in rows), Decimal("0"))


def main() -> int:
    global _token

    print("== 1. 登录与鉴权 ==")
    bad = call("POST", "/auth/login", {"username": "admin", "password": "wrong"}, expect=401, auth=False)
    check("错误密码返回 401", bad.get("code") == 40104, str(bad))
    unauth = call("GET", "/materials", expect=401, auth=False)
    check("未登录访问业务接口返回 401", unauth.get("code") == 40100, str(unauth))

    login = call("POST", "/auth/login", {"username": "admin", "password": "admin123"}, auth=False)
    _token = login["token"]
    check("登录成功并拿到令牌", bool(_token) and login["user"]["role"] == "admin")
    me = call("GET", "/auth/me")
    check("当前用户信息正确", me["username"] == "admin")

    print("== 2. 基础数据 ==")
    warehouses = call("GET", "/warehouses?page_size=50")["items"]
    materials = call("GET", "/materials?page_size=200")["items"]
    projects = call("GET", "/projects?page_size=50")["items"]
    options = call("GET", "/dict/options")
    check(f"仓库 {len(warehouses)} 个", len(warehouses) >= 3)
    check(f"材料 {len(materials)} 种", len(materials) >= 20)
    check(f"项目 {len(projects)} 个", len(projects) >= 1)
    check("字典选项按类型分组", "material_category" in options and "unit" in options)
    check("材料编码符合 CL+类别+流水", all(m["code"].startswith("CL") and len(m["code"]) == 8 for m in materials))

    wh = warehouses[0]["id"]
    wh2 = warehouses[1]["id"]
    inv_rows = call("GET", f"/inventory?warehouse_id={wh}&page_size=50")["items"]
    check("库存查询有数据", len(inv_rows) > 0)
    material_id = inv_rows[0]["material_id"]
    before = stock(wh, material_id)

    print("== 3. 入库：草稿不占库存，确认才生效 ==")
    draft = call(
        "POST",
        "/inbounds",
        {
            "warehouse_id": wh,
            "in_type": "purchase",
            "supplier": "冒烟测试供应商",
            "items": [{"material_id": material_id, "qty": 10}],
        },
        expect=201,
    )
    check("新建入库单为草稿", draft["status"] == "draft")
    check("单号以 RK 开头", draft["order_no"].startswith("RK"), draft["order_no"])
    check("单价留空时取参考价", draft["items"][0]["unit_price"] > 0)
    check("金额 = 数量 × 单价", Decimal(str(draft["items"][0]["amount"])) == Decimal(str(draft["items"][0]["qty"])) * Decimal(str(draft["items"][0]["unit_price"])))
    check("草稿不改变库存", stock(wh, material_id) == before)

    confirmed = call("POST", f"/inbounds/{draft['id']}/confirm")
    check("确认后状态为 confirmed", confirmed["status"] == "confirmed")
    check("确认后库存 +10", stock(wh, material_id) == before + 10, f"{stock(wh, material_id)} vs {before + 10}")

    again = call("POST", f"/inbounds/{draft['id']}/confirm", expect=400)
    check("重复确认被拒绝", again.get("code") == 40011, str(again))
    check("重复确认不影响库存", stock(wh, material_id) == before + 10)

    ledger = call("GET", f"/inventory/ledger?material_id={material_id}&warehouse_id={wh}&page_size=1")["items"][0]
    check("流水 qty_after 等于当前库存", Decimal(str(ledger["qty_after"])) == before + 10)
    check("流水关联来源单号", ledger["biz_no"] == draft["order_no"])

    print("== 4. 出库：超量整单拒绝 ==")
    huge = call("POST", "/outbounds", {"warehouse_id": wh, "out_type": "scrap", "items": [{"material_id": material_id, "qty": 999999}]}, expect=201)
    rejected = call("POST", f"/outbounds/{huge['id']}/confirm", expect=400)
    check("超量出库返回库存不足码", rejected.get("code") == 40010, str(rejected))
    check("拒绝后库存未变", stock(wh, material_id) == before + 10)
    still = call("GET", f"/outbounds/{huge['id']}")
    check("被拒单据仍是草稿", still["status"] == "draft")

    project_id = projects[0]["id"]
    out = call(
        "POST",
        "/outbounds",
        {
            "warehouse_id": wh,
            "out_type": "project",
            "project_id": project_id,
            "items": [{"material_id": material_id, "qty": 3}],
            "confirm": True,
        },
        expect=201,
    )
    check("项目领用出库直接确认成功", out["status"] == "confirmed")
    check("出库后库存 -3", stock(wh, material_id) == before + 7)
    usage = call("GET", f"/projects/{project_id}/usage")
    check("项目领用记录可查", any(u["order_no"] == out["order_no"] for u in usage))

    no_project = call("POST", "/outbounds", {"warehouse_id": wh, "out_type": "project", "items": [{"material_id": material_id, "qty": 1}]}, expect=400)
    check("项目领用未选项目被拒绝", no_project.get("code") == 40061, str(no_project))

    print("== 5. 移库：同仓拦截、总量守恒 ==")
    same = call("POST", "/transfers", {"from_warehouse_id": wh, "to_warehouse_id": wh, "items": [{"material_id": material_id, "qty": 1}]}, expect=400)
    check("移出移入同仓被拒绝", same.get("code") == 40071, str(same))

    total_before = total_stock(material_id)
    move = call(
        "POST",
        "/transfers",
        {"from_warehouse_id": wh, "to_warehouse_id": wh2, "reason": "allocate", "items": [{"material_id": material_id, "qty": 2}], "confirm": True},
        expect=201,
    )
    check("移库单确认成功", move["status"] == "confirmed")
    check("移出仓 -2", stock(wh, material_id) == before + 5)
    check("全系统总量不变", total_stock(material_id) == total_before, f"{total_stock(material_id)} vs {total_before}")

    print("== 6. 盘点：按快照差异调整 ==")
    st = call("POST", "/stocktakes", {"warehouse_id": wh2, "remark": "冒烟测试盘点"}, expect=201)
    check("盘点单冻结账面快照", len(st["items"]) > 0)
    target = next((i for i in st["items"] if i["material_id"] == material_id), st["items"][0])
    book = Decimal(str(target["book_qty"]))
    actual = (book - 1).quantize(Decimal("0.01"))
    st = call("PUT", f"/stocktakes/{st['id']}/items", {"items": [{"material_id": target["material_id"], "actual_qty": float(actual)}]})
    item = next(i for i in st["items"] if i["material_id"] == target["material_id"])
    check("差异 = 实盘 − 账面", Decimal(str(item["diff_qty"])) == actual - book)
    st = call("POST", f"/stocktakes/{st['id']}/confirm")
    check("盘点确认后库存等于实盘数", stock(wh2, target["material_id"]) == actual, f"{stock(wh2, target['material_id'])} vs {actual}")

    print("== 7. 作废冲正 ==")
    before_void = stock(wh, material_id)
    voided = call("POST", f"/inbounds/{draft['id']}/void")
    check("作废后状态为 voided", voided["status"] == "voided")
    check("作废后库存回退 10", stock(wh, material_id) == before_void - 10, f"{stock(wh, material_id)} vs {before_void - 10}")
    bad_void = call("POST", f"/inbounds/{draft['id']}/void", expect=400)
    check("重复作废被拒绝", bad_void.get("code") == 40011, str(bad_void))

    print("== 8. 统计与驾驶舱 ==")
    dash = call("GET", "/dashboard/overview")
    check("驾驶舱指标齐全（金额口径）", set(["total_amount", "today_in_amount", "today_out_amount", "low_stock_count", "pending_total"]) <= set(dash["metrics"]))
    check("驾驶舱 7 日趋势 7 个点", len(dash["trend"]) == 7, str(len(dash["trend"])))
    check("驾驶舱有仓库金额分布", len(dash["warehouse_dist"]) >= 3 and "amount" in dash["warehouse_dist"][0])
    check("驾驶舱有最近单据", len(dash["recent_orders"]) > 0)
    ri = call("GET", "/stats/receipt-issue")
    check("收发存有行", len(ri) > 0)
    ok_row = all(abs((r["opening"] + r["in_qty"] - r["out_qty"] + r["adjust_qty"]) - r["closing"]) < 0.011 for r in ri)
    check("收发存每行满足 期初+入−出±调整=期末", ok_row)
    cons = call("GET", "/stats/consumption?limit=5")
    check("消耗排行可取", isinstance(cons, list))
    pu = call("GET", "/stats/project-usage")
    check("项目用料分析可取", len(pu) == len(projects))

    print("== 9. 账实恒等式（直接读库） ==")
    conn = sqlite3.connect(DB_FILE)
    bad = conn.execute(
        """
        select i.material_id, i.warehouse_id, i.qty, coalesce(l.total, 0)
        from inventory i left join (
            select material_id, warehouse_id, sum(qty_change) total from stock_ledger
            group by material_id, warehouse_id
        ) l on l.material_id = i.material_id and l.warehouse_id = i.warehouse_id
        where round(i.qty, 2) != round(coalesce(l.total, 0), 2)
        """
    ).fetchall()
    ledger_only = conn.execute(
        """
        select l.material_id, l.warehouse_id, sum(l.qty_change) total from stock_ledger l
        left join inventory i on i.material_id = l.material_id and i.warehouse_id = l.warehouse_id
        where i.id is null group by l.material_id, l.warehouse_id having round(total, 2) != 0
        """
    ).fetchall()
    conn.close()
    check("库存数量 = 流水累计", not bad, str(bad[:3]))
    check("不存在无库存记录的流水", not ledger_only, str(ledger_only[:3]))

    print()
    print(f"通过 {_passed} 项，失败 {len(_failed)} 项")
    if _failed:
        for name in _failed:
            print("  失败：" + name)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
