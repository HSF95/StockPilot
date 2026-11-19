from datetime import date, datetime, time
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Material, OutboundItem, OutboundOrder, Project, ProjectMaterial, StockLedger, Warehouse
from ...models.base import BIZ_ADJUST, BIZ_IN, BIZ_OUT, BIZ_TRANSFER_IN, BIZ_TRANSFER_OUT, CONFIRMED
from ...schemas import ConsumptionRow, ProjectUsageRow, ReceiptIssueRow
from ..deps import get_current_user
from ..errors import ApiError
from ..order_utils import q2

router = APIRouter(prefix="/stats", tags=["统计报表"])


def _default_range(start: date | None, end: date | None) -> tuple[datetime, datetime]:
    """不传期间时默认统计本月 1 日至今天。"""
    today = date.today()
    end = end or today
    start = start or end.replace(day=1)
    if start > end:
        raise ApiError("开始日期不能晚于结束日期", code=40091)
    return datetime.combine(start, time.min), datetime.combine(end, time.max)


@router.get("/receipt-issue", response_model=list[ReceiptIssueRow], summary="收发存汇总")
def receipt_issue(
    start: date | None = None,
    end: date | None = None,
    warehouse_id: int | None = None,
    category_code: str | None = None,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    """期初 + 入库 − 出库 ± 调整 = 期末；移出、移入单列，不计入消耗。

    期初用「期间之前所有流水累计」直接推导，不依赖上期报表，避免报表断档后对不上。
    """
    begin, finish = _default_range(start, end)

    def agg(extra_conds):
        stmt = (
            select(StockLedger.material_id, StockLedger.biz_type, func.sum(StockLedger.qty_change))
            .where(*extra_conds)
            .group_by(StockLedger.material_id, StockLedger.biz_type)
        )
        if warehouse_id:
            stmt = stmt.where(StockLedger.warehouse_id == warehouse_id)
        return db.execute(stmt).all()

    opening_map: dict[int, Decimal] = {}
    for material_id, _, total in agg([StockLedger.created_at < begin]):
        opening_map[material_id] = q2(total or 0)

    period_map: dict[int, dict[str, Decimal]] = {}
    for material_id, biz_type, total in agg([StockLedger.created_at >= begin, StockLedger.created_at <= finish]):
        period_map.setdefault(material_id, {})[biz_type] = q2(total or 0)

    materials = db.execute(select(Material).order_by(Material.code)).scalars().all()
    rows: list[dict] = []
    for m in materials:
        if category_code and m.category_code != category_code:
            continue
        opening = opening_map.get(m.id, Decimal("0.00"))
        bucket = period_map.get(m.id, {})
        in_qty = bucket.get(BIZ_IN, Decimal("0.00"))
        out_qty = -bucket.get(BIZ_OUT, Decimal("0.00"))
        t_out = -bucket.get(BIZ_TRANSFER_OUT, Decimal("0.00"))
        t_in = bucket.get(BIZ_TRANSFER_IN, Decimal("0.00"))
        adjust = bucket.get(BIZ_ADJUST, Decimal("0.00"))
        closing = q2(opening + in_qty - out_qty + adjust)

        # 期间内毫无变动的材料不占报表行，除非有期初结存
        if not any([in_qty, out_qty, t_out, t_in, adjust, opening]):
            continue

        rows.append(
            {
                "material_id": m.id,
                "material_code": m.code,
                "material_name": m.name,
                "spec": m.spec,
                "unit": m.unit,
                "opening": float(opening),
                "in_qty": float(in_qty),
                "out_qty": float(out_qty),
                "transfer_out": float(t_out),
                "transfer_in": float(t_in),
                "adjust_qty": float(adjust),
                "closing": float(closing),
            }
        )
    return rows


@router.get("/consumption", response_model=list[ConsumptionRow], summary="材料消耗排行")
def consumption(
    start: date | None = None,
    end: date | None = None,
    project_id: int | None = None,
    warehouse_id: int | None = None,
    limit: int = 20,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    """按已确认出库单统计，金额取单据行金额，不按参考价重算。"""
    begin, finish = _default_range(start, end)
    conds = [
        OutboundOrder.status == CONFIRMED,
        OutboundOrder.confirmed_at >= begin,
        OutboundOrder.confirmed_at <= finish,
    ]
    if project_id:
        conds.append(OutboundOrder.project_id == project_id)
    if warehouse_id:
        conds.append(OutboundOrder.warehouse_id == warehouse_id)

    rows = db.execute(
        select(
            Material.id,
            Material.code,
            Material.name,
            Material.spec,
            Material.unit,
            func.sum(OutboundItem.qty),
            func.sum(OutboundItem.amount),
        )
        .join(OutboundItem, OutboundItem.material_id == Material.id)
        .join(OutboundOrder, OutboundOrder.id == OutboundItem.order_id)
        .where(*conds)
        .group_by(Material.id, Material.code, Material.name, Material.spec, Material.unit)
        .order_by(func.sum(OutboundItem.amount).desc())
        .limit(min(max(limit, 1), 100))
    ).all()

    return [
        {
            "material_id": mid,
            "material_code": code,
            "material_name": name,
            "spec": spec,
            "unit": unit,
            "qty": float(q2(qty)),
            "amount": float(q2(amount)),
        }
        for mid, code, name, spec, unit, qty, amount in rows
    ]


@router.get("/project-usage", response_model=list[ProjectUsageRow], summary="项目用料分析")
def project_usage(db: Session = Depends(get_db), _=Depends(get_current_user)):
    """计划量取项目材料清单，实际消耗取已确认出库单，二者口径不同但可对照。"""
    plan_rows = db.execute(
        select(
            ProjectMaterial.project_id,
            func.count(ProjectMaterial.id),
            func.coalesce(func.sum(ProjectMaterial.plan_qty), 0),
        ).group_by(ProjectMaterial.project_id)
    ).all()
    plan_map = {pid: (kinds, q2(plan)) for pid, kinds, plan in plan_rows}

    used_rows = db.execute(
        select(
            OutboundOrder.project_id,
            func.coalesce(func.sum(OutboundItem.qty), 0),
            func.coalesce(func.sum(OutboundItem.amount), 0),
        )
        .join(OutboundItem, OutboundItem.order_id == OutboundOrder.id)
        .where(OutboundOrder.status == CONFIRMED, OutboundOrder.project_id.is_not(None))
        .group_by(OutboundOrder.project_id)
    ).all()
    used_map = {pid: (q2(qty), q2(amount)) for pid, qty, amount in used_rows}

    projects = db.execute(select(Project).order_by(Project.id)).scalars().all()
    result = []
    for p in projects:
        kinds, plan = plan_map.get(p.id, (0, Decimal("0.00")))
        used_qty, used_amount = used_map.get(p.id, (Decimal("0.00"), Decimal("0.00")))
        progress = float((used_qty / plan * 100).quantize(Decimal("0.01"))) if plan > 0 else 0.0
        result.append(
            {
                "project_id": p.id,
                "project_code": p.code,
                "project_name": p.name,
                "material_kinds": kinds,
                "used_qty": float(used_qty),
                "used_amount": float(used_amount),
                "plan_qty": float(plan),
                "progress": progress,
            }
        )
    return result


@router.get("/material-trend", summary="近 N 天某材料的出入库趋势")
def material_trend(
    material_id: int,
    days: int = 7,
    warehouse_id: int | None = None,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    if db.get(Material, material_id) is None:
        raise ApiError("材料不存在", code=40421, status_code=404)
    days = min(max(days, 1), 90)

    conds = [StockLedger.material_id == material_id]
    if warehouse_id:
        conds.append(StockLedger.warehouse_id == warehouse_id)
    rows = db.execute(
        select(
            func.date(StockLedger.created_at),
            StockLedger.biz_type,
            func.sum(StockLedger.qty_change),
        )
        .where(*conds)
        .group_by(func.date(StockLedger.created_at), StockLedger.biz_type)
        .order_by(func.date(StockLedger.created_at))
    ).all()

    pivot: dict[str, dict[str, Decimal]] = {}
    for day, biz_type, total in rows:
        bucket = pivot.setdefault(str(day), {})
        bucket[biz_type] = q2(total or 0)
    return [
        {
            "date": day,
            "in_qty": float(bucket.get(BIZ_IN, Decimal("0")) + bucket.get(BIZ_TRANSFER_IN, Decimal("0"))),
            "out_qty": float(-(bucket.get(BIZ_OUT, Decimal("0")) + bucket.get(BIZ_TRANSFER_OUT, Decimal("0")))),
        }
        for day, bucket in sorted(pivot.items())[-days:]
    ]
