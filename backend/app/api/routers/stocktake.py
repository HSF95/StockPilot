from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Inventory, Stocktake, StocktakeItem, Warehouse
from ...models.base import DRAFT, to_qty
from ...schemas import Page, StocktakeIn, StocktakeItemUpdate, StocktakeOut
from ...services.code_rule import next_no
from ...services.stock import StockError, StockService, confirm_stocktake, void_order
from ..deps import PageParams, get_current_user, operator_name, page_params
from ..errors import ApiError
from ..order_utils import day_range
from ..paging import paginate

router = APIRouter(prefix="/stocktakes", tags=["盘点管理"])


def _get(db: Session, order_id: int) -> Stocktake:
    order = db.get(Stocktake, order_id)
    if order is None:
        raise ApiError("盘点单不存在", code=40471, status_code=404)
    return order


@router.get("", response_model=Page[StocktakeOut], summary="盘点单列表")
def list_stocktakes(
    keyword: str | None = None,
    warehouse_id: int | None = None,
    status: str | None = None,
    start: date | None = None,
    end: date | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(Stocktake).order_by(Stocktake.id.desc())
    conds = []
    if keyword:
        conds.append(Stocktake.order_no.like(f"%{keyword}%"))
    if warehouse_id:
        conds.append(Stocktake.warehouse_id == warehouse_id)
    if status:
        conds.append(Stocktake.status == status)
    begin, finish = day_range(start, end)
    if begin:
        conds.append(Stocktake.created_at >= begin)
    if finish:
        conds.append(Stocktake.created_at <= finish)
    rows, total = paginate(db, stmt, Stocktake, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/{order_id}", response_model=StocktakeOut, summary="盘点单详情")
def get_stocktake(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    return _get(db, order_id)


@router.post("", response_model=StocktakeOut, status_code=201, summary="发起盘点（冻结账面快照）")
def create_stocktake(payload: StocktakeIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if db.get(Warehouse, payload.warehouse_id) is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)

    stmt = select(Inventory).where(Inventory.warehouse_id == payload.warehouse_id)
    if payload.material_ids:
        stmt = stmt.where(Inventory.material_id.in_(payload.material_ids))
    else:
        stmt = stmt.where(Inventory.qty > 0)
    inventories = db.execute(stmt).scalars().all()
    if not inventories:
        raise ApiError("该仓库没有可盘点的库存，请先入库或指定材料", code=40081)

    order = Stocktake(
        order_no=next_no(db, "stocktake"),
        warehouse_id=payload.warehouse_id,
        remark=payload.remark,
        created_by=operator_name(user),
    )
    for inv in inventories:
        book = to_qty(inv.qty)
        order.items.append(
            StocktakeItem(material_id=inv.material_id, book_qty=book, actual_qty=book, diff_qty=Decimal("0.00"))
        )

    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.put("/{order_id}/items", response_model=StocktakeOut, summary="录入实盘数")
def update_items(
    order_id: int, payload: StocktakeItemUpdate, db: Session = Depends(get_db), _=Depends(get_current_user)
):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的盘点单可以录入实盘数", code=40082)

    index = {item.material_id: item for item in order.items}
    for entry in payload.items:
        item = index.get(entry.material_id)
        if item is None:
            raise ApiError(f"材料 {entry.material_id} 不在本次盘点范围内", code=40083)
        actual = to_qty(entry.actual_qty)
        if actual < 0:
            raise ApiError("实盘数不能为负数", code=40084)
        item.actual_qty = actual
        item.diff_qty = to_qty(actual - to_qty(item.book_qty))

    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/confirm", response_model=StocktakeOut, summary="确认盘点（按差异调整库存）")
def confirm(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    order = _get(db, order_id)
    # 确认前再取一次实时账面数，仅用于提示：差异仍以发起时的快照为准
    for item in order.items:
        current = StockService.balance(db, item.material_id, order.warehouse_id)
        item.diff_qty = to_qty(to_qty(item.actual_qty) - to_qty(item.book_qty))
        item.remark = "" if current == to_qty(item.book_qty) else f"账面已变为 {current}，仍按快照调整"
    try:
        confirm_stocktake(db, order, operator=operator_name(user))
    except StockError:
        db.rollback()
        raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/void", response_model=StocktakeOut, summary="作废盘点单（回退调整）")
def void(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    order = _get(db, order_id)
    try:
        void_order(db, order, operator=operator_name(user))
    except StockError:
        db.rollback()
        raise
    db.commit()
    db.refresh(order)
    return order


@router.delete("/{order_id}", summary="删除草稿盘点单")
def delete_stocktake(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的盘点单可以删除", code=40085)
    db.delete(order)
    db.commit()
    return {"deleted": order_id}
