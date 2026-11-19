from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import DictItem, InboundItem, Inventory, Material, OutboundItem, ProjectMaterial, StocktakeItem, TransferItem
from ...schemas import MaterialIn, MaterialOut, Page, StatusIn
from ...services.code_rule import next_material_code
from ..deps import PageParams, get_current_user, page_params, require_admin
from ..errors import ApiError
from ..paging import paginate

router = APIRouter(prefix="/materials", tags=["材料档案"])

CATEGORY_TYPE = "material_category"


def category_ordinal(db: Session, category_code: str) -> int:
    """材料编码里的类别位取自字典顺序，是编码规则的一部分，不能随手改。"""
    rows = db.execute(
        select(DictItem).where(DictItem.type_code == CATEGORY_TYPE).order_by(DictItem.sort, DictItem.id)
    ).scalars().all()
    for index, item in enumerate(rows, start=1):
        if item.item_code == category_code:
            return index
    raise ApiError(f"材料类别 {category_code} 不在字典中，请先在基础配置中维护", code=40031)


def _check_unit(db: Session, unit: str) -> None:
    ok = db.execute(
        select(func.count()).select_from(DictItem).where(
            DictItem.type_code == "unit", DictItem.item_code == unit, DictItem.status == 1
        )
    ).scalar()
    if not ok:
        raise ApiError(f"计量单位 {unit} 不在字典中", code=40032)


@router.get("", response_model=Page[MaterialOut], summary="材料列表")
def list_materials(
    keyword: str | None = None,
    category_code: str | None = None,
    status: int | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(Material).order_by(Material.code)
    conds = []
    if keyword:
        like = f"%{keyword}%"
        conds.append(or_(Material.code.like(like), Material.name.like(like), Material.spec.like(like)))
    if category_code:
        conds.append(Material.category_code == category_code)
    if status is not None:
        conds.append(Material.status == status)
    rows, total = paginate(db, stmt, Material, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/options", summary="材料下拉选项（可按仓库带出可用量）")
def material_options(
    warehouse_id: int | None = None,
    keyword: str | None = None,
    category_code: str | None = None,
    only_available: bool = False,
    limit: int = 200,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    conds = [Material.status == 1]
    if keyword:
        like = f"%{keyword}%"
        conds.append(or_(Material.code.like(like), Material.name.like(like), Material.spec.like(like)))
    if category_code:
        conds.append(Material.category_code == category_code)

    stmt = select(Material).where(*conds).order_by(Material.code).limit(min(max(limit, 1), 500))
    materials = db.execute(stmt).scalars().all()

    qty_map: dict[int, Decimal] = {}
    if warehouse_id:
        rows = db.execute(select(Inventory).where(Inventory.warehouse_id == warehouse_id)).scalars().all()
        qty_map = {r.material_id: r.qty for r in rows}

    items = []
    for m in materials:
        available = float(qty_map.get(m.id, Decimal("0")))
        if only_available and available <= 0:
            continue
        items.append(
            {
                "value": m.id,
                "label": f"{m.name} {m.spec}".strip(),
                "code": m.code,
                "name": m.name,
                "spec": m.spec,
                "unit": m.unit,
                "category_code": m.category_code,
                "ref_price": float(m.ref_price),
                "available": available if warehouse_id else None,
            }
        )
    return items


@router.get("/next-code", summary="预览下一个材料编码")
def preview_code(category_code: str, db: Session = Depends(get_db), _=Depends(get_current_user)):
    return {"code": next_material_code(db, category_code, category_ordinal(db, category_code))}


@router.get("/{material_id}", response_model=MaterialOut, summary="材料详情")
def get_material(material_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    row = db.get(Material, material_id)
    if row is None:
        raise ApiError("材料不存在", code=40421, status_code=404)
    return row


@router.post("", response_model=MaterialOut, status_code=201, summary="新增材料")
def create_material(payload: MaterialIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    _check_unit(db, payload.unit)
    code = (payload.code or "").strip() or next_material_code(
        db, payload.category_code, category_ordinal(db, payload.category_code)
    )
    if db.execute(select(Material).where(Material.code == code)).scalar_one_or_none():
        raise ApiError(f"材料编码 {code} 已存在", code=40033)
    if db.execute(
        select(Material).where(Material.name == payload.name, Material.spec == payload.spec)
    ).scalar_one_or_none():
        raise ApiError("同名同规格的材料已存在，请核对规格型号", code=40034)

    row = Material(
        code=code,
        name=payload.name,
        spec=payload.spec,
        unit=payload.unit,
        category_code=payload.category_code,
        safety_stock=Decimal(str(payload.safety_stock)).quantize(Decimal("0.01")),
        ref_price=Decimal(str(payload.ref_price)).quantize(Decimal("0.01")),
        remark=payload.remark,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/{material_id}", response_model=MaterialOut, summary="修改材料")
def update_material(material_id: int, payload: MaterialIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(Material, material_id)
    if row is None:
        raise ApiError("材料不存在", code=40421, status_code=404)
    if payload.unit != row.unit:
        _check_unit(db, payload.unit)
    if payload.category_code != row.category_code:
        # 编码前缀绑定了类别，改类别会让编码与类别对不上，历史编码也不能变
        raise ApiError("材料类别不允许修改；如需归类调整请新建材料并停用原材料", code=40035)
    if payload.code and payload.code != row.code:
        raise ApiError("材料编码由系统生成，不允许修改", code=40036)

    row.name = payload.name
    row.spec = payload.spec
    row.unit = payload.unit
    row.safety_stock = Decimal(str(payload.safety_stock)).quantize(Decimal("0.01"))
    row.ref_price = Decimal(str(payload.ref_price)).quantize(Decimal("0.01"))
    row.remark = payload.remark
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{material_id}/status", response_model=MaterialOut, summary="启用或停用材料")
def set_material_status(
    material_id: int, payload: StatusIn, db: Session = Depends(get_db), _=Depends(require_admin)
):
    row = db.get(Material, material_id)
    if row is None:
        raise ApiError("材料不存在", code=40421, status_code=404)
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{material_id}", summary="删除材料（仅未被任何单据引用时可删）")
def delete_material(material_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(Material, material_id)
    if row is None:
        raise ApiError("材料不存在", code=40421, status_code=404)

    refs = 0
    for model in (InboundItem, OutboundItem, TransferItem, StocktakeItem, ProjectMaterial):
        refs += db.execute(
            select(func.count()).select_from(model).where(model.material_id == material_id)
        ).scalar() or 0
    if refs:
        raise ApiError("该材料已被单据或项目清单引用，只能停用不能删除", code=40037)

    stock = db.execute(
        select(func.count()).select_from(Inventory).where(
            Inventory.material_id == material_id, Inventory.qty != 0
        )
    ).scalar()
    if stock:
        raise ApiError("该材料还有库存，不能删除", code=40038)

    db.delete(row)
    db.commit()
    return {"deleted": material_id}
