---
title: 多用户系统 · 架构设计（评论审核 / 回复 / 屏蔽词 / 点赞 / 访问看板）
type: 设计文档
status: 批次 A/B 均已实施（2026-11-27 按代码复核）
date: 2026-10-09
version: v0.3
supersedes: v0.2
trigger: 五项改进需求 + 追加要求（评论回复 / 作者删评 / 屏蔽词 / 先审后发 / 统一评论管理 / 访客点赞）
---

# 多用户系统 · 架构设计 v0.3

> 批次 A（动效、退出登录、展示页缺陷、初始页动效）已实施，决策见 `project-memory/03-决策记录.md` ADR-24。
> 批次 B（评论回复 / 审核 / 屏蔽词 / 统一管理、点赞、访问看板）已实施：`post_comments`、`post_likes`、`page_views`、`interactions`、`comments_admin`、`stats` 与对应前端页面均存在；本文保留为设计依据，状态以代码为准（2026-11-27 复核）。

## 变更摘要（v0.2 → v0.3）

| 类别 | 变更 |
|---|---|
| 收敛决策 | 回答 v0.2 §12 待确认项：**严格先审后发**为默认；**访客可点赞**（接受清缓存可重复，IP 限流兜底）；埋点默认开启可关闭；分页 20 楼 / 预览 3 回复维持 |
| 评论补全 | 新增：两层结构语义精确定义、软删除后回复链占位、读者编辑窗口、垃圾启发式、`我的评论` 前端入口、评论/点赞**计数批量接口**（防 N+1） |
| 架构补全 | 新增：**不建外键**的原因（`documents` 为派生表，重建会牵连业务数据；`users` 可删）、孤儿数据生命周期、代理 IP 信任、埋点 UV 去重与 bot 判定、`page_views` 保留期 |
| 安全补全 | 新增：代理层 `X-Forwarded-For` 可信配置、注册滥用、内容清洗归一化（NFKC）、审核审计落 `admin_audit_logs`、枚举防护 |
| 接口补全 | 新增 §7.2 接口契约（请求/响应/错误码），可直接据此编码 |
| 去重 | 删除 v0.2 与 §3.5 重复的清洗描述，合并进 §4.4 |

---

## 0. 范围与结论

| # | 需求 | 状态 | 落点 |
|---|---|---|---|
| 1 | 切换动效卡顿与残留 | 已实施 | §1 |
| 2 | 账号退出入口 | 已实施 | §1 |
| 3 | 展示页点击缺陷 | 已实施 | §1 |
| 4 | 初始页 → 首页动效 | 已实施 | §1 |
| 5 | 多用户：注册 / 评论（回复 + 审核 + 屏蔽词 + 统一管理）/ 点赞 / 访问看板 | 已实施（2026-11-27 复核） | §2–§12 |

> 批次 B 已按 §12 分三小批落地：数据表、审核状态机、评论/点赞/统计接口与后台页面均已在仓库中；本节保留为设计追溯。

---

## 1. 批次 A 实施结果（结论）

四项体验与缺陷问题已按 ADR-24 落地，此处只留结论。

- **展示页点击后顶栏消失、页面置底**：根因是 `.desktop` 用 `overflow:hidden`——它仍是可编程滚动的容器，展示页 iframe 内锚点跳转会跨帧滚动外层，把绝对定位顶栏顶出视口。改为 `overflow:clip`，并修正卡片标签语义、给 iframe 加 `sandbox`、消除选中态竞态。
- **账号退出**：新建 `web/src/components/Ui/AccountMenu.vue`（个人资料 / 个性化设置 / 退出登录），博客与知识库顶栏共用同一组件。
- **初始页**：morph 1.1s → 0.55s、退场总时长 1.6s → 1.1s，删除滚动暗层 `.bh-fade`，玻璃面默认浓度下调至深 0.5 / 浅 0.45。
- **切换动效**：过渡窗口内挂起玻璃采样（`data-transitioning`），初始页在线时暂停背景光斑，`.bh-entry` 改为动画 + 定时器双保险摘除。

---

## 2. 需求解析与设计目标

### 2.1 用户诉求拆解

| 原始诉求 | 设计含义 |
|---|---|
| 评论需要有回复 | 两层结构：顶层评论 + 回复；回复指向具体人 |
| 作者删评 | 作者可删除任意评论（软删除，可追溯） |
| 后台还有屏蔽词 | 作者可维护词库；命中词影响审核 |
| 评论先存 → 审核 → 发布 | 默认「先审后发」状态机 |
| 后台统一的评论管理 | 单一评论工作台：待审/已发布/已拒绝/回收站/屏蔽词 |
| 访客允许点赞 | 点赞是唯一免登录写操作，需防滥用 |
| 考虑全面（架构/安全/功能），参考成熟软件 | 逐项对标主流产品范式，见 §2.3 |

### 2.2 设计原则

