from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Inventory, Material, StockLedger, Warehouse
from ...schemas import InventoryOut, InventorySummary, LedgerOut, Page, StockAlertOut
from ..deps import PageParams, get_current_user, page_params
from ..errors import ApiError
from ..order_utils import day_range, q2

router = APIRouter(prefix="/inventory", tags=["库存管理"])

BIZ_LABEL = {
    "IN": "入库",
    "OUT": "出库",
    "TRANSFER_OUT": "移出",
    "TRANSFER_IN": "移入",
    "ADJUST": "盘点调整",
}


def _inventory_conds(keyword, warehouse_id, category_code, only_low, low_ids: set[int] | None = None):
    conds = []
    if keyword:
        like = f"%{keyword}%"
        conds.append(or_(Material.code.like(like), Material.name.like(like), Material.spec.like(like)))
    if warehouse_id:
        conds.append(Inventory.warehouse_id == warehouse_id)
    if category_code:
        conds.append(Material.category_code == category_code)
    if only_low:
        # 低库存按材料合计判定，这里筛的是"该材料整材料偏低"的行
        conds.append(Inventory.material_id.in_(list(low_ids or {-1})))
    return conds


def _low_material_ids(db: Session) -> set[int]:
    """安全库存挂在材料上，因此判定口径是「该材料全系统合计」是否低于安全库存。

    若按「材料 × 仓库」逐行判断，同一材料在多个仓库会被重复计入预警，
    且隐含"每个仓库都要备满整份安全库存"的错误假设。
    """
    rows = db.execute(
        select(Material.id, Material.safety_stock, func.coalesce(func.sum(Inventory.qty), 0))
        .join(Inventory, Inventory.material_id == Material.id, isouter=True)
        .where(Material.safety_stock > 0)
        .group_by(Material.id, Material.safety_stock)
    ).all()
    return {mid for mid, safety, total in rows if q2(total) < q2(safety)}


def _row(inv: Inventory, material: Material, warehouse: Warehouse, low_ids: set[int] | None = None) -> dict:
    qty = q2(inv.qty)
    low = material.id in (low_ids or set())
    return {
        "material_id": material.id,
        "material_code": material.code,
        "material_name": material.name,
        "spec": material.spec,
        "unit": material.unit,
        "category_code": material.category_code,
        "warehouse_id": warehouse.id,
        "warehouse_name": warehouse.name,
        "qty": float(qty),
        "safety_stock": float(q2(material.safety_stock)),
        "amount": float(q2(qty * q2(material.ref_price))),
        "is_low": low,
    }


