# 多用户架构 + 初始页音乐 + 主题视觉重设计 Spec

> change-id: `redesign-multiuser-music-hero`

## Why

1. 当前账号体系为「单作者 + 只读读者」的二元模型，账号资料（昵称/简介/头像）全局仅一份 `account.md`，不支持多用户各自的资料与偏好；且已出现测试遗留脏数据（展示名被写成「旧用户」），用户误以为登录账号被篡改。
2. 初始页（BlogHero）缺少音乐体验；深浅两主题的文字布局不一致；暗色星系偏小偏左、与博客首页衔接生硬；亮色月球比例过大、缺少轨道/引力可视化；全站存在命名错误「知识花园」（应为「知识博客」）。

## 默认账号核查结论（s2，先行答复）

- **系统从未内置「默认账号」**：`server/app/auth.py` 只有注册逻辑（`register()`），首个注册用户自动成为 `author`，没有任何 seed/默认用户名代码。
- 数据库（`C:\Users\adminT\BokeData\boke.db`）现有 5 个账号，全部为注册产生：

| 用户名 | 角色 | 注册时间 |
|---|---|---|
| **minste** | **author（唯一作者）** | 2026-09-03 02:04 |
| 想做自己 | reader | 2026-09-04 02:37 |
| testuser2008383946 | reader | 2026-09-07 07:25 |
| author1 | reader | 2026-09-07 19:41 |
| reader1 | reader | 2026-09-07 19:41 |

- **密码无法找回**：PBKDF2-SHA256 单向哈希，不存明文。重置命令（已存在）：`python -m app.cli reset-password minste <新密码>`。
- **「用户名被改」的真相**：首页欢迎语显示的名字来自 `account.md` 的 `name` 字段（展示昵称），当前该文件为测试遗留脏数据（`name: 旧用户`、`updated_at: x`、`github.com/old`），并非登录账号被改动。本次将恢复展示名并加固写入逻辑。

## What Changes

- **多用户架构（s1）**：`users` 表扩展资料与偏好列；账号 API 升级为 per-user；作者获得用户管理能力；前端偏好按用户分桶。
- **脏数据修复（s2）**：`account.md` 恢复为默认展示资料「星萤」（与 seed 一致），消除「旧用户」误导。
- **全站重命名（s3）**：「知识花园」→「知识博客」。
- **初始页音乐（s4/s7）**：初始页内置背景音乐播放器——视觉为「转动的星系」（替代黑胶唱片隐喻），右侧歌词面板；后端新增音乐文件服务；个性化面板可配置。
- **主题一致性（s5）**：深浅两主题初始页文字放置与元素集合统一。
- **暗色星系（s6）**：右移、放大、细节增强；滚动推进时初始页背景压暗（暗隐），与博客首页衔接更顺滑。
- **亮色月球（s8）**：月球缩至当前 75%；显式轨道；引力可视化（下方弯曲网格/引力井）；亮色背景增加博客首页风格的浅淡多彩过渡。

**BREAKING**：无对外破坏性变更。`PUT /api/account` 由「仅作者」放宽为「登录用户写自己的资料」，行为向后兼容（作者写作者）。

## Impact

- 受影响 specs：无既有 spec 目录，本变更独立成立。
- 受影响代码：
  - 后端：`server/app/db/database.py`（users 表迁移）、`server/app/auth.py`、`server/app/routers/auth.py`、`server/app/routers/account.py`、`server/app/knowledge/account_service.py`、新增 `server/app/routers/music.py`
  - 前端：`web/src/blog/BlogHero.vue`、`web/src/blog/binaryEarth.ts`、`web/src/components/Ui/SettingsPanel.vue`、`web/src/components/Ui/SettingsBlog.vue`、`web/src/components/widgets/WidgetBox.vue`、`web/src/components/widgets/registry.ts`、`web/src/stores/ui.ts`、`web/src/stores/auth.ts`、`web/index.html`
  - 数据：`C:\Users\adminT\BokeData\account.md`（脏数据修复）
  - 文案：根目录 `index.html`、`server/app/routers/showcase.py`

---

## ADDED Requirements

### Requirement: 多用户资料与设置（s1）

系统 SHALL 为每个注册用户提供独立的账号资料（展示昵称/简介/头像/链接）与偏好设置存储。

#### Scenario: 用户表迁移
- **WHEN** 后端启动执行 `init_db()`（含旧库）
- **THEN** `users` 表增量新增列：`display_name TEXT`、`bio TEXT`、`avatar TEXT`、`avatar_style TEXT DEFAULT 'ring'`、`links TEXT`（JSON）、`settings TEXT`（JSON），旧库自动迁移不丢数据

#### Scenario: 当前用户资料读写
- **WHEN** 登录用户调用 `GET /api/auth/me`
- **THEN** 返回含 `username/role/display_name/profile/settings` 的完整资料；`PUT /api/auth/me/profile` 更新**自己的**资料（非作者也允许）

#### Scenario: 访客与博客前台展示
- **WHEN** 未登录访问 `GET /api/account` 或打开博客首页
- **THEN** 展示名/简介/头像取自**作者（首个 author）** 的资料；作者资料仍持久化于 `account.md`（单一事实源，向后兼容），普通读者资料存于 `users` 表

#### Scenario: 作者用户管理
- **WHEN** 作者打开 设置 → 账号 → 用户管理
- **THEN** 可见全部用户（用户名/角色/注册时间）；可重置任意读者密码、删除任意读者；不可删除自己或其他作者

### Requirement: 初始页背景音乐（s4）

系统 SHALL 在初始页（BlogHero）内置背景音乐播放器，且用户可在个性化设置中配置。

