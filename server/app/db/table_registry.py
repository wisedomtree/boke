"""数据后台表注册表：白名单表 → 元数据（列/主键/可写性）。

设计动机（传统企业后台的"元数据驱动通用 CRUD"）：
- 通用 CRUD 引擎禁止直接接收前端的表名/列名——否则等于把 SQL 注入面暴露给客户端；
- 因此所有可操作对象必须先在此登记，路由只接受注册表里的名字，值全部参数化绑定；
- 列白名单同时是"脱敏边界"：`users.password_hash` 未登记 → 既不返回也无法写入。

补充约定：
- `virtual=True` 的列不是真实数据库列，由路由特殊处理（如 users.password 建号时设初始密码）；
- `derived=True` 的表由事实源（Markdown）重建生成，人工编辑会在下次重建后被覆盖，前端据此提示。
"""
from __future__ import annotations

from dataclasses import dataclass

# 列类型：text 文本 / int 整数 / bool 布尔（SQLite 存 0/1）/ json JSON 对象或数组
ColType = str


@dataclass(frozen=True)
class Column:
    name: str
    label: str
    type: ColType = "text"
    editable: bool = True          # 是否允许在新增/编辑中提交
    required: bool = False         # 新增时必填（非空）
    virtual: bool = False          # 非真实列，由路由特殊处理（如初始密码）


@dataclass(frozen=True)
class TableDef:
    name: str                      # 真实表名（同时是 API 路径片段）
    label: str                     # 中文名（前端导航/标题）
    pk: str                        # 主键列（单列；复合主键表设为只读）
    columns: tuple[Column, ...]
    order_by: str = ""             # 固定排序表达式（白名单常量，不拼接用户输入）
    auto_pk: bool = False          # 新增时缺主键则服务端生成 uuid hex
    writable: bool = True          # 是否允许新增/编辑/删除
    derived: bool = False          # 由事实源重建生成 → 编辑会被覆盖
    note: str = ""                 # 前端提示文案

    @property
    def column_map(self) -> dict[str, Column]:
        return {c.name: c for c in self.columns}

    def real_columns(self) -> tuple[Column, ...]:
        return tuple(c for c in self.columns if not c.virtual)

    def searchable(self) -> tuple[str, ...]:
        """可参与关键词模糊搜索的列（仅文本列，避免对 JSON/数字做无意义 LIKE）。"""
        return tuple(c.name for c in self.columns if not c.virtual and c.type == "text")


_USERS = TableDef(
    name="users", label="用户", pk="id", auto_pk=True,
    order_by="created_at, username",
    note="密码列不可见；如需改密请用「账号」页的重置密码，或在此填写初始密码。",
    columns=(
        Column("id", "ID", editable=False),
        Column("username", "用户名", required=True),
        Column("role", "角色", required=True),
        Column("display_name", "昵称"),
        Column("bio", "简介"),
        Column("avatar", "头像"),
        Column("avatar_style", "头像样式"),
        Column("links", "社交链接", type="json"),
        Column("settings", "偏好", type="json"),
        Column("created_at", "注册时间", editable=False),
        Column("password", "初始密码", virtual=True, required=True),
    ),
)

_MUSIC = TableDef(
    name="music_tracks", label="音乐曲目", pk="id", auto_pk=True,
    order_by="sort, created_at",
    note="audio_path 为 music_dir 内文件名或 http(s) 外链；删除记录不会删除音频文件。",
    columns=(
        Column("id", "ID", editable=False),
        Column("name", "曲目名", required=True),
        Column("audio_path", "音频", required=True),
        Column("artist", "艺术家"),
        Column("album", "专辑"),
        Column("lrc_text", "歌词"),
        Column("sort", "排序", type="int"),
        Column("visible", "可见", type="bool"),
        Column("created_at", "创建时间", editable=False),
        Column("updated_at", "更新时间", editable=False),
    ),
)

_DOCUMENTS = TableDef(
    name="documents", label="个人文档", pk="id", auto_pk=True,
    order_by="updated_at DESC, created_at DESC", derived=True,
    note="派生索引：由 kb_dir 下的 Markdown 重建生成，直接编辑会在下次重建后被覆盖；"
         "删除会同时删除磁盘 Markdown 文件。",
    columns=(
        Column("id", "ID", editable=False),
        Column("kind", "类型", required=True),
        Column("title", "标题", required=True),
        Column("type", "形态"),
        Column("tags", "标签", type="json"),
        Column("category", "分类"),
        Column("rel_path", "路径"),
        Column("public", "公开", type="bool"),
        Column("source", "来源"),
        Column("version", "版本", type="int"),
        Column("synced", "已同步", type="bool"),
        Column("body_hash", "内容指纹"),
        Column("doc_meta", "扩展元数据", type="json"),
        Column("created_at", "创建时间"),
        Column("updated_at", "更新时间"),
    ),
)

_LLMWIKI = TableDef(
    name="llmwiki_docs", label="LLMWiki 词条", pk="id", auto_pk=True,
    order_by="updated_at DESC, created_at DESC", derived=True,
    note="派生索引：由 llmwiki 事实源重建生成，人工改动会被重建覆盖（状态机字段仅供参考）。",
    columns=(
        Column("id", "ID", editable=False),
        Column("name", "文件名", required=True),
        Column("source_path", "源路径"),
        Column("format", "格式"),
        Column("status", "状态", required=True),
        Column("compiled", "已编译", type="bool"),
        Column("compiled_hash", "编译指纹"),
        Column("body_hash", "内容指纹"),
        Column("chunk_count", "切片数", type="int"),
        Column("wiki_title", "词条标题"),
        Column("error", "错误"),
        Column("created_at", "创建时间"),
        Column("updated_at", "更新时间"),
    ),
)

