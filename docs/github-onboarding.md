# GitHub 协作上手指南

面向第一次使用 GitHub 的项目成员。读完并照做，你可以独立完成：把项目下载到自己的电脑、修改文件、把改动上传、发起合并申请，最终让自己的代码进入项目主线。

不需要任何编程基础，不需要理解 Git 的原理，所有命令都可以直接复制粘贴。

| 项目 | 说明 |
| --- | --- |
| 适用仓库 | `git@github.com:HSF95/ai-camp-project.git` |
| 适用系统 | Windows 10/11 为主，macOS 差异在括号内注明 |
| 首次配置耗时 | 约 40 分钟（注册账号、装软件、配密钥） |
| 日常单次提交耗时 | 约 3 分钟 |

---

## 零、开始之前，先搞清楚三件事

**第一件：每人一个账号，不能共用。**

GitHub 靠账号识别「这次改动是谁做的」。四个人共用一个账号，提交记录会混成一个人，出了问题无法追溯，也无法并行操作（同一账号在两台电脑上同时推送容易互相打断）。所以每个人都要自己注册。

**第二件：代码在云端和本地各有一份。**

云端的叫远程仓库，就是 GitHub 上那个网页。本地的叫工作副本，是你电脑上的一个文件夹。你在本地改文件，改完要「推上去」，云端才会变。别人推上去的改动，你要「拉下来」，本地才会变。所有操作都是在这两份之间同步。

**第三件：主线分支 `main` 是「随时能用的版本」，你不在上面改东西。**

如果四个人都直接改主线，任何一个人写错，整个项目就跑不起来了，而且分不清是谁弄坏的。所以规则是：每个人从 `main` 复制一条自己的分支，在自己的分支上改，改完申请合并回 `main`。合并前由组长看一眼，确认没问题再放进去。

这个「申请合并」的动作叫 Pull Request，简称 PR。整份文档里最重要的是记住这个概念：**你永远在自己的分支上工作，通过 PR 让别人把你的改动并进主线。**

```
                    ┌─────────────────────────────┐
                    │   main（主线，随时可用）      │
                    └──────────┬──────────────────┘
                               │ ① 复制一条自己的分支
                    ┌──────────▼──────────────────┐
                    │  feature/zhangsan-login     │
                    │  （你自己的分支，随便改）      │
                    └──────────┬──────────────────┘
                               │ ② 改完推送
                    ┌──────────▼──────────────────┐
                    │  GitHub 上的 PR（申请合并）   │
                               │ ③ 组长审查通过
                    └──────────┬──────────────────┘
                               │ ④ 合并回 main
                    ┌──────────▼──────────────────┐
                    │  main 更新，所有人拉取最新    │
                    └─────────────────────────────┘
```

---

## 一、你需要准备什么

开始之前对照检查一遍，缺一样都会在后面卡住。

- [ ] 一个能正常收信的邮箱（QQ 邮箱、163、Gmail 都行，能收到验证码即可）
- [ ] 一台自己的电脑，有管理员权限（安装软件时需要）
- [ ] 稳定的网络（注册和首次推送需要访问 github.com）
- [ ] 约 40 分钟不被打断的时间（首次配置不建议中途停下）
- [ ] 一个英文或拼音的名字标识，用于分支命名和提交记录

不需要准备的：不需要服务器，不需要数据库，不需要买任何东西，不需要懂编程。

---

## 二、注册 GitHub 账号

### 2.1 填写注册信息

1. 浏览器打开 <https://github.com/signup>
2. 第一栏填**邮箱**。建议用你日常会看的邮箱，后面验证和通知都发到这里。
3. 第二栏填**密码**。要求至少 8 位，且包含数字和小写字母。建议单独设一个，不要和你单位账号同密码。
4. 第三栏填**用户名**（Username）。这一栏最需要注意，规则如下：

| 要求 | 说明 |
| --- | --- |
| 只能用英文字母、数字、单个连字符 | 不能有中文、空格、下划线、点 |
| 全站唯一 | 被别人占了就得换，系统会实时提示 |
| 会出现在仓库地址里 | 别人看到 `github.com/你的用户名/xxx` |
| 以后改起来很麻烦 | 改了之后旧的链接、邀请都会失效，尽量一次定好 |

