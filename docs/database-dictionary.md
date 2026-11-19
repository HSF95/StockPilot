# 材料仓库管理系统 · 数据库字典

| 项 | 内容 |
| --- | --- |
| 版本 | v1.0 |
| 更新日期 | 2026-11-19 |
| 对应代码 | `backend/app/models/`（8 个模型文件，18 张表） |
| 对应数据库 | SQLite 3，文件 `backend/wms.db`，WAL 模式 |
| 适用范围 | 一期范围：材料档案、入库、出库、移库、盘点、库存追溯、统计与驾驶舱 |
| 维护要求 | 任何增删字段、修改枚举、调整约束，必须同步更新本文档对应小节，并在文末「变更记录」追加一行 |

---

## 一、如何使用这份文档

这份文档解决三个问题：

1. **看到界面上的一个数字，知道它来自哪张表的哪个字段。** 每个模块小节都标了「数据来源」。
2. **看到一张表，知道谁在写它、谁在读它。** 每张表都有「写入入口 / 读取入口」，指到具体的 API 与服务。
3. **改动之前，知道会牵动什么。** 每张表末尾的「注意」写明了已存在的约束与坑。

建议的查阅顺序：先看第二章的全局约定与第三章的表关系图，建立"三类数据"的整体印象；再按模块翻到具体表；写 SQL 时直接看第七章的查询示例。

---

## 二、全局设计约定

### 2.1 三类数据，三种生命期

系统里 18 张表按性质分为三类，理解这一层划分，后面所有表都不用死记。

| 类别 | 表 | 特征 | 能否改 | 能否删 |
| --- | --- | --- | --- | --- |
| **主数据** | `warehouse`、`material`、`project`、`project_material` | 描述"有什么"，被单据引用 | 可改（编码除外） | 只停用，不物理删除 |
| **配置数据** | `dict_type`、`dict_item`、`code_rule`、`sys_user` | 驱动下拉框与单号规则 | 可改 | 可删（有引用检查） |
| **业务数据** | `inbound_order/item`、`outbound_order/item`、`transfer_order/item`、`stocktake/item` | 记录"发生了什么"，头行结构 | 草稿可改，已确认不可改 | 草稿可删，已确认只能作废 |
| **账本数据** | `inventory`、`stock_ledger` | 库存真相与变动痕迹 | `inventory` 只由引擎改；`stock_ledger` 只增不改不删 | 不可删 |

一句话记住核心：**单据是意图，流水是事实，库存是事实的当前累计值。**

### 2.2 通用字段约定

| 约定 | 说明 |
| --- | --- |
| 主键 | 统一 `id INTEGER PRIMARY KEY AUTOINCREMENT`，业务编码另设 `code` 或 `order_no` 唯一索引 |
| 时间戳 | 除 `stock_ledger` 外，所有表都有 `created_at`、`updated_at`，由数据库默认值与 ORM `onupdate` 维护，业务代码不手工赋值 |
| 数量与金额 | 统一 `NUMERIC(14,2)`，代码中为 `Decimal`，服务层 `q2()` 统一量化到两位小数。**禁止用 float 参与计算与存储** |
| 布尔语义 | 不建 boolean 列，统一用 `status INTEGER`：`1` 启用、`0` 停用 |
| 软删除 | 主数据表不做物理删除，只置 `status = 0`，保证历史流水与单据始终有可关联对象 |
| 空字符串 | 文本可选字段一律 `NOT NULL DEFAULT ''`，不存 `NULL`，避免前端出现 `null` 与 `''` 两种空值 |
| 外键 | 全部开启 `PRAGMA foreign_keys = ON`，外键真实生效 |
| 编码生成 | 所有业务编码由服务端生成，前端不生成、不允许修改 |

### 2.3 数值精度与单位

- `qty`（数量）：14 位整数 + 2 位小数。吨、立方米等连续计量单位保留两位小数；"个/套"这类计数单位同样按两位小数存储，只是实际填整数。
- `unit_price`、`amount`、`ref_price`、`safety_stock`：同样 `NUMERIC(14,2)`。
- `amount` 由服务端按 `qty × unit_price` 计算后落库，不信任前端传值。
- 库存不做四舍五入的位置运算，只在写入前 `quantize` 一次，避免 0.30000000000000004 类尾数。

**跨计量单位不可求和**：吨、立方米、块、套混在同一列相加没有业务意义。因此凡是跨材料的汇总（驾驶舱指标、仓库分布、类别分布、趋势），一律用**金额**口径；只有在同一材料内（或同单位筛选后）比较数量才是有效的。库存列表的合计行仅作规模参考，判断库存水平要看金额与安全库存两条线。

### 2.4 表清单总览

| # | 表名 | 中文名 | 所属模块 | 典型行数量级 |
| --- | --- | --- | --- | --- |
| 1 | `dict_type` | 字典类型 | 基础配置 | 十级 |
| 2 | `dict_item` | 字典项 | 基础配置 | 几十 |
| 3 | `code_rule` | 编码规则 | 基础配置 | 6 行固定 |
| 4 | `sys_user` | 系统用户 | 登录 | 十级 |
| 5 | `warehouse` | 仓库 | 仓库管理 | 十级 |
| 6 | `material` | 材料档案 | 基础配置 | 百至千级 |
| 7 | `project` | 项目 | 项目管理 | 十至百级 |
| 8 | `project_material` | 项目材料清单 | 项目管理 | 千级 |
| 9 | `inventory` | 库存账本 | 库存管理 | 材料数 × 仓库数 |
| 10 | `stock_ledger` | 库存流水 | 库存管理 | 增长最快，万级起 |
| 11 | `inbound_order` | 入库单头 | 入库管理 | 千级 |
| 12 | `inbound_item` | 入库单行 | 入库管理 | 万级 |
| 13 | `outbound_order` | 出库单头 | 出库管理 | 千级 |
| 14 | `outbound_item` | 出库单行 | 出库管理 | 万级 |
| 15 | `transfer_order` | 移库单头 | 移库管理 | 百级 |
| 16 | `transfer_item` | 移库单行 | 移库管理 | 千级 |
| 17 | `stocktake` | 盘点单头 | 盘点管理 | 百级 |
| 18 | `stocktake_item` | 盘点单行 | 盘点管理 | 千级 |

---

## 三、表关系总览

### 3.1 结构图

