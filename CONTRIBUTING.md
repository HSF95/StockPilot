# 协作规范

团队采用小规模协作，规则的作用是减少沟通成本，不是增加流程负担。以下约定请全部遵守。

第一次使用 GitHub 的成员，先看 [docs/github-onboarding.md](docs/github-onboarding.md)，那里有从注册账号到发起 PR 的完整操作步骤。

## 一、分支策略

采用简化版主干开发，不用 Git Flow。

| 分支 | 用途 | 权限 |
| --- | --- | --- |
| `main` | 始终可运行、可演示的版本 | 禁止直接 push，仅通过 PR 合入 |
| `feature/<人名>-<功能>` | 个人功能开发 | 各自使用，当天合并后删除 |
| `fix/<人名>-<问题>` | 缺陷修复 | 同上 |

分支命名示例：`feature/huoshifeng-login`、`fix/liming-chart-render`。

规则：分支存活时间不超过两天。做不完就拆小，先合一部分，不要养一个长期不合并的大分支。

## 二、提交信息

格式：`<类型>: <简短说明>`

| 类型 | 含义 |
| --- | --- |
| `feat` | 新功能 |
| `fix` | 修复缺陷 |
| `docs` | 文档变更 |
| `refactor` | 重构，不改变行为 |
| `style` | 格式调整，不影响逻辑 |
| `chore` | 构建、依赖、配置 |

示例：

```
feat: 增加数据上传入口的格式校验
fix: 修正统计口径重复计数的问题
docs: 补充接口说明与调用示例
```

要求：一条提交只做一件事。禁止 `update`、`修改`、`提交一下` 这类无信息量的说明。

## 三、Pull Request

1. 推送分支后，在 GitHub 上发起 PR，目标分支选 `main`。
2. PR 标题与提交信息同格式，描述里写清：改了什么、为什么改、怎么验证。
3. 至少一位成员 Review 通过后由提交者自行合并（Squash merge）。
4. 合并后立即删除远端分支。

小 PR 是效率的关键。超过 400 行的改动请拆开，Review 的人看不完，出问题也难定位。

## 四、冲突处理

发现冲突时不要慌张，按以下顺序处理：

```bash
git fetch origin
git switch feature/<你的分支>
git rebase origin/main     # 把主线变更叠到你的分支上
# 解决冲突后
git add <冲突文件>
git rebase --continue
git push --force-with-lease
```

`--force-with-lease` 只会覆盖你自己的分支，不会误伤他人，可以放心使用。

两人同时改同一个文件的最优解是提前分工，而不是事后解决冲突。拆任务时按文件边界拆，不要按功能模块交叉拆。

## 五、每日节奏

- **早上 10 分钟站会**：昨天做了什么、今天做什么、卡在哪里。
- **晚上一次合并窗口**：确保当天成果进 `main`，第二天所有人从最新 `main` 拉分支。
- **决策当天记录**：写进 `docs/decision-log.md`，避免后续回头重新争论。

## 六、禁止事项

- 禁止 `git push --force` 到 `main`。
- 禁止提交密钥、令牌、账号密码、单位内部数据。
- 禁止把 `node_modules`、虚拟环境、大文件、数据集提交进仓库。
- 禁止长时间不合并的分支。
- 禁止在 `main` 上直接改代码，哪怕只改一行。

## 七、常用命令

```bash
# 同步最新主线
git switch main && git pull

# 开新分支
git switch -c feature/你的名字-任务名

# 查看状态与差异
git status
git diff

# 暂存并提交
git add <文件>
git commit -m "feat: 说明"

# 推送并建立追踪
git push -u origin HEAD

# 查看提交历史
git log --oneline --graph --all -20
```