建议用「拼音姓 + 拼音名」或「拼音名 + 数字」，例如 `zhangsan`、`zhangsan01`、`zs-huang`。不要用 `admin`、`test123` 这类，也不要包含单位或项目敏感信息。

5. 完成后可能要求做一次人机验证（拼图或选图），按提示完成。
6. 下一步会要求选择偏好，全部选最下面的跳过或默认即可，不影响使用。
7. 注册完成后，**去邮箱点验证链接**。没验证的账号无法被邀请进私有仓库。

### 2.2 验证邮箱

打开你填的邮箱，找发件人为 GitHub 的邮件，标题类似 `[GitHub] Please verify your email address`。点邮件里的 `Verify email address` 按钮。

如果没收到，检查垃圾邮件箱；仍没有的话，登录 GitHub 后在 Settings → Emails 页面点 `Resend verification email`。

### 2.3 把用户名发给组长

注册完成后，把你**完整的用户名**（不是昵称、不是邮箱）发给组长。组长需要用它在仓库里添加协作者，用户名错了会搜不到人。

到这里，第一章结束。接下来装软件。

---

## 三、安装 Git 并配置身份

Git 是管理代码版本的工具，也是把你的改动上传到 GitHub 的通道。

### 3.1 安装

**Windows**：按 `Win` 键，输入 `powershell`，回车打开蓝色窗口，粘贴下面这行回车：

```powershell
winget install --id Git.Git -e --source winget
```

如果提示找不到 winget，改为手动安装：打开 <https://git-scm.com/download/win>，下载 64 位安装包，双击运行，**所有选项保持默认，一路点 Next 到底**。

安装完成后，**关掉所有已打开的窗口**（包括 PowerShell、VS Code、资源管理器），重新打开一个，否则新装的命令不生效。

**macOS**：打开「终端」，粘贴 `xcode-select --install`，按提示装完即可。

### 3.2 验证是否装好

重新打开 PowerShell（或 macOS 终端），输入：

```bash
git --version
```

看到类似 `git version 2.47.1` 就成功了。如果提示「不是内部或外部命令」，说明安装没生效，重启电脑再试。

### 3.3 配置你的身份

Git 需要在每次提交里记录作者。**把下面两行的内容换成你自己的**，然后逐行执行：

```bash
git config --global user.name "张三"
git config --global user.email "你注册GitHub用的邮箱"
```

注意：姓名用中文也可以，但建议和你在项目里的称呼一致，方便组长在提交记录里认人。邮箱必须和你 GitHub 账号的邮箱一致，否则 GitHub 无法把你的提交和你的账号关联起来（提交记录里会显示不出头像）。

顺手再配三项，都是为了避免后面的麻烦：

```bash
git config --global init.defaultBranch main
git config --global core.autocrlf true
git config --global core.quotepath false
```

第一行统一默认分支名，第二行处理 Windows 与 macOS 的换行符差异（macOS 用户改为 `input`），第三行避免中文文件名显示成乱码。

配置完成后检查一遍：

```bash
git config --global --list
```

应该能看到你刚填的姓名和邮箱。

---

## 四、把你的电脑和 GitHub 账号连起来

这一步配好之后，以后推送代码就不用再输密码。GitHub 已经不支持用账号密码推送，所以必须配置密钥或令牌，二选一。

### 方案 A：SSH 密钥（推荐，配一次长期有效）

**第一步，生成密钥。** 在 PowerShell 里执行（把邮箱换成你自己的）：

```bash
ssh-keygen -t ed25519 -C "你注册GitHub用的邮箱"
```

接下来会出现三行提示，**全部直接按回车**：

- `Enter file in which to save the key` → 直接回车，用默认位置
- `Enter passphrase` → 直接回车，不设密码（设了每次都要输，容易忘）
- `Enter same passphrase again` → 直接回车

看到一串由点和加号组成的图案，最后显示 `Your identification has been saved`，就成功了。

**第二步，复制公钥。** 执行：

```bash
clip < ~/.ssh/id_ed25519.pub
```

macOS 用 `pbcopy < ~/.ssh/id_ed25519.pub`。

