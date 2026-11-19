# 技术决策记录

每条决策记录一次，写清背景、选项、结论和理由。目的是第三天回头有人问「为什么这么做」时不用重新争论。

格式如下，新决策追加在末尾。

---

## D-001 仓库使用 GitHub 私有仓库协作

- **日期**：2026-11-19
- **背景**：四人三天协同开发，需要统一的代码托管与 Review 流程。
- **选项**：GitHub 私有仓库 / Gitee / 内网 GitLab / 仅本地。
- **结论**：GitHub 私有仓库，SSH 方式拉取推送。仓库地址 `git@github.com:HSF95/ai-camp-project.git`。
- **理由**：网络实测可用，PR 与分支保护功能完整，三人协作成本最低。
- **影响**：全员需配置 SSH 密钥或访问令牌，需在第一天完成；仓库维护者负责邀请协作者。

---

## D-002 采用简化主干开发，不引入 Git Flow

- **日期**：2026-11-19
- **背景**：三天周期，四人规模，流程必须轻。
- **选项**：Git Flow / 简化主干开发 / 全员直接推 main。
- **结论**：简化主干开发，短分支 + PR + Squash 合并。
- **理由**：Git Flow 的 develop、release 分支在三天内只会增加合并负担；直接推 main 又缺少评审与回滚能力。
- **影响**：分支存活不超过 24 小时，每人每天至少一次合并。

---

## D-003 技术栈选型：Vue 3 + FastAPI + SQLite

- **日期**：2026-11-19
- **背景**：项目定为材料仓库管理系统，页面以列表、表单、详情为主，三人开发、三天交付。
- **选项**：Vue 3 + FastAPI + SQLite / Next.js 全栈 TypeScript + Prisma / Java Spring Boot + MySQL。
- **结论**：前端 Vue 3 + TypeScript + Vite + Element Plus + ECharts，后端 Python 3.11 + FastAPI + SQLAlchemy 2.0，数据库 SQLite，JWT 鉴权。
- **理由**：Element Plus 的表格与表单组件直接覆盖九成页面形态，省掉大量自写组件时间；FastAPI 自带 OpenAPI 文档，前后端可并行；SQLite 零安装，省掉装库建库配账号三个环节，克隆即跑。Spring Boot 在三天周期内启动成本过高。
- **影响**：前期必须抽出列表、表单、详情三套页面模板，否则二十个页面做不完；库存变动统一收口到 service 层单一入口，禁止业务代码直接改库存表；若后续并发写入增加，仅替换连接串即可迁移 PostgreSQL，业务代码无需改动。详见 `docs/PRD.md`。
