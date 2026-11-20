# 接口说明（v0.2）

| 项 | 内容 |
| --- | --- |
| 服务地址 | 开发环境 `http://127.0.0.1:8000` |
| 统一前缀 | `/api` |
| 接口规模 | 56 个资源路径、81 个接口 |
| 在线调试 | `http://127.0.0.1:8000/api/docs`（Swagger UI，可直接发请求） |
| 契约文件 | `http://127.0.0.1:8000/api/openapi.json` |
| 认证方式 | 除登录与健康检查外，全部要求 `Authorization: Bearer <token>` |
| 数据格式 | 请求与响应均为 `application/json` |

---

## 一、统一约定

### 1.1 成功响应

- 单体资源：直接返回对象，如 `GET /api/materials/1` 返回材料对象。
- 列表分页：统一返回四字段。

```json
{ "items": [], "total": 24, "page": 1, "page_size": 20 }
```

- 字典选项、下拉选项等轻列表直接返回数组。

### 1.2 失败响应

HTTP 状态码区分大类，`code` 为业务码，前端只需读 `message` 提示用户。

```json
{ "code": 40010, "message": "库存不足：可用 5，需要 10", "detail": { "material_id": 3, "warehouse_id": 1 } }
```

| HTTP | 场景 | 典型 code |
| --- | --- | --- |
| 400 | 业务校验失败 | 40010 库存不足、40011 单据状态不允许、40052 同单重复材料 |
| 401 | 未登录/令牌失效 | 40100 未登录、40101 已过期、40104 账号或密码错误 |
| 403 | 无权限 | 40300 非管理员执行配置操作 |
| 404 | 对象不存在 | 40411 仓库不存在、40421 材料不存在、40441 入库单不存在 |
| 422 | 参数格式错误 | 42200，`detail` 内含具体字段路径 |

### 1.3 分页与筛选

所有列表接口支持 `page`（默认 1）、`page_size`（默认 20，上限 200）。其余筛选参数见各接口说明，未传即不过滤。

### 1.4 登录

```http
POST /api/auth/login
{ "username": "admin", "password": "admin123" }
```

```json
{
  "token": "eyJhbGciOi...",
  "token_type": "Bearer",
  "expires_in": 43200,
  "user": { "id": 1, "username": "admin", "display_name": "系统管理员", "role": "admin", "status": 1 }
}
```

令牌有效期 8 小时。前端在 Axios 请求拦截器统一注入，响应拦截器遇 401 清空登录态并跳登录页。

---

## 二、认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/login` | 账号密码登录，返回令牌 |
| GET | `/api/auth/me` | 当前用户信息，用于刷新页面后恢复登录态 |

---

## 三、基础配置

### 3.1 字典

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/dict/types` | 字典类型列表，可选 `status` |
| POST | `/api/dict/types` | 新增类型（管理员） |
| PUT | `/api/dict/types/{id}` | 修改类型（编码不可改） |
| DELETE | `/api/dict/types/{id}` | 删除类型（有字典项时拒绝） |
| GET | `/api/dict/items` | 字典项列表，可选 `type_code`、`status` |
| GET | `/api/dict/options` | **全量选项按类型分组**，前端启动取一次并缓存 |
| POST | `/api/dict/items` | 新增字典项（管理员） |
| PUT | `/api/dict/items/{id}` | 修改字典项名称、排序、状态 |
| DELETE | `/api/dict/items/{id}` | 删除字典项 |

`/api/dict/options` 返回结构：

```json
{
  "material_category": [{ "value": "01", "label": "主材", "sort": 1 }],
  "unit":              [{ "value": "t",  "label": "吨",   "sort": 1 }],
  "inbound_type":      [{ "value": "purchase", "label": "采购入库", "sort": 1 }]
}
```

前端做法：登录后调一次，存入 Pinia，所有下拉框用 `options[type_code]` 渲染，避免每页各查一次。

### 3.2 编码规则

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/code-rules` | 六条规则列表 |
| PUT | `/api/code-rules/{id}` | 修改前缀、日期格式、流水长度（管理员） |
| GET | `/api/code-rules/{biz_type}/preview` | 预览下一个单号，不消耗序号 |