这行命令直接把公钥复制到了剪贴板，屏幕上不会有任何输出，**这是正常的**。如果你想确认复制了什么，可以执行 `cat ~/.ssh/id_ed25519.pub` 看一眼，内容形如 `ssh-ed25519 AAAAC3Nza... 你的邮箱`，是一整行。

⚠️ 注意区分两个文件：`id_ed25519` 是**私钥，绝对不能发给任何人**；`id_ed25519.pub` 是公钥，可以放心粘贴。认准结尾的 `.pub`。

**第三步，把公钥加到 GitHub。**

1. 登录 GitHub，点右上角头像 → `Settings`
2. 左侧栏找到 `SSH and GPG keys`
3. 点右上角绿色按钮 `New SSH key`
4. `Title` 随便填，建议写电脑名，比如 `我的笔记本`（以后配了多台电脑好区分）
5. `Key type` 保持默认的 `Authentication Key`
6. `Key` 一栏点进去，粘贴（Ctrl+V）刚才复制的公钥
7. 点 `Add SSH key`，可能需要再输一次账号密码确认

**第四步，测试连接。**

```bash
ssh -T git@github.com
```

第一次连接会提示：

```
The authenticity of host 'github.com' can't be established.
Are you sure you want to continue connecting (yes/no)?
```

这是正常的，输入 `yes` 回车。

成功的话会显示：

```
Hi 你的用户名! You've successfully authenticated, but GitHub does not provide shell access.
```

看到 `Hi 你的用户名!` 就说明配好了。如果报错，跳到第十一章对照处理。

### 方案 B：GitHub Desktop（不想碰命令行就选这个）

如果你对命令行完全没有把握，可以装 GitHub Desktop，它用浏览器授权登录，不需要配密钥也不需要令牌：

1. 打开 <https://desktop.github.com/> 下载安装
2. 打开后点 `Sign in to GitHub.com`，浏览器会弹出授权页面，点 `Authorize desktop`
3. 授权完成后回到 GitHub Desktop

它也有图形界面可以做提交、推送、创建分支。但**发 PR、合并仍需在网页上操作**，且本指南后续的命令对应到界面上不一定直观，所以只建议作为辅助工具，主要流程仍按方案 A 走。

---

## 五、等待组长把你加入项目

这一步你不需要做任何操作，但需要知道发生了什么。

项目是**私有仓库**，没有权限的人打开链接会显示 404，克隆会报 `Repository not found`。组长添加你之后，你的邮箱会收到一封邀请邮件，标题类似 `[GitHub] @HSF95 invited you to collaborate on HSF95/ai-camp-project`。

**你必须点开邮件接受邀请，否则加不进去。** 这是最容易被漏掉的一步，很多人以为组长加完就能用了。

邮件里有 `View invitation` 按钮，点进去后页面上有绿色的 `Accept invitation`，点它。

如果邮件找不到，也可以直接打开 <https://github.com/HSF95/ai-camp-project>，页面上方会出现 `You have been invited to collaborate` 的提示，点 `Accept` 即可。

**验证方法**：浏览器打开 <https://github.com/HSF95/ai-camp-project>，能看到代码文件和 README 内容，而不是 404，就说明权限到位了。

---

## 六、把项目下载到自己的电脑（克隆）

这一步只需要做一次。**不要重复克隆出多份**，否则你会搞不清自己改的是哪一份。

### 6.1 选一个放代码的目录

建议放在纯英文路径下，例如 `D:\work`。避免三个地方：

- 路径含中文（部分工具会出问题）
- 桌面或文档目录如果开了 OneDrive / 坚果云自动同步，会拖慢速度甚至造成文件锁冲突
- C 盘根目录或系统目录

打开 PowerShell，切换到这个目录：

```bash
cd D:\work
```

如果这个目录还不存在，先建一个：`mkdir D:\work`。

### 6.2 执行克隆

```bash
git clone git@github.com:HSF95/ai-camp-project.git
```

成功的话会看到类似输出：

```
Cloning into 'ai-camp-project'...
remote: Enumerating objects: 42, done.
remote: Counting objects: 100% (42/42), done.
Receiving objects: 100% (42/42), done.
```

### 6.3 进入项目目录

```bash
cd ai-camp-project
```