@router.get("", response_model=Page[InventoryOut], summary="库存查询（材料 × 仓库）")
def list_inventory(
    keyword: str | None = None,
    warehouse_id: int | None = None,
    category_code: str | None = None,
    only_low: bool = False,
    include_zero: bool = False,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    low_ids = _low_material_ids(db)
    conds = _inventory_conds(keyword, warehouse_id, category_code, only_low, low_ids)
    if not include_zero:
        conds.append(Inventory.qty != 0)

    total = db.execute(
        select(func.count()).select_from(Inventory)
        .join(Material, Material.id == Inventory.material_id)
        .where(*conds)
    ).scalar() or 0

    rows = db.execute(
        select(Inventory, Material, Warehouse)
        .join(Material, Material.id == Inventory.material_id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .where(*conds)
        .order_by(Material.code, Warehouse.id)
        .offset(params.offset)
        .limit(params.page_size)
    ).all()

    return {
        "items": [_row(inv, m, w, low_ids) for inv, m, w in rows],
        "total": total,
        "page": params.page,
        "page_size": params.page_size,
    }


@router.get("/summary", response_model=InventorySummary, summary="当前筛选条件下的合计")
def inventory_summary(
    keyword: str | None = None,
    warehouse_id: int | None = None,
    category_code: str | None = None,
    only_low: bool = False,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    conds = _inventory_conds(keyword, warehouse_id, category_code, only_low, _low_material_ids(db))
    rows = db.execute(
        select(Inventory.qty, Material.ref_price)
        .join(Material, Material.id == Inventory.material_id)
        .where(*conds)
    ).all()
    total_qty = sum((q2(q) for q, _ in rows), Decimal("0.00"))
    total_amount = sum((q2(q) * q2(p) for q, p in rows), Decimal("0.00"))
    return {"total_qty": float(total_qty), "total_amount": float(q2(total_amount)), "row_count": len(rows)}


@router.get("/ledger", response_model=Page[LedgerOut], summary="库存流水追溯")
def list_ledger(
    material_id: int | None = None,
    warehouse_id: int | None = None,
    biz_type: str | None = None,
    biz_no: str | None = None,
    start: date | None = None,
    end: date | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    conds = []
    if material_id:
        conds.append(StockLedger.material_id == material_id)
    if warehouse_id:
        conds.append(StockLedger.warehouse_id == warehouse_id)
    if biz_type:
        conds.append(StockLedger.biz_type == biz_type)
    if biz_no:
        conds.append(StockLedger.biz_no == biz_no)
    begin, finish = day_range(start, end)
    if begin:
        conds.append(StockLedger.created_at >= begin)
    if finish:
        conds.append(StockLedger.created_at <= finish)

    total = db.execute(select(func.count()).select_from(StockLedger).where(*conds)).scalar() or 0
    rows = db.execute(
        select(StockLedger, Material, Warehouse)
        .join(Material, Material.id == StockLedger.material_id)
        .join(Warehouse, Warehouse.id == StockLedger.warehouse_id)
        .where(*conds)
        .order_by(StockLedger.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).all()

    items = [
        {
            "id": ledger.id,
            "created_at": ledger.created_at,
            "material_id": m.id,
            "material_code": m.code,
            "material_name": m.name,
            "spec": m.spec,
            "unit": m.unit,
            "warehouse_id": w.id,
            "warehouse_name": w.name,
            "biz_type": ledger.biz_type,
            "biz_no": ledger.biz_no,
            "qty_change": float(q2(ledger.qty_change)),
            "qty_after": float(q2(ledger.qty_after)),
            "operator": ledger.operator,
            "remark": ledger.remark,
        }
        for ledger, m, w in rows
    ]
    return {"items": items, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/alerts", response_model=list[StockAlertOut], summary="低于安全库存的材料")
def stock_alerts(
    limit: int = 50,
    warehouse_id: int | None = None,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    """按材料合计库存与安全库存比较，一个材料只出现一次，按缺口从大到小排。

    传 warehouse_id 时只看该仓的库存量，用于"这个库该补什么料"的场景。
    """
    stmt = (
        select(
            Material.id,
            Material.code,
            Material.name,
            Material.spec,
            Material.unit,
            Material.category_code,
            Material.safety_stock,
            func.coalesce(func.sum(Inventory.qty), 0),
        )
        .join(
            Inventory,
            and_(
                Inventory.material_id == Material.id,
                Inventory.warehouse_id == warehouse_id if warehouse_id else True,
            ),
            isouter=True,
        )
        .where(Material.safety_stock > 0, Material.status == 1)
        .group_by(
            Material.id, Material.code, Material.name, Material.spec,
            Material.unit, Material.category_code, Material.safety_stock,
        )
    )

    rows = db.execute(stmt).all()
    alerts = []
    for mid, code, name, spec, unit, category, safety, total in rows:
        qty = q2(total)
        safety = q2(safety)
        if qty >= safety:
            continue
        alerts.append(
            {
                "material_id": mid,
                "material_code": code,
                "material_name": name,
                "spec": spec,
                "unit": unit,
                "category_code": category,
                "qty": float(qty),
                "safety_stock": float(safety),
                "gap": float(q2(safety - qty)),
            }
        )
    alerts.sort(key=lambda x: x["gap"], reverse=True)
    return alerts[: min(max(limit, 1), 200)]


@router.get("/by-warehouse", summary="按仓库汇总库存分布（驾驶舱用）")
def by_warehouse(db: Session = Depends(get_db), _=Depends(get_current_user)):
    rows = db.execute(
        select(Warehouse.id, Warehouse.name, func.coalesce(func.sum(Inventory.qty), 0), func.count(Inventory.id))
        .join(Inventory, Inventory.warehouse_id == Warehouse.id, isouter=True)
        .group_by(Warehouse.id, Warehouse.name)
        .order_by(Warehouse.id)
    ).all()
    return [{"warehouse_id": i, "warehouse_name": n, "qty": float(q2(q)), "rows": c} for i, n, q, c in rows]


@router.get("/by-category", summary="按材料类别汇总（驾驶舱用）")
def by_category(db: Session = Depends(get_db), _=Depends(get_current_user)):
    rows = db.execute(
        select(
            Material.category_code,
            func.coalesce(func.sum(Inventory.qty), 0),
            func.coalesce(func.sum(Inventory.qty * Material.ref_price), 0),
        )
        .join(Inventory, Inventory.material_id == Material.id, isouter=True)
        .group_by(Material.category_code)
        .order_by(Material.category_code)
    ).all()
    return [
        {"category_code": code, "qty": float(q2(q)), "amount": float(q2(amount))} for code, q, amount in rows
    ]


@router.get("/{material_id}/by-warehouse", response_model=list[InventoryOut], summary="某材料在各仓库的分布")
def material_balance(material_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    if db.get(Material, material_id) is None:
        raise ApiError("材料不存在", code=40421, status_code=404)
    rows = db.execute(
        select(Inventory, Material, Warehouse)
        .join(Material, Material.id == Inventory.material_id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .where(Inventory.material_id == material_id)
        .order_by(Warehouse.id)
    ).all()
    low_ids = _low_material_ids(db)
    return [_row(inv, m, w, low_ids) for inv, m, w in rows]