`biz_type`：`warehouse`、`project`、`inbound`、`outbound`、`transfer`、`stocktake`。

---

## 四、主数据

### 4.1 仓库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/warehouses` | 列表，支持 `keyword`（编码/名称/仓管员）、`status` |
| GET | `/api/warehouses/options` | 下拉选项（仅启用） |
| GET | `/api/warehouses/{id}` | 详情 |
| POST | `/api/warehouses` | 新增（`code` 留空自动生成） |
| PUT | `/api/warehouses/{id}` | 修改 |
| PATCH | `/api/warehouses/{id}/status` | 启用/停用，body `{"status": 0}` |
| DELETE | `/api/warehouses/{id}` | 删除（软删除：置为停用，记录保留） |

### 4.2 材料

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/materials` | 列表，支持 `keyword`、`category_code`、`status` |
| GET | `/api/materials/options` | 下拉选项，**传 `warehouse_id` 时附带 `available` 可用量**，`only_available=true` 只返回有货的 |
| GET | `/api/materials/next-code?category_code=01` | 预览下一个材料编码 |
| GET | `/api/materials/{id}` | 详情 |
| POST | `/api/materials` | 新增（`code` 留空自动生成，校验单位与类别在字典中） |
| PUT | `/api/materials/{id}` | 修改（编码与类别不可改） |
| PATCH | `/api/materials/{id}/status` | 启用/停用 |
| DELETE | `/api/materials/{id}` | 删除（软删除：置为停用，记录保留） |

新建材料请求体：

```json
{
  "name": "螺纹钢筋", "spec": "HRB400 φ12", "unit": "t",
  "category_code": "01", "safety_stock": 30, "ref_price": 4180
}
```

### 4.3 项目

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/projects` | 列表，支持 `keyword`、`status` |
| GET | `/api/projects/options` | 下拉选项 |
| GET | `/api/projects/{id}` | 详情 |
| GET | `/api/projects/{id}/materials` | 材料清单 + 计划量/已领量/剩余/进度 |
| GET | `/api/projects/{id}/usage` | 领用记录（取自已确认出库单） |
| PUT | `/api/projects/{id}/materials` | **覆盖式**维护计划清单，body 为数组 `[{"material_id":1,"plan_qty":100}]` |
| POST / PUT | `/api/projects`、`/api/projects/{id}` | 新增 / 修改 |
| PATCH | `/api/projects/{id}/status` | 启用/停用 |
| DELETE | `/api/projects/{id}` | 删除（软删除：置为停用，记录保留） |

---

## 五、入库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/inbounds` | 列表，支持 `keyword`、`warehouse_id`、`status`、`in_type`、`start`、`end` |
| GET | `/api/inbounds/{id}` | 详情（含明细行与合计） |
| POST | `/api/inbounds` | 新建，`confirm=true` 时保存并直接确认 |
| PUT | `/api/inbounds/{id}` | 修改（仅草稿） |
| POST | `/api/inbounds/{id}/confirm` | 确认入库 |
| POST | `/api/inbounds/{id}/void` | 作废（生成反向冲正流水） |
| DELETE | `/api/inbounds/{id}` | 删除（仅草稿） |

请求体：

```json
{
  "warehouse_id": 1,
  "in_type": "purchase",
  "supplier": "广州建材集团",
  "remark": "",
  "confirm": false,
  "items": [
    { "material_id": 3, "qty": 20, "unit_price": 4180 }
  ]
}
```

说明：`unit_price` 省略或传 0 时取材料参考价；`amount` 由服务端计算，不要传。响应的 `items[]` 已带 `material_code`、`material_name`、`spec`、`unit`，列表页无需二次查询材料。

---