**这一步非常关键。** 后面所有 Git 命令都必须在这个目录里执行。如果你关了窗口重新打开，记得先 `cd D:\work\ai-camp-project`，否则会报 `fatal: not a git repository`。

### 6.4 确认下载成功

```bash
ls
```

应该能看到 `README.md`、`docs`、`CONTRIBUTING.md`、`scripts` 等。看到这些就说明项目已经完整下载到本地了。

---

## 七、日常开发流程：五步走

以下是从「开始改代码」到「代码进主线」的完整流程。**记住这五步，其余都是细节。**

### 第一步：同步主线，拿到最新代码

每次开工前第一件事，先切回主线并拉取最新版本：

```bash
git switch main
git pull
```

`git switch` 是切换分支，`git pull` 是把云端的最新代码拉下来。如果输出显示 `Already up to date`，说明已经是最新，可以继续。

**为什么每次都要做**：别人可能昨天推了改动，你本地还是旧的。基于旧代码改，最后合并时就会冲突。

### 第二步：从主线开一条自己的分支

```bash
git switch -c feature/你的拼音名-任务名
```

例如 `feature/zhangsan-login`、`feature/lisi-inventory-query`。命名规则跟仓库的 [CONTRIBUTING.md](../CONTRIBUTING.md) 一致：

| 前缀 | 什么时候用 |
| --- | --- |
| `feature/` | 做新功能 |
| `fix/` | 修 bug |

确认当前在哪个分支，随时执行：

```bash
git branch
```

前面带 `*` 的就是当前分支。

**一条分支只做一件事**，不要在一个分支里既改登录又改统计。分支做完合并后就应该删掉，活不过两天，做不完就拆小先合一部分。

### 第三步：改文件

用你习惯的编辑器改代码或文档。几个建议：

- 用 VS Code 打开项目文件夹即可，不要用 Word 编辑 `.md` 文件（会破坏格式）
- 改完自己先跑一遍、看一遍，确认没问题
- 不确定要不要提交的文件，先别 `git add`

### 第四步：提交并上传

先看自己改了哪些文件：

```bash
git status
```

输出里红色的文件是改动过但还没加入提交的，绿色的是已加入的。确认清单里**只有你想提交的文件**，没有 `.env`、密钥、`node_modules` 之类。

然后逐个加入并提交：

```bash
git add 文件路径
git commit -m "feat: 增加材料列表的导出功能"
```

`git add .` 可以一次加入所有改动，但**新手不建议**——它会把你没注意到的临时文件、配置文件一起提交上去。宁可多敲几次文件名。

提交信息的格式照 `CONTRIBUTING.md` 来，`<类型>: <说明>`：

```bash
git commit -m "feat: 增加材料列表的导出功能"
git commit -m "fix: 修正库存数量为负的问题"
git commit -m "docs: 补充接口调用示例"
```

禁止写 `update`、`修改`、`提交一下` 这类看不出内容的说明。

最后推送：

```bash
git push -u origin HEAD
```

`-u` 是建立追踪关系，**第一次推送某条分支时要加，之后同一条分支再推就不用了**，直接 `git push`。

推送成功后，终端里会打印一个链接，形如：

```
remote: Create a pull request for 'feature/zhangsan-login' on GitHub by visiting:
remote:      https://github.com/HSF95/ai-camp-project/pull/new/feature/zhangsan-login
```

**把这个链接复制下来，下一步要用。**

### 第五步：发起合并申请（PR）

1. 打开上一步的链接，或者直接打开仓库页面——推送后几秒内，页面顶部会出现一条黄色横幅，写着 `feature/zhangsan-login had recent pushes`，右边有绿色按钮 `Compare & pull request`，点它。
2. 进入填写页面，检查两个下拉框：

   - 左边 `base` 应该是 `main`（合并到哪）
   - 右边 `compare` 是你的分支（从哪合）

   顺序反了会导致合并方向错误，务必确认是 `main ← 你的分支`。

3. 填标题，格式和提交信息一致，例如 `feat: 增加材料列表的导出功能`
4. 填描述。仓库已经配了模板，会看到三段提示，按提示写清楚：

   - 改了什么
   - 为什么改
   - 怎么验证（比如「打开材料列表页，点导出按钮，下载的 xlsx 里包含 12 条数据」）

