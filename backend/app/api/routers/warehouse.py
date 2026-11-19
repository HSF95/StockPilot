from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import InboundOrder, Inventory, OutboundOrder, TransferOrder, Warehouse
from ...schemas import Page, StatusIn, WarehouseIn, WarehouseOut
from ...services.code_rule import next_no
from ..deps import PageParams, get_current_user, page_params, require_admin
from ..errors import ApiError
from ..paging import paginate

router = APIRouter(prefix="/warehouses", tags=["仓库管理"])


@router.get("", response_model=Page[WarehouseOut], summary="仓库列表")
def list_warehouses(
    keyword: str | None = None,
    status: int | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(Warehouse).order_by(Warehouse.id)
    conds = []
    if keyword:
        like = f"%{keyword}%"
        conds.append(or_(Warehouse.code.like(like), Warehouse.name.like(like), Warehouse.manager.like(like)))
    if status is not None:
        conds.append(Warehouse.status == status)
    rows, total = paginate(db, stmt, Warehouse, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/options", summary="仓库下拉选项")
def warehouse_options(db: Session = Depends(get_db), _=Depends(get_current_user)):
    rows = db.execute(select(Warehouse).where(Warehouse.status == 1).order_by(Warehouse.id)).scalars().all()
    return [{"value": w.id, "label": w.name, "code": w.code, "type_code": w.type_code} for w in rows]


@router.get("/{warehouse_id}", response_model=WarehouseOut, summary="仓库详情")
def get_warehouse(warehouse_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    row = db.get(Warehouse, warehouse_id)
    if row is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)
    return row


@router.post("", response_model=WarehouseOut, status_code=201, summary="新增仓库")
def create_warehouse(payload: WarehouseIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    code = (payload.code or "").strip() or next_no(db, "warehouse")
    if db.execute(select(Warehouse).where(Warehouse.code == code)).scalar_one_or_none():
        raise ApiError(f"仓库编码 {code} 已存在", code=40021)
    row = Warehouse(
        code=code,
        name=payload.name,
        type_code=payload.type_code,
        location=payload.location,
        manager=payload.manager,
        remark=payload.remark,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/{warehouse_id}", response_model=WarehouseOut, summary="修改仓库")
def update_warehouse(
    warehouse_id: int, payload: WarehouseIn, db: Session = Depends(get_db), _=Depends(require_admin)
):
    row = db.get(Warehouse, warehouse_id)
    if row is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)
    if payload.code and payload.code != row.code:
        if db.execute(select(Warehouse).where(Warehouse.code == payload.code)).scalar_one_or_none():
            raise ApiError(f"仓库编码 {payload.code} 已存在", code=40021)
        row.code = payload.code
    row.name = payload.name
    row.type_code = payload.type_code
    row.location = payload.location
    row.manager = payload.manager
    row.remark = payload.remark
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{warehouse_id}/status", response_model=WarehouseOut, summary="启用或停用仓库")
def set_warehouse_status(
    warehouse_id: int, payload: StatusIn, db: Session = Depends(get_db), _=Depends(require_admin)
):
    row = db.get(Warehouse, warehouse_id)
    if row is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{warehouse_id}", summary="删除仓库（仅有空仓库可删）")
def delete_warehouse(warehouse_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(Warehouse, warehouse_id)
    if row is None:
        raise ApiError("仓库不存在", code=40411, status_code=404)

    stock = db.execute(
        select(func.count()).select_from(Inventory).where(
            Inventory.warehouse_id == warehouse_id, Inventory.qty != 0
        )
    ).scalar()
    if stock:
        raise ApiError(f"该仓库还有 {stock} 条非零库存，不能删除，请先移库或停用", code=40022)

    used = 0
    for model, col in (
        (InboundOrder, InboundOrder.warehouse_id),
        (OutboundOrder, OutboundOrder.warehouse_id),
        (TransferOrder, TransferOrder.from_warehouse_id),
        (TransferOrder, TransferOrder.to_warehouse_id),
    ):
        used += db.execute(select(func.count()).select_from(model).where(col == warehouse_id)).scalar() or 0
    if used:
        raise ApiError("该仓库已被历史单据引用，只能停用不能删除", code=40023)

    db.delete(row)
    db.commit()
    return {"deleted": warehouse_id}
