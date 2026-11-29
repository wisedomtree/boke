"""CLI（Typer）：运维/摄取/索引重建/种子数据 —— 对齐"CLI 最高权限"偏好。"""
from __future__ import annotations

import typer

from ..config import settings
from ..db.database import init_db
from ..knowledge.llmwiki_service import ingest_folder, ingest_item

app = typer.Typer(name="boke", help="Boke 知识库 CLI")


@app.command()
def init():
    """初始化数据库与目录。"""
    init_db()
    settings.ensure_dirs()
    typer.echo(f"初始化完成：{settings.data_root}")


@app.command()
def ingest(path: str):
    """摄取单个文件或目录到 LLMwiki。"""
    p = settings.llmwiki_raw_dir.parent
    import os
    target = os.path.expanduser(path)
    settings.ensure_dirs()
    if os.path.isdir(target):
        res = ingest_folder(__import__("pathlib").Path(target))
    elif os.path.isfile(target):
        res = ingest_item(__import__("pathlib").Path(target))
    else:
        typer.echo("路径不存在", err=True)
        raise typer.Exit(1)
    typer.echo(f"接受 {res.get('accepted', 0)}，跳过 {res.get('skipped', 0)}")


@app.command()
def rebuild():
    """从 Markdown 重建轻索引（含域/标签/链接派生索引）。"""
    from ..knowledge.personal_service import rebuild_index
    from ..knowledge.graph_service import rebuild as rebuild_graph
    from ..knowledge import domain_index
    n = rebuild_index()
    rebuild_graph()
    stats = domain_index.rebuild_all()  # 域派生：事实源 → domains/domain_members/tags/links
    typer.echo(f"已重建 {n} 条索引与图谱；域派生：{stats}")


@app.command()
def seed():
    """写入示例个人层文档（演示用，public 项呈现为博客）+ 预置账号与收集演示文件。"""
    from ..models.schemas import DocUpsert
    from ..knowledge.personal_service import create_doc, find_doc_by_title
    from ..knowledge import collect_service
    from ..knowledge.account_service import save_account
    from ..models.schemas import AccountIn
    from ..routers.about import ensure_about
    samples = [
        DocUpsert(kind="article", title="深入理解 RAG 混合检索", public=True,
                  category="技术", tags=["RAG", "LLM", "搜索"], content_type="article",
                  content="""
# 深入理解 RAG 混合检索

`检索增强生成（RAG）`是让大模型"先查证、再作答"的范式。

## 为什么要混合检索
- **BM25/关键词**：精确术语、代码、路径、标签召回稳定。
- **向量**：语义、概括类问题更友好。
- 二者加权合并，取长补短。

## 分块与溯源
按语义边界切分，且每个 chunk 携带来源，保证可追溯、防幻觉。
"""),
        DocUpsert(kind="note", title="我的 DeepSeek 工作流", public=True,
                  category="生活", tags=["DeepSeek", "效率"], content_type="article",
                  content="""
# 我的 DeepSeek 工作流

用 **DeepSeek Harness** 作为智能体入口。知识库以插件形式暴露检索/读原文能力，让智能体"了解我、会用我的知识"。
"""),
        DocUpsert(kind="article", title="学习架构设计：分层与解耦", public=False,
                  category="技术", tags=["架构", "NestJS"], content_type="article",
                  content="# 分层与解耦\n\n面向可维护性：清晰分层、安全、日志、性能。"),
        DocUpsert(kind="note", title="偏好：写作习惯", public=False,
                  category="偏好", tags=["偏好"], content_type="article",
                  content="# 偏好\n\n中文写作为主；标题用 Markdown 标题；代码块保持完整。"),
    ]
    # 幂等：同标题+同类型的文档已存在则跳过，重复执行 seed 不再产生重复文章
    created = skipped = 0
    for s in samples:
        if find_doc_by_title(s.title.strip(), s.kind) is not None:
            skipped += 1
            continue
        create_doc(s)
        created += 1
    n_coll = collect_service.dump_demo_collects()
    ensure_about()
    save_account(AccountIn(name="星萤",
                           bio="在代码与星光之间漫游的旅人 · 全栈 / 创作者 / 星穹玩家",
                           avatar="",
                           links=[]))
    typer.echo(f"示例文档：新写入 {created} 条、跳过已存在 {skipped} 条；采集 {n_coll} 个收集演示文件，并预置账号")


