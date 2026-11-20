"""Dify chatflow 客户端。

方向：后端 → Dify，只需要出向可达，不需要 Dify 回连本机。
配置项：`DIFY_BASE_URL`、`DIFY_API_KEY`（见 backend/.env）。

这里刻意不引入 requests/httpx：urllib 足够，少一个依赖就少一处离线安装的麻烦。
调用是阻塞的（单轮 5~13 秒），FastAPI 的同步端点跑在线程池里，不会卡住事件循环。
"""

import json
import urllib.error
import urllib.request

from ..config import settings


class DifyError(Exception):
    """调用 Dify 失败：网络不通、鉴权失败、应用内部报错。"""


def chat(query: str, conversation_id: str = "", user: str = "wms-agent") -> dict:
    """发一句话给 chatflow，返回原始响应。

    响应里的 conversation_id 必须由调用方保存，下一轮带回来，多轮上下文才接得上。
    """
    if not settings.dify_api_key:
        raise DifyError("未配置 DIFY_API_KEY，请在 backend/.env 中填写 Dify 应用的 API 密钥")

    url = settings.dify_base_url.rstrip("/") + "/v1/chat-messages"
    payload = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "conversation_id": conversation_id or "",
        "user": user,
        "auto_generate_name": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer %s" % settings.dify_api_key,
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=settings.dify_timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = ""
        try:
            raw = exc.read().decode("utf-8", "replace")
            detail = json.loads(raw).get("message") or raw
        except Exception:
            detail = raw or str(exc)
        raise DifyError("Dify 返回 %s：%s" % (exc.code, detail)) from exc
    except urllib.error.URLError as exc:
        raise DifyError("连接 Dify 失败（%s）：%s" % (url, exc.reason)) from exc
    except json.JSONDecodeError as exc:
        raise DifyError("Dify 响应不是合法 JSON：%s" % exc) from exc