```
                        ┌──────────────┐        ┌──────────────┐
                        │  dict_type   │──1:N──▶│  dict_item   │
                        └──────────────┘        └──────────────┘
                           （类型）                 （项：类别/单位/各类业务类型）

  ┌───────────┐      ┌────────────┐        ┌──────────────┐
  │ warehouse │      │  material  │        │   project    │
  └─────┬─────┘      └──────┬─────┘        └──────┬───────┘
        │ 1:N               │ 1:N                 │ 1:N
        │                   │                     ▼
        │                   │            ┌──────────────────┐
        │                   │            │ project_material │
        │                   │            └──────────────────┘
        │                   │              （计划量 / 已领量）
        │                   │
        ├──────────┬────────┴─────────┬──────────────┐
        ▼          ▼                  ▼              ▼
  ┌──────────┐ ┌──────────┐   ┌─────────────┐  ┌──────────────┐
  │ inbound  │ │ outbound │   │  transfer   │  │  stocktake   │
  │ _order   │ │ _order   │   │  _order     │  │              │
  └────┬─────┘ └────┬─────┘   └──────┬──────┘  └──────┬───────┘
       │1:N          │1:N            │1:N              │1:N
       ▼             ▼               ▼                 ▼
  inbound_item  outbound_item  transfer_item    stocktake_item
       │             │               │                 │
       └─────────────┴───────┬───────┴─────────────────┘
                             │ 确认时统一经 StockService.change()
                             ▼
                    ┌─────────────────┐        ┌────────────────┐
                    │    inventory    │◀──校验──│  stock_ledger  │
                    │ （材料 × 仓库） │        │  （只增不改）  │
                    └─────────────────┘        └────────────────┘

  ┌──────────┐        ┌────────────┐
  │ code_rule│        │  sys_user  │
  └──────────┘        └────────────┘
   （生成单号）          （登录与角色）
```

### 3.2 关系清单

| 关系 | 基数 | 说明 |
| --- | --- | --- |
| `dict_type` → `dict_item` | 1:N | 通过 `type_code` 关联，非外键（字典项允许先建后补类型，应用层校验） |
| `material` → `inventory` | 1:N | 一种材料在多个仓库各有一行库存 |
| `warehouse` → `inventory` | 1:N | 一个仓库有多行库存 |
| `inventory` 唯一键 | (material_id, warehouse_id) | 决定"材料 × 仓库"只有一行，是账本唯一性根基 |
| `material` → `stock_ledger` | 1:N | 每次变动一行 |
| 单据头 → 单据行 | 1:N | 四类单据结构一致，行表通过 `order_id` 回指 |
| `project` → `outbound_order` | 1:N | 项目领用出库挂项目；其余出库类型 `project_id` 为空 |
| `project` → `project_material` | 1:N | 一个项目一份材料清单，`(project_id, material_id)` 唯一 |
| `transfer_order` → `warehouse` | 2 个外键 | `from_warehouse_id` 与 `to_warehouse_id` 分别指向仓库表 |
| `stocktake` → `stocktake_item` | 1:N | `(order_id, material_id)` 唯一，一张盘点单里同一材料只能出现一次 |

### 3.3 业务动作与触表的对应关系

这张表回答"我点一下确认，数据库里到底发生了什么"。

| 业务动作 | 同一事务内写入的表 | 先读取校验的表 | 幂等/拦截 |
| --- | --- | --- | --- |
| 新建入库单（草稿） | `inbound_order`、`inbound_item`、`code_rule`（序号 +1） | `warehouse`、`material` | 材料必须启用，同单同材料不可重复行 |
| 确认入库 | `inventory`（+）、`stock_ledger`（IN）、`inbound_order`（状态/确认人/时间） | `inbound_order.status` 必须为 draft | 已确认再确认抛 40011 |
| 确认出库 | `inventory`（−）、`stock_ledger`（OUT）、`outbound_order`、`project_material.used_qty`（+） | `inventory`（可用量）、`project` | 可用量不足整单回滚，返回 40010 |
| 确认移库 | `inventory`（移出 −、移入 + 两行）、`stock_ledger`（TRANSFER_OUT、TRANSFER_IN 两条）、`transfer_order` | 移出仓可用量 | 同仓拦截；两侧同事务，不出现单边 |
| 确认盘点 | `inventory`（按差异调整）、`stock_ledger`（ADJUST）、`stocktake`、`stocktake_item.diff_qty` | 台账快照 `book_qty` | 差异为 0 的行不写流水 |
| 作废单据 | `inventory`（反向）、`stock_ledger`（反向同 biz_type，备注"作废冲正"）、单据 `status=voided` | 单据必须为 confirmed | 已作废不可再作废 |
| 删除草稿 | 单据头 + 行（级联删除） | 单据必须为 draft | 已确认单据不可删 |
| 维护项目计划 | `project_material`（覆盖式） | `project`、`material` | 已领用量 `used_qty` 不清零 |

---

## 四、基础配置类表

### 4.1 `dict_type` 字典类型

**用途**：定义有哪些"下拉选项组"，是字典的两级结构中的第一级。

**所属模块**：基础配置 → 数据字典。

**写入入口**：`POST/PUT/DELETE /api/dict/types`（管理员）。
**读取入口**：`GET /api/dict/types`、`GET /api/dict/options`（前端启动时整包取一次并缓存）。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `type_code` | VARCHAR(32) | 否 | — | 类型编码 | 唯一。程序里按此编码取选项，**一经使用不可修改** |
| `type_name` | VARCHAR(64) | 否 | — | 类型名称 | 界面显示用，可改 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | |
| `status` | INTEGER | 否 | `1` | 状态 | 1 启用 / 0 停用 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`type_code` 唯一。

**注意**：删除类型前必须先删掉其下所有字典项，接口返回 40003，避免出现"孤儿字典项"。

### 4.2 `dict_item` 字典项

**用途**：字典的第二级，系统里所有"枚举"都落在这张表，代码中不写死枚举值。

**所属模块**：基础配置 → 数据字典。被材料类别、计量单位、入库类型、出库类型、仓库类型、移库原因六处引用。

**写入入口**：`POST/PUT/DELETE /api/dict/items`（管理员）。
**读取入口**：`GET /api/dict/items?type_code=`、`GET /api/dict/options`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `type_code` | VARCHAR(32) | 否 | — | 所属字典类型 | 对应 `dict_type.type_code` |
| `item_code` | VARCHAR(32) | 否 | — | 项编码 | 业务表里存的就是这个值（如 `purchase`、`t`、`01`） |
| `item_name` | VARCHAR(64) | 否 | — | 项名称 | 界面显示（如"采购入库""吨""主材"） |
| `sort` | INTEGER | 否 | `0` | 排序号 | 升序，决定下拉框顺序；**材料类别的排序号同时决定材料编码中的类别位** |
| `status` | INTEGER | 否 | `1` | 状态 | 1 启用 / 0 停用 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`(type_code, item_code)` 唯一；`type_code` 普通索引。

**系统内置的六个字典类型**：

| type_code | 含义 | 内置项（item_code / item_name） |
| --- | --- | --- |
| `material_category` | 材料类别 | 01 主材、02 辅材、03 周转材料、04 低值易耗 |
| `unit` | 计量单位 | t 吨、m3 立方米、m 米、m2 平方米、pcs 个、set 套、kg 千克 |
| `inbound_type` | 入库类型 | purchase 采购入库、return 退料入库、surplus 盘盈入库、other 其他入库 |
| `outbound_type` | 出库类型 | project 项目领用、scrap 报废出库、loss 盘亏出库、other 其他出库 |
| `warehouse_type` | 仓库类型 | center 中心库、site 现场库、turnover 周转库 |
| `transfer_reason` | 移库原因 | allocate 调拨、borrow 借用、centralize 集中管理 |

