"""SQLite 骨架：本地优先的轻索引（元数据 / FTS5 / chunk / 图谱）。"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from ..config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id          TEXT PRIMARY KEY,            -- uuid
    kind        TEXT NOT NULL,                -- article|note|preference|habit|memory|wiki
    title       TEXT NOT NULL,
    type        TEXT,                         -- 内容形态（文章/视频/音乐/链接）
    tags        TEXT,                         -- JSON 数组
    category    TEXT,
    rel_path    TEXT,                         -- 相对 kb_dir 或 llmwiki 的路径
    public      INTEGER NOT NULL DEFAULT 0,
    source      TEXT,                         -- human|ai|web
    version     INTEGER DEFAULT 1,
    synced      INTEGER DEFAULT 0,
    created_at  TEXT,
    updated_at  TEXT,
    body_hash   TEXT,                         -- 增量索引用
    doc_meta    TEXT                          -- 扩展元数据 JSON
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts5_docs USING fts5(doc_id, title, body);

-- LLMwiki 原文全文兜底（G5）：原文不进向量库，仅建 FTS 供编译摘要未覆盖的细节全文召回
CREATE VIRTUAL TABLE IF NOT EXISTS fts5_wiki_raw USING fts5(doc_id, title, body);

CREATE TABLE IF NOT EXISTS chunks (
    id          TEXT PRIMARY KEY,
    doc_id      TEXT NOT NULL,
    kind        TEXT NOT NULL,                -- personal|compiled|raw_cut
    seq         INTEGER,
    content     TEXT,
    meta        TEXT,                         -- 含 source_*/标题/路径 等 JSON
    vector      BLOB                          -- embedding 向量（float32 打包）
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);

CREATE TABLE IF NOT EXISTS llmwiki_docs (
    id            TEXT PRIMARY KEY,            -- 稳定 doc_id
    name          TEXT NOT NULL,               -- 原始文件名
    source_path   TEXT,                        -- 相对 llmwiki_raw_dir 的路径
    format        TEXT,
    status        TEXT NOT NULL DEFAULT 'pending',  -- pending|indexing|ready|pending_compile|compiled|failed|superseded
    compiled      INTEGER DEFAULT 0,           -- 是否已生成 LLM 编译词条
    compiled_hash TEXT,                        -- 编译产物指纹（增量重建）
    body_hash     TEXT,                        -- 内容指纹（增量索引用）
    chunk_count   INTEGER DEFAULT 0,
    wiki_title    TEXT,
    error         TEXT,
    created_at    TEXT,
    updated_at    TEXT
);

CREATE TABLE IF NOT EXISTS graph_nodes (
    id      TEXT PRIMARY KEY,
    label   TEXT NOT NULL,
    kind    TEXT NOT NULL,                    -- tag|category|topic|concept
    weight  INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS graph_edges (
    from_id TEXT NOT NULL,
    to_id   TEXT NOT NULL,
    weight  INTEGER DEFAULT 1,
    PRIMARY KEY (from_id, to_id)
);
CREATE INDEX IF NOT EXISTS idx_edges_from ON graph_edges(from_id);

CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,            -- uuid
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,               -- PBKDF2-SHA256, 格式 salt$iter$hash
    role          TEXT NOT NULL DEFAULT 'reader',  -- author|reader（首个注册为 author）
    created_at    TEXT,
    display_name  TEXT,                        -- 展示昵称（默认 = username）
    bio           TEXT,
    avatar        TEXT,                        -- 头像 URL
    avatar_style  TEXT DEFAULT 'ring',         -- none|ring|accent|gradient
    links         TEXT,                        -- 社交链接 JSON 数组
    settings      TEXT                         -- 前端偏好 JSON 对象
);
CREATE TABLE IF NOT EXISTS sessions (
    token     TEXT PRIMARY KEY,                -- 随机不透明令牌
    user_id   TEXT NOT NULL,
    created_at TEXT,
    expires_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- ===== OKF 事实源 → 派生索引 一致性（kb-framework-okf-git M1） =====
-- 影子表 index_manifest：path → content_hash，记录「事实源文件已被索引」的状态。
-- 增量重建以此为基准比对；索引必须始终可由事实源全量重建，增量只是优化、全量是兜底。
CREATE TABLE IF NOT EXISTS index_manifest (
    path          TEXT PRIMARY KEY,           -- 相对数据根 posix 路径（如 llmwiki/raw/x.md）
    content_hash  TEXT NOT NULL,              -- 文件内容 sha256
    kind          TEXT NOT NULL,              -- raw|wiki （事实源类型）
    doc_id        TEXT,                       -- 关联 llmwiki_docs.id（raw=stable_id，wiki=frontmatter id）
    indexed_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_manifest_kind ON index_manifest(kind);

-- 索引代：重建状态机版本快照。检索读取单一版本，避免读写并发下读到半一致索引。
CREATE TABLE IF NOT EXISTS index_meta (
    version      INTEGER PRIMARY KEY,         -- 单调递增的代号
    status       TEXT NOT NULL,               -- idle|building|done|failed
    scope        TEXT NOT NULL,               -- incremental|full
    started_at   TEXT,
    finished_at  TEXT,
    scanned      INTEGER DEFAULT 0,           -- 本次扫描发现的文件数
    processed    INTEGER DEFAULT 0,           -- 已处理文件数
    failed_count INTEGER DEFAULT 0
);

-- 重建逐文件结果日志（可诊断 / 看板展示）
CREATE TABLE IF NOT EXISTS rebuild_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    version    INTEGER NOT NULL,
    path       TEXT NOT NULL,
    status     TEXT NOT NULL,                 -- ok|error|deleted
    error      TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rebuild_logs_version ON rebuild_logs(version);

-- 设置中心重设计：AI 调用记录（BokeAgent / DeepSeek Harness 本次调用落一条，供知情权看板）
CREATE TABLE IF NOT EXISTS ai_call_logs (
    id         TEXT PRIMARY KEY,
    service    TEXT NOT NULL,                  -- boke | harness
    ts         TEXT NOT NULL,
    action     TEXT,                           -- ask | stream | proxy
    status     TEXT NOT NULL,                  -- ok | demo | error
    latency_ms INTEGER,
    tokens_in  INTEGER,
    tokens_out INTEGER,
    query      TEXT,                           -- ≤200 字符截断
    error      TEXT,
    meta       TEXT
);
CREATE INDEX IF NOT EXISTS idx_ai_logs_ts ON ai_call_logs(ts DESC);

-- 音乐信息表（第 19 轮 C1）：初始页 GalaxyPlayer 曲目管理事实源。
-- 音频文件存放在 music_dir，表内存储引用文件名与歌词文本及元数据，支持多首增删改查。
CREATE TABLE IF NOT EXISTS music_tracks (
    id          TEXT PRIMARY KEY,            -- uuid hex
    name        TEXT NOT NULL,               -- 显示名
    audio_path  TEXT NOT NULL,               -- 音频文件名（相对 music_dir，如 song.mp3）
    lrc_text    TEXT,                        -- 歌词全文（LRC 格式；NULL = 纯音乐）
    artist      TEXT,                        -- 艺术家
    album       TEXT,                        -- 专辑
    sort        INTEGER NOT NULL DEFAULT 0,  -- 排序权重（小者靠前）
    visible     INTEGER NOT NULL DEFAULT 1,  -- 是否在曲目清单中可见
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_music_sort ON music_tracks(sort);
"""


