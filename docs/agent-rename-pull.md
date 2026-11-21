# 仓库更名后的换址与拉取 · Agent 执行指引

> **面向 Agent 执行。** 目标是把本地仓库从旧地址 `HSF95/wms-project` 切换到新地址 `HSF95/StockPilot`，拉到最新代码，并让运行中的服务加载新版本。
>
> 全程只做三件事：换 remote、拉代码、重启服务。**不改本地目录名，不删 `.env`，不做任何 `reset --hard` 或 `clean -fd`。**
>
> **这份文档怎么到你手上**：若是组长直接发的文件，存到项目目录下再执行即可；若你是从仓库 `git pull` 拉下来的，说明旧地址的重定向仍然有效，说明第 4、5 步本来就能走通，照常执行。

---

## 0. 背景：这次更新带来了什么

仓库已由 `HSF95/wms-project` 更名为 `HSF95/StockPilot`，内容上有三处实质变化，都要求重启服务才生效：

| 变化 | 影响 |
| --- | --- |
| 系统更名「仓友 StockPilot」 | 页面标题、顶栏、登录页、浏览器标签 |
| `backend/app/services/dify.py` 加 `ProxyHandler({})` | 后端对话不再被系统代理劫持，**必须重启后端** |
| `scripts/check_env.py` 同步改为无代理探测 | 自检不再误报 `unreachable` |

旧地址目前仍能通过 GitHub 重定向工作，但重定向依赖旧名不被占用，不要依赖它。

---

## 1. 第 0 步：确认项目目录（必须先做）

不同的机器目录不同。先确认真实路径，后面所有命令都在这个目录下执行：

```powershell
Get-ChildItem -Path D:\opt\wms-project, "$env:USERPROFILE\Desktop\wms-project" -Directory -ErrorAction SilentlyContinue | Select-Object FullName
```

拿到实际路径后进入，并确认它确实是一个 git 仓库：

```powershell
Set-Location D:\opt\wms-project        # ← 换成上一步得到的实际路径
git rev-parse --show-toplevel
```

判定：输出一个绝对路径即正确。报 `not a git repository` 说明目录选错，**停止**，重新确认路径。

> **不要为了"跟上改名"把本地目录重命名为 StockPilot。** 组员机器上的绝对路径、`scripts/` 下的启动脚本、`.env` 的读取位置都与 `wms-project` 这个名字绑定，改名会让后续所有命令失效。

---

## 2. 第 1 步：体检四项

```powershell
git status --short
git branch --show-current
git remote -v
git log --oneline -1
```

逐项记录，后面要用：

| 项目 | 期望 | 不符时 |
| --- | --- | --- |
| `git status --short` | 空 | 有输出 → 第 2 步先暂存 |
| 当前分支 | `main` | 不是 → 第 3 步切回 |
| `remote` | 含 `wms-project` | 已是 `StockPilot` → 第 4 步可跳过换址 |
| 最新提交 | 任意 | 记录，拉取后与远端比对 |

---

## 3. 第 2 步：保护本地改动

**工作区不干净时直接 `git pull` 会被拒绝，或产生半个冲突。** 有改动就先暂存：

```powershell
$dirty = git status --porcelain
if ($dirty) {
    git stash push -u -m ("rename-pull-" + (Get-Date -Format "yyyyMMdd-HHmm"))
    Write-Output "STASHED: 本地改动已暂存"
} else {
    Write-Output "CLEAN: 工作区干净，无需暂存"
}
```

判定：输出 `STASHED` 时，记住稍后要恢复；输出 `CLEAN` 时跳过第 6 步。

---

## 4. 第 3 步：切回主分支

```powershell
git checkout main
```

判定：出现 `Switched to branch 'main'` 或 `Already on 'main'` 都算通过。

若提示有未提交改动导致切换失败，说明第 2 步的暂存没做，回第 2 步。