**注意**：
- 修改 `item_name` 不影响历史单据，因为单据存的是 `item_code`，展示时再回字典翻译。字典项被删除后，历史单据的该字段会显示为原始编码。
- **`material_category` 的 `sort` 参与材料编码生成**。调整排序会让新材料的编码类别位变化，已生成的编码不变，因此投产后再调整排序会造成新旧编码不一致。确需调整时，先停用旧类别、新增类别。

### 4.3 `code_rule` 编码规则

**用途**：定义各类业务单号的生成方式，是"单号唯一"的唯一实现处。

**所属模块**：基础配置 → 编码规则（P1 页面，接口已就绪）。
**写入入口**：`PUT /api/code-rules/{id}`（管理员）；`current_seq`/`seq_date` 由建单服务内部改动。
**读取入口**：`GET /api/code-rules`、`GET /api/code-rules/{biz_type}/preview`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `biz_type` | VARCHAR(32) | 否 | — | 业务类型 | 唯一。取值 `warehouse`/`project`/`inbound`/`outbound`/`transfer`/`stocktake` |
| `biz_name` | VARCHAR(64) | 否 | `''` | 业务名称 | 如"入库单" |
| `prefix` | VARCHAR(16) | 否 | — | 单号前缀 | WH、PR、RK、CK、YK、PD |
| `date_format` | VARCHAR(16) | 否 | `yyyyMMdd` | 日期段格式 | `none` 无日期、`yy` 两位年、`yyyyMMdd` 八位日期 |
| `seq_length` | INTEGER | 否 | `3` | 流水号长度 | 不足位左补 0，如 003 |
| `current_seq` | INTEGER | 否 | `0` | 当日已用序号 | 生成单号时 +1；跨日归零 |
| `seq_date` | VARCHAR(16) | 否 | `''` | 序号所属日期段 | 与当前日期段不一致即判定跨日，先归零再 +1 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`biz_type` 唯一。

**单号构成**：`prefix + 日期段 + 定长序号`，例如 `RK20261119003`。

**注意**：
- 上表中的六条规则由 `seed.py` 初始化，**不要删除**，否则对应业务无法建单（接口会报"未配置编码规则"）。
- 序号自增在事务内完成，SQLite 由写锁串行化；若改为 PostgreSQL，需要在该行加 `SELECT ... FOR UPDATE`。
- 修改 `prefix` 或 `seq_length` 只影响后续单号，历史单号不变。
- 预览接口不消耗序号，可放心用于界面提示。

---

## 五、主数据表

### 5.1 `warehouse` 仓库

**用途**：空间维度的主数据。所有库存、单据都挂在某个仓库上。

**所属模块**：仓库管理 → 仓库列表；被入库、出库、移库、库存查询、盘点、驾驶舱引用。

**写入入口**：`POST/PUT /api/warehouses`、`PATCH /api/warehouses/{id}/status`、`DELETE /api/warehouses/{id}`（均需管理员）。
**读取入口**：`GET /api/warehouses`（分页列表）、`/api/warehouses/options`（下拉）。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `code` | VARCHAR(32) | 否 | — | 仓库编码 | 唯一。留空时自动生成 `WH` + 3 位流水 |
| `name` | VARCHAR(64) | 否 | — | 仓库名称 | 如"中心材料库" |
| `type_code` | VARCHAR(32) | 否 | `''` | 仓库类型 | 取自字典 `warehouse_type`：center/site/turnover |
| `location` | VARCHAR(128) | 否 | `''` | 所在位置 | 地址或桩号描述 |
| `manager` | VARCHAR(32) | 否 | `''` | 仓管员 | 姓名，作为该仓单据的默认操作人来源 |
| `status` | INTEGER | 否 | `1` | 状态 | 1 启用 / 0 停用。停用后不出现在开单下拉框，不可作为移库对象 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`code` 唯一索引。

**注意**：
- 删除前置检查：存在非零库存则拒绝（40022）；被任意历史单据引用则拒绝（40023）。实际使用中**应当只停用不删除**。
- 停用不会影响历史单据的展示与统计，只影响新单据的可选范围。

### 5.2 `material` 材料档案

**用途**：系统的**管理主体**。入库、出库、移库、盘点、库存、统计全部围绕这张表展开。

**所属模块**：基础配置 → 材料档案；被所有单据行、库存账本、项目材料清单引用。

**写入入口**：`POST/PUT /api/materials`、`PATCH /api/materials/{id}/status`、`DELETE /api/materials/{id}`（均需管理员）。
**读取入口**：`GET /api/materials`、`/api/materials/options?warehouse_id=`（可带出可用量）、`/api/materials/next-code`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | 单据行、流水、库存均引用此 id |
| `code` | VARCHAR(32) | 否 | — | 材料编码 | 唯一。`CL` + 类别两位序号 + 4 位流水，如 `CL020001` |
| `name` | VARCHAR(100) | 否 | — | 材料名称 | 如"螺纹钢筋" |
| `spec` | VARCHAR(100) | 否 | `''` | 规格型号 | 如"HRB400 φ12"，与名称共同构成唯一识别 |
| `unit` | VARCHAR(16) | 否 | `''` | 计量单位 | 取自字典 `unit`，如 t、m3、pcs |
| `category_code` | VARCHAR(32) | 否 | `''` | 材料类别 | 取自字典 `material_category`，如 01、02 |
| `safety_stock` | NUMERIC(14,2) | 否 | `0` | 安全库存 | 低于此值进入库存预警；为 0 表示不预警。判定口径是**该材料全系统合计库存**，不是单个仓库的库存 |
| `ref_price` | NUMERIC(14,2) | 否 | `0` | 参考单价 | 建单时若未填单价则取此值；用于库存金额估算，非财务成本。驾驶舱的库存总额按此价实时计算 |
| `status` | INTEGER | 否 | `1` | 状态 | 1 启用 / 0 停用。停用后不可开新单，历史数据保留 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`code` 唯一索引；应用层校验"名称 + 规格"不重复（40034）。

**编码规则详解**：

```
CL 02 0001
│  │  └── 该类别下第 4 位流水，按已有最大编码 +1
│  └───── 类别位：取 material_category 字典项的排序号（01→01，02→02 …）
└──────── 固定前缀
```

**注意**：
- 编码一旦生成不可修改；类别也不可修改（40035）。需要换类别时，新建材料并停用原材料。
- 删除前置检查：被单据行、盘点行、项目清单任一处引用则拒绝（40037）；仍有库存则拒绝（40038）。
- `ref_price` 变动会立即影响库存金额与驾驶舱的库存总额（金额 = 各仓 qty × 当前 ref_price 汇总），因此它不是"历史成本"，而是"当前估值"。

