# 仓友 StockPilot

面向工程与生产场景的材料出入库、库存、盘点与用量分析系统。以材料为主数据，所有库存变动以单据为唯一入口，材料从入库到项目领用形成可追溯台账。

## 当前状态

需求文档见 [docs/PRD.md](docs/PRD.md)，包含模块划分、页面清单、领域模型、业务规则与技术选型。技术栈为 Vue 3 + TypeScript + FastAPI，开发阶段数据库使用 SQLite，生产部署切换 PostgreSQL 只改 `DATABASE_URL`。

已完成：数据模型（18 张表）、库存引擎、种子数据、接口层（56 个资源路径、81 个接口）、前端页面（14 个页面接通真实接口，含登录、权限与驾驶舱）。

当前可直接登录系统走完整业务动线：入库 → 项目领用出库 → 仓库间移库 → 盘点调账 → 库存与报表查看。

## 目录约定

| 路径 | 用途 |
| --- | --- |
| `backend/` | FastAPI 服务：`app/models` 数据模型、`app/services` 库存引擎、`app/api` 接口层、`seed.py` 灌数、`smoke_test.py` 接口冒烟测试 |
| `scripts/` | `setup-dev.ps1` 初始化环境、`start-dev.ps1` 启动开发、`start-demo.ps1` 启动演示、`check_env.py` 环境自检、`serve-dist.mjs` 压缩静态服务、`md2docx.py` 文档转换 |
| `frontend/src/api/` | 请求层：`http.ts` 统一鉴权与错误提示，`index.ts` 按业务域列出全部接口 |
| `frontend/src/views/` | 页面：登录、驾驶舱、库存、单据、档案、统计、配置 |
| `frontend/src/layouts/` | 应用骨架：顶栏 + 左侧导航，菜单由路由 `meta` 推导 |
| `frontend/src/stores/` | `auth` 登录态、`meta` 字典与下拉缓存 |
| `docs/PRD.md` | 需求文档：模块、页面、业务规则、技术框架 |
| `docs/database-dictionary.md` | **数据库字典**：18 张表的字段中文含义、模块归属、关系、校验 SQL |
| `docs/api-reference.md` | 接口说明：端点清单、入参出参、错误码、联调方式 |
| `docs/ui-style.md` | 界面样式规范：色彩、字体、栅格、组件与 Element Plus 变量映射 |
| `docs/collaboration.md` | 协作总纲：角色、环境、Git 流程、每日节奏、演示方案 |
| `docs/github-onboarding.md` | GitHub 上手教程：注册、配环境、提交、PR、合并全流程 |
| `docs/env-setup.md` | **开发环境搭建（Agent 可执行）**：版本要求、SSH 配置、一键初始化脚本、六项自检、故障表、验收清单 |
| `docs/remote-access.md` | **远程访问演示环境**：Tailscale 组网接入步骤、验证清单、故障排查，供 Agent 直接执行 |
| `docs/team.md` | 成员与角色分工 |
| `docs/plan.md` | 分期计划与里程碑 |
| `docs/decision-log.md` | 技术决策记录，避免重复讨论 |
| `knowledge/` | **项目知识库**：仓储业务逻辑、库存引擎设计、踩坑记录、组网方法、协作经验，见 [knowledge/README.md](knowledge/README.md) |
| `dify/` | **自然语言交互智能体**：Dify chatflow DSL、生成器、校验与测试脚本，见 [dify/README.md](dify/README.md) |
| `README.md` | 项目说明，对外唯一入口 |

## 环境要求

- Git 2.30 及以上
- Node.js 20 及以上
- Python 3.11 及以上
- 数据库：本期演示使用 Python 内置的 SQLite，**无需安装**；生产部署按 PRD 使用 PostgreSQL 14 及以上，切换只改 `DATABASE_URL`
- pandoc 3.x（仅文档转换需要）

## 仓库地址

- 远程：`git@github.com:HSF95/StockPilot.git`
- 默认分支：`main`
- 可见性：私有，需被邀请为协作者后才能访问
- 说明：仓库原名 `wms-project`，2026-11-21 更名为 `StockPilot`；本地目录名仍沿用 `wms-project`，克隆时请显式指定，以免既有路径失效

## 快速开始

