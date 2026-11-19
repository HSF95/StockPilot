# 材料仓库管理系统 PRD

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v0.1 |
| 日期 | 2026-11-19 |
| 状态 | 讨论稿，待评审 |
| 范围 | AI 编程实训营三天交付版 |

## 一、背景与目标

小组四人，三天周期，需交付一个可演示、可讲清商业逻辑的完整系统。选择材料仓库管理系统，原因是业务模型稳定、页面形态规整、数据可构造，能在短时间内做出闭环，且演示时业务动线天然清晰。

目标：围绕「材料」这一管理主体，打通入库、出库、库存、盘点四条主线，配套基础配置与统计大屏，形成一个可操作、数据自洽的最小可用系统（MVP）。

### 范围内

- 材料档案、仓库档案、项目档案的维护
- 入库单、出库单的创建与确认，库存实时联动
- 库存查询、库存流水追溯、低库存预警
- 盘点任务与差异调整
- 基础配置：数据字典、编码规则
- 统计报表与驾驶舱大屏

### 范围外

以下内容明确不做，写入本节的目的是防止范围失控：

- 多组织、多租户、跨仓调拨审批流
- 条码枪、RFID、称重设备等硬件对接
- 与财务系统、ERP 的接口对接
- 供应商全生命周期管理（仅保留名称字段）
- 移动端 App（大屏与 Web 端自适应即可）
- 复杂的多级审批流（三天版为单级确认）

## 二、角色与权限

| 角色 | 职责 | 可见范围 |
| --- | --- | --- |
| 系统管理员 | 基础配置、材料与仓库档案、用户管理 | 全部 |
| 仓管员 | 入库、出库、盘点作业 | 单据与库存 |
| 项目成员 | 查看项目用料、提交领用申请 | 本项目相关 |

三天版权限简化为两层：管理员拥有全部权限，普通用户仅可操作业务单据、不可修改基础配置。权限用路由守卫加接口校验实现，不做细粒度数据权限。

## 三、核心业务动线

系统只有三条主动线，所有页面都应服务于这三条线。

### 动线一：材料入库

```
维护材料档案 → 新建入库单（选仓库 → 添加材料 → 填数量单价）
→ 确认单据 → 库存增加 → 写入库存流水
```

关键点：入库单确认的瞬间，库存数量与流水必须在同一个事务内落地，不允许出现「单据已确认但库存没变」的中间状态。

### 动线二：项目领用出库

```
创建项目 → 维护项目材料清单（计划用量）
→ 新建出库单（选项目 → 选仓库 → 添加材料 → 填领用数量）
→ 确认单据 → 库存减少 → 项目累计用料增加 → 写入库存流水
```

关键点：出库必须绑定项目，这是本系统区别于通用仓储系统的地方——每一份出库都能回答「用到哪里去了」。超出计划用量时需要提示但允许继续（三天版不做硬拦截）。

### 动线三：库存盘点

```
发起盘点（选仓库 → 生成账面数快照）
→ 逐条录入实盘数 → 系统计算差异
→ 确认盘点 → 按差异调整库存 → 写入库存流水
```

关键点：盘点开始时必须冻结账面数快照。若盘点期间发生出入库，以快照为准计算差异，否则差异永远对不上。

## 四、领域模型

### 4.1 实体关系

```mermaid
erDiagram
    WAREHOUSE ||--o{ INVENTORY : contains
    MATERIAL ||--o{ INVENTORY : stocked_in
    MATERIAL ||--o{ INBOUND_ITEM : included
    MATERIAL ||--o{ OUTBOUND_ITEM : included
    INBOUND_ORDER ||--|{ INBOUND_ITEM : has
    OUTBOUND_ORDER ||--|{ OUTBOUND_ITEM : has
    WAREHOUSE ||--o{ INBOUND_ORDER : receives
    WAREHOUSE ||--o{ OUTBOUND_ORDER : issues
    PROJECT ||--o{ OUTBOUND_ORDER : consumes
    PROJECT ||--o{ PROJECT_MATERIAL : plans
    MATERIAL ||--o{ PROJECT_MATERIAL : planned
    MATERIAL ||--o{ STOCK_LEDGER : traces
    WAREHOUSE ||--o{ STOCKTAKE : counted
    STOCKTAKE ||--|{ STOCKTAKE_ITEM : has
    MATERIAL ||--o{ STOCKTAKE_ITEM : counted
```

### 4.2 核心实体与字段

