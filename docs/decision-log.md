# 技术决策记录

每条决策记录一次，写清背景、选项、结论和理由。目的是后续有人问「为什么这么做」时不用重新争论。

格式如下，新决策追加在末尾。

---

## D-001 代码托管采用 GitHub 私有仓库

- **日期**：2026-11-19
- **背景**：项目需要统一的代码托管、分支管理与代码评审流程，团队采用小规模协作，不单独部署 Git 服务。
- **选项**：GitHub 私有仓库 / Gitee / 自建 GitLab / 仅本地仓库。
- **结论**：GitHub 私有仓库，SSH 方式拉取推送。仓库地址 `git@github.com:HSF95/ai-camp-project.git`。
- **理由**：PR 与分支管理功能完整，无需自建服务器和额外运维；私有仓库满足内部代码不外泄的要求。自建 GitLab 在当前团队规模下，运维成本高于收益。
- **影响**：开发人员需配置 SSH 密钥并接受协作者邀请。受网络环境影响，22 端口可能出现连接重置，已将 `github.com` 在 `~/.ssh/config` 中映射至 `ssh.github.com:443`。

---

## D-002 采用简化主干开发，不引入 Git Flow

- **日期**：2026-11-19
- **背景**：团队规模小、迭代节奏快，流程本身不应成为负担。
- **选项**：Git Flow / 简化主干开发 / 全员直接推 main。
- **结论**：简化主干开发，短分支 + PR + Squash 合并。
- **理由**：Git Flow 的 develop、release 分支在单一主线产品上只会增加合并成本，本项目也不维护多版本并行；全员直接推 `main` 则缺少评审与回滚能力。
- **影响**：分支保持短生命周期，建议不超过两天；合并使用 Squash，保证 `main` 上一条提交对应一个完整变更，便于回滚。

---

## D-003 技术栈选型：Vue 3 + FastAPI + PostgreSQL

- **日期**：2026-11-19
- **背景**：系统页面以列表、表单、详情为主，核心业务难点在于库存并发扣减的准确性与统计汇总的效率。
- **选项**：Vue 3 + FastAPI + PostgreSQL / Next.js 全栈 TypeScript + Prisma + PostgreSQL / Java Spring Boot + MySQL。
- **结论**：前端 Vue 3 + TypeScript + Vite + Element Plus + ECharts，后端 Python 3.11 + FastAPI + SQLAlchemy 2.0，数据库 PostgreSQL 14+，JWT 鉴权。
- **理由**：Element Plus 的表格与表单组件覆盖九成页面形态，显著减少自写组件的工作量；FastAPI 自带 OpenAPI 文档，前后端接口契约清晰；PostgreSQL 提供行级锁与 `SELECT ... FOR UPDATE`，是保证库存扣减正确的必要条件——SQLite 为库级写锁，并发写入会退化为排队阻塞。Spring Boot 相对本项目体量偏重，引入的运维复杂度收益不明显。
- **影响**：库存变动统一收口到 service 层单一入口，禁止业务代码直接修改库存表；开发阶段可用 SQLite 加速环境搭建，但需避免使用方言特有语法，上线前统一迁移至 PostgreSQL。详见 `docs/PRD.md`。