**开工前请先读 [docs/collaboration.md](docs/collaboration.md)**，其中定义了角色分工、环境策略、Git 流程与每日节奏，是团队协作的总纲。

**第一次使用 GitHub 的成员，请接着阅读 [docs/github-onboarding.md](docs/github-onboarding.md)**，从注册账号、安装配置到发起 PR 有完整步骤与报错对照。

```bash
# 1. 克隆（需已配置 SSH 密钥，且已被邀请为协作者）
#    末尾的 wms-project 是本地目录名，与团队既有路径保持一致
git clone git@github.com:HSF95/StockPilot.git wms-project
cd wms-project

# 2. 确认提交身份，使用真实姓名，便于追溯
git config user.name "你的姓名"
git config user.email "你的邮箱"

# 3. 从最新 main 开工作分支
git switch -c feature/你的拼音名-任务名
```

若克隆时报 `Repository not found`，通常是未被邀请为协作者，而非网络问题。若推送时报 `Connection reset`，将 `~/.ssh/config` 中的 `github.com` 指向 `ssh.github.com` 的 443 端口。

### 启动

首次使用需初始化环境（检查工具链与版本、建虚拟环境、装依赖、生成配置、建库灌数、自检）：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1
```

之后每次启动：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
```

两个脚本最后都会打印 `PASS` 行：初始化打印 `PASS: 开发环境就绪`，启动打印 `PASS: 开发环境已启动`。没有 `PASS` 说明某一步没通，按输出里的 `FAIL` 提示处理。完整步骤与故障表见 [docs/env-setup.md](docs/env-setup.md)。

脚本会同时拉起后端 8000 与前端 5173，并在确认两者真正可用后打印局域网访问地址。也可分别手动执行：

```powershell
# 后端（在 backend 目录）
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 前端（在 frontend 目录）
npm run dev
```

远程演示不要用开发服务器。Tailscale 打洞失败时会退回 DERP 中继，单次往返几百毫秒，而 `npm run dev` 的首屏要发几百个模块请求，页面会一直转圈直到超时。改用构建产物：

```powershell
cd frontend
npm run build
npm run preview        # 监听 4173，同样带 /api 代理
```

| 地址 | 用途 |
| --- | --- |
| `http://localhost:5173` | 前端页面（本机） |
| `http://192.168.11.9:5173` | 同一局域网内的其他设备 |
| `http://wms-demo.tailea5826.ts.net:4173` | 已加入 tailnet 的设备，可跨网络访问（生产构建产物） |
| `http://100.96.125.38:4173` | 同上，IP 形式，不依赖 DNS 解析 |
| `http://localhost:8000/api/docs` | 接口文档，可直接调试 |
| `http://localhost:8000/api/health` | 健康检查，返回数据库连通状态与表数量 |
| `http://localhost:8000/api/meta/tables` | 列出全部表与行数，建表后自检用 |

默认账号 `admin / admin123`（管理员，可维护档案与配置），另一个 `clerk / user123`（仓管员，只能开单与查询，档案页的新增按钮不可见）。两个账号都由 `seed.py` 写入，投产前必须修改。

### 页面与接口对照

改页面时按这张表定位文件与后端接口，不用在目录里翻。

| 路由 | 页面 | 文件 | 主要接口 |
| --- | --- | --- | --- |
| `/login` | 登录 | `views/LoginView.vue` | `POST /auth/login` |
| `/dashboard` | 驾驶舱 | `views/DashboardView.vue` | `GET /dashboard/overview` |
| `/inventory` | 库存查询（明细 / 预警 / 流水） | `views/InventoryView.vue` | `GET /inventory`、`/summary`、`/alerts`、`/ledger` |
| `/orders/inbound` | 入库单 | `views/orders/OrderView.vue`（`kind="inbound"`） | `/inbounds` 增删改查 + `/confirm`、`/void` |
| `/orders/outbound` | 出库单 | 同上（`kind="outbound"`） | `/outbounds` 同上 |
| `/orders/transfer` | 移库单 | 同上（`kind="transfer"`） | `/transfers` 同上 |
| `/orders/stocktake` | 盘点单 | `views/orders/StocktakeView.vue` | `/stocktakes`、`/items`、`/confirm`、`/void` |
| `/master/materials` | 材料档案 | `views/master/MaterialView.vue` | `/materials`、`/next-code`、`/status` |
| `/master/warehouses` | 仓库档案 | `views/master/WarehouseView.vue` | `/warehouses`、`/status` |
| `/master/projects` | 项目档案 | `views/master/ProjectView.vue` | `/projects`、`/materials`、`/usage` |
| `/stats` | 统计报表 | `views/StatsView.vue` | `/stats/receipt-issue`、`/consumption`、`/project-usage` |
| `/config/dicts` | 数据字典 | `views/config/DictView.vue` | `/dict/types`、`/dict/items` |
| `/config/code-rules` | 编码规则 | `views/config/CodeRuleView.vue` | `/code-rules`、`/code-rules/{biz}/preview` |