> 如果你之前在 `feature/huangyun-dify-bypass-proxy` 这类分支上工作，其内容已合并进 `main`，切走后本地分支可留可删，不影响结果。

---

## 5. 第 4 步：把 remote 换成新地址

```powershell
git remote set-url origin git@github.com:HSF95/StockPilot.git
git remote -v
```

判定：`fetch` 与 `push` 两行都应显示 `git@github.com:HSF95/StockPilot.git`。

先验证新地址确实可访问，再拉取：

```powershell
git ls-remote --heads origin main
```

判定：输出一行 `<40位sha>  refs/heads/main` 即通。若报 `Permission denied (publickey)`，是 SSH 密钥问题，不是仓库改名问题，按 [github-onboarding.md](github-onboarding.md) 的报错对照处理。

---

## 6. 第 5 步：拉取

```powershell
git pull origin main
```

判定：

- 出现 `Fast-forward` 或 `Already up to date` → 通过；
- 出现 `CONFLICT` / `Automatic merge failed` → **立即停止**，不要手动解冲突，把冲突文件名回报给组长。

拉取后确认最近提交里包含更名相关的两条：

```powershell
git log --oneline -5
```

期望能看到 `feat(brand): 系统更名为「仓友 StockPilot」` 与 `docs: 同步仓库更名 StockPilot 后的克隆地址`。

---

## 7. 第 6 步：恢复暂存的改动

第 2 步输出过 `STASHED` 才执行：

```powershell
git stash list
git stash pop
```

判定：

- 正常恢复 → 输出 `Dropped refs/stash@{0}`，通过；
- 报 `CONFLICT` → 停止，把冲突文件名回报组长，不要自行取舍。

若 `git stash list` 为空，说明没有暂存内容，跳过。

---

## 8. 第 7 步：停掉旧服务

`start-dev.ps1` 与 `start-demo.ps1` 在端口被占用时会直接 `FAIL`，不会自动清理，所以必须先停。

```powershell
foreach ($p in 8000, 5173, 4173) {
    $conns = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        $proc = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        if ($proc -and @('python','node') -contains $proc.ProcessName) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            Write-Output ("STOPPED: {0} PID {1} 端口 {2}" -f $proc.ProcessName, $proc.Id, $p)
        } else {
            Write-Output ("SKIP: 端口 {0} 被非 python/node 进程占用（PID {1}），请人工确认" -f $p, $c.OwningProcess)
        }
    }
}
Write-Output "DONE"
```

判定：出现 `SKIP` 时不要强行结束那个进程，先确认它是什么，避免误杀其他软件。

> 如果服务是在别的终端窗口里手动起的，直接关掉那些窗口也可以，效果相同。

---

## 9. 第 8 步：重启服务（二选一）

按你原先的使用方式选一条，**不要两个都跑**。

### A. 开发模式（前端 5173，日常调试用）

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
```

后端带 `--reload`，改动会自动重载；前端为 Vite 开发服务器，热更新。

### B. 演示模式（前端 4173，生产构建，远程访问用这个）

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1
```

会先 `npm run build` 再起服务。**页面标题属于构建产物，不重建就仍是旧名字**，所以这条路径必须走脚本，不要只重启进程。

两个脚本都以打印 `PASS` 为成功标志，并会等待服务真正响应，比"看进程起来了"可靠。

---

## 10. 第 9 步：验证四项

### 10.1 后端活着

```powershell
curl.exe -s -m 8 http://127.0.0.1:8000/api/health
```

期望：JSON 里 `"status":"ok"`。

### 10.2 前端名称已更新

开发模式（5173）：

```powershell
curl.exe -s -m 8 http://127.0.0.1:5173/ | Select-String "<title>"
```

演示模式（4173）：

```powershell
curl.exe -s -m 8 http://127.0.0.1:4173/ | Select-String "<title>"
```

期望：`<title>仓友 · StockPilot</title>`。仍是「材料仓库管理系统」说明前端没重建或没重启，回第 8 步。