### 5.3 `project` 项目

**用途**：消耗维度的主数据。用于回答"这批料用到哪个工程上"。

**所属模块**：项目管理 → 项目列表 / 项目详情；被出库单（项目领用）与项目用料分析引用。

**写入入口**：`POST/PUT /api/projects`、`PATCH /api/projects/{id}/status`、`DELETE /api/projects/{id}`（管理员）。
**读取入口**：`GET /api/projects`、`/api/projects/options`、`/api/projects/{id}`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `code` | VARCHAR(32) | 否 | — | 项目编码 | 唯一。自动生成 `PR` + 两位年 + 3 位流水，如 `PR26001` |
| `name` | VARCHAR(100) | 否 | — | 项目名称 | |
| `manager` | VARCHAR(32) | 否 | `''` | 项目负责人 | |
| `start_date` | DATE | 是 | NULL | 开工日期 | 可空；有值时不得晚于竣工日期 |
| `end_date` | DATE | 是 | NULL | 竣工日期 | 可空 |
| `status` | INTEGER | 否 | `1` | 状态 | 1 在建 / 0 停用。停用后不可再作为领用对象 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`code` 唯一索引。

**注意**：删除前置检查：已被出库单引用则拒绝（40043），只能停用。

### 5.4 `project_material` 项目材料清单

**用途**：项目维度的材料计划与实耗对照表。回答"这个项目计划用多少、实际领了多少、进度如何"。

**所属模块**：项目管理 → 项目详情 → 材料清单 / 用料进度。
**写入入口**：`PUT /api/projects/{id}/materials`（覆盖式维护）、出库确认时自动累加 `used_qty`（由 `StockService._accumulate_project_usage` 完成）。
**读取入口**：`GET /api/projects/{id}/materials`、`GET /api/stats/project-usage`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `project_id` | INTEGER | 否 | — | 项目 id | 外键 → `project.id` |
| `material_id` | INTEGER | 否 | — | 材料 id | 外键 → `material.id` |
| `plan_qty` | NUMERIC(14,2) | 否 | `0` | 计划用量 | 项目预算口径，人工维护 |
| `used_qty` | NUMERIC(14,2) | 否 | `0` | 累计领用量 | **系统自动累计**：出库确认 +qty，作废 −qty。不要手工改 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`(project_id, material_id)` 唯一；两列各有普通索引。

**派生指标**（不落库，查询时计算）：

- 剩余量 `remain_qty = plan_qty − used_qty`
- 用料进度 `progress = used_qty / plan_qty × 100%`（`plan_qty = 0` 时记 0）

**注意**：
- 出库单**绑定项目**时才会累加；`out_type != 'project'` 的出库不影响此表。
- 已领用量超过计划量时系统只提示不拦截（PRD F3 明确"超出计划用量时提示但不拦截"）。
- 覆盖式维护接口不会清零 `used_qty`；删除清单行也不会删除对应的历史出库流水。

---

## 六、库存账本类表

### 6.1 `inventory` 库存账本

**用途**：全系统**唯一的库存真相**。任何时点问"某材料在某仓有多少"，答案只来自这张表。

**所属模块**：库存管理 → 库存查询、库存预警；驾驶舱指标条与仓库分布。
**写入入口**：**只允许** `backend/app/services/stock.py::StockService.change()` 写入。业务代码、接口层都不得直接 update 本表。
**读取入口**：`GET /api/inventory`、`/api/inventory/summary`、`/api/inventory/alerts`、`/api/inventory/by-warehouse`、`/api/inventory/by-category`、`/api/inventory/{material_id}/by-warehouse`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `material_id` | INTEGER | 否 | — | 材料 id | 外键 → `material.id` |
| `warehouse_id` | INTEGER | 否 | — | 仓库 id | 外键 → `warehouse.id` |
| `qty` | NUMERIC(14,2) | 否 | `0` | 当前结存数量 | 正常业务下**不得为负**；等于该材料该仓全部流水 `qty_change` 之和 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | 该"材料 × 仓库"第一次发生业务时建立 |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | 每次变动自动刷新 |

**索引与约束**：
- 唯一键 `uq_inventory_material_wh (material_id, warehouse_id)`——账本唯一性的根基，同一材料同一仓库只能有一行。
- 两列各有普通索引。

**注意**：
- 本表**没有仓库名称、材料名称**，展示时需 join `material`、`warehouse`。这是刻意设计：名称改动不影响账本。
- 库存行的"删除"不存在。数量归零后行保留，用于保留历史关联。
- 校验查询见 8.2。

### 6.2 `stock_ledger` 库存流水

**用途**：库存变动的**事实记录**，只增不改不删。既是审计依据，也是所有报表的数据源。

**所属模块**：库存管理 → 库存流水；统计报表（收发存、消耗排行、趋势）；驾驶舱 7 日趋势。
**写入入口**：同样只能经 `StockService.change()`。
**读取入口**：`GET /api/inventory/ledger`、`/api/stats/receipt-issue`、`/api/stats/material-trend`、`/api/dashboard/overview`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | 自增即时间顺序 |
| `material_id` | INTEGER | 否 | — | 材料 id | 外键 → `material.id` |
| `warehouse_id` | INTEGER | 否 | — | 仓库 id | 外键 → `warehouse.id` |
| `biz_type` | VARCHAR(16) | 否 | — | 业务类型 | `IN` 入库、`OUT` 出库、`TRANSFER_OUT` 移出、`TRANSFER_IN` 移入、`ADJUST` 盘点调整 |
| `biz_no` | VARCHAR(32) | 否 | `''` | 来源单号 | 如 `RK20261119001`；同一张单据的多条流水用同一 `biz_no` 串联 |
| `qty_change` | NUMERIC(14,2) | 否 | — | 变动数量 | **带符号**：入库/移入为正，出库/移出为负，盘点按差异正负 |
| `qty_after` | NUMERIC(14,2) | 否 | — | 变动后结存 | 写入瞬间的库存快照，用于逐笔对账 |
| `operator` | VARCHAR(32) | 否 | `''` | 操作人 | 确认单据的登录用户显示名；作废时为作废操作人 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | 作废流水写"作废冲正"，盘点写"盘点调整" |
| `created_at` | DATETIME | 否 | — | 发生时间 | **业务发生时间**，非插入时间。补录历史数据时可指定 |

**索引**：
- `ix_ledger_material_wh (material_id, warehouse_id)`——按材料查流水、账实核对
- `ix_ledger_biz_no (biz_no)`——按单号查全一张单据的变动
- `ix_ledger_created (created_at)`——按时间区间出报表

**注意**：
- **没有 `updated_at`**，这是刻意的：流水不可修改。
- 唯一能产生"反方向流水"的场景是作废单据，此时写一条同 `biz_type`、相反 `qty_change` 的新流水，而不是删除原流水。
- 移库在同一张单据下产生两条流水：移出仓 `TRANSFER_OUT`（负）、移入仓 `TRANSFER_IN`（正），`biz_no` 相同。
- 报表只认这张表，不认单据表——因为单据表只有"意向数量"，流水才是"实际发生"。