## 六、出库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/outbounds` | 列表，额外支持 `project_id`、`out_type` |
| GET | `/api/outbounds/{id}` | 详情（含 `project_name`） |
| POST / PUT / DELETE | 同上模式 | 新建 / 修改 / 删除草稿 |
| POST | `/api/outbounds/{id}/confirm` | 确认出库，可用量不足整单拒绝 |
| POST | `/api/outbounds/{id}/void` | 作废，冲正库存与项目累计用量 |

请求体：

```json
{
  "warehouse_id": 1, "out_type": "project", "project_id": 2,
  "items": [{ "material_id": 3, "qty": 5 }],
  "confirm": true
}
```

校验：`out_type = "project"` 必须传 `project_id`；其他类型传了 `project_id` 会被拒绝。确认时先整体校验可用量，再逐行扣减，不会出现"扣了一半发现不够"。

---

## 七、移库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/transfers` | 列表，支持 `from_warehouse_id`、`to_warehouse_id`、`status`、`start`、`end` |
| GET | `/api/transfers/{id}` | 详情（含两侧仓库名） |
| POST / PUT / DELETE | 同上模式 | 新建 / 修改 / 删除草稿 |
| POST | `/api/transfers/{id}/confirm` | 确认移库，两侧同事务 |
| POST | `/api/transfers/{id}/void` | 作废，两侧同时冲回 |

请求体：

```json
{
  "from_warehouse_id": 1, "to_warehouse_id": 2, "reason": "allocate",
  "items": [{ "material_id": 3, "qty": 2 }],
  "confirm": true
}
```

前端应在选完移出仓库与材料后调用 `/api/materials/options?warehouse_id=` 拿到可用量，实时显示"最多可移 N"。

---

## 八、盘点

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/stocktakes` | 列表，支持 `keyword`、`warehouse_id`、`status`、`start`、`end` |
| GET | `/api/stocktakes/{id}` | 详情（含账面、实盘、差异） |
| POST | `/api/stocktakes` | 发起盘点，自动冻结账面快照 |
| PUT | `/api/stocktakes/{id}/items` | 批量录入实盘数 |
| POST | `/api/stocktakes/{id}/confirm` | 确认，按差异调整库存 |
| POST | `/api/stocktakes/{id}/void` | 作废，回退调整 |
| DELETE | `/api/stocktakes/{id}` | 删除（仅草稿） |

发起盘点：

```json
{ "warehouse_id": 1, "material_ids": [3, 5], "remark": "月度例行盘点" }
```

`material_ids` 留空表示盘点该仓库全部有库存的材料。录入实盘数：

```json
{ "items": [{ "material_id": 3, "actual_qty": 18 }, { "material_id": 5, "actual_qty": 200 }] }
```

返回的 `diff_count`（有差异行数）、`total_diff`（差异合计）可直接用于列表页红字提示。

---

## 九、库存与流水

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/inventory` | 库存列表，支持 `keyword`、`warehouse_id`、`category_code`、`only_low`、`include_zero` |
| GET | `/api/inventory/summary` | 同筛选条件下的合计（`total_qty`、`total_amount`、`row_count`） |
| GET | `/api/inventory/ledger` | 流水，支持 `material_id`、`warehouse_id`、`biz_type`、`biz_no`、`start`、`end` |
| GET | `/api/inventory/alerts` | 低于安全库存清单，支持 `limit`、`warehouse_id` |
| GET | `/api/inventory/by-warehouse` | 按仓库汇总（驾驶舱分布图） |
| GET | `/api/inventory/by-category` | 按材料类别汇总（驾驶舱饼图） |
| GET | `/api/inventory/{material_id}/by-warehouse` | 某材料在各仓的分布 |

库存行字段：`qty` 数量、`amount` 金额（qty × 参考价）、`safety_stock` 安全库存、`is_low` 是否偏低。