@app.command()
def reset_password(username: str, new_password: str):
    """重置指定用户的密码（清空其全部会话，强制重新登录）。"""
    from fastapi import HTTPException

    from ..auth import reset_password as do_reset
    try:
        do_reset(username, new_password)
    except HTTPException as e:
        typer.echo(str(e.detail), err=True)
        raise typer.Exit(1)
    typer.echo("密码已重置，请重新登录")


@app.command()
def bench(repeat: int = 5):
    """性能基线（P2-1）：进程内直接调用热路径，输出中位数 / P95（毫秒）。

    不启 HTTP，避免网络噪声；同一数据根连续跑 repeat 次。指标只用于前后对比，
    不写成「感觉更快」式结论。
    """
    import statistics
    import time

    from ..knowledge import personal_service, search_service

    def _health() -> None:
        from ..db.database import db
        with db() as con:
            con.execute("SELECT 1").fetchone()

    init_db()
    cases = [
        ("health(db)", _health),
        ("list_docs(public+body)", lambda: personal_service.list_docs(public_only=True,
                                                                     include_body=True)),
        ("list_docs_page(public)", lambda: personal_service.list_docs_page(
            public_only=True, page=1, page_size=6)),
        ("list_docs(all)", personal_service.list_docs),
        ("public_stats", personal_service.public_stats),
        ("search(unified)", lambda: search_service.unified_search(
            "检索 基线", scope="unified", rewrite=False)),
    ]
    typer.echo(f"{'case':<26}{'median':>9}{'p95':>9}{'min':>9}{'max':>9}  (ms)")
    for name, fn in cases:
        fn()  # 预热：首跑含连接/缓存初始化，不计入样本
        samples: list[float] = []
        for _ in range(max(1, repeat)):
            t0 = time.perf_counter()
            fn()
            samples.append((time.perf_counter() - t0) * 1000)
        samples.sort()
        p95 = samples[min(len(samples) - 1, int(round(0.95 * (len(samples) - 1))))]
        typer.echo(f"{name:<26}{statistics.median(samples):>9.1f}{p95:>9.1f}"
                   f"{samples[0]:>9.1f}{samples[-1]:>9.1f}")


@app.command()
def metrics(days: int = 7):
    """量化汇总（D-7 / B-9）：内容量、索引量、LLM 延迟与 Token、访问量，JSON 输出。"""
    import json

    from ..routers.eval import ops_summary
    init_db()
    typer.echo(json.dumps(ops_summary(days=days), ensure_ascii=False, indent=2))


@app.command("eval-gate")
def eval_gate(retriever: str = "production", metric: str = "recall@5",
              tolerance: float = 0.02, update: bool = False):
    """评测门禁（P1）：指标低于已登记基线（容差内）时以退出码 1 失败。

    评估集缺失或基线未登记时输出 skipped 并以 0 退出——门禁只挡真实回退，
    不因本地缺数据阻断开发；`--update` 用于确认新基线。
    """
    import json

    from ..knowledge.evaluator.gate import run_gate
    init_db()
    res = run_gate(retriever=retriever, metric=metric, tolerance=tolerance, update=update)
    typer.echo(json.dumps(res, ensure_ascii=False, indent=2))
    if res.get("status") == "failed":
        raise typer.Exit(1)


@app.command()
def run(host: str = None, port: int = None):
    """启动 API 服务。"""
    import uvicorn
    uvicorn.run("app.main:app", host=host or settings.host,
                port=port or settings.port, reload=False)


if __name__ == "__main__":
    app()