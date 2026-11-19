from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import CodeRule, DictItem, DictType
from ...schemas import CodeRuleIn, CodeRuleOut, DictItemIn, DictItemOut, DictTypeIn, DictTypeOut
from ..deps import require_admin
from ..errors import ApiError

router = APIRouter(prefix="/dict", tags=["基础配置"])


# ---------------------------------------------------------------- 字典类型


@router.get("/types", response_model=list[DictTypeOut], summary="字典类型列表")
def list_types(status: int | None = None, db: Session = Depends(get_db)):
    stmt = select(DictType).order_by(DictType.id)
    if status is not None:
        stmt = stmt.where(DictType.status == status)
    return db.execute(stmt).scalars().all()


@router.post("/types", response_model=DictTypeOut, status_code=201, summary="新增字典类型")
def create_type(payload: DictTypeIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    exists = db.execute(select(DictType).where(DictType.type_code == payload.type_code)).scalar_one_or_none()
    if exists:
        raise ApiError(f"字典类型编码 {payload.type_code} 已存在", code=40001)
    row = DictType(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/types/{type_id}", response_model=DictTypeOut, summary="修改字典类型")
def update_type(type_id: int, payload: DictTypeIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(DictType, type_id)
    if row is None:
        raise ApiError("字典类型不存在", code=40401, status_code=404)
    if payload.type_code != row.type_code:
        # 改编码会打断已有业务数据的引用，直接禁止
        raise ApiError("字典类型编码不允许修改", code=40002)
    row.type_name = payload.type_name
    row.remark = payload.remark
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return row


@router.delete("/types/{type_id}", summary="删除字典类型")
def delete_type(type_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(DictType, type_id)
    if row is None:
        raise ApiError("字典类型不存在", code=40401, status_code=404)
    used = db.execute(
        select(func.count()).select_from(DictItem).where(DictItem.type_code == row.type_code)
    ).scalar()
    if used:
        raise ApiError(f"该类型下还有 {used} 个字典项，请先删除字典项", code=40003)
    db.delete(row)
    db.commit()
    return {"deleted": type_id}


# ---------------------------------------------------------------- 字典项


@router.get("/items", response_model=list[DictItemOut], summary="字典项列表")
def list_items(type_code: str | None = None, status: int | None = None, db: Session = Depends(get_db)):
    stmt = select(DictItem).order_by(DictItem.type_code, DictItem.sort, DictItem.id)
    if type_code:
        stmt = stmt.where(DictItem.type_code == type_code)
    if status is not None:
        stmt = stmt.where(DictItem.status == status)
    return db.execute(stmt).scalars().all()


@router.get("/options", summary="全量字典型选项，前端启动时取一次")
def all_options(db: Session = Depends(get_db)):
    """按类型分组返回启用中的字典项，前端统一缓存，避免每个下拉框各查一次。"""
    rows = db.execute(
        select(DictItem).where(DictItem.status == 1).order_by(DictItem.type_code, DictItem.sort, DictItem.id)
    ).scalars().all()
    grouped: dict[str, list[dict]] = {}
    for item in rows:
        grouped.setdefault(item.type_code, []).append(
            {"value": item.item_code, "label": item.item_name, "sort": item.sort}
        )
    return grouped


@router.post("/items", response_model=DictItemOut, status_code=201, summary="新增字典项")
def create_item(payload: DictItemIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    parent = db.execute(select(DictType).where(DictType.type_code == payload.type_code)).scalar_one_or_none()
    if parent is None:
        raise ApiError(f"字典类型 {payload.type_code} 不存在", code=40004)
    exists = db.execute(
        select(DictItem).where(DictItem.type_code == payload.type_code, DictItem.item_code == payload.item_code)
    ).scalar_one_or_none()
    if exists:
        raise ApiError(f"类型 {payload.type_code} 下已存在编码 {payload.item_code}", code=40005)
    row = DictItem(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/items/{item_id}", response_model=DictItemOut, summary="修改字典项")
def update_item(item_id: int, payload: DictItemIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(DictItem, item_id)
    if row is None:
        raise ApiError("字典项不存在", code=40402, status_code=404)
    row.item_name = payload.item_name
    row.sort = payload.sort
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return row


@router.delete("/items/{item_id}", summary="删除字典项")
def delete_item(item_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(DictItem, item_id)
    if row is None:
        raise ApiError("字典项不存在", code=40402, status_code=404)
    # 已经生成的历史单据保存的是编码，删掉字典项不影响历史数据，但会让下拉框缺少选项，
    # 因此建议停用而非删除；这里仍允许删除，由前端提示风险。
    db.delete(row)
    db.commit()
    return {"deleted": item_id}


# ---------------------------------------------------------------- 编码规则

code_router = APIRouter(prefix="/code-rules", tags=["基础配置"])


def _date_part(fmt: str, when: date) -> str:
    if fmt == "none":
        return ""
    if fmt == "yy":
        return when.strftime("%y")
    return when.strftime("%Y%m%d")


@code_router.get("", response_model=list[CodeRuleOut], summary="编码规则列表")
def list_rules(db: Session = Depends(get_db)):
    return db.execute(select(CodeRule).order_by(CodeRule.id)).scalars().all()


@code_router.put("/{rule_id}", response_model=CodeRuleOut, summary="修改编码规则")
def update_rule(rule_id: int, payload: CodeRuleIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    row = db.get(CodeRule, rule_id)
    if row is None:
        raise ApiError("编码规则不存在", code=40403, status_code=404)
    if payload.date_format not in ("none", "yy", "yyyyMMdd"):
        raise ApiError("日期格式仅支持 none / yy / yyyyMMdd", code=40006)
    row.prefix = payload.prefix
    row.date_format = payload.date_format
    row.seq_length = payload.seq_length
    db.commit()
    db.refresh(row)
    return row


@code_router.get("/{biz_type}/preview", summary="预览下一个单号（不占用序号）")
def preview(biz_type: str, db: Session = Depends(get_db)):
    rule = db.execute(select(CodeRule).where(CodeRule.biz_type == biz_type)).scalar_one_or_none()
    if rule is None:
        raise ApiError(f"业务类型 {biz_type} 未配置编码规则", code=40404, status_code=404)
    part = _date_part(rule.date_format, date.today())
    seq = 1 if rule.seq_date != part else rule.current_seq + 1
    return {"biz_type": biz_type, "preview": f"{rule.prefix}{part}{seq:0{rule.seq_length}d}"}