`is_low` 与 `/api/inventory/alerts` 都按**材料级**判定：该材料在全系统的合计库存低于安全库存才算偏低。安全库存字段挂在材料档案上，不挂在仓库上，按"材料 × 仓库"逐行比较会让同一材料在多个仓库被重复计入预警。`alerts` 返回 `gap`（缺口 = 安全库存 − 合计库存），按缺口降序。

流水行字段：`biz_type`（`IN`/`OUT`/`TRANSFER_OUT`/`TRANSFER_IN`/`ADJUST`）、`biz_no` 来源单号、`qty_change` 带符号变动、`qty_after` 变动后结存。前端需自备业务类型的中文映射，建议放在常量文件里。

---

## 十、统计与驾驶舱

| 方法 | 路径 | 主要入参 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/stats/receipt-issue` | `start`、`end`、`warehouse_id`、`category_code` | 收发存汇总，移库单列不计消耗 |
| GET | `/api/stats/consumption` | `start`、`end`、`project_id`、`warehouse_id`、`limit` | 材料消耗排行（按金额降序） |
| GET | `/api/stats/project-usage` | — | 项目用料分析（计划量、已用量、进度） |
| GET | `/api/stats/material-trend` | `material_id`、`days`、`warehouse_id` | 某材料近 N 天出入库趋势 |
| GET | `/api/dashboard/overview` | — | 驾驶舱一次性取全量数据 |

`/api/dashboard/overview` 返回结构：

```json
{
  "metrics": {
    "material_count": 24, "warehouse_count": 3, "project_count": 4,
    "total_amount": 884658.3,
    "today_in_amount": 128400.5, "today_out_amount": 42310.8,
    "today_orders": { "inbound": 3, "outbound": 4, "transfer": 0 },
    "pending": { "inbound": 1, "outbound": 1, "transfer": 0, "stocktake": 0 },
    "pending_total": 2, "low_stock_count": 9
  },
  "warehouse_dist": [{ "name": "中心材料库", "amount": 530818.79, "material_count": 18 }],
  "category_dist":  [{ "category_code": "01", "amount": 412000.0 }],
  "trend": [{ "date": "2026-11-18", "in_amount": 95000.0, "out_amount": 31000.0 }],
  "recent_orders": [{ "type": "inbound", "type_label": "入库", "id": 16,
                      "order_no": "RK20261119002", "warehouse_name": "中心材料库",
                      "status": "confirmed", "created_at": "2026-11-19 09:32", "created_by": "陈明" }],
  "generated_at": "2026-11-19 22:30:00"
}
```

**口径说明**：驾驶舱的指标条、仓库分布、类别分布、7 日趋势全部使用**金额**，不使用数量。原因是不同材料的计量单位不同（吨、块、米、套），数量相加没有业务意义。金额取自已确认单据的明细行金额，不受材料参考价调整影响。

大屏每 30 秒轮询此接口即可，不必拆成多个请求。

---

## 十一、智能体

自然语言操作库存。**方向是后端 → Dify**：后端拿着 `DIFY_API_KEY` 调 chatflow，拿到带信封的回答后在本机执行，不需要 Dify 回调。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/agent/chat` | 对话入口：解析 → 确认 → 执行（一次性返回） |
| POST | `/api/agent/chat/stream` | 同上，SSE 流式（页面在用） |
| POST | `/api/agent/execute` | 按结构化计划落库，或执行只读查询（回调模式，备用） |

### 11.1 对话入口

```json
POST /api/agent/chat
{ "message": "把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库", "conversation_id": "" }
```

`conversation_id` 首轮留空，之后每轮带上上一轮返回的值，多轮上下文才接得上。

响应：

```json
{ "ok": true, "action": "confirm", "conversation_id": "…",
  "reply": "【确认单】移库 ｜ …",
  "plan": { "intent": "transfer", "material_id": 1, "qty": 5, "from_warehouse_id": 1,
            "to_warehouse_id": 2, "from_warehouse_name": "中心材料库", "to_warehouse_name": "一号线现场库" } }
```