**material 材料**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | int PK | 主键 |
| code | varchar(32) UK | 材料编码，规则生成 |
| name | varchar(100) | 名称 |
| spec | varchar(100) | 规格型号 |
| unit | varchar(16) | 计量单位，取自字典 |
| category_code | varchar(32) | 材料类别，取自字典 |
| safety_stock | decimal(12,2) | 安全库存，低于此值触发预警 |
| status | tinyint | 1 启用 0 停用 |
| remark | varchar(255) | 备注 |

**warehouse 仓库**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | int PK | 主键 |
| code | varchar(32) UK | 仓库编码 |
| name | varchar(64) | 仓库名称 |
| address | varchar(255) | 位置 |
| manager | varchar(32) | 负责人 |
| status | tinyint | 1 启用 0 停用 |

**inventory 库存**（核心表）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | int PK | 主键 |
| material_id | int FK | 材料 |
| warehouse_id | int FK | 仓库 |
| qty | decimal(12,2) | 当前数量 |
| updated_at | datetime | 最后变动时间 |

唯一约束 `(material_id, warehouse_id)`。这是整个系统的账本，任何库存变动只能通过服务层统一入口修改。

**stock_ledger 库存流水**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | int PK | 主键 |
| material_id | int FK | 材料 |
| warehouse_id | int FK | 仓库 |
| biz_type | varchar(16) | IN 入库 / OUT 出库 / ADJUST 调整 |
| biz_no | varchar(32) | 来源单据号 |
| qty_change | decimal(12,2) | 变动数量，正负号表示方向 |
| qty_after | decimal(12,2) | 变动后结存 |
| operator | varchar(32) | 操作人 |
| created_at | datetime | 时间 |

流水只增不改不删。它是库存准确性的唯一追溯依据，也是统计报表的数据源。

**inbound_order / inbound_item 入库单**

单据头：order_no、warehouse_id、in_type（采购/退料/盘盈/其他）、supplier、status、remark、created_by、confirmed_at。
单据行：material_id、qty、unit_price、amount。

**outbound_order / outbound_item 出库单**

单据头：order_no、warehouse_id、out_type（项目领用/报废/盘亏/其他）、project_id、status、remark、created_by、confirmed_at。
单据行：material_id、qty、unit_price、amount。

**project 项目**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | int PK | 主键 |
| code | varchar(32) UK | 项目编码 |
| name | varchar(100) | 项目名称 |
| manager | varchar(32) | 项目负责人 |
| start_date / end_date | date | 起止日期 |
| status | tinyint | 1 进行中 0 已结束 |

**project_material 项目材料清单**

project_id、material_id、plan_qty（计划用量）、used_qty（累计领用）。用于出库时提示是否超计划，以及项目用料分析。

**stocktake / stocktake_item 盘点单**

单据头：order_no、warehouse_id、status、created_by、confirmed_at。
单据行：material_id、book_qty（快照账面数）、actual_qty（实盘数）、diff_qty（差异）。

**dict_type / dict_item 数据字典**

字典类型：材料类别、计量单位、入库类型、出库类型、仓库类型。
字典项：type_code、item_code、item_name、sort、status。

**code_rule 编码规则**

biz_type（material/warehouse/project/inbound/outbound/stocktake）、prefix、date_format、seq_length、current_seq。

## 五、功能模块与页面清单

优先级说明：P0 为三天必须完成，P1 为有余力再做，P2 为不做。

| 模块 | 页面 | 核心功能 | 优先级 |
| --- | --- | --- | --- |
| 登录 | 登录页 | 账号密码登录，JWT 签发 | P0 |
| 工作台 | 首页 | 今日出入库数量、库存总量、待办单据、预警提示 | P1 |
| 驾驶舱 | 大屏页 | 全屏指标展示，自动轮询刷新 | P0 |
| 入库管理 | 入库单列表 | 分页查询、按仓库/类型/状态/日期筛选 | P0 |
| 入库管理 | 新建入库单 | 选仓库、动态增删材料行、单价数量联动金额、保存草稿或直接确认 | P0 |
| 入库管理 | 入库单详情 | 查看明细、确认、作废 | P0 |
| 出库管理 | 出库单列表 | 同入库，增加按项目筛选 | P0 |
| 出库管理 | 新建出库单 | 选仓库与项目、加材料行、余额校验、超计划提示 | P0 |
| 出库管理 | 出库单详情 | 查看明细、确认、作废 | P0 |
| 库存管理 | 库存查询 | 材料 × 仓库的二维视图，按材料名/仓库/类别筛选，显示合计 | P0 |
| 库存管理 | 库存流水 | 按材料或仓库追溯每次变动及来源单据 | P0 |
| 库存管理 | 库存预警 | 低于安全库存的材料清单，一键跳转补货入库 | P1 |
| 盘点管理 | 盘点单列表 | 查询、状态筛选 | P0 |
| 盘点管理 | 盘点作业 | 生成账面快照、录入实盘数、实时显示差异 | P0 |
| 盘点管理 | 差异确认 | 汇总差异、确认后调整库存 | P0 |
| 项目管理 | 项目列表 | 查询、新建、编辑、启停 | P0 |
| 项目管理 | 项目详情 | 基本信息、材料清单、领用记录、用料进度 | P0 |
| 仓库管理 | 仓库列表 | 查询、新建、编辑、启停 | P0 |
| 基础配置 | 材料档案 | 列表、新建、编辑、启停、按类别筛选 | P0 |
| 基础配置 | 数据字典 | 字典类型与字典项的增删改查 | P0 |
| 基础配置 | 编码规则 | 各业务前缀、流水长度的配置与预览 | P1 |
| 统计报表 | 收发存汇总 | 按期间统计期初、入库、出库、期末 | P0 |
| 统计报表 | 材料消耗排行 | 按项目或按材料维度统计领用量与金额 | P1 |
| 统计报表 | 项目用料分析 | 各项目的材料成本构成 | P1 |