---

## 七、单据类表

### 7.0 四类单据的公共结构

入库、出库、移库、盘点采用统一的"头 + 行"结构，字段语义一致，便于复用列表、表单、详情三套页面模板。

**单据头公共字段**（四张头表都有）：

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `order_no` | VARCHAR(32) | 否 | — | 单号 | 唯一索引。按 `code_rule` 生成，前端不可指定 |
| `status` | VARCHAR(16) | 否 | `draft` | 单据状态 | `draft` 草稿 / `confirmed` 已确认 / `voided` 已作废 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | |
| `created_by` | VARCHAR(32) | 否 | `''` | 制单人 | 登录用户显示名 |
| `confirmed_by` | VARCHAR(32) | 否 | `''` | 确认人 | 确认时写入 |
| `confirmed_at` | DATETIME | 是 | NULL | 确认时间 | 确认时写入；报表按此时间归期 |
| `voided_at` | DATETIME | 是 | NULL | 作废时间 | 作废时写入 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**单据行公共字段**（四张行表都有）：

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `order_id` | INTEGER | 否 | — | 所属单据 id | 外键 → 对应头表，级联删除 |
| `material_id` | INTEGER | 否 | — | 材料 id | 外键 → `material.id` |
| `qty` | NUMERIC(14,2) | 否 | — | 数量 | 必须 > 0 |
| `unit_price` | NUMERIC(14,2) | 否 | `0` | 单价 | 留空取 `material.ref_price` |
| `amount` | NUMERIC(14,2) | 否 | `0` | 金额 | 服务端按 `qty × unit_price` 计算 |
| `remark` | VARCHAR(255) | 否 | `''` | 行备注 | |

**状态机**（四类单据一致）：

```
              ┌──────── 可修改、可删除、不占库存
              ▼
          ┌────────┐   confirm    ┌───────────┐   void    ┌────────┐
  新建 ──▶│ draft  │─────────────▶│ confirmed │──────────▶│ voided │
          └────────┘              └───────────┘           └────────┘
              │                        │                       │
              └── 删除（不写流水）      └── 反向冲正后置作废     └── 终态
```

### 7.1 `inbound_order` 入库单头

**用途**：记录一次收货。材料从"外部"进入某仓库。

**所属模块**：入库管理 → 入库单列表 / 新建 / 详情。

**写入入口**：`POST /api/inbounds`、`PUT /api/inbounds/{id}`、`POST /api/inbounds/{id}/confirm`、`POST /api/inbounds/{id}/void`、`DELETE /api/inbounds/{id}`。
**读取入口**：`GET /api/inbounds`、`GET /api/inbounds/{id}`；驾驶舱"最近单据"。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `warehouse_id` | INTEGER | 否 | — | 收货仓库 | 外键 → `warehouse.id`，整单所有行进同一仓库 |
| `in_type` | VARCHAR(32) | 否 | `purchase` | 入库类型 | 取自字典 `inbound_type`：purchase/return/surplus/other |
| `supplier` | VARCHAR(128) | 否 | `''` | 供应商 | 文本，不做供应商主数据（一期范围外） |
| `order_no` … `updated_at` | — | — | — | 公共字段 | 见 7.0 |

**索引与约束**：`order_no` 唯一；`warehouse_id` 普通索引。

### 7.2 `inbound_item` 入库单行

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `order_id` | INTEGER | 否 | — | 所属入库单 | 外键 → `inbound_order.id` |
| `material_id` / `qty` / `unit_price` / `amount` / `remark` | — | — | — | 行公共字段 | 见 7.0 |

**索引**：`order_id`、`material_id` 各一个普通索引。

**注意**：同一张单据内同一材料只允许一行（服务端 40052 拦截），需要多批次时分行到不同单据或合并数量。

### 7.3 `outbound_order` 出库单头

**用途**：记录一次发料。材料离开仓库，可能归属某个项目。

**所属模块**：出库管理 → 出库单列表 / 新建 / 详情；项目详情"领用记录"。

**写入入口**：`POST /api/outbounds`、`PUT /api/outbounds/{id}`、`POST /api/outbounds/{id}/confirm`、`POST /api/outbounds/{id}/void`、`DELETE /api/outbounds/{id}`。
**读取入口**：`GET /api/outbounds`、`GET /api/outbounds/{id}`、`GET /api/projects/{id}/usage`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `warehouse_id` | INTEGER | 否 | — | 出库仓库 | 外键 → `warehouse.id` |
| `out_type` | VARCHAR(32) | 否 | `project` | 出库类型 | 取自字典 `outbound_type`：project/scrap/loss/other |
| `project_id` | INTEGER | **是** | NULL | 所属项目 | 外键 → `project.id`。`out_type = project` 时**必填**；其他类型必须为空 |
| `order_no` … `updated_at` | — | — | — | 公共字段 | 见 7.0 |

**索引与约束**：`order_no` 唯一；`warehouse_id`、`project_id` 普通索引。

**注意**：
- `project_id` 是唯一可空的业务外键，空值本身就是业务语义（"非项目领用"），不要用 0 代替。
- 确认时会同步累加 `project_material.used_qty`；作废时反向扣回。若项目清单中没有该材料，系统会自动补一行（`plan_qty = 0`）。

### 7.4 `outbound_item` 出库单行

结构与 `inbound_item` 完全一致，字段含义见 7.0。索引：`order_id`、`material_id`。

### 7.5 `transfer_order` 移库单头

**用途**：记录一次仓库间调拨。**双仓库结构**是它区别于其他三类单据的标志。

**所属模块**：移库管理 → 移库单列表 / 新建 / 详情。

**写入入口**：`POST /api/transfers`、`PUT /api/transfers/{id}`、`POST /api/transfers/{id}/confirm`、`POST /api/transfers/{id}/void`、`DELETE /api/transfers/{id}`。
**读取入口**：`GET /api/transfers`、`GET /api/transfers/{id}`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `from_warehouse_id` | INTEGER | 否 | — | 移出仓库 | 外键 → `warehouse.id` |
| `to_warehouse_id` | INTEGER | 否 | — | 移入仓库 | 外键 → `warehouse.id`，**不得与移出仓库相同** |
| `reason` | VARCHAR(32) | 否 | `''` | 移库原因 | 取自字典 `transfer_reason`：allocate/borrow/centralize |
| `order_no` … `updated_at` | — | — | — | 公共字段 | 见 7.0 |

**索引与约束**：`order_no` 唯一；两个仓库列各有普通索引。

**注意**：
- 本表有两个指向 `warehouse` 的外键，写关联查询时必须显式指定 `foreign_keys`，否则 SQLAlchemy 无法判断该 join 哪一个。
- 移库**不改变全系统总量**，只改变仓库分布，因此不参与"消耗"统计。任何把 `TRANSFER_OUT` 计入出库消耗的报表都是错的。

