# AI 编程实训营 · 小组项目

四人小组在三天内协同完成的项目仓库。

## 当前状态

题目已定：材料仓库管理系统。需求文档见 [docs/PRD.md](docs/PRD.md)，技术栈为 Vue 3 + FastAPI + SQLite。

## 目录约定

| 路径 | 用途 |
| --- | --- |
| `src/` | 源代码（按题目确定技术栈后建立） |
| `docs/PRD.md` | 需求文档：模块、页面、业务规则、技术框架 |
| `docs/team.md` | 成员与角色分工 |
| `docs/plan.md` | 三天计划与里程碑 |
| `docs/decision-log.md` | 技术决策记录，避免重复讨论 |
| `README.md` | 项目说明，对外唯一入口 |

## 环境要求

- Git 2.30 及以上
- 代码编辑器：VS Code 或 Cursor
- 技术栈相关依赖：待题目确定后补充

## 仓库地址

- 远程：`git@github.com:HSF95/ai-camp-project.git`
- 默认分支：`main`
- 可见性：私有，需被邀请为协作者后才能访问

## 快速开始

组员首次上手，按顺序执行三条命令即可：

```bash
# 1. 克隆（需已配置 SSH 密钥，且已被邀请为协作者）
git clone git@github.com:HSF95/ai-camp-project.git
cd ai-camp-project

# 2. 确认提交身份，用真实姓名，便于追溯
git config user.name "你的姓名"
git config user.email "你的邮箱"

# 3. 从最新 main 开自己的工作分支
git switch -c feature/你的拼音名-任务名
```

## 协作方式

详见 [CONTRIBUTING.md](CONTRIBUTING.md)。核心约定三条：

1. `main` 分支始终保持可运行，任何人不得直接向 `main` 推送。
2. 每人使用 `feature/xxx` 短分支，当天完成当天合并，分支存活不超过 24 小时。
3. 所有合并走 Pull Request，至少一人 Review 通过后合入。

## 三天节奏

| 时间 | 目标 |
| --- | --- |
| 第一天上午 | 确定题目与范围，拆分任务，搭建可运行的最小骨架 |
| 第一天下午 | 打通主链路，晚间完成第一次合并 |
| 第二天 | 功能开发与联调，持续小步合并 |
| 第三天上午 | 收口：补齐文档、修复缺陷、冻结功能 |
| 第三天下午 | 演示准备与最终提交 |

## 文档转换

Markdown 转 Word（用于分享给组员编辑）：

```bash
python scripts/md2docx.py docs/PRD.md
```

产物为同名 `.docx`。首次运行自动生成中文排版模板：A4 页面、正文宋体小四、1.5 倍行距、标题微软雅黑、表格 10.5pt 细边框。模板缓存在 `scripts/templates/`，改样式时加 `--rebuild-template` 重建。

依赖 pandoc 3.x，未安装时先装：

```bash
winget install --id JohnMacFarlane.Pandoc
```

## 许可

内部培训用途，未授权不得外传。
