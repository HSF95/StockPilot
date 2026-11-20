from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import OutboundItem, OutboundOrder, Project, Warehouse
from ...models.base import DRAFT
from ...schemas import OutboundIn, OutboundOut, Page
from ...services.code_rule import next_no
from ...services.stock import StockError, confirm_outbound, recall_order, void_order
from ..deps import PageParams, get_current_user, operator_name, page_params
from ..errors import ApiError
from ..order_utils import build_items, day_range, ensure_can_recall
from ..paging import paginate

router = APIRouter(prefix="/outbounds", tags=["出库管理"])


def _get(db: Session, order_id: int) -> OutboundOrder:
    order = db.get(OutboundOrder, order_id)
    if order is None:
        raise ApiError("出库单不存在", code=40451, status_code=404)
    return order


def _check_project(db: Session, out_type: str, project_id: int | None) -> None:
    """项目领用必须绑定项目；非项目领用不允许挂项目，避免统计口径混淆。"""
    if out_type == "project":
        if not project_id:
            raise ApiError("出库类型为「项目领用」时必须选择所属项目", code=40061)
        project = db.get(Project, project_id)
        if project is None:
            raise ApiError("所选项目不存在", code=40431, status_code=404)
        if project.status != 1:
            raise ApiError(f"项目「{project.name}」已停用，不能领用", code=40062)
    elif project_id:
        raise ApiError("仅「项目领用」类型的出库单可以绑定项目", code=40063)


@router.get("", response_model=Page[OutboundOut], summary="出库单列表")
def list_outbounds(
    keyword: str | None = None,
    warehouse_id: int | None = None,
    project_id: int | None = None,
    status: str | None = None,
    out_type: str | None = None,
    start: date | None = None,
    end: date | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(OutboundOrder).order_by(OutboundOrder.id.desc())
    conds = []
    if keyword:
        conds.append(OutboundOrder.order_no.like(f"%{keyword}%"))
    if warehouse_id:
        conds.append(OutboundOrder.warehouse_id == warehouse_id)
    if project_id:
        conds.append(OutboundOrder.project_id == project_id)
    if status:
        conds.append(OutboundOrder.status == status)
    if out_type:
        conds.append(OutboundOrder.out_type == out_type)
    begin, finish = day_range(start, end)
    if begin:
        conds.append(OutboundOrder.created_at >= begin)
    if finish:
        conds.append(OutboundOrder.created_at <= finish)
    rows, total = paginate(db, stmt, OutboundOrder, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/{order_id}", response_model=OutboundOut, summary="出库单详情")
def get_outbound(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    return _get(db, order_id)


@router.post("", response_model=OutboundOut, status_code=201, summary="新建出库单")
def create_outbound(payload: OutboundIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if db.get(Warehouse, payload.warehouse_id) is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)
    _check_project(db, payload.out_type, payload.project_id)

    order = OutboundOrder(
        order_no=next_no(db, "outbound"),
        warehouse_id=payload.warehouse_id,
        out_type=payload.out_type,
        project_id=payload.project_id if payload.out_type == "project" else None,
        remark=payload.remark,
        created_by=operator_name(user),
    )
    for data in build_items(db, payload.items):
        order.items.append(OutboundItem(**data))

    db.add(order)
    db.flush()
    if payload.confirm:
        try:
            confirm_outbound(db, order, operator=operator_name(user))
        except StockError:
            db.rollback()
            raise
    db.commit()
    db.refresh(order)
    return order


@router.put("/{order_id}", response_model=OutboundOut, summary="修改出库单（仅草稿）")
def update_outbound(
    order_id: int, payload: OutboundIn, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的单据可以修改", code=40055)
    _check_project(db, payload.out_type, payload.project_id)

    order.warehouse_id = payload.warehouse_id
    order.out_type = payload.out_type
    order.project_id = payload.project_id if payload.out_type == "project" else None
    order.remark = payload.remark
    order.items.clear()
    db.flush()
    for data in build_items(db, payload.items):
        order.items.append(OutboundItem(**data))

    if payload.confirm:
        try:
            confirm_outbound(db, order, operator=operator_name(user))
        except StockError:
            db.rollback()
            raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/confirm", response_model=OutboundOut, summary="确认出库（校验可用量）")
def confirm(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    order = _get(db, order_id)
    try:
        confirm_outbound(db, order, operator=operator_name(user))
    except StockError:
        db.rollback()
        raise
    db.commit()
    db.refresh(order)
    return order


@router.post("/{order_id}/void", response_model=OutboundOut, summary="作废出库单（冲正库存与项目领用）")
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


@router.post("/{order_id}/recall", response_model=OutboundOut, summary="撤回已确认出库单（冲正后回到草稿）")
def recall(order_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """把已确认的单据退回草稿，供录错后修改重确认。

    与作废的区别是终态：撤回后单据仍可用，库存已按原单冲正。
    权限：管理员不限，普通仓管限本人当天确认的单据。
    """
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


@router.delete("/{order_id}", summary="删除草稿出库单")
def delete_outbound(order_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    order = _get(db, order_id)
    if order.status != DRAFT:
        raise ApiError("只有草稿状态的单据可以删除", code=40056)
    db.delete(order)
    db.commit()
    return {"deleted": order_id}