页面总数约二十个，其中 P0 十五个。三天内四人完成的前提是**所有页面共用同一套列表、表单、详情页模板**，不做定制化布局。

## 六、关键业务规则

1. **库存不为负**：出库与盘亏调整前校验目标仓库可用数量，不足则拒绝并提示差额。
2. **库存变动唯一入口**：所有影响数量的操作，统一调用 `StockService.change(material_id, warehouse_id, qty_change, biz_type, biz_no, operator)`，禁止在业务代码里直接 update inventory。
3. **事务一致性**：单据确认与库存变动、流水写入必须在同一事务内完成。
4. **幂等**：单据确认前校验状态，已确认的单据不可重复确认；作废只允许对已确认单据执行，且需反向生成冲正流水。
5. **单据状态机**：`draft 草稿 → confirmed 已确认 → voided 已作废`。草稿不占用库存，确认才落地。
6. **快照原则**：盘点开始时把账面数写入 `book_qty`，之后不再随库存变动而变。
7. **软删除**：材料、仓库、项目不做物理删除，只置 `status = 0`，避免历史流水失去关联对象。
8. **金额精度**：数量与金额统一用 `decimal(12,2)`，禁止用浮点。
9. **单号唯一**：按编码规则生成，日期 + 流水，当日流水从 001 起。
10. **操作留痕**：所有单据记录 `created_by` 与 `confirmed_at`，流水记录 `operator`。

## 七、编码规则

| 业务 | 规则 | 示例 |
| --- | --- | --- |
| 材料 | `CL` + 类别码 2 位 + 流水 4 位 | CL010001 |
| 仓库 | `WH` + 流水 3 位 | WH001 |
| 项目 | `PR` + 年份后两位 + 流水 3 位 | PR26001 |
| 入库单 | `RK` + yyyyMMdd + 流水 3 位 | RK20261119001 |
| 出库单 | `CK` + yyyyMMdd + 流水 3 位 | CK20261119001 |
| 盘点单 | `PD` + yyyyMMdd + 流水 3 位 | PD20261119001 |

实现建议：单号在服务端生成，用数据库唯一索引兜底，冲突时重试一次。前端不生成任何编码。

## 八、驾驶舱大屏

面向演示场景，单屏 1920×1080，用 `transform: scale()` 等比缩放适配任意分辨率。

布局分四区：

- 顶部指标条：库存总量、库存总金额、今日入库笔数、今日出库笔数、预警材料数
- 左上：仓库库存分布（柱状图，按仓库汇总数量）
- 左下：材料类别占比（环形图）
- 中间：近七日出入库趋势（双折线）
- 右侧：项目用料 TOP5（横向条形图）+ 低库存预警列表（滚动）
- 底部：实时动态滚动条，展示最近十笔出入库记录

数据每 30 秒轮询一次。演示前需预置足量数据，否则图表会空。

## 九、技术框架

### 9.1 推荐方案