### 7.6 `transfer_item` 移库单行

结构与 `inbound_item` 一致。字段含义见 7.0。

**注意**：行上不区分方向，方向由头表的 `from/to` 决定；确认时由引擎为每行生成一负一正两条流水。

### 7.7 `stocktake` 盘点单头

**用途**：记录一次库存盘点。盘点开始时冻结账面快照，确认时按差异调整库存。

**所属模块**：盘点管理 → 盘点单列表 / 盘点作业 / 差异确认。

**写入入口**：`POST /api/stocktakes`（发起并冻结快照）、`PUT /api/stocktakes/{id}/items`（录入实盘数）、`POST /api/stocktakes/{id}/confirm`、`POST /api/stocktakes/{id}/void`、`DELETE /api/stocktakes/{id}`。
**读取入口**：`GET /api/stocktakes`、`GET /api/stocktakes/{id}`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `order_no` | VARCHAR(32) | 否 | — | 单号 | 唯一，`PD` + 日期 + 流水 |
| `warehouse_id` | INTEGER | 否 | — | 盘点仓库 | 外键 → `warehouse.id`，一次只盘一个仓库 |
| `status` | VARCHAR(16) | 否 | `draft` | 状态 | draft / confirmed / voided |
| `remark` / `created_by` / `confirmed_by` / `confirmed_at` / `voided_at` / `created_at` / `updated_at` | — | — | — | 公共字段 | 见 7.0 |

**索引与约束**：`order_no` 唯一；`warehouse_id` 普通索引。

**注意**：盘点单与其他单据的差异在于"发起即锁定快照"——`draft` 状态下库存仍可被其他单据变动，但本单的差异计算始终以 `book_qty` 为准。

### 7.8 `stocktake_item` 盘点单行

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `order_id` | INTEGER | 否 | — | 所属盘点单 | 外键 → `stocktake.id` |
| `material_id` | INTEGER | 否 | — | 材料 id | 外键 → `material.id` |
| `book_qty` | NUMERIC(14,2) | 否 | `0` | 账面数（快照） | 发起盘点瞬间的库存，**此后不随库存变化** |
| `actual_qty` | NUMERIC(14,2) | 否 | `0` | 实盘数 | 人工录入，默认等于账面数 |
| `diff_qty` | NUMERIC(14,2) | 否 | `0` | 差异数量 | `= actual_qty − book_qty`，录入时实时计算；确认时再算一次 |
| `remark` | VARCHAR(255) | 否 | `''` | 备注 | 确认时若期间账面已变化，写入提示文字 |

**索引与约束**：`(order_id, material_id)` 唯一；两列各有普通索引。

**注意**：
- 确认时按 `diff_qty` 生成 `ADJUST` 流水；`diff_qty = 0` 的行不写流水。
- 若盘点期间发生了其他出入库，账面数已变，但调整量仍按快照差异执行——这是 PRD 第 3.4 节"快照原则"的直接体现。此时期末库存 = 快照账面 + 期间变动 + 差异，可能会与实盘数不一致，属于设计接受的偏差，需通过再次盘点收敛。

---

## 八、用户与权限表

### 8.1 `sys_user` 系统用户

**用途**：登录鉴权与角色区分。一期只有"管理员 / 普通用户"两层。

**所属模块**：登录页；所有需要鉴权的接口。

**写入入口**：一期无用户管理界面，由 `seed.py` 初始化；后续可用脚本或二期界面对 `password_hash` 与 `role` 写入。
**读取入口**：`POST /api/auth/login`、`GET /api/auth/me`。

| 字段 | 类型 | 可空 | 默认 | 中文含义 | 说明与取值 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | 否 | 自增 | 主键 | |
| `username` | VARCHAR(32) | 否 | — | 登录账号 | 唯一索引 |
| `password_hash` | VARCHAR(128) | 否 | — | 密码哈希 | bcrypt 结果，**绝不存明文**；长度足够容纳 60 字符哈希与算法前缀 |
| `display_name` | VARCHAR(32) | 否 | `''` | 显示名 | 写入单据 `created_by`、流水 `operator` |
| `role` | VARCHAR(16) | 否 | `admin` | 角色 | `admin` 管理员（可维护基础配置）、`user` 普通用户（只能操作单据） |
| `status` | INTEGER | 否 | `1` | 状态 | 1 启用 / 0 停用；停用后登录返回 403 |
| `created_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 创建时间 | |
| `updated_at` | DATETIME | 否 | CURRENT_TIMESTAMP | 更新时间 | |

**索引与约束**：`username` 唯一索引。

**初始账号**：`admin / admin123`（由 `seed.py` 写入，投产前必须改）。

**注意**：角色只影响"基础配置维护"这一层。所有登录用户都可以建单、确认、作废，这是 PRD F8 的明确边界，不做细粒度数据权限。

---

## 九、枚举与状态值域汇总

### 9.1 单据状态

| 值 | 中文 | 可执行动作 | 是否占库存 |
| --- | --- | --- | --- |
| `draft` | 草稿 | 修改、删除、确认 | 否 |
| `confirmed` | 已确认 | 作废 | 是 |
| `voided` | 已作废 | 无（终态） | 否（已反向冲正） |

### 9.2 流水业务类型

| 值 | 中文 | `qty_change` 符号 | 产生场景 |
| --- | --- | --- | --- |
| `IN` | 入库 | 正 | 入库单确认；作废时产生负值冲正 |
| `OUT` | 出库 | 负 | 出库单确认；作废时产生正值冲正 |
| `TRANSFER_OUT` | 移出 | 负 | 移库单确认（移出仓） |
| `TRANSFER_IN` | 移入 | 正 | 移库单确认（移入仓） |
| `ADJUST` | 盘点调整 | 正或负 | 盘点确认，按差异 |

### 9.3 启用状态

| 值 | 含义 | 影响 |
| --- | --- | --- |
| `1` | 启用 | 出现在下拉框，可被新单据引用 |
| `0` | 停用 | 不出现在下拉框，不可开新单，历史数据不受影响 |

### 9.4 角色

| 值 | 含义 | 权限 |
| --- | --- | --- |
| `admin` | 管理员 | 全部业务接口 + 基础配置维护 + 档案增删改 |
| `user` | 普通用户 | 业务接口读写（建单、确认、作废、查询），基础配置只读 |

### 9.5 编码规则日期格式

| 值 | 含义 | 示例（2026-11-19） |
| --- | --- | --- |
| `none` | 无日期段 | WH001 |
| `yy` | 两位年 | PR26001 |
| `yyyyMMdd` | 八位日期 | RK20261119001 |

---

## 十、校验规则与核对 SQL

以下 SQL 可直接在 Navicat / DB Browser for SQLite 中执行，用于巡检数据质量。

### 10.1 账实恒等式（最重要的一条）

> 任一「材料 × 仓库」的 `inventory.qty` 必须等于该组合全部 `stock_ledger.qty_change` 之和。

```sql
-- 返回行即代表账实不符，正常情况下应为 0 行
SELECT i.material_id, i.warehouse_id, i.qty AS 账面, COALESCE(l.total, 0) AS 流水累计
FROM inventory i
LEFT JOIN (
    SELECT material_id, warehouse_id, SUM(qty_change) AS total
    FROM stock_ledger GROUP BY material_id, warehouse_id
) l ON l.material_id = i.material_id AND l.warehouse_id = i.warehouse_id
WHERE ROUND(i.qty, 2) <> ROUND(COALESCE(l.total, 0), 2);
```

### 10.2 无主流水（流水有、库存行无）

```sql
SELECT l.material_id, l.warehouse_id, SUM(l.qty_change) AS 累计
FROM stock_ledger l
LEFT JOIN inventory i ON i.material_id = l.material_id AND i.warehouse_id = l.warehouse_id
WHERE i.id IS NULL
GROUP BY l.material_id, l.warehouse_id
HAVING ROUND(SUM(l.qty_change), 2) <> 0;
```

### 10.3 负库存

```sql
SELECT i.*, m.name, m.spec, w.name AS 仓库
FROM inventory i
JOIN material m ON m.id = i.material_id
JOIN warehouse w ON w.id = i.warehouse_id
WHERE i.qty < 0;
```

### 10.4 单据与流水对照（确认了却没动库存）

```sql
-- 已确认但没有任何流水的单据
SELECT 'inbound' AS 类型, o.order_no FROM inbound_order o
LEFT JOIN stock_ledger l ON l.biz_no = o.order_no AND l.biz_type = 'IN'
WHERE o.status = 'confirmed' GROUP BY o.id HAVING COUNT(l.id) = 0
UNION ALL
SELECT 'outbound', o.order_no FROM outbound_order o
LEFT JOIN stock_ledger l ON l.biz_no = o.order_no AND l.biz_type = 'OUT'
WHERE o.status = 'confirmed' GROUP BY o.id HAVING COUNT(l.id) = 0;
```

### 10.5 移库守恒

```sql
-- 每张移库单：移出总量应等于移入总量
SELECT o.order_no,
       SUM(CASE WHEN l.biz_type = 'TRANSFER_OUT' THEN -l.qty_change ELSE 0 END) AS 移出,
       SUM(CASE WHEN l.biz_type = 'TRANSFER_IN'  THEN  l.qty_change ELSE 0 END) AS 移入