前端三条约定，加页面时照做即可：

1. **请求只走 `src/api/index.ts`**，不在页面里直接写 URL。响应拦截器已经把 `data` 剥出来了，页面拿到的就是数据本体；失败自动弹提示，401 自动清理凭证回登录页，页面不写重复的错误处理。
2. **下拉数据从 `useMetaStore()` 取**（`meta.warehouses`、`meta.options('inbound_type')`、`meta.label('unit', row.unit)`），不各自请求字典接口。字典改了之后调用 `meta.load(true)` 刷新缓存。
3. **菜单跟着路由走**。新增页面只需在 `router/index.ts` 里加一条带 `meta.title / icon / group` 的子路由，左侧导航会自动出现，不用改布局组件。

### 接口层自检

接口层改动后跑一遍冒烟测试，48 项断言覆盖确认入库、超量出库拦截、移库守恒、盘点调整、作废冲正、收发存恒等式与账实校验：

```powershell
# 服务已启动的前提下（backend 目录）
.venv\Scripts\python.exe smoke_test.py
```

输出以「通过 N 项，失败 0 项」结束即视为正常，任何 `[FAIL]` 都会指出具体环节。

### 初始化数据库

表结构在服务启动时自动创建（`Base.metadata.create_all`），演示数据需手动灌一次。在 `backend` 目录执行：

```powershell
# 首次初始化：建表 + 灌入 3 仓库 / 24 材料 / 4 项目 / 近 10 天单据
.venv\Scripts\python.exe seed.py

# 需要清空重建时
.venv\Scripts\python.exe seed.py --reset
```

灌数结束会打印各表行数并做账实校验：**库存数量必须等于该材料该仓库流水累计值**，不一致会列出来。这条校验不通过，说明库存引擎有问题，不要往下做页面。

数据库为单文件 SQLite，路径 `backend/wms.db`。Navicat 用「SQLite」类型连接、选中该文件即可查看，无需主机与端口；服务运行期间也能读（已开启 WAL）。

字段含义、模块归属与校验 SQL 见 [docs/database-dictionary.md](docs/database-dictionary.md)，该文档与 `backend/app/models/` 一一对应，改表结构时同步更新。

## 协作方式

详见 [CONTRIBUTING.md](CONTRIBUTING.md)。核心约定三条：

1. `main` 分支始终保持可运行，任何人不得直接向 `main` 推送。
2. 使用 `feature/xxx` 短分支，分支存活不超过两天，做不完就拆小先合一部分。
3. 所有合并走 Pull Request，至少一人 Review 通过后合入。

## 开发流程

1. 从最新 `main` 拉取并开分支。
2. 本地开发与自测，提交信息遵循 `feat/fix/docs/refactor` 约定。
3. 推送分支并发起 PR，写清改动、原因与验证方式。
4. Review 通过后 Squash 合并，删除远端分支。

分期计划与里程碑见 [docs/plan.md](docs/plan.md) 与 PRD 第十节。

## 文档转换

Markdown 转 Word（用于分享给他人编辑）：

```bash
python scripts/md2docx.py docs/PRD.md
```

产物为同名 `.docx`。首次运行自动生成中文排版模板：A4 页面、正文宋体小四、1.5 倍行距、标题微软雅黑、表格 10.5pt 细边框。模板缓存在 `scripts/templates/`，改样式时加 `--rebuild-template` 重建。

依赖 pandoc 3.x，未安装时先装：

```bash
winget install --id JohnMacFarlane.Pandoc
```

## 许可

内部使用，未经授权不得外传。