1. **单一事实源**：评论/点赞/埋点是**运行时业务数据**，存 SQLite，**不进 Markdown 事实源**（与 `documents` 派生索引语义不同，重建不影响它们）。
2. **状态显式化**：评论一切流转走状态机，禁止用「有无行」隐含状态；删除为软删除。
3. **门禁在服务层**：权限不靠前端隐藏按钮，服务层二次校验（沿用 `require_auth` / `require_author` 范式）。
4. **零依赖优先**：图表自绘 SVG、限流自实现滑动窗口、屏蔽词朴素扫描——不引入 ECharts / Aho-Corasick / 第三方词库。
5. **不阻塞主流程**：埋点与审计「尽力而为」，失败静默，绝不影响浏览与提交。

### 2.3 借鉴对照（成熟产品范式）

| 产品 | 借鉴点 | 本项目决策 |
|---|---|---|
| WordPress | 评论状态机 `pending / approved / spam / trash`，可切先审后发；屏蔽词 + 黑名单 | 五态状态机，默认先审后发（§4.3） |
| Discourse | 两层结构（顶层 + 回复）、按楼聚合、限流与信任等级、标记举报 | 只做两层；限流 + 屏蔽词（§4.5） |
| 微信公众号留言 | 精选制：先审后发，未通过不展示；作者可回复、可置顶 | 先审后发；作者回复直发（§4.3） |
| 知乎 / B 站 | 楼中楼、回复指向具体人显示「回复 @昵称」、长评折叠、作者可删 | 回复标注被回复者；长评折叠（§4.7） |
| 网易云音乐 | 评论点赞 + 热评排序 | 点赞计数；排序提供「最新 / 最热」（§4.7） |
| GitHub Issues | 评论可编辑（时间窗内）、编辑留痕 | 待审期可编辑；发布后仅可撤回（§4.6） |
| Disqus / Akismet | 审核队列 + 自动垃圾检测（链接数、重复、频率） | 启发式 `flagged`，不引入外部服务（§4.5） |
| 企业内容后台 | 统一审核队列 + 批量操作 + 操作审计 | 统一评论管理页 + 批量 + 落审计（§4.8 / §9.6） |

### 2.4 目标 / 非目标

- **目标**：其他用户注册 → 登录后可对**公开文章**评论 / 回复 / 点赞；作者可审核、删评、维护屏蔽词，并在后台看板查看访问与互动数据；访客可点赞。
- **非目标（本期不做，避免范围蔓延）**：无限盖楼、@提醒与通知推送、评论举报流、私信、第三方登录、评论附件 / 富文本 / Markdown 渲染、作者置顶（见 §13 可选）。

---

## 3. 角色与权限

### 3.1 角色

沿用既有模型：首个注册用户为 `author`，其余为 `reader`（`server/app/auth.py:119`）。本期**不新增角色**——多用户系统当前只需「一个作者 + 若干读者」，引入版主/信任等级会带来不成比例的复杂度。

### 3.2 权限矩阵

| 能力 | 访客 | 读者 reader | 作者 author |
|---|---|---|---|
| 浏览公开文章 | 可 | 可 | 可 |
| 点赞 | 可 | 可 | 可 |
| 评论 / 回复 | 不可 | 可 | 可 |
| 查看自己的评论（含待审/已拒绝） | 不可 | 可 | 可 |
| 编辑自己的待审评论 | 不可 | 可 | 可 |
| 撤回自己的评论 | 不可 | 可 | 可 |
| 删除任意评论 | 不可 | 不可 | 可 |
| 审核 / 下架 / 恢复任意评论 | 不可 | 不可 | 可 |
| 管理屏蔽词 | 不可 | 不可 | 可 |
| 访问看板 | 不可 | 不可 | 可 |
| 知识库 | 不可 | 不可 | 可 |

访客点赞是本期唯一无需登录的写操作，代价与缓解见 §9.5。

### 3.3 鉴权与越权边界

- 门禁复用 `require_auth`（登录即可）与 `require_author`（作者），与 `settings.py` / `admin.py` 同范式（`server/app/auth.py:307-318`）。
- 评论 / 点赞前**必须校验目标文章可见**：只有 `documents.public=1` 的文章可被评论 / 点赞，否则返回 404——避免通过 id 探测未公开文档（枚举防护）。可见性校验复用 `personal_service.get_doc(doc_id)` 的 `public` 判定，与 `server/app/routers/blog.py:38` 同一来源。
- 删除限「本人或作者」，审核动作限作者，编辑/撤回限本人且在状态窗口内——服务层二次校验，不依赖前端。

---

## 4. 评论系统

### 4.1 数据模型

