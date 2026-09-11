"""全局配置。所有路径集中于此，便于本地优先与可迁移。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# 数据根目录（可被环境变量覆盖，便于测试与进制隔离）
DATA_ROOT = Path(os.environ.get("BOKE_DATA_ROOT", str(Path.home() / "BokeData")))


def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _env_origins(name: str) -> list[str] | None:
    """从逗号分隔环境变量解析 CORS 白名单；未设置返回 None。"""
    raw = os.environ.get(name)
    if not raw:
        return None
    return [o.strip() for o in raw.split(",") if o.strip()]


@dataclass(frozen=True)
class Settings:
    data_root: Path = DATA_ROOT
    # 个人层：Markdown 文件 + frontmatter（博客即其中 public 子集投影）
    kb_dir: Path = DATA_ROOT / "kb"
    # 账号：账号名/简介/头像（Markdown frontmatter，单一事实来源）
    account_path: Path = DATA_ROOT / "account.md"
    avatars_dir: Path = DATA_ROOT / "avatars"
    # 编辑器图片（Vditor 上传落盘，经 /api/images 静态访问）
    images_dir: Path = DATA_ROOT / "images"
    # 关于页（博客项目介绍，Markdown 单一事实来源）
    about_path: Path = DATA_ROOT / "about.md"
    # 收集（不是我写的）：扫描目录下的文件，前端按真实文件渲染，不硬编码
    collect_dir: Path = DATA_ROOT / "collect"
    # 初始页背景音乐：音频 + 同名 .lrc 歌词（GET /api/music 扫描清单）
    music_dir: Path = DATA_ROOT / "music"
    # LLMwiki：原始文档 / 整理后词条 / 分块元数据
    llmwiki_raw_dir: Path = DATA_ROOT / "llmwiki" / "raw"
    llmwiki_wiki_dir: Path = DATA_ROOT / "llmwiki" / "wiki"  # Raw→Wiki→Schema 的 wiki 层
    # SQLite 轻索引（元数据/FTS/图谱/chunk 向量引用）
    sqlite_path: Path = DATA_ROOT / "boke.db"
    # 前端构建产物（生产托管用）
    web_dist: Path = DATA_ROOT / "web_dist"

    # 服务
    host: str = os.environ.get("BOKE_HOST", "127.0.0.1")
    port: int = int(os.environ.get("BOKE_PORT", "8765"))
    # CORS 白名单：默认 "*"（loopback 本地工具且 allow_credentials=False，读面低）。
    # 联网部署（BOKE_HOST=0.0.0.0）时务必用 BOKE_ALLOW_ORIGINS 显式收紧，逗号分隔。
    allow_origins: list[str] = field(
        default_factory=lambda: _env_origins("BOKE_ALLOW_ORIGINS") or ["*"])

    # 检索（可配置：默认检索优先，可切质量优先）
    retrieval_mode: str = os.environ.get("BOKE_RETRIEVAL", "balanced")  # fast|balanced|quality
    top_k: int = int(os.environ.get("BOKE_TOP_K", "5"))
    min_score: float = float(os.environ.get("BOKE_MIN_SCORE", "0"))  # 相似度阈值：0=不过滤
    chunk_size: int = int(os.environ.get("BOKE_CHUNK_SIZE", "600"))
    chunk_overlap: int = int(os.environ.get("BOKE_CHUNK_OVERLAP", "80"))
    vector_dim: int = int(os.environ.get("BOKE_VEC_DIM", "128"))
    source_hint_prefix: str = "kb:"

    # LLM（DeepSeek / OpenAI-compatible）；未配置 key 时进入 demo 回退模式
    llm_base_url: str = os.environ.get("BOKE_LLM_BASE", "https://api.deepseek.com")
    llm_api_key: str = os.environ.get("BOKE_LLM_KEY", "")
    llm_model: str = os.environ.get("BOKE_LLM_MODEL", "deepseek-chat")
    llm_temperature: float = float(os.environ.get("BOKE_LLM_TEMPERATURE", "0.7"))
    # 系统提示词（下沉自 llm_adapter 硬编码，可经环境变量覆盖）
    llm_system_prompt: str = os.environ.get(
        "BOKE_LLM_SYSTEM",
        "你是 Boke 个人知识库的检索助手。请优先基于检索到的来源(sources)回答问题，"
        "答案必须引用来源；不确定的内容不要编造。回答用中文，简洁、有结构。",
    )
    embed_model: str = os.environ.get("BOKE_EMBED_MODEL", "text-embedding-v1")
    # 知识编译 Schema（Raw→Wiki→Schema）：编译规则的声明式定义
    #   summary_len: 摘要长度上限（字符）；tags: auto/frontmatter/none；links: auto/off
    compile_schema: dict = field(
        default_factory=lambda: {"summary_len": 160, "tags": "auto", "links": "auto"})

    # 安全
    xss_sanitize_html: bool = _env_bool("BOKE_XSS_SANITIZE", True)
    # 敏感文件系统端点（ingest-folder/open-folder）是否仅限回环客户端访问（默认严格）
    fs_external_allowed: bool = _env_bool("BOKE_FS_EXTERNAL", False)

    # 索引与版本管理（OKF 事实源 → 派生索引 一致性，kb-framework-okf-git M1）
    #   向量后端：bruteforce（现有全量余弦，零依赖默认）/ sqlite_vec（M4 引入）
    vector_backend: str = os.environ.get("BOKE_VECTOR_BACKEND", "bruteforce")
    rebuild_on_startup: bool = _env_bool("BOKE_REBUILD_ON_STARTUP", True)  # 启动后台增量重建
    rebuild_batch: int = int(os.environ.get("BOKE_REBUILD_BATCH", "200"))   # 分页批次（50–500）
    embed_batch_size: int = int(os.environ.get("BOKE_EMBED_BATCH_SIZE", "64"))
    # Git（M2）：默认关、手动提交；开启后可用 git_auto_commit 每写盘自动提交
    git_enabled: bool = _env_bool("BOKE_GIT_ENABLED", False)
    git_auto_commit: bool = _env_bool("BOKE_GIT_AUTO_COMMIT", False)
    git_ignore: str = os.environ.get("BOKE_GIT_IGNORE", "")  # 追加到 .gitignore 的用户忽略规则

    # 评估（M5）：固定评估集 + 零 LLM 指标（Hit@K/MRR/NDCG）
    eval_set_path: str = os.environ.get("BOKE_EVAL_SET_PATH", "eval/set.json")  # 相对数据根
    eval_dashboard: bool = _env_bool("BOKE_EVAL_DASHBOARD", True)

    # AI Agent
    # 写回工具（kb_ingest_into_wiki/kb_evict_from_wiki）是否允许实际落地。
    # 默认关闭：未授权时工具只返回提示，不做任何副作用，避免智能体越权写库。
    agent_allow_write: bool = _env_bool("BOKE_AGENT_ALLOW_WRITE", False)
    # 是否启用 HITL interrupt 权限门（需 agent_allow_write 配合；前端审批面板下期对接）
    agent_hitl: bool = _env_bool("BOKE_AGENT_HITL", False)

    def ensure_dirs(self) -> None:
        for p in (
            self.kb_dir,
            self.avatars_dir,
            self.images_dir,
            self.collect_dir,
            self.music_dir,
            self.llmwiki_raw_dir,
            self.llmwiki_wiki_dir,
            self.sqlite_path.parent,
        ):
            p.mkdir(parents=True, exist_ok=True)

    def factsource_roots(self) -> list[Path]:
        """Git 纳入版本控制的「事实源」根清单（OKF 整库一仓，派生/凭据 excluded）。"""
        return [self.kb_dir, self.collect_dir, self.llmwiki_raw_dir.parent,
                self.account_path, self.about_path]


settings = Settings()