#### Scenario: 音乐源服务
- **WHEN** 后端启动且 `DATA_ROOT/music/` 存在音频文件（mp3/wav/ogg/flac/m4a）
- **THEN** `GET /api/music` 返回曲目清单（文件名 + URL）；音频经静态路由可播放；同名 `.lrc` 文件作为歌词源

#### Scenario: 初始页播放
- **WHEN** 用户进入初始页且个性化中音乐开关为开
- **THEN** 尝试自动播放（受浏览器策略限制失败则显示点击播放提示）；初始页提供播放/暂停与音量控件；滚动进入博客时音乐淡出停止

#### Scenario: 个性化配置
- **WHEN** 用户打开 设置 → 个性化 → 初始页
- **THEN** 可配置：音乐开关、音量、默认曲目（从曲目清单选择）、循环模式；配置按用户持久化（服务端 settings + 浏览器分桶）

### Requirement: 星系转动播放器与歌词（s7）

初始页音乐播放器 SHALL 以「转动的星系」为视觉主体（替代黑胶唱片隐喻），并在右侧区域显示歌词。

#### Scenario: 星系视觉
- **WHEN** 音乐播放中
- **THEN** 深色主题显示转动太阳系粒子群、浅色主题显示转动 01 星系，随播放状态旋转（暂停时减速）；视觉与主题联动

#### Scenario: 歌词显示
- **WHEN** 当前曲目存在同名 `.lrc` 歌词
- **THEN** 播放器右侧区域逐行显示歌词并随播放进度高亮当前行、平滑滚动；无歌词时显示曲目名与占位提示

#### Scenario: 侧栏组件复用
- **WHEN** 作者在个性化组件清单启用「音乐播放器」widget
- **THEN** 博客侧栏渲染同款星系转动 + 右侧歌词布局（复用同一组件）

---

## MODIFIED Requirements

### Requirement: 全站命名（s3）

系统 SHALL 以「知识博客」作为产品命名，全站替换「知识花园」。

#### Scenario: 命名替换
- **WHEN** 全局搜索「知识花园」（排除 `web/dist` 构建产物与 `.trae` 目录）
- **THEN** 以下位置替换为「知识博客」：`web/index.html` 标题、`web/src/blog/BlogHero.vue`（深色 bh-name + 浅色 bh-lmain）、`web/src/components/Ui/SettingsBlog.vue` placeholder、根目录 `index.html`、`server/app/routers/showcase.py` 示例 HTML、`server/devdata/showcase/html/c845a2c7.html`

### Requirement: 账号展示数据修复（s2）

系统 SHALL 保证博客展示名来自可信数据源且不含测试脏数据。

#### Scenario: 脏数据恢复
- **WHEN** 检测到 `account.md` 为测试遗留值（name=「旧用户」/ updated_at=x）
- **THEN** 恢复为 seed 默认资料（name=「星萤」及配套 bio），首页欢迎语随之正常显示

### Requirement: 初始页主题文字一致性（s5）

初始页深浅两主题 SHALL 采用相同的文字结构、位置与元素集合，仅配色不同。

#### Scenario: 元素与布局统一
- **WHEN** 分别查看深色与浅色初始页
- **THEN** 两主题均包含：欢迎徽章、两行标题（欢迎来到 + {名}的知识博客）、打字机文案、简介行、统计行、CTA、操作提示；文字块均位于左侧同一锚点（浅色不再单独沉底），字号层级一致

### Requirement: 暗色星系视觉（s6）

深色初始页太阳系 SHALL 右移、放大并增强细节，滚动时背景平滑暗隐过渡到博客首页。

#### Scenario: 位置与尺寸
- **WHEN** 查看深色初始页
- **THEN** `.bh-sys` 中心从 `left:50%` 右移至约 `left:60%`，尺寸从 `min(72vh,60vw)` 增至约 `min(88vh,74vw)`，文字区避让不重叠

#### Scenario: 细节增强
- **WHEN** 查看深色初始页
- **THEN** 星系新增适度细节：行星渐变纹理/光晕、至少一条小行星带粒子环、太阳辉光分层；不引入杂色

#### Scenario: 背景暗隐衔接
- **WHEN** 用户滚轮推进 hero（p 0→1）
- **THEN** 初始页背景随 p 渐进压暗并向 `--app-bg` 收敛（暗隐），退出过渡与博客首页背景无缝衔接，无跳变色差

### Requirement: 亮色月球与引力可视化（s8）

浅色初始页月球 SHALL 缩小为当前 75%，显示轨道，并以「时空弯曲网格」呈现引力可视化；背景增加浅淡多彩过渡。

#### Scenario: 月球比例
- **WHEN** 绘制浅色月球
- **THEN** 月球半径由 `R * 0.4` 调整为 `R * 0.3`（当前尺寸的 75%），粒子数随面积相应缩减

#### Scenario: 轨道与引力可视化
- **WHEN** 查看浅色初始页星球阶段
- **THEN** 月球轨道线清晰可见（实线/渐变弧线，非仅虚线）；画面下方绘制时空弯曲网格——网格随地球/月球质量产生「引力井」下陷形变，月球沿弯曲网格绕行

#### Scenario: 背景多彩过渡
- **WHEN** 查看浅色初始页背景
- **THEN** 在现有暖纸白底上叠加博客首页同源的浅淡多彩渐变（多色 radial，低饱和低透明度），过渡自然不喧宾夺主

---

## REMOVED Requirements

### Requirement: 音乐 widget 黑胶唱片式占位

**Reason**: registry 中 `music` widget 当前为静态占位（「增量组件示例」文案 + 播放按钮无功能），将被真实的星系转动播放器取代。
**Migration**: 新播放器组件复用 `music` widget id 与启用状态，用户已保存的组件开关配置不受影响。