FROM transfer_order o
JOIN stock_ledger l ON l.biz_no = o.order_no
WHERE o.status = 'confirmed'
GROUP BY o.id
HAVING 移出 <> 移入;
```

### 10.6 项目领用与清单不符

```sql
SELECT p.name AS 项目, m.name AS 材料,
       pm.used_qty AS 清单累计, COALESCE(x.qty, 0) AS 出库累计
FROM project_material pm
JOIN project p ON p.id = pm.project_id
JOIN material m ON m.id = pm.material_id
LEFT JOIN (
    SELECT o.project_id, i.material_id, SUM(i.qty) AS qty
    FROM outbound_order o JOIN outbound_item i ON i.order_id = o.id
    WHERE o.status = 'confirmed'
    GROUP BY o.project_id, i.material_id
) x ON x.project_id = pm.project_id AND x.material_id = pm.material_id
WHERE ROUND(pm.used_qty, 2) <> ROUND(COALESCE(x.qty, 0), 2);
```

### 10.7 待办与异常概览

```sql
SELECT '待确认入库' AS 指标, COUNT(*) AS 数量 FROM inbound_order  WHERE status = 'draft'
UNION ALL SELECT '待确认出库', COUNT(*) FROM outbound_order WHERE status = 'draft'
UNION ALL SELECT '待确认移库', COUNT(*) FROM transfer_order WHERE status = 'draft'
UNION ALL SELECT '待确认盘点', COUNT(*) FROM stocktake      WHERE status = 'draft'
UNION ALL SELECT '低于安全库存', COUNT(*) FROM inventory i JOIN material m ON m.id = i.material_id
          WHERE m.safety_stock > 0 AND i.qty < m.safety_stock;
```

---

## 十一、典型查询示例

### 11.1 当前库存（含材料与仓库名称、金额、是否偏低）

```sql
-- is_low 按材料合计判定：先用子查询算出每种材料的总库存，再与安全库存比较
SELECT m.code AS 材料编码, m.name AS 材料名称, m.spec AS 规格, w.name AS 仓库,
       i.qty AS 数量, m.unit AS 单位,
       ROUND(i.qty * m.ref_price, 2) AS 金额,
       CASE WHEN m.safety_stock > 0 AND COALESCE(t.total, 0) < m.safety_stock
            THEN '偏低' ELSE '正常' END AS 状态
FROM inventory i
JOIN material m ON m.id = i.material_id
JOIN warehouse w ON w.id = i.warehouse_id
LEFT JOIN (SELECT material_id, SUM(qty) AS total FROM inventory GROUP BY material_id) t
       ON t.material_id = m.id
WHERE i.qty <> 0
ORDER BY m.code, w.id;
```

### 11.2 某材料的完整流水（追溯一笔账怎么来的）

```sql
SELECT l.created_at AS 时间, w.name AS 仓库, l.biz_type AS 类型, l.biz_no AS 单号,
       l.qty_change AS 变动, l.qty_after AS 结存后, l.operator AS 操作人, l.remark AS 备注
FROM stock_ledger l
JOIN warehouse w ON w.id = l.warehouse_id
WHERE l.material_id = (SELECT id FROM material WHERE code = 'CL010001')
ORDER BY l.id;
```

### 11.3 一张单据产生的全部变动

```sql
SELECT l.created_at, l.biz_type, w.name AS 仓库, m.name AS 材料,
       l.qty_change, l.qty_after
FROM stock_ledger l
JOIN warehouse w ON w.id = l.warehouse_id
JOIN material m ON m.id = l.material_id
WHERE l.biz_no = 'RK20261119001'
ORDER BY l.id;
```

### 11.4 期间收发存（期初 + 入库 − 出库 ± 调整 = 期末，移库单列）

```sql
WITH params AS (SELECT '2026-11-01' AS d1, '2026-11-30' AS d2),
agg AS (
    SELECT material_id,
           SUM(CASE WHEN date(created_at) < (SELECT d1 FROM params) THEN qty_change ELSE 0 END) AS opening,
           SUM(CASE WHEN date(created_at) BETWEEN (SELECT d1 FROM params) AND (SELECT d2 FROM params)
                     AND biz_type = 'IN'  THEN qty_change ELSE 0 END) AS in_qty,
           SUM(CASE WHEN date(created_at) BETWEEN (SELECT d1 FROM params) AND (SELECT d2 FROM params)
                     AND biz_type = 'OUT' THEN -qty_change ELSE 0 END) AS out_qty,
           SUM(CASE WHEN date(created_at) BETWEEN (SELECT d1 FROM params) AND (SELECT d2 FROM params)
                     AND biz_type = 'ADJUST' THEN qty_change ELSE 0 END) AS adjust_qty
    FROM stock_ledger GROUP BY material_id
)
SELECT m.code AS 材料编码, m.name AS 材料, ROUND(a.opening, 2) AS 期初,
       ROUND(a.in_qty, 2) AS 入库, ROUND(a.out_qty, 2) AS 出库,
       ROUND(a.adjust_qty, 2) AS 调整,
       ROUND(a.opening + a.in_qty - a.out_qty + a.adjust_qty, 2) AS 期末