```sql
CREATE TABLE IF NOT EXISTS post_comments (
  id           TEXT PRIMARY KEY,                -- uuid hex
  post_id      TEXT NOT NULL,                   -- documents.id（软引用，不建外键，见下）
  user_id      TEXT NOT NULL,                   -- 评论者 users.id（软引用，不建外键）
  parent_id    TEXT,                            -- 被回复的评论 id；顶层为 NULL
  root_id      TEXT NOT NULL,                   -- 所属顶层评论 id；顶层等于自身 id
  content      TEXT NOT NULL,                   -- 纯文本，已清洗
  content_hash TEXT,                            -- 同楼短窗重复内容去重
  status       TEXT NOT NULL DEFAULT 'pending', -- pending|published|rejected|hidden|deleted
  flagged      INTEGER NOT NULL DEFAULT 0,      -- 命中屏蔽词或异常频次（0/1）
  flag_words   TEXT,                            -- 命中词 JSON 数组，作者可见
  reviewed_by  TEXT,                            -- 审核者 users.id
  reviewed_at  TEXT,
  review_note  TEXT,                            -- 拒绝/下架原因，作者与本人可见
  edited_at    TEXT,                            -- 待审期编辑留痕
  created_at   TEXT NOT NULL,
  updated_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_comments_post   ON post_comments(post_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_status ON post_comments(status, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_root   ON post_comments(root_id, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_user   ON post_comments(user_id, created_at);

CREATE TABLE IF NOT EXISTS comment_banned_words (
  id         TEXT PRIMARY KEY,
  word       TEXT NOT NULL UNIQUE,
  action     TEXT NOT NULL DEFAULT 'flag',      -- flag 标记待审 | block 直接拒绝
  note       TEXT,
  created_at TEXT NOT NULL
);
```

**为什么不建外键**（重要，勿在实现时「顺手补上」）：

- `documents` 是**派生索引**（`server/app/db/table_registry.py` 中 `_DOCUMENTS.derived=True`），由 Markdown 事实源重建生成，重建过程会重建其行。若对 `documents(id)` 建 `ON DELETE CASCADE`，一次全量重建就会**清空全部评论与点赞**。故 `post_id` 用字符串软引用。
- `users` 是真实表，但作者可删除读者（`server/app/auth.py:262` `delete_user`）。若对 `users(id)` 建级联，删用户会连带删评论，破坏讨论上下文。故 `user_id` 亦为软引用；用户被删后评论保留，展示层回退为「已注销用户」。
- 连接已 `PRAGMA foreign_keys=ON`（`server/app/db/database.py:185`），因此上述「不建 FK」是显式决策而非疏忽。

`root_id` 让「按楼取全部回复」变成一次索引查询，不必递归；`content_hash` 用于拦截同楼短时间内的重复粘贴。

### 4.2 两层结构语义

- **顶层评论**：`parent_id = NULL`，`root_id = id`。
- **回复**：`parent_id` 指向**被回复的那条评论**（可能是顶层，也可能是同楼另一条回复），`root_id` 恒指向所属顶层评论。
- 因此**任意回复都归属某个顶层楼**，深度恒为两层；对回复再回复，视觉上仍平铺在该楼内，仅以「回复 @昵称」标注目标——与 Discourse / B 站一致，避免无限嵌套带来的渲染与分页复杂度。
- 楼内回复**按时间正序**（先来先见，符合对话直觉）；顶层楼**按时间倒序**（新楼在前），另提供「最热」排序（按该楼点赞数 + 回复数加权，见 §4.7）。

### 4.3 审核状态机

默认路径即用户要求的「先存 → 审核 → 发布」：提交后落 `pending`，作者审核后转 `published`。

| 当前状态 | 动作 | 目标状态 | 触发者 |
|---|---|---|---|
| — | 提交 | pending | 读者 |
| — | 提交 | published（免审直发） | 作者 |
| pending | 编辑 | pending（留 `edited_at`） | 本人 |
| pending | 通过 | published | 作者 |
| pending | 拒绝 | rejected | 作者 |
| published | 下架 | hidden | 作者 |
| hidden | 恢复 | published | 作者 |
| pending / rejected / hidden | 删除 | deleted | 作者 |
| pending / published | 撤回 | deleted | 本人 |

规则细节：

- **作者评论直发**：作者即审核人，无需自审，落 `published`。
- **命中 `block` 词**：直接落 `rejected`，不进待审队列，但保留记录与命中词（便于作者发现漏网或误伤）。
- **命中 `flag` 词**：落 `pending` 且 `flagged=1`，在待审队列**置顶**，便于优先处理。
- **软删除**：一律 `deleted`，行保留供追溯；`deleted` 内容不出现在任何前台接口正文中。
- **删除后回复链完整性**：若被删评论**仍有子回复**，前台在该位置显示占位「该评论已删除」（不带内容、不可展开），以保持楼的上下文；若无子回复，则该条连同其占位一并隐藏。这是 WordPress / Discourse 处理「删除中间楼层」的通行做法。
- 前端删除走二次确认（复用 `web/src/components/Ui/ConfirmDialog.vue`），拒绝 / 下架可填原因，原因对作者与本人可见（`review_note`）。

### 4.4 屏蔽词与内容清洗

**清洗（提交时，服务端）**：

