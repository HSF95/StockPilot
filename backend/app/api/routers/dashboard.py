"""驾驶舱聚合接口。

口径约定：
- 全库金额、仓库分布、类别分布一律用**金额**（qty × 参考单价），不用数量。
  不同材料的计量单位不同（吨 / 块 / 米），数量相加没有业务意义。
- 出入库金额取单据行的 `amount`（已确认单据），不是按当前参考价反算，
  历史单据金额不会因调价而变化。
- 趋势与今日指标按 `confirmed_at` 归期，草稿单不计入。
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import (
    InboundItem,
    InboundOrder,
    Inventory,
    Material,
    OutboundItem,
    OutboundOrder,
    Project,
    Stocktake,
    TransferOrder,
    Warehouse,
)
from ...models.base import CONFIRMED, DRAFT
from ..deps import get_current_user
from ..order_utils import q2

router = APIRouter(prefix="/dashboard", tags=["驾驶舱"])


def _amount_between(db: Session, model, item_model, start: datetime, end: datetime) -> Decimal:
    """某类单据在时间区间内的金额合计，取自已确认单据的明细行。"""
    total = db.execute(
        select(func.coalesce(func.sum(item_model.amount), 0))
        .join(model, model.id == item_model.order_id)
        .where(model.status == CONFIRMED, model.confirmed_at >= start, model.confirmed_at <= end)
    ).scalar()
    return q2(total or 0)


@router.get("/overview", summary="驾驶舱总览：指标条 + 分布 + 趋势 + 待办")
def overview(db: Session = Depends(get_db), _=Depends(get_current_user)):
    today = date.today()
    day_begin = datetime.combine(today, time.min)
    day_end = datetime.combine(today, time.max)

    # ---- 指标条
    material_count = db.execute(
        select(func.count()).select_from(Material).where(Material.status == 1)
    ).scalar() or 0
    warehouse_count = db.execute(
        select(func.count()).select_from(Warehouse).where(Warehouse.status == 1)
    ).scalar() or 0
    project_count = db.execute(
        select(func.count()).select_from(Project).where(Project.status == 1)
    ).scalar() or 0

    total_amount = db.execute(
        select(func.coalesce(func.sum(Inventory.qty * Material.ref_price), 0)).join(
            Material, Material.id == Inventory.material_id
        )
    ).scalar()

    today_in_amount = _amount_between(db, InboundOrder, InboundItem, day_begin, day_end)
    today_out_amount = _amount_between(db, OutboundOrder, OutboundItem, day_begin, day_end)

    today_in_orders = db.execute(
        select(func.count()).select_from(InboundOrder).where(
            InboundOrder.status == CONFIRMED, InboundOrder.confirmed_at >= day_begin
        )
    ).scalar() or 0
    today_out_orders = db.execute(
        select(func.count()).select_from(OutboundOrder).where(
            OutboundOrder.status == CONFIRMED, OutboundOrder.confirmed_at >= day_begin
        )
    ).scalar() or 0
    today_transfer_orders = db.execute(
        select(func.count()).select_from(TransferOrder).where(
            TransferOrder.status == CONFIRMED, TransferOrder.confirmed_at >= day_begin
        )
    ).scalar() or 0

    # ---- 待办：草稿态单据
    pending = {
        "inbound": db.execute(
            select(func.count()).select_from(InboundOrder).where(InboundOrder.status == DRAFT)
        ).scalar() or 0,
        "outbound": db.execute(
            select(func.count()).select_from(OutboundOrder).where(OutboundOrder.status == DRAFT)
        ).scalar() or 0,
        "transfer": db.execute(
            select(func.count()).select_from(TransferOrder).where(TransferOrder.status == DRAFT)
        ).scalar() or 0,
        "stocktake": db.execute(
            select(func.count()).select_from(Stocktake).where(Stocktake.status == DRAFT)
        ).scalar() or 0,
    }

    # ---- 低库存：按材料合计判定（安全库存挂在材料上，不在仓库上）
    low_rows = db.execute(
        select(Material.safety_stock, func.coalesce(func.sum(Inventory.qty), 0))
        .join(Inventory, Inventory.material_id == Material.id, isouter=True)
        .where(Material.safety_stock > 0, Material.status == 1)
        .group_by(Material.id, Material.safety_stock)
    ).all()
    low_stock = len([1 for safety, total in low_rows if q2(total) < q2(safety)])

    # ---- 仓库分布（金额）
    wh_rows = db.execute(
        select(
            Warehouse.name,
            func.coalesce(func.sum(Inventory.qty * Material.ref_price), 0),
            func.count(func.distinct(Inventory.material_id)),
        )
        .join(Inventory, Inventory.warehouse_id == Warehouse.id, isouter=True)
        .join(Material, Material.id == Inventory.material_id, isouter=True)
        .group_by(Warehouse.id, Warehouse.name)
        .order_by(Warehouse.id)
    ).all()
    warehouse_dist = [
        {"name": name, "amount": float(q2(amount)), "material_count": kinds} for name, amount, kinds in wh_rows
    ]

    # ---- 类别分布（金额）
    cat_rows = db.execute(
        select(Material.category_code, func.coalesce(func.sum(Inventory.qty * Material.ref_price), 0))
        .join(Inventory, Inventory.material_id == Material.id, isouter=True)
        .group_by(Material.category_code)
        .order_by(Material.category_code)
    ).all()
    category_dist = [{"category_code": code, "amount": float(q2(amount))} for code, amount in cat_rows]

    # ---- 近 7 日趋势（金额）
    trend = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        b = datetime.combine(d, time.min)
        e = datetime.combine(d, time.max)
        trend.append(
            {
                "date": d.isoformat(),
                "in_amount": float(_amount_between(db, InboundOrder, InboundItem, b, e)),
                "out_amount": float(_amount_between(db, OutboundOrder, OutboundItem, b, e)),
            }
        )

    # ---- 最近单据（四类混排，取最新 10 条）
    recent = []
    for model, kind, label in (
        (InboundOrder, "inbound", "入库"),
        (OutboundOrder, "outbound", "出库"),
        (TransferOrder, "transfer", "移库"),
        (Stocktake, "stocktake", "盘点"),
    ):
        rows = db.execute(select(model).order_by(model.id.desc()).limit(10)).scalars().all()
        for order in rows:
            recent.append(
                {
                    "type": kind,
                    "type_label": label,
                    "id": order.id,
                    "order_no": order.order_no,
                    "warehouse_name": getattr(order, "warehouse_name", "") or getattr(order, "from_warehouse_name", ""),
                    "status": order.status,
                    "created_at": order.created_at.isoformat(sep=" ", timespec="minutes"),
                    "created_by": order.created_by,
                }
            )
    recent.sort(key=lambda x: x["created_at"], reverse=True)

    return {
        "metrics": {
            "material_count": material_count,
            "warehouse_count": warehouse_count,
            "project_count": project_count,
            "total_amount": float(q2(total_amount or 0)),
            "today_in_amount": float(today_in_amount),
            "today_out_amount": float(today_out_amount),
            "today_orders": {
                "inbound": today_in_orders,
                "outbound": today_out_orders,
                "transfer": today_transfer_orders,
            },
            "pending": pending,
            "pending_total": sum(pending.values()),
            "low_stock_count": low_stock,
        },
        "warehouse_dist": warehouse_dist,
        "category_dist": category_dist,
        "trend": trend,
        "recent_orders": recent[:10],
        "generated_at": datetime.now().isoformat(sep=" ", timespec="seconds"),
    }