5. 点绿色按钮 `Create pull request`

到这里你的工作就完成了，等组长审查。

**PR 提交后还能继续改。** 如果组长提出修改意见，你只要在同一个分支上继续改、提交、推送，改动会**自动追加到这个 PR 里**，不需要重新发一次 PR。这是 PR 相比邮件的最大好处。

---

## 八、组长：如何把组员加进项目

需要仓库的管理员权限（仓库创建者默认就有）。

### 8.1 邀请协作者

1. 打开仓库页面，点顶部 `Settings`
2. 左侧栏点 `Collaborators`（新版界面可能在 `Access` 分组下）
3. 点绿色按钮 `Add people`
4. 在弹出的搜索框里输入组员的**用户名**或**注册邮箱**，从下拉结果里选中正确的人
5. 选择权限角色，选 `Write`。这一项要给对：

   | 角色 | 能做什么 | 是否够用 |
   | --- | --- | --- |
   | Read | 只能看代码，不能推 | 不够 |
   | **Write** | 可以推分支、发 PR | **选这个** |
   | Maintain | 可以改仓库设置、管议题 | 权限过大 |
   | Admin | 完全控制，包括删仓库 | 不要给 |

6. 点 `Add` 确认，对方会收到邀请邮件

### 8.2 逐个确认是否接受

邀请发出去**不等于加进来了**，必须对方点邮件里的 `Accept invitation`。在 `Settings → Collaborators` 页面能看到每个人的状态：

- 显示头像和用户名 = 已接受，可以正常协作
- 显示 `Invitation pending` / `Pending invite` = 还没接受，需要催一下

如果对方说「我点了但没收到邮件」，让他直接用浏览器打开仓库链接，页面上会有接受邀请的按钮。

### 8.3 关于分支保护（重要，避免误解）

GitHub 的强制分支保护（禁止直接推 `main`、必须 PR 才能合入）**在免费账号的私有仓库上属于付费功能**。如果你在 `Settings → Branches` 里看到提示需要升级到 Pro 或 Team，说明当前用不了。

这不影响流程，只是「禁止直接推 main」这条从系统强制变成了**约定自律**。实际执行靠两点：

- 组员自觉走 PR（本指南和 `CONTRIBUTING.md` 都已写明）
- 你在合并时把关，看到有人直接推了 `main` 就及时指出

如果训练或协作环境提供了组织账号（Organization），那就有完整的保护功能，可以开起来：`Settings → Branches → Add branch protection rule`，规则名填 `main`，勾选 `Require a pull request before merging`。

---

## 九、组长：如何审查并合并 PR

### 9.1 找到待处理的 PR

打开仓库页面，点顶部 `Pull requests` 标签，能看到所有待处理的申请。你自己会被自动列为 reviewer，右上角铃铛也会有通知。

### 9.2 看改动

点进 PR，重点看两个地方：

- `Conversation` 标签：看描述写得清不清楚，以及最下方有没有冲突提示
- `Files changed` 标签：看具体改了哪些行，绿色是新增，红色是删除

**先确认没有冲突**。在 `Conversation` 页最下方，如果显示绿色的 `This branch has no conflicts with the base branch`，说明可以直接合并；如果显示 `This branch has conflicts that must be resolved`，需要组员先处理，方法见第十章。

### 9.3 给意见

在 `Files changed` 里，鼠标移到某一行左侧，会出现蓝色加号，点击可以针对这一行写评论。写完点 `Start a review`，全部意见写完后一起提交：

- `Approve`：同意合并
- `Request changes`：需要修改，组员改完会自动通知你再看

小问题不必卡住流程，可以在评论里说明「这个下个版本再优化」，先合并。

### 9.4 合并

确认没问题后，点绿色的 `Merge pull request` 按钮右侧的下拉箭头，**选择 `Squash and merge`**，不要用默认的 `Create a merge commit`。

两者区别：Squash 会把这条分支上的多次提交压成一条记录进主线。这样主线的历史是一条一条的功能，回滚时一条就是一个完整功能，不会出现「半个功能」。仓库的 `CONTRIBUTING.md` 已经约定了用 Squash。

点击后弹出合并信息编辑框，标题默认是 PR 标题，确认无误后点 `Confirm squash and merge`。