- 去除控制字符与零宽字符（`\u200b-\u200f`、`\ufeff` 等）、折叠连续空行与多余空白、去首尾空白。
- 长度上限 `comment_max_len`（默认 500 字，按 Unicode 字符计）；URL 数量上限 `comment_link_max`（默认 2），超限直接拒绝。
- 空内容 / 纯空白 / 纯符号直接 400。

**屏蔽词匹配**：

- 词库由作者在评论管理页维护，写入 `comment_banned_words`。
- 匹配前对**正文与词条同时做归一化**：Unicode `NFKC` 规范化（全角转半角、兼容字符折叠）→ 大小写折叠 → 去零宽字符 → 去常见分隔符（`*`、空格、`.`、`-`、`_`），避免「敏*感*词」这类绕过。
- 词量在数千以内，用归一化后的**多模式子串扫描**即可，不引入 Aho-Corasick 等额外结构，也不引第三方词库依赖。
- 每次提交时读词库，带 60 秒内存缓存，改词后无需重启即生效（最多 60s 延迟）。
- 命中结果写 `flag_words`（JSON 数组），供作者在待审队列判断；`block` 与 `flag` 两类命中均记录，不因直接拒绝而丢失线索。

### 4.5 垃圾与滥用抑制

在屏蔽词之外，用**零依赖启发式**给出 `flagged` 提示（仅辅助作者判断，不自动删除）：

- 同楼 60 秒内 `content_hash` 相同 → 直接拒绝（防重复提交 / 连点）。
- 同用户短窗高频（见 §9.4 限流）→ 触发限流 429；临界值附近仍放行的，标 `flagged`。
- 正文含链接 ≥ 2 且长度很短 → `flagged`（典型外链广告形态）。
- 同 IP 多账号短时同文 → `flagged`（识别小号灌水）。

不引入 Akismet / 云端风控：本地优先、离线可用的定位下，启发式 + 人工审核已足够，且避免隐私外泄。

### 4.6 提交 / 编辑 / 撤回

- **提交**：登录读者或作者；成功返回该评论的 `status`，前端据此提示「已提交，待审核」或直接展示。
- **编辑**：**仅 `pending` 状态**可由本人在提交后 `comment_edit_window_sec`（默认 300s）内编辑，写 `edited_at`；一旦进入 `published` / `rejected`，不可再改（改内容等于绕过审核）。这与 GitHub 评论编辑窗口的思路一致。
- **撤回**：本人可撤回 `pending` / `published` 的评论（转 `deleted`）；撤回后不可恢复，需重新提交。
- 所有写操作走 `interaction_service`，状态非法（如编辑已发布评论）返回 409。

### 4.7 展示与分页

- 顶层楼分页，每页 20 楼；每楼**默认展示前 3 条回复**，超出显示「查看全部 N 条回复」，点击经 `GET /api/comments/{root_id}/replies` 拉取全量。
- 顶层排序：默认「最新」（`created_at DESC`），可切「最早」（`created_at ASC`）。**不设「最热」**——点赞是文章级（§5），评论无独立点赞，强行做热度排序属无意义设计。
- 回复行标注「回复 @昵称」；长评论（> 200 字）折叠为「展开全文」。
- **评论者能看到自己**处于 `pending` / `rejected` / `hidden` 的评论并带状态标记与 `review_note`，避免「发了没反应」的困惑——入口见 §8.4「我的评论」。
- **渲染不使用 `v-html`**：评论是纯文本，用 Vue 文本插值，再把其中的 http(s) 链接交给受控 linkify 生成 `<a>` 节点。这比走 Markdown + DOMPurify 链路更彻底地消除 XSS 面；`web/src/utils/markdown.ts` 的消毒链路继续服务于文章正文，两者不混用。

### 4.8 统一评论管理（后台）

新增作者专属页面 `web/src/components/Ui/SettingsComments.vue`，作为评论的**唯一工作台**，含五个分区：

| 分区 | 内容 | 主要操作 |
|---|---|---|
| 待审 | `status=pending`，`flagged=1` 置顶 | 通过 / 拒绝 / 删除，批量通过 |
| 已发布 | `status=published` | 下架 / 删除 |
| 已拒绝 | `status=rejected` | 恢复为待审 / 删除 |
| 回收站 | `status=deleted` | 查看，仅追溯 |
| 屏蔽词 | `comment_banned_words` | 增删改，设置 flag / block |

- 支持按文章、状态、关键词筛选与分页；批量操作为「选中多条 → 同一动作」。
- 每条展示：作者昵称、文章标题、内容、命中词、时间、状态。
- 顶部显示各状态计数徽标（待审数量醒目），便于作者一眼掌握积压。

### 4.9 计数与列表展示