_GRAPH_NODES = TableDef(
    name="graph_nodes", label="图谱节点", pk="id", auto_pk=True,
    order_by="weight DESC, label", derived=True,
    note="派生索引：随文档索引重建生成，人工增删会在重建后失效。",
    columns=(
        Column("id", "ID", editable=False),
        Column("label", "名称", required=True),
        Column("kind", "类别", required=True),
        Column("weight", "权重", type="int"),
    ),
)

# 图谱边为 (from_id,to_id) 复合主键，单主键通用 CRUD 无法安全定位一行 → 只读。
_GRAPH_EDGES = TableDef(
    name="graph_edges", label="图谱边", pk="from_id", writable=False,
    order_by="from_id, to_id", derived=True,
    note="复合主键 (from_id, to_id)，通用后台上仅提供只读浏览；请通过重新索引维护。",
    columns=(
        Column("from_id", "起点", editable=False),
        Column("to_id", "终点", editable=False),
        Column("weight", "权重", type="int", editable=False),
    ),
)

_AI_LOGS = TableDef(
    name="ai_call_logs", label="AI 调用日志", pk="id", auto_pk=True,
    order_by="ts DESC",
    note="AI 调用留痕（追加型日志）。",
    columns=(
        Column("id", "ID", editable=False),
        Column("service", "服务", required=True),
        Column("ts", "时间", required=True),
        Column("action", "动作"),
        Column("status", "状态", required=True),
        Column("latency_ms", "耗时(ms)", type="int"),
        Column("tokens_in", "输入 Token", type="int"),
        Column("tokens_out", "输出 Token", type="int"),
        Column("query", "查询"),
        Column("error", "错误"),
        Column("meta", "元数据", type="json"),
    ),
)

_MANIFEST = TableDef(
    name="index_manifest", label="索引清单", pk="path",
    order_by="indexed_at DESC", derived=True,
    note="事实源 → 索引的一致性影子表，由重建流程维护；手工改动会导致增量重建误判。",
    columns=(
        Column("path", "相对路径", required=True),
        Column("content_hash", "内容指纹", required=True),
        Column("kind", "来源类型", required=True),
        Column("doc_id", "文档 ID"),
        Column("indexed_at", "索引时间", required=True),
    ),
)

# 评论为运行时业务数据（非事实源），状态流转必须走审核接口，禁止通用 CRUD 绕过状态机 → 只读。
_POST_COMMENTS = TableDef(
    name="post_comments", label="评论", pk="id", writable=False,
    order_by="created_at DESC",
    note="评论状态（pending/published/rejected/hidden/deleted）只能经「评论管理」页流转，"
         "通用后台仅提供只读浏览，以免绕过审核。",
    columns=(
        Column("id", "ID", editable=False),
        Column("post_id", "文章 ID", editable=False),
        Column("user_id", "评论者", editable=False),
        Column("parent_id", "父评论", editable=False),
        Column("root_id", "所属楼", editable=False),
        Column("content", "内容", editable=False),
        Column("status", "状态", editable=False),
        Column("flagged", "已标记", type="bool", editable=False),
        Column("flag_words", "命中词", type="json", editable=False),
        Column("reviewed_by", "审核人", editable=False),
        Column("reviewed_at", "审核时间", editable=False),
        Column("review_note", "审核备注", editable=False),
        Column("edited_at", "编辑时间", editable=False),
        Column("created_at", "创建时间", editable=False),
        Column("updated_at", "更新时间", editable=False),
    ),
)

# 屏蔽词库：作者维护，可经通用后台直接增删改。
_BANNED_WORDS = TableDef(
    name="comment_banned_words", label="屏蔽词", pk="id", auto_pk=True,
    order_by="created_at DESC",
    note="action=flag 命中后转待审并置顶；action=block 命中直接拒绝。匹配前会做归一化"
         "（全角/大小写/分隔符折叠），改动 60 秒内生效。",
    columns=(
        Column("id", "ID", editable=False),
        Column("word", "词条", required=True),
        Column("action", "动作", required=True),
        Column("note", "备注"),
        Column("created_at", "创建时间", editable=False),
    ),
)

# 开放清单（其余表不对外暴露：sessions 涉凭据、chunks/fts5_* 为内部检索结构、
# index_meta/rebuild_logs 为重建过程状态，post_likes/page_views 为高频日志，均不适合后台直接编辑）。
_TABLES: tuple[TableDef, ...] = (
    _USERS, _MUSIC, _DOCUMENTS, _LLMWIKI, _GRAPH_NODES, _GRAPH_EDGES, _AI_LOGS, _MANIFEST,
    _POST_COMMENTS, _BANNED_WORDS,
)
_REGISTRY: dict[str, TableDef] = {t.name: t for t in _TABLES}


def get(name: str) -> TableDef | None:
    """按表名取注册信息；未登记返回 None（调用方一律 404）。"""
    return _REGISTRY.get(name)


def all_tables() -> tuple[TableDef, ...]:
    return _TABLES
