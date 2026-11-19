from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Material, OutboundItem, OutboundOrder, Project, ProjectMaterial
from ...schemas import (
    Page,
    ProjectIn,
    ProjectMaterialDetail,
    ProjectMaterialIn,
    ProjectOut,
    ProjectUsageRecord,
    StatusIn,
)
from ...services.code_rule import next_no
from ..deps import PageParams, get_current_user, page_params, require_admin
from ..errors import ApiError
from ..paging import paginate

router = APIRouter(prefix="/projects", tags=["项目管理"])


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


@router.get("", response_model=Page[ProjectOut], summary="项目列表")
def list_projects(
    keyword: str | None = None,
    status: int | None = None,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    stmt = select(Project).order_by(Project.id.desc())
    conds = []
    if keyword:
        like = f"%{keyword}%"
        conds.append(or_(Project.code.like(like), Project.name.like(like), Project.manager.like(like)))
    if status is not None:
        conds.append(Project.status == status)
    rows, total = paginate(db, stmt, Project, conds, params)
    return {"items": rows, "total": total, "page": params.page, "page_size": params.page_size}


@router.get("/options", summary="项目下拉选项")
def project_options(db: Session = Depends(get_db), _=Depends(get_current_user)):
    rows = db.execute(select(Project).where(Project.status == 1).order_by(Project.id)).scalars().all()
    return [{"value": p.id, "label": p.name, "code": p.code} for p in rows]


@router.get("/{project_id}", response_model=ProjectOut, summary="项目详情")
def get_project(project_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    row = db.get(Project, project_id)
    if row is None:
        raise ApiError("项目不存在", code=40431, status_code=404)
    return row


@router.get("/{project_id}/materials", response_model=list[ProjectMaterialDetail], summary="项目材料清单与用量进度")
def project_materials(project_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    if db.get(Project, project_id) is None:
        raise ApiError("项目不存在", code=40431, status_code=404)

    rows = db.execute(
        select(ProjectMaterial, Material)
        .join(Material, Material.id == ProjectMaterial.material_id)
        .where(ProjectMaterial.project_id == project_id)
        .order_by(Material.code)
    ).all()

    result = []
    for pm, m in rows:
        plan = _q(pm.plan_qty)
        used = _q(pm.used_qty)
        progress = float((used / plan * 100).quantize(Decimal("0.01"))) if plan > 0 else 0.0
        result.append(
            {
                "material_id": m.id,
                "material_code": m.code,
                "material_name": m.name,
                "spec": m.spec,
                "unit": m.unit,
                "plan_qty": float(plan),
                "used_qty": float(used),
                "remain_qty": float(_q(plan - used)),
                "progress": progress,
            }
        )
    return result


@router.get("/{project_id}/usage", response_model=list[ProjectUsageRecord], summary="项目领用记录")
def project_usage(project_id: int, limit: int = 100, db: Session = Depends(get_db), _=Depends(get_current_user)):
    if db.get(Project, project_id) is None:
        raise ApiError("项目不存在", code=40431, status_code=404)
    rows = db.execute(
        select(OutboundOrder, OutboundItem, Material)
        .join(OutboundItem, OutboundItem.order_id == OutboundOrder.id)
        .join(Material, Material.id == OutboundItem.material_id)
        .where(OutboundOrder.project_id == project_id, OutboundOrder.status == "confirmed")
        .order_by(OutboundOrder.id.desc(), OutboundItem.id)
        .limit(min(max(limit, 1), 500))
    ).all()
    return [
        {
            "order_no": order.order_no,
            "confirmed_at": order.confirmed_at.isoformat(sep=" ", timespec="minutes") if order.confirmed_at else None,
            "material_name": f"{m.name} {m.spec}".strip(),
            "qty": float(item.qty),
            "amount": float(item.amount),
        }
        for order, item, m in rows
    ]


@router.post("", response_model=ProjectOut, status_code=201, summary="新增项目")
def create_project(payload: ProjectIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    _validate_dates(payload.start_date, payload.end_date)
    code = (payload.code or "").strip() or next_no(db, "project")
    if db.execute(select(Project).where(Project.code == code)).scalar_one_or_none():
        raise ApiError(f"项目编码 {code} 已存在", code=40041)
    row = Project(
        code=code,
        name=payload.name,
        manager=payload.manager,
        start_date=payload.start_date,
        end_date=payload.end_date,
        remark=payload.remark,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/{project_id}", response_model=ProjectOut, summary="修改项目")
def update_project(project_id: int, payload: ProjectIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(Project, project_id)
    if row is None:
        raise ApiError("项目不存在", code=40431, status_code=404)
    _validate_dates(payload.start_date, payload.end_date)
    if payload.code and payload.code != row.code:
        raise ApiError("项目编码由系统生成，不允许修改", code=40042)
    row.name = payload.name
    row.manager = payload.manager
    row.start_date = payload.start_date
    row.end_date = payload.end_date
    row.remark = payload.remark
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{project_id}/status", response_model=ProjectOut, summary="启用或停用项目")
def set_project_status(
    project_id: int, payload: StatusIn, db: Session = Depends(get_db), _=Depends(require_admin)
):
    row = db.get(Project, project_id)
    if row is None:
        raise ApiError("项目不存在", code=40431, status_code=404)
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return row


@router.put("/{project_id}/materials", response_model=list[ProjectMaterialDetail], summary="覆盖维护项目材料计划")
def set_project_materials(
    project_id: int,
    payload: list[ProjectMaterialIn],
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    """整表覆盖：传什么就是什么。已发生的领用量保留，不会被计划调整清掉。"""
    if db.get(Project, project_id) is None:
        raise ApiError("项目不存在", code=40431, status_code=404)

    existing = {
        row.material_id: row
        for row in db.execute(select(ProjectMaterial).where(ProjectMaterial.project_id == project_id)).scalars()
    }
    keep: set[int] = set()
    for entry in payload:
        if db.get(Material, entry.material_id) is None:
            raise ApiError(f"材料 {entry.material_id} 不存在", code=40421, status_code=404)
        keep.add(entry.material_id)
        row = existing.get(entry.material_id)
        if row is None:
            db.add(
                ProjectMaterial(
                    project_id=project_id,
                    material_id=entry.material_id,
                    plan_qty=_q(entry.plan_qty),
                    used_qty=Decimal("0"),
                )
            )
        else:
            row.plan_qty = _q(entry.plan_qty)

    for material_id, row in existing.items():
        if material_id not in keep:
            db.delete(row)

    db.commit()
    return project_materials(project_id, db)


@router.delete("/{project_id}", summary="删除项目（仅有计划、无领用记录时可删）")
def delete_project(project_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(Project, project_id)
    if row is None:
        raise ApiError("项目不存在", code=40431, status_code=404)
    used = db.execute(
        select(func.count()).select_from(OutboundOrder).where(OutboundOrder.project_id == project_id)
    ).scalar()
    if used:
        raise ApiError("该项目已有出库单据引用，只能停用不能删除", code=40043)
    db.execute(
        ProjectMaterial.__table__.delete().where(ProjectMaterial.project_id == project_id)
    )
    db.delete(row)
    db.commit()
    return {"deleted": project_id}


def _validate_dates(start: date | None, end: date | None) -> None:
    if start and end and start > end:
        raise ApiError("开工日期不能晚于竣工日期", code=40044)
