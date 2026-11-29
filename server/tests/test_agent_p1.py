"""v2.0 P1 最小闭环：上下文组装 / 只读工具单飞复用 / 评测门禁。

验收口径（架构文档 §P1）：
- 上下文可解释、可裁剪：记忆块注入有上限，超限截断并在 plan_start 元信息中可见；
- 重复调用防护：同一请求内相同工具 + 相同参数只执行一次（并发同参也只一次）；
- 评测门禁：无评估集/无基线时跳过，指标低于基线（超容差）时失败。
"""
from __future__ import annotations

import asyncio
import json

from app.ai import context_assembler, tools
from app.knowledge.evaluator import gate


def test_context_assembler_injects_and_truncates_memory():
    ctx = context_assembler.assemble("问题", memory_enabled=True, memory_limit=20,
                                     memory_loader=lambda: "记" * 50)
    assert ctx.memory_injected and ctx.memory_truncated
    assert ctx.memory_chars == 20
    assert [type(m).__name__ for m in ctx.messages] == ["SystemMessage", "HumanMessage"]
    assert ctx.messages[0].content == "记" * 20
    assert ctx.summary() == {"memory_injected": True, "memory_chars": 20,
                             "memory_truncated": True,
                             "history_injected": False, "history_turns": 0,
                             "history_chars": 0, "history_truncated": False}


def test_context_assembler_injects_recent_history_window():
    history = [
        {"role": "user", "content": "问一"},
        {"role": "assistant", "content": "答一"},
        {"role": "user", "content": "问二"},
        {"role": "assistant", "content": "答二"},
    ]
    ctx = context_assembler.assemble("问三", memory_enabled=False,
                                     context_enabled=True, keep_turns=1, history=history)
    assert [type(m).__name__ for m in ctx.messages] == [
        "HumanMessage", "AIMessage", "HumanMessage"]
    assert [m.content for m in ctx.messages] == ["问二", "答二", "问三"]
    assert ctx.history_injected and ctx.history_turns == 1
    assert not ctx.history_truncated


def test_context_assembler_history_off_and_budget_trim():
    history = [{"role": "user", "content": "问一"},
               {"role": "assistant", "content": "答一"}]
    off = context_assembler.assemble("问二", memory_enabled=False, context_enabled=False,
                                     history=history)
    assert [m.content for m in off.messages] == ["问二"]
    assert not off.history_injected

    # 预算极小：从最旧开始整条丢弃，最近的对话与当前问题优先保留
    trimmed = context_assembler.assemble(
        "问三", memory_enabled=False, context_enabled=True, keep_turns=2, max_tokens=1,
        history=[{"role": "user", "content": "长" * 50},
                 {"role": "assistant", "content": "长" * 50},
                 {"role": "user", "content": "最近"}])
    assert trimmed.history_truncated
    assert [m.content for m in trimmed.messages] == ["最近", "问三"]


def test_context_assembler_without_memory_or_loader_failure():
    off = context_assembler.assemble("问题", memory_enabled=False)
    assert not off.memory_injected
    assert [type(m).__name__ for m in off.messages] == ["HumanMessage"]

    def _boom() -> str:
        raise RuntimeError("记忆库不可用")

    bad = context_assembler.assemble("问题", memory_enabled=True, memory_loader=_boom)
    assert not bad.memory_injected
    assert [type(m).__name__ for m in bad.messages] == ["HumanMessage"]


def test_readonly_tool_dedupes_same_args(monkeypatch):
    calls = {"n": 0}

    class _Doc:
        title = "标题"
        body = "正文"

        @staticmethod
        def source_ref() -> dict:
            return {"source_type": "personal", "source_id": "d1", "source_path": "d1.md",
                    "source_content": "正文", "source_chunk_id": "", "kind": "article",
                    "score": 0.0}

    def _get_doc(doc_id: str, include_body: bool = False):
        calls["n"] += 1
        return _Doc() if doc_id == "d1" else None

    monkeypatch.setattr(tools.personal_service, "get_doc", _get_doc)

    async def _run() -> tuple[str, str, str]:
        tools.reset_sources()
        a = await tools.kb_read.ainvoke({"doc_id": "d1"})
        b = await tools.kb_read.ainvoke({"doc_id": "d1"})
        c = await tools.kb_read.ainvoke({"doc_id": "missing"})
        return a, b, c

    a, b, c = asyncio.run(_run())
    assert a == b                       # 同参命中缓存
    assert "未找到记录" in c
    assert calls["n"] == 2              # d1 只执行一次；missing 是另一组参数


def test_eval_gate_skips_without_eval_set(monkeypatch):
    monkeypatch.setattr(gate, "metrics", lambda **kw: {
        "evaluated": False, "note": "未配置评估集或评估集为空"})
    res = gate.run_gate()
    assert res["status"] == "skipped" and "评估集" in res["reason"]


def test_eval_gate_regression_and_baseline_update(tmp_path, monkeypatch):
    baseline = tmp_path / "eval" / "eval_baseline.json"
    monkeypatch.setattr(gate, "baseline_path", lambda: baseline)
    state = {"score": 0.5}
    monkeypatch.setattr(gate, "metrics", lambda **kw: {
        "evaluated": True, "queries": 3, "ks": [5],
        "per_retriever": {"production": {"recall@5": state["score"]}}})

    # 无基线：跳过而不是误判失败
    skipped = gate.run_gate()
    assert skipped["status"] == "skipped" and "基线" in skipped["reason"]

    # 登记基线（原子写入，父目录自动创建）
    updated = gate.run_gate(update=True)
    assert updated["status"] == "baseline-updated" and baseline.exists()
    assert json.loads(baseline.read_text(encoding="utf-8"))["value"] == 0.5

    assert gate.run_gate()["status"] == "passed"

    # 容差内：通过；超容差：失败
    state["score"] = 0.49
    assert gate.run_gate(tolerance=0.02)["status"] == "passed"
    state["score"] = 0.4
    failed = gate.run_gate(tolerance=0.02)
    assert failed["status"] == "failed" and failed["floor"] == 0.48
