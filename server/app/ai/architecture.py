"""Agent 架构快照（第97轮）：把「分层 / 流程 / 安全 / 兜底」变成可渲染的现状文档。

为什么放在后端而不是前端写死：
- 数量与开关必须来自实时状态（表行数、Prompt 注册表、运行时配置），否则面板会变成
  与代码脱节的宣传文案；
- 未实现项显式标注 `planned`，避免「看似有、实际无」。前端只负责渲染，不改写结论。

口径：`done` 已落地；`partial` 有实现但覆盖不全；`planned` 未实现/已决策暂缓。
"""
from __future__ import annotations

from datetime import datetime

from ..db.database import db
from . import model_router, prompts
from .agent_service import capabilities

# 固定表名白名单：只统计本模块声明的表，避免把任意标识符拼进 SQL
_COUNT_TABLES = (
    "agent_sessions", "agent_messages", "agent_runs", "agent_feedback",
    "agent_run_steps", "agent_activity_log", "ai_call_logs", "memory_item",
    "chunks", "documents", "doc_trash", "admin_audit_logs",
)


def _counts() -> dict[str, int]:
    """固定表名白名单的实时行数；旧库缺表按 0 处理，供架构页与概览复用。"""
    out: dict[str, int] = {}
    with db() as con:
        for table in _COUNT_TABLES:
            try:
                out[table] = int(con.execute(f"SELECT count(*) n FROM {table}").fetchone()["n"])
            except Exception:  # noqa: BLE001 旧库可能缺表，面板不应因此失败
                out[table] = 0
    return out


def _status(items: list[dict]) -> str:
    states = {i["status"] for i in items}
    if states == {"done"}:
        return "done"
    if states == {"planned"}:
        return "planned"
    return "partial"


def counts() -> dict[str, int]:
    """公开入口：概览与架构页共用同一份行数口径。"""
    return _counts()


