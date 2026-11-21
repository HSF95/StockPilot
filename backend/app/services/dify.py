"""Dify chatflow 客户端。

方向：后端 → Dify，只需要出向可达，不需要 Dify 回连本机。
配置项：`DIFY_BASE_URL`、`DIFY_API_KEY`（见 backend/.env）。

这里刻意不引入 requests/httpx：urllib 足够，少一个依赖就少一处离线安装的麻烦。
调用是阻塞的（单轮 5~13 秒），FastAPI 的同步端点跑在线程池里，不会卡住事件循环。
"""

import json
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from ..config import settings

# Dify 走的是 Tailscale 内网地址（100.64/10）。若被 HTTP_PROXY 这类公网代理接管，
# 请求会拿着内网地址去公网回源，必然超时或被拒（403）。这里强制绕过系统代理。
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# 出向连通性预检的超时。只用来判断"这台机器到底能不能到 Dify"，
# 真正的读写仍走 settings.dify_timeout（单轮生成可能要十几秒）。
CONNECT_TIMEOUT = 3.0


class DifyError(Exception):
    """调用 Dify 失败：网络不通、鉴权失败、应用内部报错。"""


def _probe() -> None:
    """TCP 预检：连不上就立刻报错，不要等满 120 秒。

    urllib 的 timeout 同时管连接和读取。主机不可达时（典型是这台机器没连 VPN），
    连接会一直重试到 timeout，界面上就是助手转两分钟才失败。先用 3 秒握一次手，
    不通马上给出可操作的提示。
    """
    parts = urlsplit(settings.dify_base_url)
    host = parts.hostname
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if not host:
        raise DifyError("DIFY_BASE_URL 配置有误：%s" % settings.dify_base_url)
    try:
        with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT):
            return
    except OSError as exc:
        raise DifyError(
            "连不上对话服务 %s:%s（%s）。请确认本机已连 VPN；"
            "若演示用的是另一台机器，见 docs/demo-runbook.md 的转发方案。" % (host, port, exc)
        ) from exc


def _build_request(query: str, conversation_id: str, user: str, mode: str) -> urllib.request.Request:
    if not settings.dify_api_key:
        raise DifyError("未配置 DIFY_API_KEY，请在 backend/.env 中填写 Dify 应用的 API 密钥")

    url = settings.dify_base_url.rstrip("/") + "/v1/chat-messages"
    payload = {
        "inputs": {},
        "query": query,
        "response_mode": mode,
        "conversation_id": conversation_id or "",
        "user": user,
        "auto_generate_name": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer %s" % settings.dify_api_key,
            # 流式必须显式声明，否则某些反代会攒够一整块再吐出，前端看到的就是"最后一次性出现"
            "Accept": "text/event-stream" if mode == "streaming" else "application/json",
        },
    )


def _http_error(exc: urllib.error.HTTPError) -> DifyError:
    raw = ""
    try:
        raw = exc.read().decode("utf-8", "replace")
        detail = json.loads(raw).get("message") or raw
    except Exception:
        detail = raw or str(exc)
    return DifyError("Dify 返回 %s：%s" % (exc.code, detail))


def chat(query: str, conversation_id: str = "", user: str = "wms-agent") -> dict:
    """发一句话给 chatflow，返回原始响应。

    响应里的 conversation_id 必须由调用方保存，下一轮带回来，多轮上下文才接得上。
    """
    _probe()
    request = _build_request(query, conversation_id, user, "blocking")
    try:
        with _OPENER.open(request, timeout=settings.dify_timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise _http_error(exc) from exc
    except urllib.error.URLError as exc:
        raise DifyError("连接 Dify 失败（%s）：%s" % (request.full_url, exc.reason)) from exc
    except json.JSONDecodeError as exc:
        raise DifyError("Dify 响应不是合法 JSON：%s" % exc) from exc


def stream(query: str, conversation_id: str = "", user: str = "wms-agent"):
    """流式调用，逐条产出 Dify 的 SSE 事件（已解析成 dict）。

    事件类型里我们只关心三种：
    - `node_started`：节点开始执行，`data.title` 是节点名，用来给前端报"正在做什么"；
    - `message`：`answer` 是增量文本（chatflow 里只由 answer 节点产出）；
    - `message_end` / `workflow_finished`：收尾，带 conversation_id 与用量。

    生成器的异常要等到迭代时才抛，所以 try 包住整个迭代过程。
    """
    _probe()
    request = _build_request(query, conversation_id, user, "streaming")
    try:
        with _OPENER.open(request, timeout=settings.dify_timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", "replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    yield json.loads(data)
                except json.JSONDecodeError:
                    # 心跳或注释行，跳过即可，不影响后续事件
                    continue
    except urllib.error.HTTPError as exc:
        raise _http_error(exc) from exc
    except urllib.error.URLError as exc:
        raise DifyError("连接 Dify 失败（%s）：%s" % (request.full_url, exc.reason)) from exc
