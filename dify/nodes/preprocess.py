# -*- coding: utf-8 -*-
"""入参归一化。只做文本清洗与待确认状态的解码，不做任何业务判断。"""

import json
import re


def _normalize(text):
    """全角转半角、压缩空白。中文标点保留，避免把「，」和「,」判成两回事。"""
    if not text:
        return ""
    out = []
    for ch in str(text):
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    text = "".join(out)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return text.strip()


def main(query: str, pending_raw: str) -> dict:
    q = _normalize(query)
    q = q[:1000]

    pending = {}
    try:
        if pending_raw and str(pending_raw).strip():
            parsed = json.loads(pending_raw)
            if isinstance(parsed, dict) and parsed.get("intent"):
                pending = parsed
    except Exception:
        pending = {}

    has_pending = "1" if pending else "0"
    pending_summary = pending.get("summary", "") if pending else ""

    return {
        "q": q,
        "has_pending": has_pending,
        "pending_summary": pending_summary,
        "pending_json": json.dumps(pending, ensure_ascii=False),
    }