### 9.5 清理分支

合并完成后，按钮下方会出现 `Delete branch`，点它删掉远端分支。

然后回到你自己的电脑，同步一下主线：

```bash
git switch main
git pull
```

组员那边也要做同样的事，下次开工才能拿到最新代码。

### 9.6 如果组员推了不该推的东西

万一有人直接把代码推到了 `main`（比如忘了切分支），不要慌，也不要让他在 `main` 上继续改。处理方式：

1. 先在群里确认最新一次提交是谁的、改了什么
2. 如果只是小改动且确认无误，可以保留
3. 如果有问题，让他在本地执行 `git switch main && git pull`，然后由你决定回退：
   ```bash
   git switch main
   git pull
   git revert 出问题的提交号    # 生成一条反向提交，安全，不改历史
   git push
   ```
4. **不要用 `git reset --hard` 加 `git push --force`** 去删历史，这会让其他人本地的代码全部对不上，修复成本远大于问题本身

---

## 十、冲突了怎么办

### 10.1 冲突是怎么产生的

你和别人改了**同一个文件的同一处**，Git 不知道应该保留谁的，于是停下来让你决定。这不是错误，是正常的协作现象。

最常见的场景：两个人都从同一个版本的 `main` 拉分支，其中一人先合并了，另一人的 PR 就会显示冲突。

### 10.2 最简单的处理方式

**先找组长或写那段代码的人，不要自己硬解。** 硬解时如果删错了别人的代码，问题会埋到很后面才暴露，排查成本高得多。

### 10.3 自助处理步骤

如果你需要自己处理，按下面做（在**你自己的分支**上操作，不要在 main 上）：

```bash
# 1. 确保主线是最新的
git switch main
git pull

# 2. 回到你的分支
git switch feature/zhangsan-login

# 3. 把主线的改动合并进来
git merge main
```

这时终端会提示哪些文件冲突了，执行 `git status` 能看到 `both modified: 某文件`。

4. 用编辑器打开这些文件，会看到这样的标记：

```
<<<<<<< HEAD
你写的内容
=======
别人写的内容
>>>>>>> main
```

`<<<<<<<` 到 `=======` 之间是你自己的，`=======` 到 `>>>>>>>` 之间是主线上的。

5. **手工把文件改成最终应该长什么样**：保留正确的内容，删掉所有 `<<<<<<<`、`=======`、`>>>>>>>` 这些标记行。改完的文件看起来应该和正常代码一样，不能残留任何标记符号。

6. 标记已解决并提交：

```bash
git add 冲突的文件
git commit -m "chore: 解决与 main 的冲突"
git push
```

7. 回到 GitHub 上的 PR 页面，冲突提示会消失，可以继续走合并流程。

### 10.4 完全看不懂冲突内容怎么办

执行下面的命令放弃这次合并，回到干净状态，然后找组长：

```bash
git merge --abort
```

你的改动不会丢，只是这次合并被取消了。

### 10.5 预防冲突比解决冲突重要

- 拆任务时按文件边界拆：一个人改前端页面，另一个人改后端接口，不要两人同时改同一个文件
- 每天开工前先 `git pull`，不要攒几天再合并
- 分支不要养太久，做完就合，合完就删

---

## 十一、常见报错对照表

按报错原文查找，都能对应到处理方法。