- 文章**详情页**：点赞数、评论数、当前 actor 是否已赞，一次返回（`GET /api/posts/{id}/interactions`）。
- 文章**列表页**（`web/src/blog/BlogMain.vue` 列表分支）：为避免逐篇请求造成 N+1，提供批量接口 `GET /api/posts/interactions?ids=a,b,c`（上限 50），一次返回各篇的 `likes / comments / liked`。列表卡片据此展示计数，作者可选是否显示。

---

## 5. 点赞

### 5.1 标识与去重

登录用户以 `u:<user_id>` 标识，访客以 `v:<visitor_id>` 标识，统一存进 `actor_key`。`visitor_id` 是前端首次访问时生成并存入 localStorage 的随机 id（`web/src/utils/visitor.ts`），**不使用设备指纹**（不采集 canvas / WebGL 特征），实现简单且更利于隐私。

### 5.2 数据模型与幂等

```sql
CREATE TABLE IF NOT EXISTS post_likes (
  post_id    TEXT NOT NULL,                     -- documents.id（软引用，同 §4.1）
  actor_key  TEXT NOT NULL,                     -- 'u:<uid>' 或 'v:<vid>'
  user_id    TEXT,                              -- 登录时冗余，便于分析
  created_at TEXT NOT NULL,
  PRIMARY KEY (post_id, actor_key)
);
CREATE INDEX IF NOT EXISTS idx_likes_post ON post_likes(post_id);
```

点赞用 `INSERT OR IGNORE`（复合主键天然幂等），取消用 `DELETE`。接口返回最新计数与「当前 actor 是否已赞」。

### 5.3 计数

计数直接 `COUNT(*)`（数据量小，符合现状）；`/api/posts/{id}/interactions` 一次返回点赞数、当前 actor 是否已赞、已发布评论数；列表用 §4.9 的批量接口。清缓存可重复点赞是访客点赞的固有代价，靠 IP 限流兜底，见 §9.5。

---

## 6. 访问统计与看板

### 6.1 采集

```sql
CREATE TABLE IF NOT EXISTS page_views (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  page       TEXT NOT NULL,                     -- home|post:<id>|showcase|about
  post_id    TEXT,
  user_id    TEXT,
  visitor_id TEXT,
  session_id TEXT,                              -- 前端会话内随机 id，用于 PV 去重（§6.2）
  device     TEXT,                              -- desktop|mobile|tablet|bot（写入时判定）
  os         TEXT,
  browser    TEXT,
  referrer   TEXT,                              -- 仅存 host
  ip_hash    TEXT,                              -- sha256(ip + salt)，不存原始 IP
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_views_created ON page_views(created_at);
CREATE INDEX IF NOT EXISTS idx_views_post    ON page_views(post_id, created_at);
```

前端在 `web/src/views/Desktop.vue` 的视图切换与文章打开处调用 `POST /api/track/view`。该接口匿名可调、**永不抛错**（失败静默），不阻塞浏览。

### 6.2 去重与 bot 判定

- **PV 去重**：同 `session_id` 对同一 `page` 在 30 分钟内重复上报只记一次（前端 `session_id` 存 sessionStorage；后端按窗口去重，避免刷新 / 组件重挂造成虚高）。
- **UV**：按 `visitor_id`（登录用户按 `user_id`）在统计窗口内去重计数。
- **bot**：写入时按 UA 关键词（`bot / spider / crawl / headless` 等）粗粒度判定 `device='bot'`，看板默认剔除，可选查看。

### 6.3 隐私与保留

- 只存 `ip_hash`、`referrer` 的 host，以及写入时判定的粗粒度 `device / os / browser`，**不存原始 IP、不存完整 UA、不存完整 referrer URL**。
- 埋点可由 `analytics_enabled` 一键关闭，关闭后接口直接返回成功且不写库。
- `page_views` 为高频追加型日志，按 `analytics_retention_days`（默认 180）在启动时清理过期行，防止无限增长；该表**可安全清空**（非事实源）。

### 6.4 指标

- 概览：今日 / 近 7 天 / 近 30 天的 PV、UV，以及评论数、点赞数、待审数。
- 趋势：近 30 天 PV / UV 日序列；评论 / 点赞日序列。
- 热门文章 Top 10（按 PV 聚合 `post_id`，联表取标题）。
- 来源 host Top 10。
- 设备分布。

### 6.5 看板呈现

新增 `web/src/components/Ui/SettingsDashboard.vue`，图表用项目自绘 SVG，**不引入 ECharts**（符合「不擅自加依赖」，也与既有 `EvalDashboard` 的轻量风格一致）。左侧栏组件 `web/src/components/widgets/VisitWidget.vue` 由当前 localStorage 演示数据改为读 `GET /api/stats/overview`：访客只看概览数字，作者可见全部。

---

## 7. 后端分层与接口契约

### 7.1 文件职责

沿用「路由薄、服务厚」，与既有 `knowledge/*_service.py` 一致。