| action | 含义 | 附带字段 |
| --- | --- | --- |
| `confirm` | 出了确认单，等用户确认 | `plan` |
| `done` | 已建单 | `order_no`、`stock`（受影响仓库结存） |
| `answer` | 查询结果 | `rows`、`row_count`、`sql` |
| `ask` / `cancel` / `none` / `chat` / `blocked` | 纯回话，无需执行 | — |
| `error` | 执行被拒或服务不可用 | `error` 错误码、`message` |

执行失败时 `ok=false`，`error` 取 `INSUFFICIENT_STOCK`、`BAD_PLAN`、`SQL_REJECTED`、`SQL_ERROR`、`DIFY_ERROR`。
所有业务失败都是 HTTP 200 + `ok=false`，前端按 `reply` 直接展示即可。

### 11.2 流式对话

请求体与 11.1 完全一致，响应是 `text/event-stream`，四类事件：

| event | data | 说明 |
| --- | --- | --- |
| `stage` | `{"label": "正在理解你的意思"}` | 当前节点在做什么，节点名已转成人话 |
| `delta` | `{"text": "增量片段"}` | 给人看的正文，逐段到达 |
| `final` | 与 11.1 的响应体同构 | 收齐后执行完动作的结果，含 `plan` / `rows` / `order_no` |
| `error` | `{"message": "…"}` | 失败原因，流到此结束 |

```
event: stage
data: {"label": "正在理解你的意思"}

event: delta
data: {"text": "**待确认｜入库**\n\n"}

event: final
data: {"ok": true, "action": "confirm", "plan": { … }, "conversation_id": "…"}
```

两条约定：

- **信封不外发**。正文里出现 ` ```wms ` 之后的内容不会再推给前端，前端收到的 `delta` 一定是可以直接显示的文本。
- **写库仍只发生一次**。流式只改变"文本怎么送到界面"，`execute` / `query` 仍走 `_dispatch`，与非流式同一条路径，不会因为流式重放或多推一段而重复建单。

### 11.3 计划执行入口

```json
POST /api/agent/execute
{ "dry_run": false, "intent": "transfer", "operator": "智能助手", "plan": { … }, "sql": "" }
```

`intent` 取 `inbound` / `outbound` / `transfer` / `query`。

- 写操作（前三种）：`plan` 走 `services/stock` 的单据确认链路，与界面开单同一套校验与流水；`sql` 只回显、不执行。
- 查询（`query`）：执行 `sql`，服务端再过一遍闸门（单条 SELECT、只读表白名单、强制 LIMIT 200），不因为上游已校验就免检。
- `dry_run=true`：只校验参数与可用量，`message` 以「演练模式 ·」开头，不写库。

响应字段：`ok`、`intent`、`order_no`、`message`、`rows`/`row_count`、`stock`、`error`。

### 11.4 配置与鉴权

`backend/.env`：

```
DIFY_BASE_URL=http://192.1.80.109:33100
DIFY_API_KEY=app-xxxxxxxx        # Dify 应用的 API 访问密钥，不进仓库
AGENT_OPERATOR=智能助手           # 落到单据 created_by 与流水 operator
```

`/agent/chat` 与 `/agent/chat/stream` 走系统登录态（前端带 `Authorization`）；`/agent/execute` 默认放行，设了 `AGENT_TOKEN` 后必须带 `X-Agent-Token` 头。

---

## 十二、系统

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 服务与数据库自检，含 `auth_enabled` 与表数量 |
| GET | `/api/meta/tables` | 全部表与行数，用于和 Navicat 核对 |

---

## 十三、本地联调

```powershell
# 启动服务（backend 目录）
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 冒烟测试：48 项，覆盖确认、拦截、守恒、作废与账实校验
.\.venv\Scripts\python.exe smoke_test.py
```

若路演时来不及做登录页，可在 `backend/.env` 临时设置 `AUTH_ENABLED=false`，此时所有接口跳过令牌校验，以首个账号身份操作。**仅在本地演示使用**，提交代码时保持默认 `true`。