| 报错或现象 | 原因 | 处理 |
| --- | --- | --- |
| `Repository not found` | 没被邀请、或邀请了但没接受、或密钥配错账号 | 先确认浏览器能打开仓库页面；能打开说明是密钥问题，见下一行 |
| `Permission denied (publickey)` | 公钥没加到 GitHub，或加到了别的账号 | 重新执行 `ssh -T git@github.com` 看返回的用户名对不对；不对就重新配密钥 |
| `Connection reset by ... port 22` | 本地网络把 github.com 解析到了错误地址（常见于国内网络） | 见 11.1 的固定 443 通道 |
| `Connection timed out` | 22 端口被网络屏蔽 | 同上，走 443 端口 |
| `Support for password authentication was removed` | 用账号密码做 HTTPS 推送了 | 改用 SSH（第四章方案 A），或改用访问令牌 |
| `fatal: not a git repository` | 当前目录不是项目目录 | `cd D:\work\ai-camp-project` 再执行 |
| `Updates were rejected because the remote contains work` | 云端有你本地没有的提交 | 先 `git pull`，再 `git push` |
| `error: Your local changes would be overwritten` | 本地有未提交的修改，和要拉取的内容冲突 | 先 `git add` + `git commit` 提交，或 `git stash` 暂存后再拉 |
| `fatal: refusing to merge unrelated histories` | 用两种不同方式重复初始化了仓库 | 说明目录搞错了，重新克隆一份干净的，不要在这个目录里继续折腾 |
| `LF will be replaced by CRLF` | Windows 与 Mac 换行符差异的提示 | 无害，忽略即可 |
| 中文文件名显示成一串数字 | Git 默认转义非 ASCII 字符 | `git config --global core.quotepath false` |
| 提交后 GitHub 上没显示头像 | 提交邮箱和账号邮箱不一致 | 用 `git config --global user.email` 改成注册邮箱，之后的提交就正常了 |
| 推送成功但页面没变化 | 看的是 `main`，你推的是自己的分支 | 在分支下拉框里切到你的分支，或直接发 PR |

### 11.1 固定 SSH 的 443 通道（解决连接被重置）

如果 `ssh -T git@github.com` 报 `Connection reset` 或超时，说明 22 端口走不通。改用 GitHub 官方的 443 端口通道，它是为这种情况专门提供的。

**Windows**：用记事本打开（或新建）文件 `C:\Users\你的用户名\.ssh\config`，注意**文件名就叫 config，没有扩展名**，保存时编码选 UTF-8。内容是：

```
Host github.com
  HostName ssh.github.com
  Port 443
  User git
```

**macOS**：编辑 `~/.ssh/config`，内容相同。

保存后重新测试：

```bash
ssh -T git@github.com
```

看到 `Hi 你的用户名!` 就通了。之后 `git push`、`git pull` 照常用，**远程地址不需要改**。

### 11.2 如果你想彻底不用命令行改文档

对于只需要改 `.md` 文档、不写代码的成员，可以完全在网页上操作：

1. 打开仓库，点进要改的文件
2. 点右上角铅笔图标 `Edit this file`
3. 直接改内容
4. 页面下方 `Commit changes` 区域，**选择 `Create a new branch for this commit and start a pull request`**，填一个分支名
5. 点 `Propose changes`，再点 `Create pull request`

效果和本地操作完全一样：一样生成分支、一样发 PR、一样需要组长合并。代价是不能批量改多个文件，也没法在本地运行看效果。写文档、改错别字这类场景，这条路最省事。

---

## 十二、绝对不能做的事

这些每一条都造成过真实的损失，逐条看完。

1. **不要直接往 `main` 推送。** 推送前用 `git branch` 看一眼当前分支，带 `*` 的必须是你自己的 `feature/xxx`。
2. **不要提交密钥、令牌、账号密码、单位内部数据。** 一旦推上去，即使后来删掉，历史记录里仍然查得到。
3. **不要提交 `node_modules`、虚拟环境目录、大数据文件。** 会把仓库撑到几百 MB，所有人克隆都变慢。仓库的 `.gitignore` 已经排除了常见项，但仍要自己看一眼 `git status` 的清单。
4. **不要两个人同时改同一个文件。** 这是冲突的主要来源。拆任务时按文件边界拆。
5. **不要养超过两天不合并的分支。** 分支活得越久，冲突越难解。
6. **不要在别人的分支上改东西**，也不要用别人的分支继续开发。
7. **不要用 `git push --force` 推 `main`。** 会覆盖别人的提交，且无法恢复。
8. **不要把私钥 `id_ed25519`（没有 `.pub` 后缀的那个）发给任何人**，包括组长。
9. **不要在 PR 合并前就删掉自己的分支**，PR 会随之关闭。

---

## 十三、每日流程速查

### 组员每天只需记住这五组命令

```bash
# ① 开工：同步主线
git switch main && git pull

# ② 开分支（一条分支只做一件事）
git switch -c feature/你的拼音名-任务名

# ③ 改完提交（把文件路径换成实际的）
git add 文件路径
git commit -m "feat: 做了什么"

# ④ 推送（首次加 -u，之后直接 git push）
git push -u origin HEAD

# ⑤ 打开终端里给出的链接，在网页上发 PR
```

