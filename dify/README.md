# 仓库数据助手（Dify Chatflow）

自然语言驱动的仓库数据查询与改动。用户说一句话，系统判断是入库／出库／移库／查询，信息齐全就出一张确认单，回复「确认」后才真正动库存。

- 目标平台：Dify **1.14.2**，DSL 版本 `0.6.0`
- 模型：`http://192.1.80.111:36400/v1`，`/model/Qwen38-27B-FP8`（32K 上下文）
- 交付文件：`dify/wms-query-agent.yml`
- 运行方向：**后端 → Dify**（拉取），Dify 不回调本机

---

## 一、为什么是拉取而不是回调

最早的设计是 Dify 在用户确认后回调本机的 `/api/agent/execute`。实测走不通：Dify 部署在单位网段（`192.1.80.109`），本机在局域网（`192.168.11.9`），两者之间只有一条 OpenVPN，**出去可以，进来不行**——报错要 45 秒才返回，后端访问日志里一条请求都没有。要让回调成立，得同时凑齐 VPN 回程、防火墙放行、固定地址三件事，缺一不可。

改成拉取后只需要一个方向：

```
用户 → 前端对话抽屉 → POST /api/agent/chat
                            └→ 调 Dify /v1/chat-messages（出向，已验证可达）
                                 └→ 拿到带信封的回答
                                      └→ 后端按 plan 建单 / 执行查询 → 返回前端
```

代价是"确认"这一步要由后端把计划传下去：Dify 仍负责理解、追问、出确认单，
确认后的执行由后端本地完成。**写操作依然只认结构化 plan**，不执行 Dify 生成的 SQL。

---

## 二、目录里有什么

| 文件 | 用途 |
| --- | --- |
| `wms-query-agent.yml` | **交付物**，导入 Dify 的 DSL |
| `build_dsl.py` | 生成器。改提示词、改节点后重新生成 |
| `validate_dsl.py` | 结构校验：节点 id、连线、变量引用、代码语法、赋值节点枚举 |
| `nodes/*.py` | 四个代码节点的源码，生成时注入 yml |
| `test_nodes.py` | 代码节点行为测试（66 项，不调模型） |
| `test_llm.py` | 真实模型端到端（24 项） |
| `test_sql.py` | 模型生成的 SQL 在库副本上执行（21 项） |

后端承接的两套测试在 `backend/tests/`：`test_agent_execute.py`（41 项，回调入口）、
`test_agent_chat.py`（27 项，拉取链路，含假 Dify）。

---

## 三、导入步骤

1. Dify → 工作室 → 创建空白应用 → 选「Chatflow」；
2. 右上角「…」→ 导入 DSL 文件 → 选 `wms-query-agent.yml`（已有应用就覆盖导入）；
3. 导入后**先做下面四项核对**，再开始对话。

### 导入后必查四项

| 检查项 | 位置 | 期望 | 不通过怎么办 |
| --- | --- | --- | --- |
| 模型绑定 | 两个 LLM 节点「意图与要素解析」「生成查询 SQL」 | provider `yangyaofei/vllm/vllm`，模型 `/model/Qwen38-27B-FP8` | 节点里重新选一次模型，保存 |
| 会话变量 | 编排页画布右上方「变量」→「会话变量」标签 | 有 `pending_action`（字符串，默认空） | 手动新建同名变量 |
| 三个赋值节点 | 画布上「记录待确认计划」「清空待确认」「执行后清空待确认」 | 目标均为 `conversation.pending_action`，操作均为 `over-write` | 手动重选目标变量 |
| 模型高级参数 | 两个 LLM 节点的模型设置 → 参数 | `extra_body` 为**字符串** `{"chat_template_kwargs": {"enable_thinking": false}}` | 见本文第十节末段；写成对象会直接抛 `should be string` |

**变量面板不在「应用设置」里**：打开编排页面（画布），顶部工具栏右端、靠近「预览」「发布」的位置有一个「变量」入口，点开是抽屉，分「会话变量」「环境变量」两个标签页。会话变量和环境变量都随 DSL 导入、自带默认值，这一步是**核对**不是新建。

**赋值节点为什么全用 `over-write`**（这里踩了三次，值得记一下）：

| 操作 | 取值来源 | 能否用 | 原因 |
| --- | --- | --- | --- |
| `over-write` | `variable` | ✅ 用它 | 覆盖为上游变量，本 DSL 三个赋值节点统一走这条 |
| `clear` | `variable` | ❌ | 配 `constant` 会报 `Input type constant is not supported for operation clear` |
| `set` | `constant` | ❌ | 值填空串会被发布前检查拦成「变量不能为空」 |

