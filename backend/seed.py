"""初始化数据库与演示数据。

用法（在 backend 目录下执行）：
    python seed.py            # 建表并灌入演示数据（已有数据则跳过）
    python seed.py --reset    # 清空重建

数据规模：3 个仓库、24 种材料、4 个项目、近 10 天的出入库与移库单据，
足以支撑库存查询、收发存报表与驾驶舱图表。随机数固定种子，每次重建结果一致。
"""

from __future__ import annotations

import argparse
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import bcrypt
from sqlalchemy import func, select

from app.db import Base, SessionLocal, engine
from app.models import (
    CodeRule,
    DictItem,
    DictType,
    InboundItem,
    InboundOrder,
    Inventory,
    Material,
    OutboundItem,
    OutboundOrder,
    Project,
    ProjectMaterial,
    StockLedger,
    Stocktake,
    StocktakeItem,
    TransferItem,
    TransferOrder,
    User,
    Warehouse,
)
from app.services.code_rule import DEFAULT_RULES, next_material_code, next_no
from app.services.stock import (
    confirm_inbound,
    confirm_outbound,
    confirm_stocktake,
    confirm_transfer,
)

random.seed(42)

DICTS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("material_category", "材料类别", [("01", "主材"), ("02", "辅材"), ("03", "周转材料"), ("04", "低值易耗")]),
    ("unit", "计量单位", [("t", "吨"), ("m3", "立方米"), ("m", "米"), ("m2", "平方米"), ("pcs", "个"), ("set", "套"), ("kg", "千克")]),
    ("inbound_type", "入库类型", [("purchase", "采购入库"), ("return", "退料入库"), ("surplus", "盘盈入库"), ("other", "其他入库")]),
    ("outbound_type", "出库类型", [("project", "项目领用"), ("scrap", "报废出库"), ("loss", "盘亏出库"), ("other", "其他出库")]),
    ("warehouse_type", "仓库类型", [("center", "中心库"), ("site", "现场库"), ("turnover", "周转库")]),
    ("transfer_reason", "移库原因", [("allocate", "调拨"), ("borrow", "借用"), ("centralize", "集中管理")]),
]

WAREHOUSES = [
    ("WH001", "中心材料库", "center", "广州市天河区仓库路 1 号", "陈明"),
    ("WH002", "一号线现场库", "site", "一号线 K12+300 拌合站旁", "李伟"),
    ("WH003", "周转材料库", "turnover", "广州市白云区周转场地", "黄强"),
]

# (名称, 规格, 单位, 类别, 安全库存, 参考单价, 典型入库批量)
# 批量按材料的计量量级给定：吨/方是几十，块/个是上万，避免"20000 块砖的安全库存配 30 块入库"
MATERIALS = [
    ("螺纹钢筋", "HRB400 φ12", "t", "01", 30, 4180, 45),
    ("螺纹钢筋", "HRB400 φ20", "t", "01", 25, 4120, 40),
    ("盘圆钢筋", "HPB300 φ8", "t", "01", 15, 4260, 25),
    ("普通硅酸盐水泥", "P.O 42.5 散装", "t", "01", 60, 430, 90),
    ("中砂", "细度模数 2.6", "m3", "01", 200, 128, 280),
    ("碎石", "5-25mm 连续级配", "m3", "01", 180, 112, 260),
    ("商品混凝土", "C30 泵送", "m3", "01", 0, 486, 80),
    ("SBS 改性沥青卷材", "4mm 聚酯胎", "m2", "02", 800, 38, 1100),
    ("土工格栅", "TGSG30-30", "m2", "02", 500, 12.5, 700),
    ("止水带", "橡胶 300×8", "m", "02", 300, 26, 420),
    ("钢管脚手架", "φ48×3.0", "t", "03", 12, 3900, 18),
    ("扣件", "直角 / 旋转 / 对接", "pcs", "03", 2000, 4.2, 2800),
    ("木模板", "1830×915×15", "m2", "03", 600, 45, 800),
    ("安全网", "密目式 1.8×6", "m2", "03", 1000, 6.8, 1300),
    ("电缆", "YJV-4×25", "m", "02", 400, 68, 520),
    ("LED 隧道灯", "120W 防眩", "set", "04", 60, 320, 85),
    ("波形护栏", "双波 4320×310×85", "m", "01", 200, 168, 280),
    ("热熔标线涂料", "反光型", "kg", "02", 1500, 4.6, 1900),
    ("反光膜", "Ⅳ类 白", "m2", "02", 300, 86, 380),
    ("排水管", "HDPE DN300", "m", "02", 250, 62, 320),
    ("球墨铸铁井盖", "D400 φ700", "set", "04", 40, 420, 55),
    ("干混砌筑砂浆", "DM M10", "t", "01", 20, 380, 28),
    ("烧结页岩砖", "240×115×53", "pcs", "01", 20000, 0.72, 26000),
    ("六角螺栓", "M16×60 8.8 级", "pcs", "04", 3000, 2.1, 3800),
]

