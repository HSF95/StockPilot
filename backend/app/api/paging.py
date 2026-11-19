"""通用查询小工具，避免每个列表接口重复写分页。"""

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from .deps import PageParams


def paginate(db: Session, stmt: Select, model, conds: list, params: PageParams):
    """返回 (rows, total)。conds 为已构造好的过滤条件列表。"""
    total = db.execute(select(func.count()).select_from(model).where(*conds)).scalar() or 0
    rows = (
        db.execute(stmt.where(*conds).offset(params.offset).limit(params.page_size))
        .scalars()
        .unique()
        .all()
    )
    return rows, total
