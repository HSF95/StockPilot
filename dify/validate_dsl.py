# -*- coding: utf-8 -*-
"""校验生成的 DSL 能否被 Dify 导入并跑通。

校验的是「导入会报错或运行会取空值」的那类问题，不是风格问题：
- YAML 往返是否无损
- 节点 id 是否唯一、边的两端是否存在
- if-else 的 sourceHandle 是否与 case_id 对得上
- 变量选择器是否指向真实存在的节点与输出
- 代码节点能否编译、outputs 声明是否齐全
- 是否存在孤立节点、多个 answer 是否都是终点
"""

import io
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
TARGET = HERE / "wms-query-agent.yml"

LLM_OUTPUTS = {"text", "reasoning_content", "usage", "finish_reason"}
HTTP_OUTPUTS = {"body", "status_code", "headers", "files"}

errors = []
warns = []


def err(msg):
    errors.append(msg)


def warn(msg):
    warns.append(msg)


def main():
    raw = io.open(TARGET, encoding="utf-8").read()
    doc = yaml.safe_load(raw)
    doc2 = yaml.safe_load(yaml.dump(doc, allow_unicode=True))
    if doc != doc2:
        err("YAML 往返后结构发生变化")

    app = doc["app"]
    wf = doc["workflow"]
    if app["mode"] != "advanced-chat":
        err("app.mode 应为 advanced-chat，实际 %s" % app["mode"])
    if doc["version"] != "0.6.0":
        err("version 应为 0.6.0（对齐 1.14.2），实际 %s" % doc["version"])

    nodes = wf["graph"]["nodes"]
    edges = wf["graph"]["edges"]
    by_id = {}
    for n in nodes:
        i = n["id"]
        if i in by_id:
            err("节点 id 重复：%s" % i)
        by_id[i] = n

    conv = {v["name"] for v in wf.get("conversation_variables") or []}
    env = {v["name"] for v in wf.get("environment_variables") or []}

    def outputs_of(n):
        d = n["data"]
        t = d["type"]
        if t == "code":
            return set((d.get("outputs") or {}).keys())
        if t == "llm":
            return set(LLM_OUTPUTS)
        if t == "http-request":
            return set(HTTP_OUTPUTS)
        if t == "start":
            return {"sys.query", "sys.files", "sys.conversation_id", "sys.user_id", "sys.app_id", "sys.workflow_id"}
        return set()

    # ---- 边
    out_edges = {i: [] for i in by_id}
    in_edges = {i: [] for i in by_id}
    for e in edges:
        s, t, h = e["source"], e["target"], e["sourceHandle"]
        if s not in by_id:
            err("边 %s 的 source 不存在" % e["id"])
            continue
        if t not in by_id:
            err("边 %s 的 target 不存在" % e["id"])
            continue
        out_edges[s].append(e)
        in_edges[t].append(e)
        st = by_id[s]["data"]["type"]
        if st == "if-else":
            valid = {c["case_id"] for c in by_id[s]["data"]["cases"]} | {"false"}
            if h not in valid:
                err("边 %s：sourceHandle=%s 不在 if-else 的 case 里（%s）" % (e["id"], h, sorted(valid)))
        else:
            if h != "source":
                err("边 %s：%s 节点应使用 sourceHandle=source，实际 %s" % (e["id"], st, h))
        if e["data"].get("sourceType") != st:
            err("边 %s：data.sourceType=%s 与节点类型 %s 不一致" % (e["id"], e["data"].get("sourceType"), st))
        if e["data"].get("targetType") != by_id[t]["data"]["type"]:
            err("边 %s：data.targetType 与目标节点类型不一致" % e["id"])

    # ---- 连通性与终点
    for n in nodes:
        i, t = n["id"], n["data"]["type"]
        if t == "start":
            if in_edges[i]:
                err("start 节点不应有入边")
            continue
        if not in_edges[i]:
            err("节点「%s」(%s) 没有入边，永远不会执行" % (n["data"].get("title"), i))
        if t == "answer":
            if out_edges[i]:
                err("answer 节点「%s」不应有出边" % n["data"].get("title"))
        elif not out_edges[i]:
            err("节点「%s」(%s) 没有出边，流程会断在这里" % (n["data"].get("title"), i))

    # ---- if-else 每个 case 都要有出边
    for n in nodes:
        if n["data"]["type"] != "if-else":
            continue
        used = {e["sourceHandle"] for e in out_edges[n["id"]]}
        for c in n["data"]["cases"]:
            if c["case_id"] not in used:
                err("if-else「%s」的 case %s 没有出边" % (n["data"].get("title"), c["case_id"]))
        if "false" not in used:
            warn("if-else「%s」没有 false 分支，未命中时流程会断" % n["data"].get("title"))

    # ---- 变量引用
    def check_selector(sel, where):
        if not isinstance(sel, list) or len(sel) != 2:
            err("%s：变量选择器格式错误 %r" % (where, sel))
            return
        scope, key = sel
        if scope == "env":
            if key not in env:
                err("%s：引用了不存在的环境变量 %s" % (where, key))
        elif scope == "conversation":
            if key not in conv:
                err("%s：引用了不存在的会话变量 %s" % (where, key))
        elif scope == "sys":
            pass
        else:
            if scope not in by_id:
                err("%s：引用了不存在的节点 %s" % (where, scope))
                return
            outs = outputs_of(by_id[scope])
            if key not in outs:
                err("%s：节点「%s」没有输出 %s（可用：%s）"
                    % (where, by_id[scope]["data"].get("title"), key, sorted(outs)))

    for n in nodes:
        d = n["data"]
        t = d["type"]
        title = d.get("title")
        if t == "code":
            for v in d.get("variables") or []:
                check_selector(v.get("value_selector"), "代码节点「%s」输入 %s" % (title, v.get("variable")))
            if not d.get("outputs"):
                err("代码节点「%s」没有声明 outputs" % title)
            for k, spec in (d.get("outputs") or {}).items():
                if spec.get("type") not in ("string", "number", "object", "array[string]",
                                            "array[number]", "array[object]", "array[boolean]", "boolean"):
                    err("代码节点「%s」输出 %s 的类型 %r 不合法" % (title, k, spec.get("type")))
            try:
                compile(d["code"], "<%s>" % title, "exec")
            except SyntaxError as ex:
                err("代码节点「%s」语法错误：第 %s 行 %s" % (title, ex.lineno, ex.msg))
        elif t == "assigner":
            # Dify 1.14.2 的 VariableOperation 枚举，注意是 over-write 而非 overwrite
            allowed_ops = {"over-write", "clear", "append", "extend", "set",
                           "=", "+=", "-=", "/=", "remove-first", "remove-last"}
            for it in d.get("items") or []:
                check_selector(it.get("variable_selector"), "赋值节点「%s」目标" % title)
                tgt = it.get("variable_selector") or []
                if tgt and tgt[0] != "conversation":
                    err("赋值节点「%s」只能写会话变量，实际 %s" % (title, tgt))
                op = it.get("operation")
                itype = it.get("input_type")
                if op not in allowed_ops:
                    err("赋值节点「%s」operation=%r 不在 Dify 枚举内（应为 over-write）" % (title, op))
                # 操作与取值来源的合法组合。Dify 在节点执行时才校验，导入时不报，
                # 所以只能在这里静态堵住：clear 只收变量源，set/over-write 各有固定来源。
                pairs = {
                    "clear": {"variable"},
                    "set": {"constant"},
                    "over-write": {"variable"},
                    "append": {"variable", "constant"},
                    "extend": {"variable"},
                }
                if op in pairs and itype not in pairs[op]:
                    err("赋值节点「%s」operation=%s 不支持 input_type=%s（应为 %s）"
                        % (title, op, itype, " / ".join(sorted(pairs[op]))))
                if itype == "variable":
                    check_selector(it.get("value"), "赋值节点「%s」取值" % title)
                elif itype == "constant":
                    if op == "clear":
                        err("赋值节点「%s」clear 不接受常量值" % title)
                    if not isinstance(it.get("value"), str):
                        err("赋值节点「%s」常量值应为字符串" % title)
                else:
                    err("赋值节点「%s」input_type=%r 未预期" % (title, itype))
        elif t == "if-else":
            for c in d.get("cases") or []:
                for cd in c.get("conditions") or []:
                    check_selector(cd.get("variable_selector"), "条件分支「%s」" % title)
        elif t in ("answer",):
            # answer 用 {{#node.var#}} 模板，单独校验
            import re
            for m in re.finditer(r"\{\{#([0-9a-zA-Z_\-]+)\.([0-9a-zA-Z_]+)#\}\}", d.get("answer") or ""):
                check_selector([m.group(1), m.group(2)], "回复节点「%s」" % title)
        elif t == "llm":
            import re
            for p in d.get("prompt_template") or []:
                for m in re.finditer(r"\{\{#([0-9a-zA-Z_\-]+)\.([0-9a-zA-Z_]+)#\}\}", p.get("text") or ""):
                    check_selector([m.group(1), m.group(2)], "模型节点「%s」提示词" % title)

    # ---- 模型配置
    for n in nodes:
        if n["data"]["type"] != "llm":
            continue
        m = n["data"]["model"]
        if m.get("provider") != "yangyaofei/vllm/vllm":
            err("模型节点「%s」provider 非 vllm：%s" % (n["data"]["title"], m.get("provider")))
        cp = m.get("completion_params") or {}
        eb = cp.get("extra_body")
        if not isinstance(eb, str):
            # vllm provider 的 completion_params 走 pydantic 校验，extra_body 声明为
            # str；传对象（哪怕结构正确）会在模型节点执行时抛
            # PluginInvokeError: Model Parameter extra_body should be string。
            err("模型节点「%s」extra_body 必须是 JSON 字符串，当前是 %s"
                % (n["data"]["title"], type(eb).__name__))
        else:
            try:
                parsed = json.loads(eb)
            except Exception as e:
                err("模型节点「%s」extra_body 不是合法 JSON：%s" % (n["data"]["title"], e))
            else:
                if (parsed.get("chat_template_kwargs") or {}).get("enable_thinking") is not False:
                    err("模型节点「%s」extra_body 里 enable_thinking 必须为 false，"
                        "否则思考内容会吃掉 max_tokens、JSON 被截断"
                        % n["data"]["title"])
        if not isinstance(cp.get("max_tokens"), int) or cp.get("max_tokens") < 1200:
            err("模型节点「%s」max_tokens 小于 1200，思考内容会把额度吃光、JSON 尾巴被截断"
                % n["data"]["title"])

    # ---- 汇总
    print("节点 %d 个，连线 %d 条" % (len(nodes), len(edges)))
    types = {}
    for n in nodes:
        types[n["data"]["type"]] = types.get(n["data"]["type"], 0) + 1
    print("类型分布:", ", ".join("%s=%d" % kv for kv in sorted(types.items())))
    for w in warns:
        print("  [警告] " + w)
    if errors:
        print("\n发现 %d 个问题：" % len(errors))
        for e in errors:
            print("  ✗ " + e)
        return 1
    print("\n校验通过：结构、连线、变量引用、代码语法均无问题。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