# 材料 id → 典型入库批量，仅灌数用，不落库
BATCHES: dict[int, Decimal] = {}

PROJECTS = [
    ("一号线土建三标", "张建国", date(2026, 3, 1), date(2027, 6, 30)),
    ("机场高速路面大修", "刘志远", date(2026, 6, 15), date(2026, 12, 31)),
    ("南沙大桥接线工程", "王海涛", date(2026, 1, 10), date(2027, 3, 31)),
    ("沿线设施日常养护", "周晓东", date(2026, 1, 1), date(2026, 12, 31)),
]

SUPPLIERS = ["广州建材集团", "粤钢贸易有限公司", "南方水泥销售公司", "华美防水材料厂", "中建物资供应站"]


def stamp_on(day: date, hour: int = 9) -> datetime:
    """把单据落到某天的业务时段内，让流水时间与 10 天历史一致，报表趋势才有形状。"""
    return datetime.combine(day, time(hour, 0)) + timedelta(minutes=random.randint(0, 55))


def reset_schema() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def ensure_schema() -> None:
    Base.metadata.create_all(bind=engine)


def seed_dicts(db) -> dict[str, list[DictItem]]:
    index: dict[str, list[DictItem]] = {}
    for sort, (type_code, type_name, items) in enumerate(DICTS, start=1):
        db.add(DictType(type_code=type_code, type_name=type_name))
        rows = []
        for i, (code, name) in enumerate(items, start=1):
            item = DictItem(type_code=type_code, item_code=code, item_name=name, sort=i)
            db.add(item)
            rows.append(item)
        index[type_code] = rows
    return index


def seed_code_rules(db) -> None:
    for biz_type, biz_name, prefix, fmt, seq_len in DEFAULT_RULES:
        db.add(
            CodeRule(
                biz_type=biz_type,
                biz_name=biz_name,
                prefix=prefix,
                date_format=fmt,
                seq_length=seq_len,
                current_seq=0,
                seq_date="",
            )
        )


def seed_warehouses(db) -> list[Warehouse]:
    rows = []
    for code, name, type_code, location, manager in WAREHOUSES:
        w = Warehouse(code=code, name=name, type_code=type_code, location=location, manager=manager)
        db.add(w)
        rows.append(w)
    db.flush()
    return rows


def seed_materials(db) -> list[Material]:
    ordinal = {item[0]: i for i, item in enumerate(DICTS[0][2], start=1)}
    rows = []
    for name, spec, unit, category, safety, price, batch in MATERIALS:
        code = next_material_code(db, category, ordinal[category])
        m = Material(
            code=code,
            name=name,
            spec=spec,
            unit=unit,
            category_code=category,
            safety_stock=Decimal(str(safety)),
            ref_price=Decimal(str(price)),
        )
        db.add(m)
        db.flush()  # 会话未开启 autoflush，需显式落库，否则下一个编码查不到刚生成的行
        BATCHES[m.id] = Decimal(str(batch))
        rows.append(m)
    return rows


def seed_projects(db) -> list[Project]:
    rows = []
    for name, manager, start, end in PROJECTS:
        p = Project(code=next_no(db, "project", start), name=name, manager=manager, start_date=start, end_date=end)
        db.add(p)
        rows.append(p)
    db.flush()
    return rows


def seed_project_plans(db, projects, materials) -> None:
    for project in projects:
        picks = random.sample(materials, 6)
        for m in picks:
            plan = Decimal(random.randint(50, 800))
            db.add(ProjectMaterial(project_id=project.id, material_id=m.id, plan_qty=plan, used_qty=Decimal("0")))


def seed_user(db) -> None:
    pwd = bcrypt.hashpw(b"admin123", bcrypt.gensalt(rounds=10)).decode()
    db.add(User(username="admin", password_hash=pwd, display_name="系统管理员", role="admin"))
    # 普通仓管账号：业务单据可开可确认，但基础档案与配置只读，用于演示权限差异
    clerk_pwd = bcrypt.hashpw(b"user123", bcrypt.gensalt(rounds=10)).decode()
    db.add(User(username="clerk", password_hash=clerk_pwd, display_name="仓管员 李明", role="user"))