def _connect(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    con.execute("PRAGMA foreign_keys=ON;")
    con.execute("PRAGMA busy_timeout=5000;")  # WAL 多连接写入竞争时等待而非立即报 locked
    return con


@contextmanager
def db() -> sqlite3.Connection:
    settings.ensure_dirs()
    con = _connect(settings.sqlite_path)
    try:
        con.execute("BEGIN")
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db() -> None:
    settings.ensure_dirs()
    con = _connect(settings.sqlite_path)
    try:
        con.executescript(_SCHEMA)
        _migrate(con)
        con.commit()
    finally:
        con.close()


def _migrate(con: sqlite3.Connection) -> None:
    """对既有库做增量列迁移（新库无需，CREATE 已含最新列）。"""
    cols = {r["name"] for r in con.execute("PRAGMA table_info(llmwiki_docs)")}
    if cols and "compiled" not in cols:
        con.execute("ALTER TABLE llmwiki_docs ADD COLUMN compiled INTEGER DEFAULT 0")
    if cols and "compiled_hash" not in cols:
        con.execute("ALTER TABLE llmwiki_docs ADD COLUMN compiled_hash TEXT")
    # 精选模型：旧单轨 kind='llmwiki' 视为已编译产物（v0.3 迁移，幂等）
    con.execute("UPDATE chunks SET kind='compiled' WHERE kind='llmwiki'")
    # 多用户（redesign-multiuser-music-hero T2.1）：users 表增量新增资料/偏好列，旧库不丢数据
    ucols = {r["name"] for r in con.execute("PRAGMA table_info(users)")}
    if ucols:
        for col, ddl in (
            ("display_name", "ALTER TABLE users ADD COLUMN display_name TEXT"),
            ("bio", "ALTER TABLE users ADD COLUMN bio TEXT"),
            ("avatar", "ALTER TABLE users ADD COLUMN avatar TEXT"),
            ("avatar_style", "ALTER TABLE users ADD COLUMN avatar_style TEXT DEFAULT 'ring'"),
            ("links", "ALTER TABLE users ADD COLUMN links TEXT"),
            ("settings", "ALTER TABLE users ADD COLUMN settings TEXT"),
        ):
            if col not in ucols:
                con.execute(ddl)
        # 旧行回填空结构（幂等）：昵称默认取用户名，JSON 列补合法空值
        con.execute("UPDATE users SET display_name=username WHERE display_name IS NULL")
        con.execute("UPDATE users SET bio='' WHERE bio IS NULL")
        con.execute("UPDATE users SET avatar='' WHERE avatar IS NULL")
        con.execute("UPDATE users SET links='[]' WHERE links IS NULL")
        con.execute("UPDATE users SET settings='{}' WHERE settings IS NULL")