| 文件 | 职责 |
|---|---|
| `server/app/knowledge/interaction_service.py` | 评论与点赞的领域逻辑：可见性校验、清洗、屏蔽词匹配、状态机流转、限流接入、计数聚合 |
| `server/app/knowledge/stats_service.py` | 埋点写入（含去重 / bot 判定）与看板聚合、保留期清理 |
| `server/app/ratelimit.py` | 通用滑动窗口限流，评论 / 点赞 / 埋点共用；`auth.py` 的登录限流后续可迁移至此 |
| `server/app/routers/interactions.py` | 评论、回复、点赞、互动概览接口 |
| `server/app/routers/comments_admin.py` | 审核、批量操作、屏蔽词、待审计数 |
| `server/app/routers/stats.py` | 埋点与看板聚合 |
| `server/app/db/database.py` | 新增四张表（幂等 `IF NOT EXISTS`），并纳入 `_migrate` 兼容 |
| `server/app/db/table_registry.py` | 登记 `post_comments`（只读）与 `comment_banned_words`（可写）；`page_views`、`post_likes` 不登记 |
| `server/app/config.py` | 新增 §10 的配置项 |

### 7.2 接口契约

**互动（读者 / 访客）**

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/posts/{id}/comments?page&page_size&sort` | 公开 | 顶层楼分页，每楼带前 3 条回复预览 + `reply_count` |
| GET | `/api/comments/{root_id}/replies?page` | 公开 | 展开某楼全部回复 |
| POST | `/api/posts/{id}/comments` | `require_auth` | body `{content, parent_id?}`；返回 `{id, status, flagged}` |
| PUT | `/api/comments/{cid}` | `require_auth`（本人） | 待审期内编辑正文 |
| DELETE | `/api/comments/{cid}` | `require_auth`（本人或作者） | 软删除（作者删评同此接口） |
| GET | `/api/comments/mine?page` | `require_auth` | 我的评论（含待审/已拒绝 + 文章标题 + `review_note`） |
| POST | `/api/posts/{id}/like` | 公开（actor 标识） | 幂等点赞，返回 `{likes, liked}` |
| DELETE | `/api/posts/{id}/like` | 公开（actor 标识） | 取消点赞，返回 `{likes, liked}` |
| GET | `/api/posts/{id}/interactions` | 公开 | `{likes, comments, liked}` |
| GET | `/api/posts/interactions?ids=a,b,c` | 公开 | 批量，上限 50，防列表 N+1 |

**审核（作者）**

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/comments?status&flagged&post_id&q&page&page_size` | 评论队列查询 |
| POST | `/api/admin/comments/{cid}/moderate` | body `{action: approve\|reject\|hide\|restore\|delete, note?}` |
| POST | `/api/admin/comments/bulk-moderate` | body `{ids: [...], action, note?}` |
| GET | `/api/admin/comments/stats` | 各状态计数（徽标） |
| GET / POST / PUT / DELETE | `/api/admin/banned-words[/{id}]` | 屏蔽词 CRUD |