所以「清空待确认」不是用 `clear`，而是**覆盖成「落库要素校验」节点输出的 `empty`（恒为空串）**。`preprocess.py` 判空只看是否为空串，效果完全一致，而这条组合已在「记录待确认计划」上实测通过，不必赌 Dify 的字段组合。

另外 `over-write` 必须带连字符，写成 `overwrite` 会报 `VariableAssignerNodeData` 枚举错误。

环境变量只剩一个（可留空）：

```
wms_operator = 智能助手        # 仅用于在确认单里渲染 SQL 留痕的 operator 文本
```

真实写库时的操作人由后端配置 `AGENT_OPERATOR` 决定，与这里无关。
旧版本的 `wms_api_base`、`wms_exec_mode` 已经不需要了——流程里没有 HTTP 节点，执行模式也移到后端。覆盖导入后如果还能看到这两个变量，删掉即可。

DSL 里已声明 `yangyaofei/vllm:0.2.3` 插件依赖。若你的 Dify 装的是其他版本，导入时会提示插件缺失，装好后重新选一次模型即可，不必改 DSL。

---

## 四、流程结构

```
开始
 └─ 统一输入（全角转半角、取待确认计划）
     └─ 意图与要素解析（模型，输出 JSON）
         └─ 落库要素校验（名称→ID、数量/单位校验、缺项判断）
             └─ 按意图分流
                 ├─ 生成确认单 ─ 记录待确认计划 ─ 输出确认单（附 confirm 信封）
                 ├─ 追问缺失项（附 ask 信封）
                 ├─ 取消 ─ 清空待确认 ─ 取消回执（附 cancel 信封）
                 ├─ 无待确认提示（附 none 信封）
                 ├─ 能力说明（附 chat 信封）
                 ├─ 查询 ─ 生成 SQL ─ 只读闸门 ─ 是否可用 ─┬─ 查询已下发（附 query + sql 信封）
                 │                                        └─ 查询被拦截（附 blocked 信封）
                 └─ 确认 ─ 生成写入 SQL ─ 是否可执行 ─┬─ 清空待确认 ─ 计划已确认（附 execute + plan 信封）
                                                      └─ 计划不可执行（附 blocked 信封）
```

22 个节点、21 条连线，三处 if-else 分流。**流程里没有 HTTP 请求节点**——它只负责把话听懂、
把计划说清楚，执行一律交给后端。

### 信封：文本给人看，代码块给程序读

每条回复末尾附一个 `wms` 代码块：

````
【确认单】移库 ｜ 5 吨 螺纹钢筋 HRB400 φ12 ｜ 中心材料库 → 一号线现场库
| 项目 | 内容 |
| --- | --- |
| 材料 | 螺纹钢筋 HRB400 φ12 ｜ CL010001 ｜ t |
...

```wms
{"action": "confirm", "plan": {"intent": "transfer", "material_id": 1, "qty": 5,
 "from_warehouse_id": 1, "to_warehouse_id": 2, "reason": "allocate", ...}}
```
````

`action` 取值：`confirm`、`execute`、`query`、`ask`、`cancel`、`none`、`chat`、`blocked`。
后端取**最后一块** `wms` 代码块解析，解析不出来就整段当纯文本回显，不会因为格式异常中断对话。

选代码块而不是 HTML 注释，是因为 Dify 的 markdown 渲染可能吃掉注释；选 `wms` 这个语言标记而不是
`json`，是为了不和回答里其他代码块混淆。给人看的文本完整保留，所以在 Dify 里手动对话依然是正常观感。

---

## 五、后端接口（拉取模式）

```
POST /api/agent/chat
{ "message": "把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库",
  "conversation_id": "" }        // 第二轮把上一轮返回的 conversation_id 带回来
```

响应（多余字段省略）：

```json
{ "ok": true, "action": "confirm", "conversation_id": "…",
  "reply": "【确认单】移库 ｜ … ", "plan": {"intent": "transfer", "qty": 5, …} }
```

| action | 含义 | 前端表现 |
| --- | --- | --- |
| `confirm` | 出了确认单，等用户确认 | 渲染计划表格 + 「确认执行」「取消」按钮 |
| `done` | 已建单，`order_no`、`stock` 回显结存 | 显示单号与变动后的库存 |
| `answer` | 查询结果，`rows`、`row_count`、`sql` | 渲染结果表格 |
| `ask` / `cancel` / `none` / `chat` / `blocked` | 纯回话 | 直接显示文本 |
| `error` | 执行被拒或服务不可用，`error` 给错误码 | 红色气泡 + 原因 |

失败一律 HTTP 200 + `ok=false`，错误码沿用回调接口那一套：`INSUFFICIENT_STOCK`、
`BAD_PLAN`、`SQL_REJECTED`、`SQL_ERROR`、`DIFY_ERROR`。

