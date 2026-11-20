from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import InboundItem, InboundOrder, Warehouse
from ...models.base import DRAFT, to_qty
from ...schemas import InboundIn, InboundOut, Page
from ...services.code_rule import next_no
from ...services.stock import StockError, confirm_inbound, recall_order, void_order
from ..deps import PageParams, get_current_user, operator_name, page_params
from ..errors import ApiError
from ..order_utils import build_items, day_range, ensure_can_recall
from ..paging import paginate

router = APIRouter(prefix="/inbounds", tags=["入库管理"])


def _get(db: Session, order_id: int) -> InboundOrder:
    order = db.get(InboundOrder, order_id)
    if order is None:
        raise ApiError("入库单不存在", code=40441, status_code=404)
    return order


@router.get("", response_model=Page[InboundOut], summary="入库单列表")
def list_inbounds(
    keyword: str | None = None,
    warehouse_id: int | None = None,
    status: str | None = None,
    in_type: str | None = None,
    start: date | None = None,
    end: date | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(InboundOrder).order_by(InboundOrder.id.desc())
    conds = []
    if keyword:
        like = f"%{keyword}%"
        conds.append(or_(InboundOrder.order_no.like(like), InboundOrder.supplier.like(like)))
    if warehouse_id:
        conds.append(InboundOrder.warehouse_id == warehouse_id)
    if status:
        conds.append(InboundOrder.status == status)
    if in_type:
        conds.append(InboundOrder.in_type == in_type)
    begin, finish = day_range(start, end)
    if begin:
        conds.append(InboundOrder.created_at >= begin)
    if finish:
        conds.append(InboundOrder.created_at <= finish)
    rows, total = paginate(db, stmt, InboundOrder, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/{order_id}", response_model=InboundOut, summary="入库单详情")
def get_inbound(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    return _get(db, order_id)


@router.post("", response_model=InboundOut, status_code=201, summary="新建入库单")
def create_inbound(payload: InboundIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if db.get(Warehouse, payload.warehouse_id) is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)

    order = InboundOrder(
        order_no=next_no(db, "inbound"),
        warehouse_id=payload.warehouse_id,
        in_type=payload.in_type,
        supplier=payload.supplier,
        remark=payload.remark,
        created_by=operator_name(user),
    )
    for data in build_items(db, payload.items):
        order.items.append(InboundItem(**data))

    db.add(order)
    db.flush()
    if payload.confirm:
        try:
            confirm_inbound(db, order, operator=operator_name(user))
        except StockError:
            db.rollback()
            raise
    db.commit()
    db.refresh(order)
    return order


@router.put("/{order_id}", response_model=InboundOut, summary="修改入库单（仅草稿）")
def update_inbound(
    order_id: int, payload: InboundIn, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的单据可以修改", code=40055)

    order.warehouse_id = payload.warehouse_id
    order.in_type = payload.in_type
    order.supplier = payload.supplier
    order.remark = payload.remark
    order.items.clear()
    db.flush()
    for data in build_items(db, payload.items):
        order.items.append(InboundItem(**data))

    if payload.confirm:
        try:
            confirm_inbound(db, order, operator=operator_name(user))
        except StockError:
            db.rollback()
            raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/confirm", response_model=InboundOut, summary="确认入库")
def confirm(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    order = _get(db, order_id)
    try:
        confirm_inbound(db, order, operator=operator_name(user))
    except StockError:
        db.rollback()
        raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/void", response_model=InboundOut, summary="作废入库单（生成反向冲正）")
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


@router.post("/{order_id}/recall", response_model=InboundOut, summary="撤回已确认入库单（冲正后回到草稿）")
def recall(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """把已确认的入库单退回草稿。货已被领走导致冲不回时，服务层会拒绝并说明原因。"""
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


@router.delete("/{order_id}", summary="删除草稿入库单")
def delete_inbound(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的单据可以删除", code=40056)
    db.delete(order)
    db.commit()
    return {"deleted": order_id}
