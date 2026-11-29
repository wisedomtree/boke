"""IM 出站推送（ADR-99）：把简报 / 长任务 / 告警单向推到飞书、企业微信或通用 Webhook。

边界（为什么这么做）：
- 只出站、无回调：不做交互卡片与命令回执，省掉平台鉴权、事件订阅与幂等去重；
- 不新增依赖：项目生产依赖没有 httpx，这里只用标准库 urllib.request；
- 失败不影响主流程：发送结果只作为返回值与日志，简报生成照常成功；
- 只允许 http/https、8s 超时；日志只打 host，绝不打印完整 URL（URL 里通常带 bot token）。
"""
from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request

from . import runtime_settings

logger = logging.getLogger("boke.notify")

_TIMEOUT = 8.0
CHANNELS = ("auto", "feishu", "wecom", "generic")

_FEISHU_HOSTS = ("open.feishu.cn", "open.larksuite.com")


def _channel_for(url: str, channel: str = "auto") -> str:
    """显式渠道优先；auto 时按 host 识别，识别不了按通用 Webhook 处理。"""
    ch = (channel or "auto").strip().lower()
    if ch in ("feishu", "wecom", "generic"):
        return ch
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in _FEISHU_HOSTS or host.endswith(".larksuite.com"):
        return "feishu"
    if host == "qyapi.weixin.qq.com":
        return "wecom"
    return "generic"


def build_payload(text: str, channel: str) -> dict:
    """按渠道拼消息体：飞书/企微要各自的 msg_type 外壳，通用 Webhook 只发 text。"""
    if channel == "feishu":
        return {"msg_type": "text", "content": {"text": text}}
    if channel == "wecom":
        return {"msgtype": "text", "text": {"content": text}}
    return {"text": text}


def _post(url: str, payload: dict) -> tuple[int, str]:
    """POST JSON；返回 (HTTP 状态码, 响应文本前 4KB)。异常交给调用方归类。"""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return int(resp.status), resp.read(4096).decode("utf-8", errors="replace")


def _business_error(channel: str, body: str) -> str | None:
    """飞书/企微常见「HTTP 200 但业务失败」：解析 code/errcode，返回错误描述。"""
    try:
        data = json.loads(body) if body.strip() else {}
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    if channel == "feishu":
        code = data.get("code", data.get("StatusCode", 0))
        if code not in (0, "0", None):
            return f"飞书返回错误码 {code}：{data.get('msg') or data.get('StatusMessage') or ''}"
    elif channel == "wecom":
        code = data.get("errcode", 0)
        if code not in (0, "0", None):
            return f"企业微信返回错误码 {code}：{data.get('errmsg') or ''}"
    return None


def send(text: str, *, force: bool = False) -> dict:
    """发送一条文本。force=True 供「发送测试」使用：忽略开关，但仍要求 URL 合法。"""
    text = (text or "").strip()
    if not text:
        return {"status": "skipped", "reason": "消息内容为空"}
    if not force and not runtime_settings.get("notify_enabled"):
        return {"status": "skipped", "reason": "IM 通知未启用"}
    url = str(runtime_settings.get("notify_webhook") or "").strip()
    if not url:
        return {"status": "skipped", "reason": "未配置 Webhook 地址"}
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return {"status": "failed", "reason": "Webhook 必须是 http/https 地址"}

    channel = _channel_for(url, str(runtime_settings.get("notify_channel") or "auto"))
    payload = build_payload(text, channel)
    try:
        status, body = _post(url, payload)
    except Exception as e:  # noqa: BLE001 网络/超时/证书等一律降级为失败结果
        # 只记 host：Webhook URL 通常含 bot token，不能进日志
        logger.warning("notify_failed host=%s channel=%s error=%s",
                       parsed.hostname, channel, e.__class__.__name__)
        return {"status": "failed", "channel": channel,
                "reason": f"发送失败：{e.__class__.__name__}"}

    if not 200 <= status < 300:
        return {"status": "failed", "channel": channel, "reason": f"目标返回 HTTP {status}"}
    biz = _business_error(channel, body)
    if biz:
        logger.warning("notify_rejected host=%s channel=%s", parsed.hostname, channel)
        return {"status": "failed", "channel": channel, "reason": biz}
    return {"status": "sent", "channel": channel}


def notify_briefing(payload: dict) -> dict:
    """把简报压成「日期 + Top3」短消息推送；未启用时静默跳过。"""
    date = str(payload.get("date") or "")
    items = payload.get("items") or []
    lines = [f"每日技术简报 {date}".strip()]
    for i, it in enumerate(items[:3], 1):
        if not isinstance(it, dict):
            continue
        name = str(it.get("full_name") or it.get("repo") or "").strip()
        if not name:
            continue
        line = f"{i}. {name}"
        stars = it.get("stars_today")
        if stars:
            line += f" +{stars} 星"
        desc = str(it.get("description") or "").strip()
        if desc:
            line += f" — {desc[:80]}"
        lines.append(line)
    if not items:
        lines.append("今日暂无趋势数据")
    return send("\n".join(lines))