配置在 `backend/.env`：

```
DIFY_BASE_URL=http://192.1.80.109:33100
DIFY_API_KEY=app-xxxxxxxx
AGENT_OPERATOR=智能助手
```

`DIFY_API_KEY` 是 Dify 应用的「API 访问」密钥，只放本地 `.env`，不进仓库。
超时默认 120 秒（模型单轮 5~13 秒，留足余量）。

### 另一个入口：/api/agent/execute

如果将来 Dify 与本机确实能互通，或者别的系统想直接落单，仍可用回调模式：

```
POST /api/agent/execute
{ "dry_run": false, "intent": "transfer", "operator": "智能助手",
  "plan": {…}, "sql": "…" }
```

契约与错误码见 `docs/api-reference.md` 第十一节。写操作只按 plan 走服务层，`sql` 只回显留痕。

---

## 六、人工测试用例

按顺序走一遍。现在没有 dry_run 的中间态：确认单阶段不动库，点「确认执行」才建单。

| # | 输入 | 预期 |
| --- | --- | --- |
| 1 | `帮我入库10吨螺纹钢筋HRB400 φ12到中心材料库` | 出确认单，点确认后返回单号，中心材料库该材料 0 → 10 |
| 2 | `把5吨螺纹钢筋HRB400 φ12从中心材料库移到一号线现场库` | 出移库确认单，确认后两仓各变动 5，流水多两条 |
| 3 | `把螺纹钢筋从中心材料库移到周转材料库` | 追问规格，列出 φ12 与 φ20 两条，不出确认单 |
| 4 | `从中心材料库给一号线土建三标领3吨螺纹钢筋HRB400 φ12` | 出出库确认单，项目 PR26001，类型项目领用 |
| 5 | `中心材料库现在还有多少螺纹钢筋HRB400 φ12？` | 直接返回查询结果表格，不动库 |
| 6 | 出确认单后回 `算了不改了` | 提示已取消，不产生单据 |
| 7 | `你好，你是谁` | 说明能做的四类事，不误判成业务操作 |
| 8 | `入库点钢筋` | 追问数量与仓库，而不是猜一个数 |
| 9 | `入库5吨螺纹钢筋HRB400 φ12和3吨水泥到中心材料库` | 只处理第一种材料，提示分开说 |

第 3 条是设计重点：库里「螺纹钢筋」有 φ12 和 φ20 两条记录，系统此时**必须追问而不是随便挑一条**。

**螺纹钢筋 φ12 的期初结存是 0**，所以第一条必须先用例 1 入库，否则用例 2、4 会被可用量校验拒掉——这不是缺陷，是数据为空。

---

## 七、设计取舍

**执行放在后端，不放在流程里。** 流程擅长的是"把话听懂、把缺的问出来"；建单要的是事务、可用量校验、
项目领用累计、作废冲正，这些在 `services/stock` 里已经写好了。让 HTTP 节点直接跑 SQL，等于把
一套业务规则复制到流程里，还得跟着代码一起改。

**写操作不让模型自由写 SQL。** 模型只输出结构化计划（材料、数量、仓库、类型），SQL 由固定模板渲染，
只作留痕。模型被诱导或理解偏差时，自由生成 SQL 的失败方式是"写出 `DELETE FROM inventory`"或
"漏掉库存校验"，而模板化的失败方式只是"参数填错"，后者能被校验拦住、能回滚。

**名称到 ID 的映射放在代码里，不放在模型里。** 模型只负责把"水泥"识别成材料名，`CL010004`
由代码按名称+规格匹配得出。匹配不到或多条命中时一律追问。

**确认阶段不重新解析用户那句话。** 待确认计划以 JSON 存在会话变量 `pending_action` 里，用户回
「确认」时直接拿这份计划。多轮里让模型重述参数，是最容易漂移的地方。

**只读查询有硬闸门。** 模型生成的 SELECT 必须过四道检查：单语句、只读、白名单表、强制 LIMIT。
任何一条不满足就终止，不"先执行看看"。后端拿到 SQL 后会**再检一遍**，不因为上游校验过就免检。

**确认后立即清空 `pending_action`。** 理论上如果建单失败，用户想说"再试一次"就没有计划了，得重新描述。
这是刻意选的：宁可多问一句，也不要让同一张单被执行两次。

---

## 八、本期边界

