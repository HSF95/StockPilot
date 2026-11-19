"""单号生成。

规则存 code_rule 表，按 biz_type 取用。日切时把序号归零，前缀 + 日期 + 定长序号
拼成单号。并发下靠事务内自增，SQLite 由写锁串行，PostgreSQL 下再加行锁即可。
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CodeRule, Material

DEFAULT_RULES = [
    ("warehouse", "仓库", "WH", "none", 3),
    ("project", "项目", "PR", "yy", 3),
    ("inbound", "入库单", "RK", "yyyyMMdd", 3),
    ("outbound", "出库单", "CK", "yyyyMMdd", 3),
    ("transfer", "移库单", "YK", "yyyyMMdd", 3),
    ("stocktake", "盘点单", "PD", "yyyyMMdd", 3),
]


def _date_part(fmt: str, when: date) -> str:
    if fmt == "none":
        return ""
    if fmt == "yy":
        return when.strftime("%y")
    return when.strftime("%Y%m%d")


def next_no(db: Session, biz_type: str, when: date | None = None) -> str:
    """取下一个业务单号，调用方必须在同一事务内使用。"""
    when = when or date.today()
    rule = db.execute(select(CodeRule).where(CodeRule.biz_type == biz_type)).scalar_one()
    part = _date_part(rule.date_format, when)
    if rule.seq_date != part:
        rule.seq_date = part
        rule.current_seq = 0
    rule.current_seq += 1
    return f"{rule.prefix}{part}{rule.current_seq:0{rule.seq_length}d}"


def next_material_code(db: Session, category_code: str, category_ordinal: int) -> str:
    """材料编码 = CL + 类别两位序号 + 四类内流水。

    类别序号由字典顺序决定，不在材料表内重复维护。
    """
    prefix = f"CL{category_ordinal:02d}"
    used = db.execute(
        select(Material.code).where(Material.code.like(f"{prefix}%")).order_by(Material.code.desc())
    ).scalars().first()
    seq = int(used[-4:]) + 1 if used else 1
    return f"{prefix}{seq:04d}"
