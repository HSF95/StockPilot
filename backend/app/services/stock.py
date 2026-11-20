"""库存变动引擎。

全系统只有 StockService.change() 可以改 inventory，业务代码禁止直接 update。
每次变动都写一条 stock_ledger，qty_after 记录变动后结存，便于随时对账。

事务边界由调用方掌握：确认单据时把整张单据的所有行放进同一事务，任一行失败
整体回滚，不出现部分入库或单边移库。
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    InboundOrder,
    Inventory,
    OutboundOrder,
    ProjectMaterial,
    StockLedger,
    Stocktake,
    TransferOrder,
)
from ..models.base import (
    BIZ_ADJUST,
    BIZ_IN,
    BIZ_OUT,
    BIZ_TRANSFER_IN,
    BIZ_TRANSFER_OUT,
    CONFIRMED,
    DRAFT,
    VOIDED,
    to_qty,
)


class StockError(Exception):
    """库存相关的业务异常，接口层转成 400 返回。"""


class InsufficientStock(StockError):
    def __init__(self, material_id: int, warehouse_id: int, available: Decimal, required: Decimal):
        self.material_id = material_id
        self.warehouse_id = warehouse_id
        self.available = available
        self.required = required
        super().__init__(f"库存不足：材料 {material_id} 在仓库 {warehouse_id} 可用 {available}，需要 {required}")


class StockService:
    """唯一的库存变动入口。"""

    @staticmethod
    def change(
        db: Session,
        *,
        material_id: int,
        warehouse_id: int,
        delta,
        biz_type: str,
        biz_no: str,
        operator: str = "",
        remark: str = "",
        happened_at: datetime | None = None,
        allow_negative: bool = False,
    ) -> Decimal:
        delta = to_qty(delta)
        row = db.execute(
            select(Inventory)
            .where(Inventory.material_id == material_id, Inventory.warehouse_id == warehouse_id)
            .with_for_update()
        ).scalar_one_or_none()

        if row is None:
            if delta < 0 and not allow_negative:
                raise InsufficientStock(material_id, warehouse_id, Decimal("0"), -delta)
            row = Inventory(material_id=material_id, warehouse_id=warehouse_id, qty=Decimal("0"))
            db.add(row)
            db.flush()

        before = to_qty(row.qty or 0)
        after = to_qty(before + delta)
        if after < 0 and not allow_negative:
            raise InsufficientStock(material_id, warehouse_id, before, -delta)

        row.qty = after
        db.add(
            StockLedger(
                material_id=material_id,
                warehouse_id=warehouse_id,
                biz_type=biz_type,
                biz_no=biz_no,
                qty_change=delta,
                qty_after=after,
                operator=operator,
                remark=remark,
                created_at=happened_at or datetime.now(),
            )
        )
        db.flush()
        return after

    @staticmethod
    def balance(db: Session, material_id: int, warehouse_id: int) -> Decimal:
        """账面结存，盘点时用于冻结快照。"""
        qty = db.execute(
            select(Inventory.qty).where(
                Inventory.material_id == material_id, Inventory.warehouse_id == warehouse_id
            )
        ).scalar_one_or_none()
        return to_qty(qty or 0)


# ---------------------------------------------------------------- 单据确认


def confirm_inbound(db: Session, order: InboundOrder, operator: str = "", happened_at: datetime | None = None) -> None:
    stamp = happened_at or datetime.now()
    if order.status != "draft":
        raise StockError(f"单据 {order.order_no} 状态为 {order.status}，只有草稿可确认")
    if not order.items:
        raise StockError("单据没有明细，不能确认")
    for item in order.items:
        StockService.change(
            db,
            material_id=item.material_id,
            warehouse_id=order.warehouse_id,
            delta=item.qty,
            biz_type=BIZ_IN,
            biz_no=order.order_no,
            operator=operator or order.created_by,
            happened_at=stamp,
        )
    order.status = CONFIRMED
    order.confirmed_by = operator or order.created_by
    order.confirmed_at = stamp


def confirm_outbound(db: Session, order: OutboundOrder, operator: str = "", happened_at: datetime | None = None) -> None:
    stamp = happened_at or datetime.now()
    if order.status != "draft":
        raise StockError(f"单据 {order.order_no} 状态为 {order.status}，只有草稿可确认")
    if not order.items:
        raise StockError("单据没有明细，不能确认")
    # 先整体校验可用量，避免逐行扣减到一半才发现不够（SQLite 下不能靠行锁）
    need: dict[int, Decimal] = {}
    for item in order.items:
        need[item.material_id] = need.get(item.material_id, Decimal("0")) + to_qty(item.qty)
    for material_id, qty in need.items():
        available = StockService.balance(db, material_id, order.warehouse_id)
        if qty > available:
            raise InsufficientStock(material_id, order.warehouse_id, available, qty)

    for item in order.items:
        StockService.change(
            db,
            material_id=item.material_id,
            warehouse_id=order.warehouse_id,
            delta=-to_qty(item.qty),
            biz_type=BIZ_OUT,
            biz_no=order.order_no,
            operator=operator or order.created_by,
            happened_at=stamp,
        )
        if order.project_id:
            _accumulate_project_usage(db, order.project_id, item.material_id, item.qty)

    order.status = CONFIRMED
    order.confirmed_by = operator or order.created_by
    order.confirmed_at = stamp


def confirm_transfer(db: Session, order: TransferOrder, operator: str = "", happened_at: datetime | None = None) -> None:
    stamp = happened_at or datetime.now()
    """两侧变动与两条流水必须在同一事务内完成，不做部分移库。"""
    if order.status != "draft":
        raise StockError(f"单据 {order.order_no} 状态为 {order.status}，只有草稿可确认")
    if order.from_warehouse_id == order.to_warehouse_id:
        raise StockError("移出仓库与移入仓库不能相同")
    if not order.items:
        raise StockError("单据没有明细，不能确认")

    need: dict[int, Decimal] = {}
    for item in order.items:
        need[item.material_id] = need.get(item.material_id, Decimal("0")) + to_qty(item.qty)
    for material_id, qty in need.items():
        available = StockService.balance(db, material_id, order.from_warehouse_id)
        if qty > available:
            raise InsufficientStock(material_id, order.from_warehouse_id, available, qty)

    for item in order.items:
        StockService.change(
            db,
            material_id=item.material_id,
            warehouse_id=order.from_warehouse_id,
            delta=-to_qty(item.qty),
            biz_type=BIZ_TRANSFER_OUT,
            biz_no=order.order_no,
            operator=operator or order.created_by,
            happened_at=stamp,
        )
        StockService.change(
            db,
            material_id=item.material_id,
            warehouse_id=order.to_warehouse_id,
            delta=to_qty(item.qty),
            biz_type=BIZ_TRANSFER_IN,
            biz_no=order.order_no,
            operator=operator or order.created_by,
            happened_at=stamp,
        )

    order.status = CONFIRMED
    order.confirmed_by = operator or order.created_by
    order.confirmed_at = stamp


def confirm_stocktake(db: Session, order: Stocktake, operator: str = "", happened_at: datetime | None = None) -> None:
    stamp = happened_at or datetime.now()
    """按差异调整库存。差异以快照账面数为基准计算，已在录入时固化。"""
    if order.status != "draft":
        raise StockError(f"单据 {order.order_no} 状态为 {order.status}，只有草稿可确认")
    if not order.items:
        raise StockError("盘点单没有明细，不能确认")
    for item in order.items:
        diff = to_qty(item.actual_qty) - to_qty(item.book_qty)
        item.diff_qty = diff
        if diff == 0:
            continue
        StockService.change(
            db,
            material_id=item.material_id,
            warehouse_id=order.warehouse_id,
            delta=diff,
            biz_type=BIZ_ADJUST,
            biz_no=order.order_no,
            operator=operator or order.created_by,
            remark="盘点调整",
            happened_at=stamp,
        )
    order.status = CONFIRMED
    order.confirmed_by = operator or order.created_by
    order.confirmed_at = stamp


def void_order(db: Session, order, operator: str = "") -> None:
    """作废已确认单据：按原方向反向冲正，流水留痕。"""
    if order.status != CONFIRMED:
        raise StockError(f"单据 {order.order_no} 未确认，无需作废")
    kind = type(order).__name__

    if kind == "InboundOrder":
        for item in order.items:
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.warehouse_id,
                delta=-to_qty(item.qty), biz_type=BIZ_IN, biz_no=order.order_no,
                operator=operator, remark="作废冲正",
            )
    elif kind == "OutboundOrder":
        for item in order.items:
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.warehouse_id,
                delta=to_qty(item.qty), biz_type=BIZ_OUT, biz_no=order.order_no,
                operator=operator, remark="作废冲正",
            )
            if order.project_id:
                _accumulate_project_usage(db, order.project_id, item.material_id, -to_qty(item.qty))
    elif kind == "TransferOrder":
        for item in order.items:
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.to_warehouse_id,
                delta=-to_qty(item.qty), biz_type=BIZ_TRANSFER_IN, biz_no=order.order_no,
                operator=operator, remark="作废冲正",
            )
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.from_warehouse_id,
                delta=to_qty(item.qty), biz_type=BIZ_TRANSFER_OUT, biz_no=order.order_no,
                operator=operator, remark="作废冲正",
            )
    elif kind == "Stocktake":
        for item in order.items:
            if to_qty(item.diff_qty) == 0:
                continue
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.warehouse_id,
                delta=-to_qty(item.diff_qty), biz_type=BIZ_ADJUST, biz_no=order.order_no,
                operator=operator, remark="作废冲正",
            )
    else:
        raise StockError("不支持的单据类型")

    order.status = VOIDED
    order.voided_at = datetime.now()


def recall_order(db: Session, order, operator: str = "") -> None:
    """撤回已确认单据：反向冲正库存后回到草稿，改完可以重新确认。

    与 void_order 的唯一差别在终态——作废是终结，撤回是回到可编辑。
    冲正按当前时间新记流水，原流水一条不改，账实与操作痕迹都能对上。

    反向冲正会让库存减少的两类单据（入库、移库）必须先整体校验可用量：
    入库的货可能已被领走、移库的货可能已被消耗，此时硬冲会把库存冲成负数。
    遇到这种情况直接拒绝并说明原因，让用户先处理下游单据。
    """
    if order.status != CONFIRMED:
        raise StockError(f"单据 {order.order_no} 不是已确认状态，无需撤回")

    kind = type(order).__name__
    stamp = datetime.now()
    note = "撤销确认冲正"

    def _ensure_available(warehouse_id: int) -> None:
        """按材料汇总后校验，同一材料多行不会各自“够用”但合计不够。"""
        need: dict[int, Decimal] = {}
        for item in order.items:
            need[item.material_id] = need.get(item.material_id, Decimal("0")) + to_qty(item.qty)
        for material_id, qty in need.items():
            available = StockService.balance(db, material_id, warehouse_id)
            if qty > available:
                raise StockError(
                    f"撤回失败：材料 {material_id} 在该仓库可用 {available}，不足冲回 {qty}。"
                    "货物可能已被领用或移走，请先处理下游单据"
                )

    if kind == "InboundOrder":
        _ensure_available(order.warehouse_id)
        for item in order.items:
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.warehouse_id,
                delta=-to_qty(item.qty), biz_type=BIZ_IN, biz_no=order.order_no,
                operator=operator, remark=note, happened_at=stamp,
            )
    elif kind == "OutboundOrder":
        for item in order.items:
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.warehouse_id,
                delta=to_qty(item.qty), biz_type=BIZ_OUT, biz_no=order.order_no,
                operator=operator, remark=note, happened_at=stamp,
            )
            if order.project_id:
                # 领用量回退，但不允许退成负数（历史数据残缺时保底为 0）
                _accumulate_project_usage(
                    db, order.project_id, item.material_id, -to_qty(item.qty), floor_zero=True
                )
    elif kind == "TransferOrder":
        _ensure_available(order.to_warehouse_id)
        for item in order.items:
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.to_warehouse_id,
                delta=-to_qty(item.qty), biz_type=BIZ_TRANSFER_IN, biz_no=order.order_no,
                operator=operator, remark=note, happened_at=stamp,
            )
            StockService.change(
                db, material_id=item.material_id, warehouse_id=order.from_warehouse_id,
                delta=to_qty(item.qty), biz_type=BIZ_TRANSFER_OUT, biz_no=order.order_no,
                operator=operator, remark=note, happened_at=stamp,
            )
    else:
        raise StockError(f"{kind} 不支持撤回")

    # 回到可编辑状态：确认信息清空，作废时间不存在
    order.status = DRAFT
    order.confirmed_by = ""
    order.confirmed_at = None


def _accumulate_project_usage(
    db: Session, project_id: int, material_id: int, delta, floor_zero: bool = False
) -> None:
    """出库绑定项目时累计领用量；清单里没有该材料就补一行。

    floor_zero 用于撤销冲正：理论上一张已确认出库单的领用量必然够扣，
    但历史数据缺行时宁可归零也不要把 used_qty 写成负数。
    """
    row = db.execute(
        select(ProjectMaterial).where(
            ProjectMaterial.project_id == project_id, ProjectMaterial.material_id == material_id
        )
    ).scalar_one_or_none()
    if row is None:
        row = ProjectMaterial(project_id=project_id, material_id=material_id, plan_qty=Decimal("0"), used_qty=Decimal("0"))
        db.add(row)
    total = to_qty((row.used_qty or 0) + to_qty(delta))
    row.used_qty = max(Decimal("0.00"), total) if floor_zero else total
    db.flush()