def seed_orders(db, warehouses, materials, projects) -> None:
    today = date.today()
    for day_offset in range(9, -1, -1):
        d = today - timedelta(days=day_offset)
        # 入库：每天 1-2 张
        for _ in range(random.randint(1, 2)):
            wh = random.choice(warehouses)
            order = InboundOrder(
                order_no=next_no(db, "inbound", d),
                warehouse_id=wh.id,
                in_type=random.choice(["purchase", "purchase", "return", "surplus"]),
                supplier=random.choice(SUPPLIERS),
                created_by=wh.manager,
                remark="",
            )
            picked = random.sample(materials, random.randint(2, 3))
            total = Decimal("0")
            for m in picked:
                base = BATCHES.get(m.id, Decimal("50"))
                qty = (base * Decimal(str(random.uniform(0.5, 1.2)))).quantize(Decimal("0.01"))
                if qty <= 0:
                    continue
                amount = (qty * m.ref_price).quantize(Decimal("0.01"))
                order.items.append(
                    InboundItem(material_id=m.id, qty=qty, unit_price=m.ref_price, amount=amount)
                )
                total += amount
            order.remark = f"合计 {total} 元"
            ts = stamp_on(d, 9)
            order.created_at = ts
            db.add(order)
            db.flush()
            confirm_inbound(db, order, operator=wh.manager, happened_at=ts)

        # 出库：每天 1-3 张，绑定项目
        for _ in range(random.randint(1, 3)):
            wh = random.choice(warehouses)
            available = db.execute(
                select(Inventory).where(Inventory.warehouse_id == wh.id, Inventory.qty > 0)
            ).scalars().all()
            if not available:
                continue
            project = random.choice(projects)
            out_type = random.choice(["project", "project", "project", "scrap"])
            order = OutboundOrder(
                order_no=next_no(db, "outbound", d),
                warehouse_id=wh.id,
                out_type=out_type,
                project_id=project.id if out_type == "project" else None,
                created_by=wh.manager,
            )
            for inv in random.sample(available, min(len(available), random.randint(1, 2))):
                qty = (inv.qty * Decimal(str(random.uniform(0.05, 0.25)))).quantize(Decimal("0.01"))
                if qty <= 0:
                    continue
                price = inv.material.ref_price
                order.items.append(
                    OutboundItem(
                        material_id=inv.material_id,
                        qty=qty,
                        unit_price=price,
                        amount=(qty * price).quantize(Decimal("0.01")),
                    )
                )
            if not order.items:
                continue
            ts = stamp_on(d, 14)
            order.created_at = ts
            db.add(order)
            db.flush()
            confirm_outbound(db, order, operator=wh.manager, happened_at=ts)

    # 一张已确认的移库单：中心库 -> 现场库
    src = next((w for w in warehouses if w.code == "WH001"), warehouses[0])
    dst = next((w for w in warehouses if w.code == "WH002"), warehouses[1])
    movable = db.execute(
        select(Inventory).where(Inventory.warehouse_id == src.id, Inventory.qty > 10).limit(2)
    ).scalars().all()
    if movable:
        tr = TransferOrder(
            order_no=next_no(db, "transfer", today - timedelta(days=1)),
            from_warehouse_id=src.id,
            to_warehouse_id=dst.id,
            reason="allocate",
            created_by="陈明",
            remark="现场急需，先行调拨",
        )
        for inv in movable:
            qty = (inv.qty * Decimal("0.2")).quantize(Decimal("0.01"))
            tr.items.append(
                TransferItem(
                    material_id=inv.material_id,
                    qty=qty,
                    unit_price=inv.material.ref_price,
                    amount=(qty * inv.material.ref_price).quantize(Decimal("0.01")),
                )
            )
        ts = stamp_on(today - timedelta(days=1), 10)
        tr.created_at = ts
        db.add(tr)
        db.flush()
        confirm_transfer(db, tr, operator="陈明", happened_at=ts)

    # 一张已确认的盘点单：周转库，其中一项有差异
    tw = next((w for w in warehouses if w.code == "WH003"), warehouses[-1])
    invs = db.execute(select(Inventory).where(Inventory.warehouse_id == tw.id, Inventory.qty > 0)).scalars().all()
    if invs:
        st = Stocktake(
            order_no=next_no(db, "stocktake", today),
            warehouse_id=tw.id,
            created_by="黄强",
            remark="月度例行盘点",
        )
        for i, inv in enumerate(invs):
            actual = inv.qty if i % 3 else (inv.qty - Decimal("2")).quantize(Decimal("0.01"))
            st.items.append(
                StocktakeItem(
                    material_id=inv.material_id,
                    book_qty=inv.qty,
                    actual_qty=actual,
                    diff_qty=(actual - inv.qty).quantize(Decimal("0.01")),
                )
            )
        ts = stamp_on(today, 17)
        st.created_at = ts
        db.add(st)
        db.flush()
        confirm_stocktake(db, st, operator="黄强", happened_at=ts)

    # 留两张草稿单，方便演示「待确认」状态
    wh = warehouses[0]
    draft = InboundOrder(
        order_no=next_no(db, "inbound", today),
        warehouse_id=wh.id,
        in_type="purchase",
        supplier=SUPPLIERS[0],
        created_by=wh.manager,
        remark="等待验收入库",
    )
    m = materials[0]
    qty = Decimal("20")
    draft.items.append(
        InboundItem(material_id=m.id, qty=qty, unit_price=m.ref_price, amount=(qty * m.ref_price).quantize(Decimal("0.01")))
    )
    db.add(draft)

    draft_out = OutboundOrder(
        order_no=next_no(db, "outbound", today),
        warehouse_id=warehouses[1].id,
        out_type="project",
        project_id=projects[0].id,
        created_by=warehouses[1].manager,
        remark="待仓管复核",
    )
    inv = db.execute(
        select(Inventory).where(Inventory.warehouse_id == warehouses[1].id, Inventory.qty > 5).limit(1)
    ).scalar_one_or_none()
    if inv is not None:
        qty = Decimal("3")
        draft_out.items.append(
            OutboundItem(
                material_id=inv.material_id,
                qty=qty,
                unit_price=inv.material.ref_price,
                amount=(qty * inv.material.ref_price).quantize(Decimal("0.01")),
            )
        )
        db.add(draft_out)


