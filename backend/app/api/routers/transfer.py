from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import TransferItem, TransferOrder, Warehouse
from ...models.base import DRAFT
from ...schemas import Page, TransferIn, TransferOut
from ...services.code_rule import next_no
from ...services.stock import StockError, confirm_transfer, recall_order, void_order
from ..deps import PageParams, get_current_user, operator_name, page_params
from ..errors import ApiError
from ..order_utils import build_items, day_range, ensure_can_recall
from ..paging import paginate

router = APIRouter(prefix="/transfers", tags=["移库管理"])


def _get(db: Session, order_id: int) -> TransferOrder:
    order = db.get(TransferOrder, order_id)
    if order is None:
        raise ApiError("移库单不存在", code=40461, status_code=404)
    return order


def _check_warehouses(db: Session, from_id: int, to_id: int) -> None:
    if from_id == to_id:
        raise ApiError("移出仓库与移入仓库不能相同", code=40071)
    for wid in (from_id, to_id):
        wh = db.get(Warehouse, wid)
        if wh is None:
            raise ApiError(f"仓库 {wid} 不存在", code=40411, status_code=404)
        if wh.status != 1:
            raise ApiError(f"仓库「{wh.name}」已停用，不能作为移库对象", code=40072)


@router.get("", response_model=Page[TransferOut], summary="移库单列表")
def list_transfers(
    keyword: str | None = None,
    from_warehouse_id: int | None = None,
    to_warehouse_id: int | None = None,
    status: str | None = None,
    start: date | None = None,
    end: date | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(TransferOrder).order_by(TransferOrder.id.desc())
    conds = []
    if keyword:
        conds.append(TransferOrder.order_no.like(f"%{keyword}%"))
    if from_warehouse_id:
        conds.append(TransferOrder.from_warehouse_id == from_warehouse_id)
    if to_warehouse_id:
        conds.append(TransferOrder.to_warehouse_id == to_warehouse_id)
    if status:
        conds.append(TransferOrder.status == status)
    begin, finish = day_range(start, end)
    if begin:
        conds.append(TransferOrder.created_at >= begin)
    if finish:
        conds.append(TransferOrder.created_at <= finish)
    rows, total = paginate(db, stmt, TransferOrder, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/{order_id}", response_model=TransferOut, summary="移库单详情")
def get_transfer(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    return _get(db, order_id)


@router.post("", response_model=TransferOut, status_code=201, summary="新建移库单")
def create_transfer(payload: TransferIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _check_warehouses(db, payload.from_warehouse_id, payload.to_warehouse_id)

    order = TransferOrder(
        order_no=next_no(db, "transfer"),
        from_warehouse_id=payload.from_warehouse_id,
        to_warehouse_id=payload.to_warehouse_id,
        reason=payload.reason,
        remark=payload.remark,
        created_by=operator_name(user),
    )
    for data in build_items(db, payload.items):
        order.items.append(TransferItem(**data))

    db.add(order)
    db.flush()
    if payload.confirm:
        try:
            confirm_transfer(db, order, operator=operator_name(user))
        except StockError:
            db.rollback()
            raise
    db.commit()
    db.refresh(order)
    return order


@router.put("/{order_id}", response_model=TransferOut, summary="修改移库单（仅草稿）")
def update_transfer(
    order_id: int, payload: TransferIn, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的单据可以修改", code=40055)
    _check_warehouses(db, payload.from_warehouse_id, payload.to_warehouse_id)

    order.from_warehouse_id = payload.from_warehouse_id
    order.to_warehouse_id = payload.to_warehouse_id
    order.reason = payload.reason
    order.remark = payload.remark
    order.items.clear()
    db.flush()
    for data in build_items(db, payload.items):
        order.items.append(TransferItem(**data))

    if payload.confirm:
        try:
            confirm_transfer(db, order, operator=operator_name(user))
        except StockError:
            db.rollback()
            raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/confirm", response_model=TransferOut, summary="确认移库（双向同事务）")
def confirm(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    order = _get(db, order_id)
    try:
        confirm_transfer(db, order, operator=operator_name(user))
    except StockError:
        db.rollback()
        raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/void", response_model=TransferOut, summary="作废移库单（两侧同时冲回）")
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


@router.post("/{order_id}/recall", response_model=TransferOut, summary="撤回已确认移库单（两侧同时冲回后回到草稿）")
def recall(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """移库撤回要先确认移入仓的货还在，否则两侧对冲会把库存冲成负数。"""
    order = _get(db, order_id)
    ensure_can_recall(order, user)
    try:
        recall_order(db, order, operator=operator_name(user))
    except StockError:
        db.rollback()
        raise
    db.commit()
    db.refresh(order)
    return order


@router.delete("/{order_id}", summary="删除草稿移库单")
def delete_transfer(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的单据可以删除", code=40056)
    db.delete(order)
    db.commit()
    return {"deleted": order_id}
