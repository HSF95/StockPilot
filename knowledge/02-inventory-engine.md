# 数据模型与库存引擎

这篇讲这套系统的骨架：18 张表怎么分层、为什么只允许一个函数改库存、账实不对时怎么定位。数据库字段的逐条解释在 `docs/database-dictionary.md`，这里只讲设计的理由和自查方法。

## 一、五层结构

18 张表按职责分五层，依赖方向严格单向，下层不知道上层存在：

```
第 5 层  用户与权限      sys_user
第 4 层  配置            dict_type → dict_item
                        code_rule
第 3 层  主数据          warehouse  material  project → project_material
第 2 层  单据            3 类业务单据 × (头表 + 明细表)  = 6 张
                        stocktake + stocktake_item      = 2 张
第 1 层  账本            inventory（当前结存）
                        stock_ledger（变动流水）
```

| 层 | 表 | 特点 |
| --- | --- | --- |
| 账本 | `inventory`、`stock_ledger` | 只由库存引擎写入，业务代码不得直接改 |
| 单据 | `inbound_order/item`、`outbound_order/item`、`transfer_order/item`、`stocktake/item` | 有状态机，草稿态可改，确认后冻结 |
| 主数据 | `warehouse`、`material`、`project`、`project_material` | 被单据引用，只停用不删除 |
| 配置 | `dict_type`、`dict_item`、`code_rule` | 驱动下拉选项与编码规则，改这里会改变录入行为 |
| 用户 | `sys_user` | 账号、密码哈希、角色 |

**为什么分层这么重要**：账本层不知道"入库单"是什么，它只知道"某材料在某仓库加减了多少，因为某个单号"。正因如此，入库、出库、移库、盘点四种业务可以复用同一段库存逻辑；将来加"借出/归还"，也不用碰账本层。

## 二、单据头与明细分表

所有单据都是"头 + 行"两张表：

```
inbound_order          一张单：单号、仓库、状态、制单人、确认时间
  └── inbound_item     多行明细：材料、数量、单价、金额
```

三条理由：

1. **一张单可以有多行**。一次到货往往十几种材料，用一张单表达才符合业务。
2. **头上有状态，行上没有**。状态是整张单的属性，"这张单确认了"意味着所有行一起生效。如果状态放在行上，就会出现"第一行已确认、第二行还是草稿"的荒谬状态。
3. **金额和数量必须分开存**。行的 `amount` 由服务端用 `qty × unit_price` 算出并落库，不信任前端传来的合计——前端可以改，服务端算的才是凭证。

四类单据共用了 `OrderMixin`（单号、状态、制单人、确认人、确认时间、作废时间）和 `ItemMixin`（材料、数量、单价、金额），所以它们的行为高度一致，前端也因此能用同一个页面组件承载三类单据。

## 三、唯一写入入口

这是整套设计里最该记住的一条：

```python
# backend/app/services/stock.py
class StockService:
    @staticmethod
    def change(db, *, material_id, warehouse_id, delta, biz_type, biz_no,
               operator="", remark="", happened_at=None, allow_negative=False) -> Decimal:
        """改库存 + 写流水，二件事不可分离。"""
```

规则：

- `inventory` 的写入**只允许**发生在这个函数里；
- 每次调用必然产生一条 `stock_ledger`，两者在同一个事务、同一行代码路径上；
- 返回变动后的结存值，调用方不需要再去查。

**反例**（真实出现过）：盘点确认时直接写 `item.actual_qty` 并覆盖库存，没有走 `change()`。结果是库存变了、流水没记，账实等式当天就断裂。修正方式是改回"算差异、调 `change()`、流水类型 `ADJUST`"。

判断一段代码有没有违反这条约束，只需搜索：`grep -rn "\.qty *=" backend/app --include=*.py`，命中的行必须全在 `stock.py` 里。

## 四、流水只增不改，且带结存快照

`stock_ledger` 有两个不寻常的字段：