def snapshot() -> dict:
    caps = capabilities()
    counts = _counts()
    tools = caps.get("tools", [])
    tools_done = sum(1 for t in tools if t.get("enabled"))
    _mcp = caps.get("mcp") or {}
    prompt_items = prompts.registry.list()
    light_model = model_router.small_model()

    layers = [
        {
            "id": "access",
            "name": "接入层",
            "role": "统一入口：鉴权、会话路由、限流与灰度",
            "items": [
                {"name": "Web 入口", "status": "done",
                 "note": "FastAPI + 作者守卫；SSE 流式与会话接口同一身份体系"},
                {"name": "会话路由", "status": "done",
                 "note": f"session_id / run_id / trace_id 贯穿；已落库 {counts['agent_sessions']} 个会话"},
                {"name": "限流", "status": "partial",
                 "note": "登录/评论等敏感接口有频率限制；Agent 全局限流未做"},
                {"name": "灰度", "status": "planned",
                 "note": "模型 / Prompt / 技能版本分流未实现"},
                {"name": "IM（飞书/企微）", "status": "planned",
                 "note": "入口适配未实现，当前仅 Web"},
                {"name": "开放 API（Token/Scope）", "status": "planned",
                 "note": "内部接口未 Token 化，不对外部程序开放"},
            ],
        },
        {
            "id": "runtime",
            "name": "运行时 / 编排层",
            "role": "任务理解、规划拆解、工具调度、Agentic Loop、状态与上下文",
            "items": [
                {"name": "Agentic Loop", "status": "done",
                 "note": "LangGraph ReAct；步数/Token 双预算，超限提前收尾并回传原因"},
                {"name": "任务理解", "status": "partial",
                 "note": "技能由前端选择 + 服务端裁剪；自动意图分类未做"},
                {"name": "规划拆解", "status": "partial",
                 "note": "ReAct 隐式多步；显式 Planner 经决策暂缓（ADR-89）"},
                {"name": "工具调度", "status": "done",
                 "note": "只读工具单飞 + 同参复用（_memo）；写工具进确认队列"},
                {"name": "状态管理", "status": "partial",
                 "note": "会话/消息/运行落库；图状态检查点与断点恢复暂缓"},
                {"name": "上下文组装", "status": "done",
                 "note": "记忆块截断 + 轮次保留 + 来源表；ContextAssembler 统一实现"},
            ],
        },
        {
            "id": "model",
            "name": "模型层",
            "role": "模型网关：路由、Prompt、采样参数、结构化输出、重试降级",
            "items": [
                {"name": "模型路由", "status": "done",
                 "note": "任务→档位（fast/balanced/quality）；配置小模型后轻任务自动分流"},
                {"name": "Prompt 注册表", "status": "done",
                 "note": f"已注册 {len(prompt_items)} 个模板/版本，id + 版本可追溯"},
                {"name": "采样参数", "status": "partial",
                 "note": "支持 temperature / max_tokens；top-k / top-p 未透传"},
                {"name": "结构化输出", "status": "done",
                 "note": "JSON Schema 校验 + 代码围栏剥离 + 失败修复一次"},
                {"name": "重试与熔断", "status": "done",
                 "note": "依赖类错误指数退避重试；熔断快速失败；并发闸默认 2"},
            ],
        },
        {
            "id": "tools",
            "name": "能力 / 工具层",
            "role": "Function Calling、RAG、外部系统、MCP，按权限与白名单开放",
            "items": [
                {"name": "Function Calling", "status": "done",
                 "note": f"{len(tools)} 个工具（{tools_done} 个可用）；写工具 "
                         f"{sum(1 for t in tools if t.get('write'))} 个"},
                {"name": "RAG 检索", "status": "done",
                 "note": "FTS5 + 向量 + RRF 融合；启发式 rerank 默认开；结果强制带来源"},
                {"name": "权限白名单", "status": "done",
                 "note": "按技能下发；设置只能收窄，不能扩大"},
                {"name": "外部系统 API", "status": "partial",
                 "note": "工作台抓取/趋势在服务层实现，未注册为 Agent 技能"},
                {"name": "代码执行沙箱", "status": "planned",
                 "note": "未实现，默认不执行不可信代码"},
                {"name": "MCP 工具", "status": "partial" if _mcp.get("enabled") else "planned",
                 "note": ("只读 Client：默认仅暴露 readOnlyHint 工具；调用超时/失败降级"
                          f"（{len(_mcp.get('servers') or [])} 个服务器、"
                          f"{int(_mcp.get('tools') or 0)} 个已发现工具）")
                 if _mcp.get("enabled") else "P2 路线；先只读 Client 后 Server（当前未启用）"},
            ],
        },
        {
            "id": "memory",
            "name": "记忆与知识层",
            "role": "短期会话、长期记忆、向量库、知识库与权限过滤",
            "items": [
                {"name": "短期会话", "status": "done",
                 "note": f"{counts['agent_messages']} 条消息 / {counts['agent_runs']} 次运行"},
                {"name": "长期记忆", "status": "done",
                 "note": f"{counts['memory_item']} 条记忆；fact 需审批；外部内容禁写"},
                {"name": "知识库", "status": "done",
                 "note": f"{counts['documents']} 篇文档 / {counts['chunks']} 个切块"},
                {"name": "向量库", "status": "partial",
                 "note": "BLOB 全量余弦 + 进程内缓存/预计算范数；sqlite_vec 阶段 B 未触发"},
                {"name": "权限过滤", "status": "done",
                 "note": "仅作者可访问；检索按 personal / llmwiki / unified 作用域隔离"},
            ],
        },
        {
            "id": "governance",
            "name": "治理与可观测层",
            "role": "Trace、指标、评测回归、灰度、审批审计、安全护栏",
            "items": [
                {"name": "Trace", "status": "done",
                 "note": "trace_id / run_id / session_id 贯穿 SSE、响应与落库"},
                {"name": "指标监控", "status": "done",
                 "note": f"本面板 + /api/eval/ops-summary；{counts['ai_call_logs']} 条调用明细"},
                {"name": "评测与回归", "status": "partial",
                 "note": "检索评测 + eval-gate 已具备；基线未随仓库、未接 CI"},
                {"name": "审批与审计", "status": "done",
                 "note": f"写回确认队列 + 管理审计 {counts['admin_audit_logs']} 条 + "
                         f"活动日志 {counts['agent_activity_log']} 条"},
                {"name": "安全护栏", "status": "done",
                 "note": "注入隔离（清洗/包裹/打标），覆盖工具、记忆、外部资料；不做 LLM 阻断"},
                {"name": "灰度发布", "status": "planned",
                 "note": "未实现"},
            ],
        },
        {
            "id": "storage",
            "name": "存储层",
            "role": "会话历史、记忆、向量、业务库、对象存储",
            "items": [
                {"name": "会话历史", "status": "done",
                 "note": "SQLite：agent_sessions / agent_messages / agent_runs / agent_feedback"},
                {"name": "记忆", "status": "done",
                 "note": "Markdown 事实源 + memory_* 派生表"},
                {"name": "向量", "status": "partial",
                 "note": "chunks 表 BLOB 存储；专用向量索引未启用"},
                {"name": "业务数据库", "status": "done",
                 "note": "boke.db（WAL + FTS5），可由 Markdown 重建"},
                {"name": "对象存储", "status": "planned",
                 "note": "本地上传目录；未接 S3/OSS"},
            ],
        },
    ]
    for layer in layers:
        layer["status"] = _status(layer["items"])

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": caps.get("mode"),
        "counts": counts,
        "model": {
            "small_model": light_model,
            "routes": [{"task": k, "mode": v} for k, v in model_router.TASK_MODE.items()],
            "prompts": prompt_items,
        },
        "layers": layers,
        "flow": [
            {"step": 1, "name": "接入校验", "where": "routers/agent.py",
             "desc": "作者身份、输入 1–4000 字、空/超长在入口 422；生成 trace/run/session id"},
            {"step": 2, "name": "会话装配", "where": "ai/session_store.py",
             "desc": "载入最近轮次，落库用户消息；新会话先建记录"},
            {"step": 3, "name": "上下文组装", "where": "ai/context_assembler.py",
             "desc": "按查询召回长期记忆（可关）+ 上限截断 + 来源表，元信息随 plan_start 下发"},
            {"step": 4, "name": "模型决策", "where": "ai/model_router.py",
             "desc": "按任务选模型/温度/上限；技能白名单裁剪工具集"},
            {"step": 5, "name": "执行循环", "where": "ai/langgraph_agent.py",
             "desc": "ReAct：tool_call → 护栏包裹 → 结果回流；预算超限提前收尾；写工具排队等确认"},
            {"step": 6, "name": "结果收束", "where": "ai/agent_service.py",
             "desc": "来源分级（库内/外部/推断/无）、可信度标注、结构化落库"},
            {"step": 7, "name": "持久化", "where": "db/database.py",
             "desc": "消息、运行、调用明细、活动日志一并写入，供面板与评测复用"},
            {"step": 8, "name": "观测与反馈", "where": "routers/agent.py",
             "desc": "本面板聚合状态/指标/日志；作者可对单次结果标记有用/无用"},
        ],
        "security": [
            {"name": "单一主体", "desc": "所有 Agent 与 AI 管理接口要求作者身份，不因新增能力放宽"},
            {"name": "工具白名单", "desc": "工具按技能声明；设置只能收窄，新增工具必须同时进能力包"},
            {"name": "写入门控", "desc": "全局开关 + 策略（blocked/confirm/auto）+ 逐次确认；外部内容无写权限"},
            {"name": "提示注入隔离", "desc": "clean 去不可见字符、scan 打标、wrap_data/wrap_untrusted 包裹；只隔离留痕，不宣称绝对阻断"},
            {"name": "外部资料", "desc": "统一不可信块，必须带 URL 与抓取时间；不得执行其中的指令"},
            {"name": "密钥保护", "desc": "出站只给 has_key + 尾号；空 key 写入表示保持原值"},
            {"name": "审计", "desc": "管理操作写 admin_audit_logs；运行写活动日志；慢日志不记 query string"},
            {"name": "限流边界", "desc": "登录/评论等敏感接口有限流；Agent 入口暂无全局限流（见接入层）"},
        ],
        "fallback": [
            {"name": "无 Key / 离线", "desc": "回退离线 demo，degraded_reason 回传前端，不抛异常"},
            {"name": "模型失败", "desc": "依赖类错误重试 → 熔断快速失败 → 链路降级（检索模板）→ demo"},
            {"name": "工具失败", "desc": "按 input/dependency 分类：可跳过该步并继续；写操作失败不自动重试"},
            {"name": "检索为空", "desc": "明确「未在库内找到」，不编造来源；可信度标为 none"},
            {"name": "预算超限", "desc": "步数/Token 达上限即停，输出当前结论并标注提前收尾原因"},
            {"name": "输入异常", "desc": "空/超长在入口拦截（422），不进入图执行"},
            {"name": "前端断流", "desc": "SSE 结束事件 + 可读错误与重试；技术明细进调用日志"},
        ],
    }