FROM agg a JOIN material m ON m.id = a.material_id
WHERE a.opening <> 0 OR a.in_qty <> 0 OR a.out_qty <> 0 OR a.adjust_qty <> 0
ORDER BY m.code;
```

### 11.5 材料消耗排行（按金额）

```sql
SELECT m.code, m.name, m.spec, SUM(i.qty) AS 消耗量, ROUND(SUM(i.amount), 2) AS 消耗金额
FROM outbound_item i
JOIN outbound_order o ON o.id = i.order_id
JOIN material m ON m.id = i.material_id
WHERE o.status = 'confirmed'
  AND date(o.confirmed_at) BETWEEN '2026-11-01' AND '2026-11-30'
GROUP BY m.id
ORDER BY 消耗金额 DESC
LIMIT 10;
```

### 11.6 项目用料进度

```sql
SELECT p.code AS 项目编码, p.name AS 项目, COUNT(pm.id) AS 材料种类,
       ROUND(SUM(pm.plan_qty), 2) AS 计划量, ROUND(SUM(pm.used_qty), 2) AS 已领量,
       ROUND(SUM(pm.used_qty) * 100.0 / NULLIF(SUM(pm.plan_qty), 0), 2) AS 进度百分比
FROM project p
LEFT JOIN project_material pm ON pm.project_id = p.id
GROUP BY p.id ORDER BY p.id;
```

### 11.7 仓库分布与库存总额

```sql
SELECT w.name AS 仓库, COUNT(DISTINCT i.material_id) AS 材料种类,
       ROUND(SUM(i.qty), 2) AS 库存总量,
       ROUND(SUM(i.qty * m.ref_price), 2) AS 库存金额
FROM warehouse w
LEFT JOIN inventory i ON i.warehouse_id = w.id AND i.qty <> 0
LEFT JOIN material m ON m.id = i.material_id
GROUP BY w.id;
```

### 11.8 某仓库的最近业务（值班巡检用）

```sql
SELECT l.created_at, m.name AS 材料, l.biz_type AS 类型, l.biz_no AS 单号,
       l.qty_change AS 变动, l.operator AS 操作人
FROM stock_ledger l
JOIN material m ON m.id = l.material_id
WHERE l.warehouse_id = 1
ORDER BY l.id DESC LIMIT 20;
```

---

## 十二、常见误区与设计取舍

| 常见误解 | 事实 | 依据 |
| --- | --- | --- |
| "确认单据就是改单据状态" | 确认 = 同一事务内改状态 + 写库存 + 写流水（+ 项目累计） | 业务规则 3 |
| "库存表可以直接改一下纠正" | 不允许。任何数量变动必须走 `StockService.change()`，否则账实恒等式立刻被破坏 | 业务规则 2 |
| "作废是删除单据" | 作废只改状态并写反向流水，原单据与流水全部保留 | 业务规则 4 |
| "移库算出库" | 移库只改仓库分布，全系统总量不变，报表中单列且不计消耗 | 业务规则 12 |
| "盘点后库存一定等于实盘数" | 只有在盘点期间无其他出入库时才严格相等；有变动时按快照差异调整 | 业务规则 6 |
| "材料可以改类别" | 不允许。编码里的类别位与类别绑定，改了会导致编码语义错乱 | 材料档案接口 40035 |
| "参考单价是成本价" | 只是当前估值口径，用于库存金额与单据默认价，不是财务成本核算 | `material.ref_price` |
| "流水时间就是插入时间" | 是业务发生时间，补录历史数据时可指定 | `stock_ledger.created_at` |
| "库存总量可以把所有材料数量加起来" | 单位不同不能相加。跨材料汇总只看金额，数量只在同材料内可比 | 第 2.3 节 |
| "低于安全库存是按仓库算的" | 安全库存挂在材料上，判定用该材料的全系统合计库存 | `material.safety_stock` |

---

## 十三、变更与维护约定

### 13.1 新增字段的标准动作

1. 在 `backend/app/models/` 对应模型加字段，**必须给默认值**（`default=` 或 `server_default=`），否则存量行无法补齐。
2. 同步 `backend/app/schemas/` 的 `*In` / `*Out`。
3. 若字段可筛选或参与列表展示，同步对应路由的查询条件与返回。
4. 更新本文档：该表字段表加一行，必要时在「变更记录」追加。
5. 重建数据库验证：`python seed.py --reset`；本期未引入迁移工具（D-009），结构变更一律重建。

### 13.2 不允许的操作

- 直接 `UPDATE inventory` 改数量（唯一入口是库存引擎）。
- 直接 `UPDATE/DELETE stock_ledger`（流水只增不改）。
- 修改已生成单据的 `order_no`、已生成材料的 `code`。
- 物理删除被引用过的主数据。
- 在业务代码里写死字典值（应从 `dict_item` 取）。

### 13.3 重建数据库

```powershell
cd backend
.\.venv\Scripts\python.exe seed.py --reset
```

重建会清空全部数据并按固定随机种子重新灌入演示数据，灌数结束自动执行账实校验。生产数据不应使用该命令。

### 13.4 与接口层的对应关系

| 表 | 主要接口前缀 |
| --- | --- |
| `dict_type` / `dict_item` | `/api/dict` |
| `code_rule` | `/api/code-rules` |
| `sys_user` | `/api/auth` |
| `warehouse` | `/api/warehouses` |
| `material` | `/api/materials` |
| `project` / `project_material` | `/api/projects` |
| `inventory` / `stock_ledger` | `/api/inventory` |
| `inbound_order` / `inbound_item` | `/api/inbounds` |
| `outbound_order` / `outbound_item` | `/api/outbounds` |
| `transfer_order` / `transfer_item` | `/api/transfers` |
| `stocktake` / `stocktake_item` | `/api/stocktakes` |
| 跨表聚合 | `/api/stats`、`/api/dashboard` |

接口的完整入参出参见运行时的 `/api/docs`（Swagger UI），文档与代码保持同源，避免两处维护。

---

## 十四、变更记录

| 日期 | 版本 | 变更内容 | 变更人 |
| --- | --- | --- | --- |
| 2026-11-19 | v1.0 | 首版：18 张表的字段释义、模块归属、关系与校验规则 | — |

---

*本文档与 `backend/app/models/` 一一对应。字段有任何调整，请先改文档再改代码，或至少在同一次提交中一并完成。*