| 字段 | 用途 |
| --- | --- |
| `qty_change` | 本次变动量，正负均可，入库为正、出库为负 |
| `qty_after` | 变动之后的结存 |

存 `qty_after` 看起来是冗余——它完全可以用 `qty_change` 累加出来。但它在两个场景下价值极高：

1. **对账不必扫全表**。查某笔流水当时的结存，直接读，不用 `SUM` 到那一行。
2. **能定位"哪一笔开始错的"**。按时间顺序看 `qty_after` 是否与前一条的 `qty_after + qty_change` 连续，第一个断点就是错误发生的位置。

这也是审计日志的通用做法：**在事实记录里冗余一份当时的状态快照，牺牲一点存储，换回可追溯性。**

## 五、事务与并发

### 事务边界

确认一张单据时，整张单的所有行在**同一个事务**内生效：

```python
def confirm_outbound(db, order, ...):
    # 1. 先整体校验可用量
    for material_id, qty in need.items():
        available = StockService.balance(db, material_id, order.warehouse_id)
        if qty > available:
            raise InsufficientStock(...)
    # 2. 再逐行扣减
    for item in order.items:
        StockService.change(db, delta=-item.qty, ...)
    order.status = CONFIRMED
```

**为什么先校验再扣减**：如果边校验边扣减，扣到第三行发现不够时，前两行已经写了流水，虽然事务可以回滚，但错误信息会指向第三行而不是真正的问题。先整体校验，报错更准，也避免无谓的回滚。

### SQLite 下的并发现实

| 机制 | 设置 | 作用 |
| --- | --- | --- |
| 日志模式 | `PRAGMA journal_mode=WAL` | 读不阻塞写，外部工具（如 DB 浏览器）能在服务运行时查看数据 |
| 外键 | `PRAGMA foreign_keys=ON` | SQLite 默认不检查外键，必须每个连接显式打开 |
| 等待 | `PRAGMA busy_timeout=5000` | 写锁冲突时最多等 5 秒再报错，而不是立刻 `database is locked` |
| 线程 | `check_same_thread=False` | FastAPI 多线程复用连接所需 |

这里有一个必须讲清楚的认知差：`StockService.change()` 里写了 `.with_for_update()`，**在 SQLite 下它是空操作**——SQLite 没有行级锁，整个库只有一个写锁。所以并发安全实际靠"写事务串行"来保证，不是靠行锁。

那为什么还留着？因为它是给 PostgreSQL 准备的。换成 PG 后这行才有真实语义，业务代码一行不用改。这是"为未来留接口"的正确姿势：**语法现在就写对，效果暂时由底层兜住。**

**并发能力的真实上限**：4 人共用一套演示库，SQLite 够用；写入会排队，偶有几百毫秒等待，不会损坏数据。但不要把它当成生产方案——真正的多人并发写入需要 PostgreSQL。

## 六、数量与金额用 Decimal，不用 float

全系统的数量和金额统一 `Numeric(14, 2)`，写入前经 `to_qty()` 规整：

```python
def to_qty(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))
```

两个细节值得记：

- **`Decimal(str(value))` 而不是 `Decimal(value)`**。后者传入浮点数时会把浮点的二进制误差原样带进来，`Decimal(0.1)` 会得到一长串小数。
- **在入口处 quantize**，而不是在展示时格式化。入库时就统一到两位小数，后续累加、比较、求和的误差都可控。

代价是：接口响应里数字要转成 `float` 再输出（JSON 没有 Decimal 类型），转换发生在序列化层，不影响库内精度。

## 七、编码与单号的生成

单号规则存在 `code_rule` 表，而不是硬编码在代码里：

```
前缀 + 日期段 + 定长序号
RK   + 20261120 + 001   →  RK20261120001
```

