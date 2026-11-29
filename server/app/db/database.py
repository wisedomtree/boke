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
    doc_meta    TEXT,                         -- 扩展元数据 JSON
    domain      TEXT,                         -- 主域名称（派生投影；事实源 = frontmatter.domain）
    domains     TEXT,                         -- 从属域 JSON（派生投影；事实源 = frontmatter.domains）
    related     TEXT                          -- 双向链接 JSON（派生投影；事实源 = frontmatter.related）
);
CREATE INDEX IF NOT EXISTS idx_documents_title ON documents(title);
-- 博客列表公开查询形态（WHERE public=1 ORDER BY updated_at DESC）与分类筛选。
-- 当前 list_docs 仍走磁盘扫描，这两条索引是 P1 SQL 下推的预置，P0 阶段无性能收益。
CREATE INDEX IF NOT EXISTS idx_documents_public_updated ON documents(public, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_category ON documents(category);

CREATE VIRTUAL TABLE IF NOT EXISTS fts5_docs USING fts5(doc_id, title, body);

-- C-7 最小软删除：删除只登记回收站并移走事实源文件，索引照常清理（查询无需过滤）。
CREATE TABLE IF NOT EXISTS doc_trash (
    id          TEXT PRIMARY KEY,
    title       TEXT,
    kind        TEXT,
    category    TEXT,
    public      INTEGER DEFAULT 0,
    rel_path    TEXT,                         -- 原 kb 相对路径（恢复目标）
    trash_path  TEXT,                         -- 回收站内相对路径（同名冲突时加后缀）
    deleted_at  TEXT
);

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

-- Agent 运维层（v2.0 M2）：人类可读活动日志。
-- 与技术明细 ai_call_logs 分层：本表一次运行/一次管理任务/一次写操作一条，不记工具级流水。
CREATE TABLE IF NOT EXISTS agent_activity_log (
    id          TEXT PRIMARY KEY,
    ts          TEXT NOT NULL,
    kind        TEXT NOT NULL,                  -- chat|maintenance|write|error|system
    title       TEXT NOT NULL,                  -- 一句话，给人看
    detail      TEXT,                           -- 最多两句补充
    status      TEXT NOT NULL,                  -- ok|degraded|failed
    run_id      TEXT,
    refs        TEXT,                           -- JSON：来源 / 文档 id
    duration_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_agent_activity_ts ON agent_activity_log(ts DESC);

-- Agent 会话与运行记录（v2.0 P0）：服务端会话/消息/运行三元组。
-- 与 agent_activity_log 的分工：活动日志是「人看的摘要」，本三表是「可回放的原始记录」。
-- 均可按保留期清理（非事实源）；事实源仍是 Markdown 与用户输入本身。
CREATE TABLE IF NOT EXISTS agent_sessions (
    id            TEXT PRIMARY KEY,            -- uuid hex（前端持久化后复用）
    title         TEXT NOT NULL DEFAULT '新对话',
    scope         TEXT,
    skill         TEXT,
    message_count INTEGER NOT NULL DEFAULT 0,
    last_run_id   TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_sessions_updated ON agent_sessions(updated_at DESC);

CREATE TABLE IF NOT EXISTS agent_messages (
    id         TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role       TEXT NOT NULL,                  -- user|assistant|system
    content    TEXT NOT NULL,
    run_id     TEXT,
    trust      TEXT,
    sources    TEXT,                           -- JSON 数组（仅 assistant）
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_messages_session ON agent_messages(session_id, created_at);

CREATE TABLE IF NOT EXISTS agent_runs (
    id              TEXT PRIMARY KEY,          -- run_id
    trace_id        TEXT NOT NULL,             -- 单进程内与 run_id 同源，多实例时可换成跨服务追踪 id
    session_id      TEXT,
    query           TEXT,
    scope           TEXT,
    skill           TEXT,
    mode            TEXT,
    status          TEXT NOT NULL,             -- ok|degraded|failed
    trust           TEXT,
    degraded_reason TEXT,
    token_usage     TEXT,                      -- JSON
    tool_calls      TEXT,                      -- JSON（工具名序列）
    source_count    INTEGER NOT NULL DEFAULT 0,
    duration_ms     INTEGER,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_runs_created ON agent_runs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_agent_runs_session ON agent_runs(session_id, created_at);

-- Agent 观测面板（第96轮）：运行结果的人工反馈，作为后续调优的数据支撑。
-- 与 agent_runs 一对多：同一运行可先标「无用」再修正为「有用」，以最新一条为准聚合。
CREATE TABLE IF NOT EXISTS agent_feedback (
    id         TEXT PRIMARY KEY,
    run_id     TEXT NOT NULL,
    useful     INTEGER NOT NULL,               -- 1=有用 / 0=无用
    note       TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_run ON agent_feedback(run_id, created_at DESC);

-- Agent 观测 P2（第97轮）：单次运行的步骤瀑布（模型轮次 / 工具调用 / 写确认）。
-- 与 agent_runs.tool_calls（仅名字序列）互补：这里带耗时与状态，用于定位慢点与失败点。
CREATE TABLE IF NOT EXISTS agent_run_steps (
    id          TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL,
    seq         INTEGER NOT NULL,
    kind        TEXT NOT NULL,                 -- model|tool|confirm
    name        TEXT,
    status      TEXT NOT NULL,                 -- ok|failed|pending
    duration_ms INTEGER,
    detail      TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_run_steps_run ON agent_run_steps(run_id, seq);

-- 护栏命中（P2）：只统计真正命中注入规则的次数，按天/来源/规则聚合；不含原文。
CREATE TABLE IF NOT EXISTS guardrail_hits (
    day    TEXT NOT NULL,
    source TEXT NOT NULL,                      -- library|external|memory|tool
    rule   TEXT NOT NULL,
    count  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, source, rule)
);

-- 接入层计数（P2）：仅统计 /api/agent*，按天/路径/状态码聚合，不记 query 与请求体。
CREATE TABLE IF NOT EXISTS access_counters (
    day    TEXT NOT NULL,
    path   TEXT NOT NULL,
    status INTEGER NOT NULL,
    count  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, path, status)
);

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

-- 第三方音乐账号绑定（第 42 轮）：扫码登录后落 token 等凭据，供音乐组件读取账号歌单。
-- 与 sessions 同理【不登记进 table_registry】：凭据表不进通用后台 CRUD，避免越权读取/改写。
-- credential / device 为密文（app/_secret.py 的 DPAPI 封装）；provider 单账号（每平台仅一个绑定）。
CREATE TABLE IF NOT EXISTS music_accounts (
    provider    TEXT PRIMARY KEY,            -- 'kugou'（后续可扩展）
    userid      TEXT NOT NULL,               -- 平台账号 id
    nickname    TEXT,                        -- 昵称（展示用）
    avatar      TEXT,                        -- 头像 URL
    credential  TEXT NOT NULL,               -- 凭据密文（token 等 JSON）
    device      TEXT,                        -- 设备 cookie 密文（JSON，保持同一设备指纹）
    status      TEXT NOT NULL DEFAULT 'active',  -- active|invalid
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- 数据后台写审计（传统企业后台的"谁在何时改了哪张表哪一行"）：
-- 与 ai_call_logs 同为 append-only 记录表，不作为事实源，可安全清理。
CREATE TABLE IF NOT EXISTS admin_audit_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    operator   TEXT NOT NULL,                  -- 操作者 user id
    username   TEXT,                           -- 操作者用户名（冗余，免联表展示）
    table_name TEXT NOT NULL,
    pk         TEXT,                           -- 受影响行主键（复合键以 / 连接）
    action     TEXT NOT NULL,                  -- insert|update|delete
    changes    TEXT,                           -- JSON：{字段: {old, new}}；insert/delete 记录整行
    ip         TEXT
);
CREATE INDEX IF NOT EXISTS idx_admin_audit_ts ON admin_audit_logs(ts DESC);

-- ===== 批次 B：多用户互动（评论 / 屏蔽词 / 点赞 / 访问埋点） =====
-- 评论：两层结构（顶层 + 回复），状态机 pending|published|rejected|hidden|deleted。
-- post_id / user_id 均为软引用（不建外键）：documents 是派生索引会被重建，users 可被删除，
-- 建级联外键会在重建或删用户时连带清空业务数据。详见设计 §4.1。
CREATE TABLE IF NOT EXISTS post_comments (
    id           TEXT PRIMARY KEY,                -- uuid hex
    post_id      TEXT NOT NULL,                   -- documents.id（软引用）
    user_id      TEXT NOT NULL,                   -- 评论者 users.id（软引用）
    parent_id    TEXT,                            -- 被回复的评论 id；顶层为 NULL
    root_id      TEXT NOT NULL,                   -- 所属顶层评论 id；顶层等于自身
    content      TEXT NOT NULL,
    content_hash TEXT,                            -- 同楼短窗重复内容去重
    status       TEXT NOT NULL DEFAULT 'pending', -- pending|published|rejected|hidden|deleted
    flagged      INTEGER NOT NULL DEFAULT 0,      -- 命中屏蔽词或异常频次
    flag_words   TEXT,                            -- 命中词 JSON 数组
    reviewed_by  TEXT,
    reviewed_at  TEXT,
    review_note  TEXT,
    edited_at    TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_comments_post   ON post_comments(post_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_status ON post_comments(status, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_root   ON post_comments(root_id, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_user   ON post_comments(user_id, created_at);

-- 屏蔽词库：action=flag 标记待审 / block 直接拒绝。作者维护，空库起步。
CREATE TABLE IF NOT EXISTS comment_banned_words (
    id         TEXT PRIMARY KEY,
    word       TEXT NOT NULL UNIQUE,
    action     TEXT NOT NULL DEFAULT 'flag',      -- flag|block
    note       TEXT,
    created_at TEXT NOT NULL
);

-- 点赞：文章级，actor_key 区分登录用户 u:<uid> 与访客 v:<vid>，复合主键天然幂等。
CREATE TABLE IF NOT EXISTS post_likes (
    post_id    TEXT NOT NULL,                     -- documents.id（软引用）
    actor_key  TEXT NOT NULL,                     -- 'u:<uid>' | 'v:<vid>'
    user_id    TEXT,                              -- 登录时冗余，便于分析
    created_at TEXT NOT NULL,
    PRIMARY KEY (post_id, actor_key)
);
CREATE INDEX IF NOT EXISTS idx_likes_post ON post_likes(post_id);

-- 访问埋点：只存 ip_hash 与粗粒度 device/os/browser，不存原始 IP / 完整 UA / 完整 referrer。
-- 追加型日志，非事实源，可按保留期清理。
CREATE TABLE IF NOT EXISTS page_views (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page       TEXT NOT NULL,                     -- home|post:<id>|showcase|about
    post_id    TEXT,
    user_id    TEXT,
    visitor_id TEXT,
    session_id TEXT,
    device     TEXT,                              -- desktop|mobile|tablet|bot
    os         TEXT,
    browser    TEXT,
    referrer   TEXT,                              -- 仅 host
    ip_hash    TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_views_created ON page_views(created_at);
CREATE INDEX IF NOT EXISTS idx_views_post    ON page_views(post_id, created_at);
CREATE INDEX IF NOT EXISTS idx_views_session ON page_views(session_id, page, created_at);

-- ===== 动态域（knowledge-system-blueprint v1.0 / P0）=====
-- 事实源边界铁律：域实体与人工归属是【用户意图】（落 data/domains/*.md 与条目 frontmatter），
-- 下列五张表全部是【派生索引】，可整体删除后由事实源 + 内容重算（domain_index.rebuild_all）。
CREATE TABLE IF NOT EXISTS domains (
    id          TEXT PRIMARY KEY,                 -- 稳定域 id（dom_xxx，创建即固定，不因重算变）
    slug        TEXT UNIQUE,                      -- 对应 domains/{slug}.md 文件名
    name        TEXT NOT NULL,
    summary     TEXT,
    color       TEXT,
    icon        TEXT,
    pinned      INTEGER NOT NULL DEFAULT 0,       -- 钉住：禁止自动合并/分裂
    parent_id   TEXT,                             -- 谱系：分裂来源
    merged_into TEXT,                             -- 谱系：合并去向
    lifecycle   TEXT NOT NULL DEFAULT 'candidate',-- candidate|active|deprecated
    stability   REAL NOT NULL DEFAULT 0,
    sort        INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT,
    updated_at  TEXT
);

-- 归属：manual 是条目 frontmatter 的镜像（重算绝不覆盖）；auto 为机器推断可丢弃重建。
CREATE TABLE IF NOT EXISTS domain_members (
    doc_id     TEXT NOT NULL,                     -- documents.id（软引用，不建外键：documents 可重建）
    domain_id  TEXT NOT NULL,
    role       TEXT NOT NULL DEFAULT 'primary',   -- primary|secondary
    confidence REAL NOT NULL DEFAULT 0,
    source     TEXT NOT NULL DEFAULT 'auto',      -- auto|manual
    updated_at TEXT,
    PRIMARY KEY(doc_id, domain_id)
);
CREATE INDEX IF NOT EXISTS idx_dm_domain ON domain_members(domain_id, role);
CREATE INDEX IF NOT EXISTS idx_dm_doc    ON domain_members(doc_id);

-- 域间关系（派生，可重建）：连接强度 = 跨域链接 + 标签共现 + 语义桥
CREATE TABLE IF NOT EXISTS domain_edges (
    from_domain TEXT NOT NULL,
    to_domain   TEXT NOT NULL,
    weight      REAL NOT NULL DEFAULT 0,
    reason      TEXT,
    PRIMARY KEY(from_domain, to_domain)
);

-- 标签派生表（事实源 = 条目 frontmatter.tags；documents.tags JSON 列仍是快捷投影）
CREATE TABLE IF NOT EXISTS tags (
    id    TEXT PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE,
    color TEXT,
    count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS entry_tags (
    doc_id TEXT NOT NULL,
    tag_id TEXT NOT NULL,
    PRIMARY KEY(doc_id, tag_id)
);
CREATE INDEX IF NOT EXISTS idx_entry_tags_tag ON entry_tags(tag_id);

-- 双向链接（派生；目标按【标题】解析，改名不改文；未命中则 to_doc 悬空为 NULL）
CREATE TABLE IF NOT EXISTS links (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    from_doc   TEXT NOT NULL,
    to_title   TEXT NOT NULL,
    to_doc     TEXT,
    anchor     TEXT,
    type       TEXT NOT NULL DEFAULT 'ref',
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_links_from  ON links(from_doc);
CREATE INDEX IF NOT EXISTS idx_links_title ON links(to_title);

-- 域发现运行记录（P3）：一次触发落一条，兼具【节流状态】与【可观测性】两职。
-- 追加型日志，非事实源，可安全清理；候选域与 auto 归属均由本次运行产出（可重建）。
CREATE TABLE IF NOT EXISTS domain_discovery_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,                 -- ok|skipped|error
    reason      TEXT,                          -- disabled|throttled|below_min_docs|...
    docs        INTEGER DEFAULT 0,
    clusters    INTEGER DEFAULT 0,
    candidates  INTEGER DEFAULT 0,
    adopted     INTEGER DEFAULT 0,             -- 与既有域杰卡德匹配、沿袭 id 的簇数
    duration_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_discovery_runs_ts ON domain_discovery_runs(started_at DESC);

-- ===== 记忆系统（knowledge-evolution-plan §4 / P1 记忆 v1）=====
-- 事实源是 memory/<scope>/<id>.md；下列表是可重建的派生索引。
-- 双时间轴：valid_from/valid_to 是事实时间，created_at/updated_at 是系统时间；
-- 冲突只 INVALIDATE（写 valid_to），绝不物理删除。
CREATE TABLE IF NOT EXISTS memory_item (
    id           TEXT PRIMARY KEY,
    scope        TEXT NOT NULL DEFAULT 'personal',   -- personal | expert:<domain> | project:<id> | session:<id>
    type         TEXT NOT NULL,                       -- fact|preference|decision|procedure|insight|question
    statement    TEXT NOT NULL,                       -- 一句话事实/偏好（可独立成立）
    detail       TEXT,
    confidence   REAL NOT NULL DEFAULT 1.0,           -- 0~1；推断类必须低于事实类
    source_ref   TEXT,                                -- doc_id#anchor / conversation_id#msg / manual
    valid_from   TEXT,
    valid_to     TEXT,                                -- NULL=至今
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    last_used_at TEXT,
    use_count    INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'active',      -- pending|active|invalidated|archived|rejected
    hash         TEXT NOT NULL,                       -- scope+type+规范化 statement 的指纹（去重）
    tags         TEXT,                                -- JSON 数组
    domain       TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_memory_hash ON memory_item(hash);
CREATE INDEX IF NOT EXISTS idx_memory_status ON memory_item(status, type);
CREATE INDEX IF NOT EXISTS idx_memory_scope ON memory_item(scope, status);

-- 记忆间关系（派生）：support/contradict/derived_from/related；同样带有效期
CREATE TABLE IF NOT EXISTS memory_edge (
    src_id     TEXT NOT NULL,
    dst_id     TEXT NOT NULL,
    relation   TEXT NOT NULL DEFAULT 'related',
    weight     REAL NOT NULL DEFAULT 1.0,
    valid_from TEXT,
    valid_to   TEXT,
    PRIMARY KEY (src_id, dst_id, relation)
);

-- 变更日志（append-only）：ADD/UPDATE/INVALIDATE/NOOP/APPROVE/REJECT
CREATE TABLE IF NOT EXISTS memory_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id   TEXT NOT NULL,
    op          TEXT NOT NULL,
    before_json TEXT,
    after_json  TEXT,
    actor       TEXT,
    ts          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_history_mid ON memory_history(memory_id, ts DESC);

-- 常驻档案块：注入系统提示的短文本（如个人画像），有 token 上限
CREATE TABLE IF NOT EXISTS memory_block (
    id          TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    value       TEXT,
    token_limit INTEGER NOT NULL DEFAULT 1200,
    read_only   INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT
);

-- ===== 开放 API（只读，ADR-98）：作者手动创建的访问凭据 =====
-- 明文 Key 只在创建响应里回显一次；库中仅存 sha256 与展示前缀。
-- 撤销置 revoked_at 保留审计轨迹；此表不进通用后台 CRUD（凭据表禁止越权读取）。
CREATE TABLE IF NOT EXISTS api_keys (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    prefix       TEXT NOT NULL,                   -- bk_ + 前 9 位，仅用于展示/定位
    key_hash     TEXT NOT NULL UNIQUE,            -- sha256(明文 Key)
    scopes       TEXT NOT NULL DEFAULT '["blog"]', -- JSON 数组：blog|public（都只读公开内容）
    created_at   TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_api_keys_prefix ON api_keys(prefix);
"""


_dirs_ready = False  # 进程内一次性目录检查标记（见 db()）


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
    # 目录检查只在进程内首次连接前做一次：db() 是高频路径，每次 10 次 mkdir 属无谓 syscall。
    # 并发下最多多执行一次 ensure_dirs()，幂等且无副作用。
    global _dirs_ready
    if not _dirs_ready:
        settings.ensure_dirs()
        _dirs_ready = True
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
    # 动态域（P0）：documents 表增量新增域/链接投影列（旧库不丢数据；缺列会致查询报错）
    dcols = {r["name"] for r in con.execute("PRAGMA table_info(documents)")}
    if dcols:
        for col, ddl in (
            ("domain", "ALTER TABLE documents ADD COLUMN domain TEXT"),
            ("domains", "ALTER TABLE documents ADD COLUMN domains TEXT"),
            ("related", "ALTER TABLE documents ADD COLUMN related TEXT"),
        ):
            if col not in dcols:
                con.execute(ddl)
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