def verify(db) -> list[str]:
    """账实一致性校验：库存数量必须等于该材料该仓库流水累计值。"""
    problems = []
    ledgers = db.execute(
        select(StockLedger.material_id, StockLedger.warehouse_id, func.sum(StockLedger.qty_change))
        .group_by(StockLedger.material_id, StockLedger.warehouse_id)
    ).all()
    ledger_map = {(m, w): Decimal(str(s or 0)) for m, w, s in ledgers}
    for inv in db.execute(select(Inventory)).scalars():
        expected = ledger_map.pop((inv.material_id, inv.warehouse_id), Decimal("0"))
        if Decimal(str(inv.qty)) != expected.quantize(Decimal("0.01")):
            problems.append(f"库存与流水不符：材料 {inv.material_id} 仓库 {inv.warehouse_id} 库存 {inv.qty} ≠ 流水 {expected}")
    for (m, w), rest in ledger_map.items():
        if rest != 0:
            problems.append(f"存在无库存记录的流水：材料 {m} 仓库 {w} 累计 {rest}")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="清空后重建")
    args = parser.parse_args()

    if args.reset:
        reset_schema()
        print("已清空并重建表结构")
    else:
        ensure_schema()

    with SessionLocal() as db:
        if not args.reset and db.execute(select(func.count()).select_from(Material)).scalar():
            print("检测到已有数据，跳过灌数。需要重建请加 --reset")
            return

        seed_dicts(db)
        seed_code_rules(db)
        db.flush()
        warehouses = seed_warehouses(db)
        materials = seed_materials(db)
        projects = seed_projects(db)
        seed_project_plans(db, projects, materials)
        seed_user(db)
        db.flush()
        seed_orders(db, warehouses, materials, projects)
        db.commit()

        problems = verify(db)
        counts = {
            "仓库": db.execute(select(func.count()).select_from(Warehouse)).scalar(),
            "材料": db.execute(select(func.count()).select_from(Material)).scalar(),
            "项目": db.execute(select(func.count()).select_from(Project)).scalar(),
            "入库单": db.execute(select(func.count()).select_from(InboundOrder)).scalar(),
            "出库单": db.execute(select(func.count()).select_from(OutboundOrder)).scalar(),
            "移库单": db.execute(select(func.count()).select_from(TransferOrder)).scalar(),
            "盘点单": db.execute(select(func.count()).select_from(Stocktake)).scalar(),
            "库存行": db.execute(select(func.count()).select_from(Inventory)).scalar(),
            "流水行": db.execute(select(func.count()).select_from(StockLedger)).scalar(),
        }
        print("=== 灌数完成 ===")
        for k, v in counts.items():
            print(f"  {k}: {v}")
        if problems:
            print("=== 一致性问题 ===")
            for p in problems[:10]:
                print("  " + p)
        else:
            print("=== 账实校验通过：库存数量与流水累计完全一致 ===")


if __name__ == "__main__":
    main()