**埋点与看板**

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/track/view` | 公开 | body `{page, post_id?, referrer?}`；静默 |
| GET | `/api/stats/overview` | `require_author` | 概览数字 |
| GET | `/api/stats/trend` | `require_author` | 日序列 |
| GET | `/api/stats/top-posts` | `require_author` | 热门文章 |
| GET | `/api/stats/sources` | `require_author` | 来源 host |
| GET | `/api/stats/devices` | `require_author` | 设备分布 |

**错误码约定**：400 入参非法；401 未登录；403 无权限；404 目标不可见/不存在；409 状态冲突（如编辑已发布评论、重复提交）；429 限流。响应体沿用 FastAPI `{detail}`，前端 `client.ts` 已统一解析（`web/src/api/client.ts:61`）。

### 7.3 数据表登记

`post_comments` 登记进注册表但设为**只读**（`writable=False`）：状态流转必须经审核接口，通用 CRUD 不得绕过状态机。`comment_banned_words` 正常登记为可写，数据后台亦可直接维护。`page_views`（高频日志）与 `post_likes`（复合主键）不登记，理由与既有 `graph_edges` / `index_meta` 一致（`server/app/db/table_registry.py:148-158,192-196`）。

---

## 8. 前端设计

### 8.1 组件清单

| 文件 | 改动 |
|---|---|
| `web/src/utils/visitor.ts`（新） | 生成并持久化匿名 `visitor_id` 与 `session_id` |
| `web/src/api/interactions.ts`（新） | 评论 / 回复 / 点赞 / 互动概览接口 |
| `web/src/api/stats.ts`（新） | 埋点与看板接口 |
| `web/src/api/comments-admin.ts`（新） | 审核、批量、屏蔽词接口 |
| `web/src/components/PostComments.vue`（新） | 评论区：楼列表、回复、提交框、待审提示、分页、排序 |
| `web/src/components/PostLike.vue`（新） | 点赞按钮：计数与已赞态 |
| `web/src/components/MyComments.vue`（新） | 「我的评论」浮层/页面：状态与 `review_note` |
| `web/src/blog/BlogMain.vue` | 文章详情分支接入点赞与评论区；列表分支展示计数 |
| `web/src/components/Ui/SettingsComments.vue`（新） | 统一评论管理页 |
| `web/src/components/Ui/SettingsDashboard.vue`（新） | 访问看板 |
| `web/src/components/Ui/SettingsNav.vue` | 新增「评论管理」「访问看板」两个 author 专属入口 |
| `web/src/components/Ui/SettingsPanel.vue` | 接入两个新 tab |
| `web/src/stores/ui.ts` | `SettingsTab` 增加 `'comments'` 与 `'dashboard'` |
| `web/src/components/Ui/AccountMenu.vue` | 新增「我的评论」入口（复用 ADR-24 的账号菜单） |
| `web/src/components/widgets/VisitWidget.vue` | 改读真实统计 |
| `web/src/views/Desktop.vue` | 视图切换与文章打开处上报 `page` |

### 8.2 评论区交互与状态

- 状态齐全：加载骨架、空态（「还没有评论，来说两句」）、错误态（可重试）、提交中禁用按钮、限流 429 提示。
- 未登录用户点「发布」时，复用既有 `web/src/components/Ui/AuthGate.vue` 浮层（由 `auth.gateOpen` 驱动）。
- 提交后按返回 `status` 给反馈：`published` 直接插入列表；`pending` 提示「已提交，待审核」并插入带「待审」标记的自身评论；`rejected`（命中 block 词）提示「内容包含被禁止的词汇，未发布」。
- 点赞按钮乐观更新，失败回滚。

### 8.3 后台两页

- `SettingsComments.vue`：五分区（§4.8），左筛选 + 中列表 + 右详情，批量选择条；沿用设置中心三栏骨架。
- `SettingsDashboard.vue`：概览卡 + 折线（趋势）+ 柱状（热门）+ 分布（设备/来源），全部自绘 SVG，配色走主题 token。

### 8.4 入口与导航

- 读者：`AccountMenu` → 「我的评论」，查看自己评论的审核状态。
- 作者：设置中心左栏新增「评论管理」「访问看板」两项（author 专属，reader 不渲染）。

---

## 9. 安全设计

### 9.1 内容安全（XSS）

评论按**纯文本**存储与服务端清洗，前端以文本插值渲染，**不走 `v-html`**，从根上避免存储型 XSS。文章正文仍走既有的 Markdown + DOMPurify 链路（`web/src/utils/markdown.ts`），两条链路互不影响。

### 9.2 注入与越权

- 所有 SQL 参数化绑定；管理接口的表名 / 列名取自注册表，不接受前端任意标识符，沿用 `server/app/routers/admin.py` 的既有约定。
- 评论目标必须为公开文章（404 防枚举）；删除限本人或作者，审核限作者，编辑/撤回限本人且在状态窗口内。
- `post_id` / `user_id` 为软引用字符串，写入前校验目标存在（文章公开、用户存在），避免脏引用。

### 9.3 CSRF

现有鉴权用 `Authorization: Bearer` 头而非 Cookie（`web/src/api/client.ts:20-23`），浏览器不会自动携带，跨站请求无法冒用登录态，因此**天然免 CSRF**，无需额外 token。访客点赞与埋点无登录态，按 §9.5 处理。

### 9.4 限流与代理 IP

- 通用滑动窗口限流（`server/app/ratelimit.py`），内存态、重启清零（可接受，属本地优先应用）：
  - 评论：单用户 5 条 / 分钟、20 条 / 天（`comment_rate_per_min` / `comment_rate_per_day`）。
  - 点赞 / 埋点：单 IP 30 次 / 分钟。
  - 注册：沿用 `auth.py` 既有登录/注册限流（`server/app/auth.py:42`）。
- **代理 IP 信任**：部署在 nginx 反代后（见 `docs/design/deployment-and-performance-roadmap_v1.0.md`），`request.client.host` 会是代理地址，导致限流与 `ip_hash` 全部误判。新增 `trusted_proxies` 配置，仅当请求来自可信代理时才采信 `X-Forwarded-For` 最右非可信段；默认空（直连场景不采信，避免伪造 XFF 绕过限流）。

### 9.5 访客点赞与埋点的滥用

访客点赞无登录态，`visitor_id` 存本地、清缓存即可重复，这是**已知且被接受的代价**（用户明确要求访客可点赞）。缓解：IP 限流 + `actor_key` 去重；若后续刷赞明显，再考虑把点赞收敛为仅登录用户（只需改一处权限判定）。埋点同样按 IP / visitor 限流，且可整体关闭。

### 9.6 审计与隐私

- 审核动作（通过 / 拒绝 / 下架 / 恢复 / 删除）与屏蔽词增删改复用 `admin_audit_logs` 记录操作者、目标与变更（`server/app/db/audit_log.py` `record()`，尽力而为、失败不影响主流程）。
- 访问明细只保留哈希与粗粒度信息（§6.3），并有保留期上限。

### 9.7 垃圾内容

屏蔽词（§4.4）+ 启发式（§4.5）+ 人工审核队列（§4.8）三层，够用且零外部依赖。

---

## 10. 配置项

新增于 `server/app/config.py`，均可经环境变量覆盖，与既有 `_env_bool` 风格一致。

| 配置 | 默认 | 说明 |
|---|---|---|
| `comment_moderation` | `pre` | `pre` 先审后发（默认，符合用户要求）；`post` 先发后审 |
| `comment_max_len` | `500` | 单条评论长度上限（字符） |
| `comment_link_max` | `2` | 单条评论 URL 数量上限 |
| `comment_edit_window_sec` | `300` | 待审评论可编辑窗口 |
| `comment_rate_per_min` | `5` | 单用户每分钟评论上限 |
| `comment_rate_per_day` | `20` | 单用户每日评论上限 |
| `analytics_enabled` | `true` | 是否记录访问明细 |
| `analytics_ip_salt` | 随机 | `ip_hash` 使用的盐 |
| `analytics_retention_days` | `180` | 访问明细保留天数，超期清理 |
| `trusted_proxies` | 空 | 可信反代地址（逗号分隔），决定是否采信 `X-Forwarded-For` |

---

## 11. 迁移、兼容与数据生命周期

- 四张新表全部 `IF NOT EXISTS`，在 `server/app/db/database.py` 启动建表并纳入 `_migrate`；**不动既有表**，老数据零迁移。
- 既有 `reader` 用户直接获得评论与点赞能力，无需改角色。
- `page_views` 首次为空时看板显示空态。
- **数据生命周期**：
  - 删除文章（`documents` 行消失）→ 评论 / 点赞成孤儿。本期在 `personal_service` 删除文档的路径上**顺带软清理**其评论与点赞（作者操作）；不做数据库级联（见 §4.1 理由）。
  - 删除用户 → 评论保留（显示「已注销用户」），点赞保留（`actor_key` 仍有效但不再计入 UV）。
  - `page_views` 按保留期清理；`admin_audit_logs` 与 `ai_call_logs` 同属可安全清理的追加日志，本期不自动清理。

---

## 12. 分批实施与验收

- **B1 后端地基**：建表 + `interaction_service`（评论 / 回复 / 审核 / 屏蔽词 / 编辑撤回）+ `stats_service` + 三个路由 + `ratelimit.py` + 注册表登记 + 后端单测（评论状态机、屏蔽词归一化、限流、点赞幂等、聚合、可见性 404）。
- **B2 前端互动**：`visitor.ts` + 评论组件 + 点赞组件 + 埋点接入 + `VisitWidget` 改真实数据 + `我的评论` 入口。
- **B3 后台**：评论管理页 + 访问看板 + `SettingsNav` / `SettingsPanel` / `ui.ts` 接入。

每批收尾按 `AGENTS.md` 更新 `project-memory/` 对应文档与 ADR；B 全部完成后补一条批次 B 的 ADR。

---

## 13. 决策收敛（已定，进入实施）

按「功能是否必要需综合衡量完备性」的原则逐项裁定：

| 事项 | 裁定 | 理由 |
|---|---|---|
| 访客点赞 | **做**（接受「清缓存可重复」） | 用户明确要求访客可点赞；IP 限流兜底 |
| 评论置顶 | **不做** | 非核心诉求，属锦上添花；先不做，避免范围蔓延 |
| 列表卡片显示评论数 | **做** | 已有批量接口，成本低、读者体验提升明显 |
| 埋点默认开启 | **做**（默认开、可一键关） | 看板需数据；隐私已最小化 |
| 屏蔽词初始词库 | **空库起步** | 不预置敏感词（避免不当内容与误伤），由作者自行维护 |
| 评论「最热」排序 | **不做** | 点赞是文章级，评论无独立点赞，热度排序无依据 |
| 评论举报流 / @通知 / 无限盖楼 | **不做** | 非目标，见 §2.4 |

---

## 附：复核涉及的关键文件

- 鉴权与角色：`server/app/auth.py`、`server/app/routers/auth.py`
- 数据库与注册表：`server/app/db/database.py`、`server/app/db/table_registry.py`、`server/app/db/audit_log.py`
- 后台范式：`server/app/routers/admin.py`
- 配置与安全：`server/app/config.py`、`server/app/security.py`
- 博客前台接口：`server/app/routers/blog.py`
- 前端：`web/src/api/client.ts`、`web/src/components/Ui/AccountMenu.vue`、`web/src/components/Ui/AuthGate.vue`、`web/src/components/Ui/ConfirmDialog.vue`、`web/src/components/widgets/VisitWidget.vue`、`web/src/utils/markdown.ts`
- 部署（代理 IP 相关）：`docs/design/deployment-and-performance-roadmap_v1.0.md`
- 决策：`project-memory/03-决策记录.md`（ADR-15~24）