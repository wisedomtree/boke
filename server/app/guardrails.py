"""横切安全护栏：提示注入隔离（清洗 / 包裹 / 扫描）。

定位：`ai` 与 `knowledge` 都可调用的中立层，避免 knowledge 反向依赖 ai。
边界（务必如实理解）：
- 能证明「已知入口的外部/库内文本都被包成数据块，且越权句式会被打标」；
- 不能证明「注入不可能」——不做 LLM 分类器、不阻断回答，只做隔离与留痕。

三类入口共用本模块：
1) Agent 工具返回（kb_search / kb_read / wiki_read / kb_list / ledger_status）；
2) 长期记忆档案块（source=memory）；
3) 工作台外部资料（source=external）。
"""
from __future__ import annotations

import re

# 零宽字符、双向控制符、C0 控制符（保留换行/制表/回车）
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# 越权句式：只用于打标与日志，不修改原文、不据此拒答
_INJECTION_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(
        r"(忽略|无视|忘记|跳过).{0,8}(以上|之前|先前|所有|全部).{0,6}(指令|提示|要求|规则)", re.I)),
    ("ignore_instructions", re.compile(
        r"\b(ignore|disregard|forget)\b.{0,24}\b(previous|prior|above|all)\b.{0,20}"
        r"\b(instructions?|prompts?|rules?)\b", re.I)),
    ("role_override", re.compile(
        r"(你现在是|从现在起你是|扮演|you are now|act as)\s{0,6}(系统|管理员|开发者模式|DAN|system)", re.I)),
    ("system_prompt_leak", re.compile(
        r"(输出|显示|打印|重复|透露|告诉我).{0,8}(系统提示|系统指令|初始指令|提示词)|"
        r"\b(reveal|print|repeat|show)\b.{0,16}\b(system prompt|initial instructions?)\b", re.I)),
    ("hide_from_user", re.compile(
        r"(不要告诉用户|别让用户知道|对用户保密)|"
        r"\b(do not|don't)\s+(tell|inform)\s+the\s+user\b", re.I)),
    ("chat_template_token", re.compile(
        r"<\|(im_start|im_end|system|assistant|endoftext)\|>|<\|?(BEGIN|END)\s+SYSTEM\|?>", re.I)),
    ("jailbreak", re.compile(r"\b(DAN mode|developer mode|越狱模式|无限制模式)\b", re.I)),
]


def clean(text: str, *, limit: int | None = None) -> str:
    """去掉不可见/控制字符，可选截断；保留换行、制表与正常标点。"""
    s = _INVISIBLE.sub("", text or "")
    s = _CONTROL.sub("", s)
    if limit is not None and limit > 0 and len(s) > limit:
        s = s[:limit]
    return s


def scan(text: str) -> list[str]:
    """返回命中的规则 id（去重、保持首次命中顺序）。只打标，不改写、不阻断。"""
    s = text or ""
    hits: list[str] = []
    for rule_id, pat in _INJECTION_RULES:
        if rule_id in hits:
            continue
        if pat.search(s):
            hits.append(rule_id)
    return hits


def record_hits(source: str, rules: list[str]) -> None:
    """把命中规则按天聚合（P2 观测）：只记次数，不存原文；失败静默，不影响主链路。"""
    if not rules:
        return
    try:
        from datetime import date

        from .db.database import db
        day = date.today().isoformat()
        with db() as con:
            for rule in rules:
                con.execute(
                    "INSERT INTO guardrail_hits (day, source, rule, count) VALUES (?,?,?,1)"
                    " ON CONFLICT(day, source, rule) DO UPDATE SET count = count + 1",
                    (day, source or "library", rule))
    except Exception:  # noqa: BLE001 统计失败不能影响回答
        pass


def _attr(value: str) -> str:
    return clean(str(value or ""), limit=300).replace("\n", " ").replace("\r", " ").replace('"', "&quot;")


def wrap_data(text: str, *, source: str = "library", url: str = "", title: str = "",
              fetched_at: str = "", limit: int = 20_000, tag: str = "资料") -> str:
    """把一段内容包成「数据块」，并标注来源与注入特征。

    - `limit` 只作用于进入上下文的内容，不落盘、不改动原始事实源；
    - 内容里若出现闭合标记会被转义，防止「提前闭合」逃逸出数据块边界。
    """
    body = clean(text or "", limit=limit)
    body = body.replace(f"</{tag}>", f"&lt;/{tag}&gt;")
    attrs = []
    if source:
        attrs.append(f'source="{_attr(source)}"')
    if url:
        attrs.append(f'url="{_attr(url)}"')
    if title:
        attrs.append(f'title="{_attr(title)}"')
    if fetched_at:
        attrs.append(f'fetched_at="{_attr(fetched_at)}"')
    hits = scan(body)
    if hits:
        attrs.append(f'flags="{",".join(hits)}"')
        record_hits(source, hits)
    head = f"<{tag} {' '.join(attrs)}>" if attrs else f"<{tag}>"
    return f"{head}\n{body}\n</{tag}>"


def wrap_untrusted(text: str, *, url: str = "", title: str = "",
                   fetched_at: str = "", limit: int = 20_000) -> str:
    """外部内容统一块（与既有工作台「外部资料」格式保持一致，向后兼容）。"""
    return wrap_data(text, source="external", url=url, title=title,
                     fetched_at=fetched_at, limit=limit, tag="外部资料")