| 业务 | 前缀 | 日期段 | 样例 |
| --- | --- | --- | --- |
| 仓库 | `WH` | 无 | `WH001` |
| 项目 | `PR` | 两位年 | `PR26004` |
| 入库 | `RK` | 年月日 | `RK20261120001` |
| 出库 | `CK` | 年月日 | `CK20261120001` |
| 移库 | `YK` | 年月日 | `YK20261120001` |
| 盘点 | `PD` | 年月日 | `PD20261120001` |

生成逻辑在 `next_no()` 里，有一个不显眼但重要的行为：**日期段变化时序号自动归零**。跨天不归零会出现 `RK20261120002` 这种看不出日期的单号，人工核对时非常难受。

**并发注意**：`next_no()` 依赖"取号与用号在同一事务内"。SQLite 的写锁让这件事天然成立；换 PG 后需要对该行加锁，否则两个并发请求会拿到同一个号，撞上 `order_no` 的唯一约束。

材料编码是另一套规则：`CL` + 类别两位序号 + 四位类内流水，例如 `CL010001`。类别序号由字典项的排序决定，不在材料表里重复维护——这是为了避免"字典改了顺序，材料编码含义跟着变"的不一致。

## 八、账实校验：三条自查命令

怀疑数据不对时，按顺序跑这三条。全部通过，说明账本没坏。

### 1. 库存是否等于流水累计（最重要）

```sql
SELECT i.material_id, i.warehouse_id, i.qty,
       COALESCE(SUM(l.qty_change), 0) AS ledger_sum
FROM inventory i
LEFT JOIN stock_ledger l
       ON l.material_id = i.material_id
      AND l.warehouse_id = i.warehouse_id
GROUP BY i.id
HAVING ABS(i.qty - COALESCE(SUM(l.qty_change), 0)) > 0.001;
```

**没有返回行 = 通过。** 有返回行说明某处绕过 `StockService.change()` 改了库存，或者有人直接动过数据库。

### 2. 单据明细是否与流水对得上

```sql
-- 已确认的入库单，其明细合计应等于该单号的 IN 流水合计
SELECT o.order_no, SUM(it.qty) AS item_qty,
       (SELECT SUM(qty_change) FROM stock_ledger
         WHERE biz_no = o.order_no AND biz_type = 'IN') AS ledger_qty
FROM inbound_order o JOIN inbound_item it ON it.order_id = o.id
WHERE o.status = 'confirmed'
GROUP BY o.id
HAVING ABS(SUM(it.qty) - (SELECT SUM(qty_change) FROM stock_ledger
         WHERE biz_no = o.order_no AND biz_type = 'IN')) > 0.001;
```

### 3. 流水快照是否连续

按 `id` 顺序检查每行的 `qty_after` 是否等于上一行同材料同仓库的 `qty_after + qty_change`。第一个不连续的位置，就是问题发生的时间点。这一步在排查"数字从哪天开始不对"时特别有用。

项目里已经实现了这三条的自动化版本：`backend/smoke_test.py`（48 项断言），起服务后跑一次即可。

## 九、扩展点

模型预留了但没有实现的能力，以及要实现时该动哪里：

| 想加的能力 | 动哪里 | 难点 |
| --- | --- | --- |
| 库存预占 | 新增 `reservation` 表；`change()` 增加 `reserved` 维度 | 预占的释放时机（超时、作废、确认）容易漏 |
| 批次与效期 | `inventory` 的唯一键加 `batch_no`；流水加批次 | 出库时要选批次，先进先出需要策略 |
| 多计量单位 | 材料表加换算率；单据行记"录入单位 + 基本单位数量" | 换算误差与四舍五入规则 |
| 移动加权平均成本 | 流水加 `unit_cost`、`balance_cost` | 每次变动都要重算均价，性能与精度都要考虑 |
| 多级审批 | 单据状态加 `pending` | 状态机变复杂，所有"只认 confirmed"的地方都要改 |

**共同点**：四项扩展全在账本和单据层，主数据层几乎不动。这是分层设计带来的好处——改动被限制在预期的地方。