### 10.3 自检

```powershell
Set-Location backend
.venv\Scripts\python.exe ..\scripts\check_env.py --require-dify
```

期望最后一行 `PASS`。其中 `DIFY_REACH` 应为 `ok`。

### 10.4 确认用的是新代码

```powershell
Set-Location ..
Select-String -Path scripts\check_env.py, backend\app\services\dify.py -Pattern "ProxyHandler" | Select-Object Filename, LineNumber
```

期望：两个文件名都出现。只出现一个说明拉取不完整，`git pull` 再来一次。

---

## 11. 收尾：清理与汇报

可选，把已合并的本地分支删掉（先确认不在该分支上）：

```powershell
git branch -d feature/huangyun-dify-bypass-proxy
```

按下面模板回报，缺项就说明没做完：

```
[换址拉取结果]
目录：<实际路径>
分支：<当前分支>
HEAD：<git log --oneline -1 的前 8 位>
remote：<git remote get-url origin>
暂存：<STASHED 已恢复 / CLEAN 无>
后端：<healthy / 失败现象>
前端标题：<实际抓到的 title>
自检：<PASS / 具体失败项>
```

---

## 12. 异常分支速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `Permission denied (publickey)` | SSH 密钥未配置或未加载 | 按 [github-onboarding.md](github-onboarding.md) 配置，与改名无关 |
| `Repository not found` | 用的是旧地址且重定向失效，或没有协作者权限 | 确认 remote 已是 `StockPilot`；确认已被邀请 |
| `Your local changes would be overwritten` | 没做第 2 步暂存 | 回第 2 步 stash 后重试 |
| `CONFLICT` / `Automatic merge failed` | 本地改动与远端同名文件冲突 | **停止**，回报冲突文件名，不自行解决 |
| 脚本报 `端口 8000 已被占用` | 旧服务没停干净 | 回第 7 步，或关掉原终端窗口 |
| 页面标题仍是旧名 | 前端没重建（演示模式）或没重启（开发模式） | 回第 8 步按模式重跑脚本 |
| `check_env` 报 `IMPORT fail` | 不在 `backend` 目录下执行，或用了系统 Python | 必须用 `backend\.venv\Scripts\python.exe`，且在 `backend` 目录内 |
| `check_env` 报 `DIFY_REACH unreachable` | 链路不通，或拉到的是旧代码 | 先按 10.4 确认代码版本，再按 [dify-link-troubleshooting.md](dify-link-troubleshooting.md) 排查 |
| 后端起来了但对话报错 | 后端没重启，仍在跑旧 `dify.py` | 回第 7、8 步 |

---

## 13. 明确不要做的事

| 不要做 | 原因 |
| --- | --- |
| `git reset --hard` / `git clean -fd` | 会不可逆地丢掉本地改动，冲突应上报而非清除 |
| 把项目目录改名成 `StockPilot` | 脚本与文档里的绝对路径全部失效 |
| 删除或重写 `backend/.env` | 里面有 `DIFY_BASE_URL` 与密钥，拉取不会覆盖它，删了要重新配 |
| 为了"干净"重新 `git clone` | 会丢本地 `.env`、数据库与 `node_modules`，且要重新跑初始化 |
| 同时启动 dev 与 demo 两套 | 8000 端口冲突，两个脚本都会 FAIL |
| 只重启前端不重启后端 | 品牌改了但对话仍走旧代理逻辑 |

---

## 14. 附：为什么不用重新克隆

`git remote set-url` 只改一行配置，历史、分支、本地未推送的提交全部保留；`git clone` 则要在新目录重新拉一遍，还得再配 `.env`、装依赖、初始化数据库。前者三十秒，后者半小时，且容易在演示前引入新的不确定性。

本地目录名与仓库名解耦，是 Git 的常规用法：仓库叫什么由远端决定，目录叫什么由你决定，两者没有绑定关系。