| 层次 | 选型 | 理由 |
| --- | --- | --- |
| 前端框架 | Vue 3 + TypeScript + Vite | 上手快，AI 生成代码准确率高，构建快 |
| UI 组件库 | Element Plus | 表格、表单、弹窗组件齐全，正好覆盖本系统九成页面形态 |
| 图表 | ECharts 5 | 大屏与报表通用，配置化程度高 |
| 状态管理 | Pinia | 轻量，够用 |
| 请求层 | Axios + 统一拦截器 | 集中处理 token 与错误提示 |
| 后端框架 | Python 3.11 + FastAPI | 代码量小，自带 OpenAPI 文档，便于前后端并行开发 |
| ORM | SQLAlchemy 2.0 | 模型清晰，事务控制直观 |
| 数据校验 | Pydantic v2 | 与 FastAPI 天然配合 |
| 数据库 | SQLite 3 | 零安装，单文件随项目走，三天交付最优解 |
| 认证 | JWT + bcrypt | 无状态，无需会话存储 |
| 部署 | Uvicorn + Nginx（或 Docker Compose） | 单机即可承载演示流量 |

数据库选 SQLite 的理由要说清：三天项目的并发量不超过十人，SQLite 的写锁完全够用，而且省掉了装库、建库、配账号三个环节，组员克隆下来直接能跑。如果后续需要多人同时写，再切 PostgreSQL，SQLAlchemy 换连接串即可，业务代码不用动。

### 9.2 备选方案

若团队更熟悉 JavaScript，可全栈 TypeScript：Next.js 14 + Prisma + SQLite + Ant Design + ECharts。优势是一种语言到底、部署只需一个进程；劣势是前后端耦合，两人并行开发时容易互相阻塞。四人组更推荐前后端分离的推荐方案。

### 9.3 目录结构

```
backend/
  app/
    api/          # 按模块拆路由：material, warehouse, inbound, outbound,
                  # inventory, stocktake, project, dict, auth, stats
    models/       # SQLAlchemy 模型
    schemas/      # Pydantic 出入参
    services/     # 业务逻辑，库存变动集中在此
    core/         # 配置、数据库会话、安全
    main.py
  seed.py         # 演示数据生成脚本
frontend/
  src/
    api/          # 接口封装，按模块分文件
    views/
      inbound/  outbound/  inventory/  stocktake/
      project/  warehouse/  setting/  stats/  dashboard/
    components/   # 共用表格、表单、选择器
    router/
    stores/
```

### 9.4 前端复用原则

二十个页面里，列表页、表单页、详情页各只有一种形态。第一天必须先把三套模板做出来，后面所有页面都基于模板填空。这是三天能做完的唯一路径。

## 十、三天排期与分工

| 时间 | 内容 | 负责 |
| --- | --- | --- |
| D1 上午 | 建库建表、登录鉴权、材料与仓库档案 CRUD | 后端 A + 前端 B |
| D1 下午 | 入库单全流程（含库存联动）、三套页面模板 | 后端 A + 前端 B/C |
| D2 上午 | 出库单、项目档案与材料清单 | 后端 C + 前端 B |
| D2 下午 | 库存查询与流水、盘点全流程 | 后端 A + 前端 C |
| D3 上午 | 统计报表、驾驶舱大屏、数据字典与编码规则 | 前端 D + 后端 A |
| D3 下午 | 联调、演示数据、彩排、文档收口 | 全员 |

角色建议：

| 角色 | 人数 | 职责 |
| --- | --- | --- |
| 后端核心 | 1 | 数据模型、库存引擎、单据接口 |
| 前端业务 | 1 | 模板、单据与库存页面 |
| 前端业务 | 1 | 档案、盘点、统计页面 |
| 大屏与交付 | 1 | 大屏、演示数据、文档、彩排 |

## 十一、验收标准

1. 从零开始，能完成一次完整的「建材料 → 建仓库 → 入库 → 建项目 → 出库 → 查库存 → 盘点」闭环，数据前后一致。
2. 库存数量与流水累计值始终相等，任何操作后都能对平。
3. 出库超出可用库存时，系统给出明确拒绝而不是产生负库存。
4. 盘点确认后，库存调整到位且流水有据可查。
5. 大屏在 1920×1080 下无溢出、无错位，数据每 30 秒刷新。
6. 全新环境按 README 三步可启动，无需人工改配置。

## 十二、待确认事项

| 编号 | 事项 | 影响 |
| --- | --- | --- |
| Q1 | 「项目配置」是否包含材料计划用量，还是仅做项目档案 | 决定 project_material 表是否保留 |
| Q2 | 是否需要多仓库调拨 | 若需要，需增加调拨单，工作量约半天 |
| Q3 | 演示数据规模（材料条数、历史单据量） | 决定大屏是否好看、SQLite 是否能扛 |
| Q4 | 是否需要审批流（提交 → 审核 → 通过） | 三天版建议单级确认，若加审批需增加状态与待办页 |
| Q5 | 登录是否需要区分角色权限 | 若只做演示，可简化为统一账号 |