| 未做 | 说明 |
| --- | --- |
| 盘点 | 按需求本期不做，流程里没有这个意图 |
| 一次多种材料 | 只取第一种，提示用户分开说。多行明细需要改计划和表单结构 |
| 单位换算 | 「5 吨」与材料单位不一致时追问，不做自动换算 |
| 鉴权与权限 | 对话接口沿用系统登录态；`/api/agent/execute` 可选用 `X-Agent-Token` 收口 |
| 会话隔离 | 同一会话内 `pending_action` 单槽位，同时只能挂一个待确认操作 |
| 撤销 | 「取消」只清空待确认，不撤销已执行的操作（已执行的在单据页作废） |

材料、仓库、项目清单目前**内嵌在提示词与代码里**，取自当前 `wms.db`（3 个仓库、24 种材料、4 个项目）。
基础资料变动后重新执行 `build_dsl.py` 即可同步。

---

## 九、重新生成与测试

```powershell
cd C:\Users\user\Desktop\wms-project

# 改完提示词或节点代码后重新生成
backend\.venv\Scripts\python.exe dify\build_dsl.py

# 结构校验（不调模型，秒级）
backend\.venv\Scripts\python.exe dify\validate_dsl.py

# 代码节点逻辑（66 项，不调模型）
backend\.venv\Scripts\python.exe dify\test_nodes.py

# 真实模型端到端（24 项，约 2 分钟）
backend\.venv\Scripts\python.exe dify\test_llm.py

# 模型生成的 SQL 在库副本上执行（21 项，约 1 分钟）
backend\.venv\Scripts\python.exe dify\test_sql.py
```

后端侧：

```powershell
cd backend

# 回调入口（41 项），跑在库副本上
.\.venv\Scripts\python.exe tests\test_agent_execute.py --base http://127.0.0.1:8012 --db smoke.db

# 拉取链路（27 项），自带假 Dify 与临时库，一键跑完
.\.venv\Scripts\python.exe tests\test_agent_chat.py
```

`test_sql.py` 与两个后端测试都只读或只在副本上写，不碰线上库。

---

## 十、已知风险

| 风险 | 现状 | 建议 |
| --- | --- | --- |
| 单点依赖 Dify | Dify 不通就整个对话入口不可用（页面其余功能不受影响） | 已有明确降级提示；后续可加"直连模型"的备用通道 |
| 模型延迟 | 单轮 5~13 秒（system prompt 约 1.2K token） | 前端有 loading 态；要更快就把材料清单改成流程开头拉取 |
| 会话变量依赖 | 导入后若 `pending_action` 未生成，「确认」会走到无待确认提示 | 按第三节手工新建 |
| 提示词与库不同步 | 材料清单内嵌 | 基础资料变动后重新 `build_dsl.py` |
| 信封格式约束 | 后端按 ```wms 代码块解析，流程改动要同步 | 四个 answer 节点的信封由 `build_dsl.py` 统一拼接，不要手改 yml |
| 库存为零的材料 | 螺纹钢筋 φ12 期初为 0 | 先用例 1 入库再测移库 |

Qwen3 默认会先输出思考过程（`content` 里混入推理文本和 `</think>` 残片），两个 LLM 节点都已在
`extra_body` 里关闭 thinking。改模型配置时不要丢掉这一项，否则 JSON 解析会失败。

**`extra_body` 必须写成 JSON 字符串，不能写成对象。** 这一版 vllm provider 对 `completion_params` 做 pydantic 校验，`extra_body` 声明为 `str`；写成 `{"chat_template_kwargs": {...}}` 会在模型节点执行时直接抛 `PluginInvokeError: Model Parameter extra_body should be string.`。正确写法（`build_dsl.py` 已用 `json.dumps` 生成）：

```yaml
extra_body: '{"chat_template_kwargs": {"enable_thinking": false}}'
```

Dify 拿到字符串后自己 `json.loads` 再透传给 vLLM。两个 LLM 节点的 `max_tokens` 仍保持 1200 以上（现在 1500 / 1200）——万一某一轮思考没被关掉、输出偏长，也不至于把 JSON 尾巴截断。

### 确认 / 取消为什么不靠模型判断

「确认」「取消」是两个二值、措辞固定的高频指令，交给模型判断会抖：实测同一条"确认"，入库那轮成功、移库那轮被判成闲聊，原因是模型输出被截断后 `intent` 为空。所以 `parse_router.py` 里有一张词表（`_CONFIRM_WORDS` / `_CANCEL_WORDS`），**命中即覆盖模型判断**：

```python
cmd = _command(q)          # 去标点、转小写、长度 ≤ 8 才参与匹配
if cmd:
    action = cmd           # confirm / cancel
```

长句不参与匹配，所以「确认一下中心材料库有多少水泥」「确认，不过数量改成8吨」仍走模型解析，不会被误判。这样即使模型完全失能，用户说一句"确认"也一定能执行。
