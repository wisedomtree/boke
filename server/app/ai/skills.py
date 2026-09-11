"""Agent 能力包（Skill）层：把「任务 → 工具子集 + 系统提示」翻译成声明式配置。

规约（`docs/design/5-backend/ai-agent-design_v1.0.md` §4）：
- 不触碰模型调用，只做「选工具 + 拼系统提示」；
- 每个 skill 的系统提示一律强调「必须基于来源回答、不确定不编造、标注来源」；
- `writable=True` 的 skill 才可能被授予写回工具（具体写还是被 `settings.agent_allow_write` 门控）。
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:  # 仅类型标注，避免运行时强依赖
    from langchain_core.tools import BaseTool

SkillName = Literal["general_qa", "wiki_maintain", "summarize", "writing"]

# 工具按名字引用，由 tools.py 的 ALL_TOOLS 注册表解析，避免此处强耦合工具对象。
SKILL_TOOLS: dict[str, list[str]] = {
    "general_qa": ["kb_search", "kb_read"],
    "wiki_maintain": ["ledger_status", "kb_list", "wiki_search", "wiki_read", "kb_read",
                      "kb_ingest_into_wiki", "kb_evict_from_wiki"],
    "summarize": ["kb_read", "wiki_read"],
    "writing": ["kb_read"],   # 写作助手：可读记录作上下文，不授予检索/写回
}

WRITABLE: dict[str, bool] = {
    "general_qa": False,
    "wiki_maintain": True,
    "summarize": False,
    "writing": False,
}

# 以下工具属于「写回」语义，用于 tool_call 事件上标记 need_approval。
WRITE_TOOLS: frozenset[str] = frozenset({"kb_ingest_into_wiki", "kb_evict_from_wiki"})

SKILLS: dict[str, dict] = {
    "general_qa": {
        "desc": "通用知识问答：跨全库检索并基于来源回答",
    },
    "wiki_maintain": {
        "desc": "LLMwiki 管理员：浏览整理日志、深读词条、把记录/收集挑选进入或移出 LLMwiki",
    },
    "summarize": {
        "desc": "摘要：读取指定记录/词条并生成结构化摘要",
    },
    "writing": {
        "desc": "写作润色：针对用户给定的文本润色/续写/翻译/纠错，不擅自扩写",
    },
}

_BASE_RULES = (
    "第二条准则：务必『基于工具返回的来源回答』，回答中引用来源时给出文档位置。"
    "不确定的内容绝不编造，宁可明说『知识库中没有』。回答用中文，简洁、有结构。"
)


def resolve_skill(skill: SkillName | None, scope: str) -> SkillName:
    """显式 skill 优先；否则按 scope 推导：LLMwiki 维护场景走 wiki_maintain，其余默认 general_qa。"""
    if skill in SKILLS:
        return skill
    if scope == "llmwiki":
        return "wiki_maintain"
    return "general_qa"


def build_system_prompt(skill: SkillName) -> str:
    role = {
        "general_qa": "你是 Boke 个人知识库的检索助手，面向记录/博客全文与 LLMwiki 增强层。",
        "wiki_maintain": (
            "你是 Boke 的『LLMwiki 管理员』，负责维护外来文档型增强知识库："
            "先盘点整理日志(ledger_status)了解哪些记录/收集尚在、哪些已进入 LLMwiki；"
            "用户明确要求时，可用写回工具把某篇挑选进入(kb_ingest_into_wiki)或移出(kb_evict_from_wiki)知识库；"
            "写回必须先征得用户明确同意，绝不擅自写入。"
        ),
        "summarize": "你是 Boke 的摘要助手，把指定记录或 LLMwiki 词条提炼成结构化、可读的摘要。",
        "writing": (
            "你是 Boke 的写作润色助手。用户会给你一段选中的文本并说明意图（润色/续写/翻译/纠错）。"
            "只针对用户给定的文本处理，绝不擅自扩写知识库外部内容；"
            "需要上下文时可读取用户指定的记录(kb_read)。输出直接给出处理后的文本，不要加多余解释。"
        ),
    }[skill]
    return f"{role}\n\n{_BASE_RULES}"


def resolve_tools(tool_names: list[str], all_tools: list["BaseTool"]) -> list["BaseTool"]:
    by_name = {t.name: t for t in all_tools}
    return [by_name[n] for n in tool_names if n in by_name]