### 每日节奏建议

| 时间 | 做什么 |
| --- | --- |
| 开工时 | 花 10 分钟同步代码、对齐今天各自做什么、昨天卡在哪 |
| 上午 | 在自己的分支上开发，中途可以多次 commit，不必等做完才提交 |
| 下午 | 完成一个可用的片段就推送并发 PR，不要全部堆到收工 |
| 收工前 | 确认当天的 PR 都已合并，未合并的说明进度和卡点 |
| 合并后 | 切回 `main` 拉取最新，删掉已合并的本地分支 `git branch -d 分支名` |

### 组员上手检查表

第一次配置完成后，逐项打勾，全部通过就可以正常参与协作了：

- [ ] 能登录 GitHub，邮箱已验证
- [ ] 已把用户名发给组长，且已接受邀请（能打开仓库页面，不是 404）
- [ ] `git --version` 有输出
- [ ] `git config --global --list` 里姓名和邮箱正确，邮箱与 GitHub 一致
- [ ] `ssh -T git@github.com` 返回 `Hi 你的用户名!`
- [ ] 本地已有项目目录，`git status` 显示 `On branch main`、`nothing to commit`
- [ ] 能独立走完一次「开分支 → 改文件 → 提交 → 推送 → 发 PR」全流程
- [ ] 知道推送前要用 `git branch` 确认不在 `main` 上

### 组长检查表

- [ ] 四位成员的邀请都已接受（`Settings → Collaborators` 里无 pending）
- [ ] 所有成员权限为 `Write`，没有误给 `Admin`
- [ ] 已告知所有人：不得直推 `main`，全部走 PR
- [ ] 已确认成员都能成功推送（让每人推一个测试分支验证一次）
- [ ] 已明确 PR 的审查人是谁，避免 PR 挂着没人管
- [ ] 已约定每天的合并时间窗口

---

## 十四、名词对照

文档里出现的术语，一次说清，不用另外查。

| 术语 | 通俗解释 |
| --- | --- |
| 仓库 Repository | 存放项目所有文件和历史的容器，对应 GitHub 上一个页面 |
| 克隆 Clone | 把云端仓库完整下载到本地，只需做一次 |
| 分支 Branch | 从主线分出来的独立工作线，你在上面随便改，不影响别人 |
| `main` | 默认的主线分支，始终保持可运行 |
| 提交 Commit | 给当前改动拍一张快照，带说明，是本地操作 |
| 推送 Push | 把本地提交上传到云端 |
| 拉取 Pull | 把云端的新改动下载到本地 |
| 远程 Origin | 云端仓库在你本地的代称，`origin/main` 就是云端的 main |
| PR / Pull Request | 申请把自己的分支合并进主线，需要别人审查同意 |
| Review | 审查，看代码并给同意或修改意见 |
| Merge | 合并，把分支的改动并入主线 |
| Squash | 合并时把多次提交压成一条，保持主线历史干净 |
| 冲突 Conflict | 两人改了同一处，需要人工决定保留哪个 |
| Fork | 复制别人的仓库到自己账号下，本项目是内部协作，用不到 |

---

## 十五、卡住了怎么办

按这个顺序尝试，比在群里问「为什么不行」快得多。

1. **先看报错原文。** 把终端的完整报错复制下来，对照第十一章的表格。九成的报错都能在上面找到。
2. **确认当前目录和分支。** 执行 `pwd` 和 `git branch`，确认自己在项目目录里、在正确的分支上。这两个信息不对，后面全会错。
3. **确认网络。** 执行 `ssh -T git@github.com`，如果这一步失败，先解决连接问题，其他都不用试。
4. **问人的时候带上三样信息**：你想做什么、执行了什么命令、完整的报错内容（不要截图裁掉一半，也不要只说「报错了」）。

最后一条建议：**第一次操作时，让组长在旁边看着走一遍。** 前面这些步骤单看都简单，但第一次做时在「复制公钥」「接受邀请」「确认 base 和 compare 方向」这几个地方出错率最高，而这几处的报错信息往往指向错误的方向，自己排查很耗时间。
