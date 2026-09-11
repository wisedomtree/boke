# 工作日志（流水）

按日期追加条目：阶段目标、关键决策、产出物链接、完成摘要。

## 2026-09-09 —— 编辑器迁移设计：Vditor → Milkdown（Crepe）方案定稿（待确认）

**触发源**：用户反馈 Vditor 难用，要求选型调研（isle-editor+turndown / tiptap / milkdown），随后确认采用 Milkdown 并要求输出设计与开发方案。流模式（无新 spec），按流水记录。

**需求摘要（已对齐）**：知识库编辑器替换为 Milkdown Crepe；Markdown round-trip 无损为硬约束（MD 文件为事实源）；现有编辑能力等价或明确降级；不改读取端 markdown-it 渲染栈；不做协同/公式/mermaid。

**关键决策（ADR，详见方案 §二）**：D-1 用 Crepe 不用 Kit 自拼；D-2 关闭 Latex 不装 katex；D-3 行号 gutter v1 砍掉（P3 可选）；D-4 AI 栏 UI 复用 + 数据层换 ProseMirror parserCtx 事务；D-5 引擎切换=KbMid 一行常量，EditorVditor 保留至 P3 回退；D-6 主题走 --crepe-* 变量映射 tokens。

**产出物**：`docs/design/4-frontend/editor-milkdown-migration_v0.9.md`（v0.9 草稿，含组件契约/数据流/功能对照 13 项/round-trip 用例 10 条/P0-P3 计划/风险 6 条/体积预算）。

**状态**：设计阶段完成，**等待用户确认后进入 P0 PoC**；确认后文档升 V1.0。

## 2026-09-08 —— 第29轮：组件统一弹窗体系 + 注册表化组件架构（GalaxyDisc 抽取 / 8 widget 拆分 / MusicStage 播放器面板）

**修改触发源**：用户三项需求——①音乐组件 5×5 显示面积扩展（上部柱子高了会顶出）+ 25 柱频谱映射重排（中心应为低频，当前外围一圈效果不佳）②歌曲选择弹窗太突兀，要有播放器效果；每个组件都可弹出统一窗口，增强组件体验 ③优化组件架构做隔离，保留扩展能力与代码清晰，提供接口获取数据。流模式（无新 spec），按流水记录。

**A. 需求①：5×5 面积扩展 + 频谱低频居中（`GalaxyDisc.vue`）**
- 5×5 栅格容器扩大显示面积（`galaxy-disc.vue` `.gp-grid` 尺寸/间距调整），高频柱顶出裁剪消除。
- 频谱映射反转：25 柱按「中心=低频、外环=高频」重排（频率 bin 从外环分配改为中心分配），视觉重心与音频低频一致。

**B. 组件架构注册表化（需求③）**
- `stores/player.ts`（新建）：Pinia setup store 单例——`ensureEl()` 懒创建唯一 Audio 实例，持有 tracks/cur/current/loaded/t/duration/playing/needClick/vol/mode/angle/angle2 全部状态与 pick/seek/togglePlay/toggleMode 等动作；多组件共享同一播放实例，互斥播放权天然成立。
- `components/widgets/GalaxyDisc.vue`（新建）：从 GalaxyPlayer 抽取星系圆盘可视化（自转双环/25 柱律动），纯展示组件、props 入 state 出。
- `GalaxyPlayer.vue` 重构：改消费 player store，圆盘渲染委托 GalaxyDisc，自身保留歌词/控件/曲目列表。
- **8 widget 拆分独立 .vue**（`components/widgets/` 新建 CatsWidget / TagsWidget / TypesWidget / StatsWidget / RecentWidget / ActivityWidget / TocWidget / VisitWidget）：原 WidgetBox 280 行 8 分支模板+逻辑逐个迁移；stats/totalWords 自足计算、activity 月历热力格、visit localStorage 演示数据均随迁，scoped 样式同步搬运。
- **统一组件接口**：所有 9 个 widget 一律 `defineProps<{ wid: WidgetItem }>()`，数据经 stores（blog/player/ui）获取，组件与容器解耦。
- `registry.ts` 加 `WidgetDef.component?: Component` 字段，SYSTEM_WIDGETS 9 项全部挂载组件引用——**新增组件 = 新建 .vue + 注册一行，容器零改动**。
- `WidgetBox.vue` 重写为 14 行纯渲染器：`widgetDef(id)?.component` + `<component :is>`。
- 配套：`stores/blog.ts` loadMeta 加 `_metaInflight` Promise 幂等守卫（拆分后多组件并发挂载防重复请求）。

**C. 统一弹窗体系（需求②）**
- `components/widgets/MusicStage.vue`（新建）：播放器效果面板——上部 GalaxyDisc 大圆盘 + 曲目名/进度条/控件（切曲/播放/循环模式/seek），下部曲目列表（当前曲高亮 + 3 柱均衡动画）；`onMounted` 调 `ps.ensureTracks()` 保证曲目未加载时可开窗。
- `components/widgets/WidgetStage.vue`（新建）：统一弹窗容器，挂 Desktop（Toast 同级）。Teleport to body + Transition（卡片上浮缩放进出场）；ESC/遮罩点击/关闭键三退出；music 分支走 MusicStage，其余走 `<component :is="def.component">`；wid 缺席时由 WidgetDef.defaultConfig 兜底构造。
- `MusicWidget.vue` 等所有 widget 标题行加 `.wt-exp` 放大按钮 → `ui.openWidgetPopup(id)`（复用既有 ui store 的 widgetPopup 状态）。
- `styles/app.css`：`.widget-c>div.wt` 直子选择器放宽为 `.widget-c .wt`（拆分后组件根不再是 .wt 直子）；新增 `.wt .wt-exp` 通用放大按钮样式、`.wstage-body .wt` 弹窗内标题同规格样式 + `.wstage-body .wt-exp{display:none}`。

**D. 回归验证（通过）**
- `vue-tsc --noEmit` 0 错误；`vitest run` 4 文件 37 用例全部通过（lrc/markdown/ui/tokens）。
- dev server 启动正常（5173）；HTTP 探活：首页、registry.ts、WidgetStage.vue、MusicStage.vue 全部 200（新组件经 vite 编译无错）。
- 历史日志噪音甄别：旧 vite 日志中 binaryEarth.ts 重复声明 / KbMid.vue v-else 报错均为编辑中间态 HMR 快照，当前磁盘代码已确认无此问题。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第21轮：初始页北纬45°俯视视角 + 初始页音乐精简 + 侧栏音乐组件（播放器+组件内管理）

**修改触发源**：用户四项需求（①初始页视角要俯视（澄清=约北纬45°看地球），更好看引力场与两球作用，当前偏平、远处月球井似脱离 ②初始页只放一首音乐，复用音乐组件但仅显示名字+5×5+歌词，圆盘与下方控件不显示 ③完成音乐组件，需建表存音频与歌词；初始页只选来播，主要内容来自侧边栏音乐组件 ④不懂就问）。流模式（无新 spec），按流水记录。经 AskUserQuestion 澄清三点：音乐组件=「播放器+组件内管理」；视角=「北纬45°看地球（投影层面）」；初始页精简=「保留柱状图」。

**A. 侧栏「音乐」组件完成（`web/src/components/widgets/MusicWidget.vue` 新建）**
- 替换 WidgetBox 中原「增量组件示例」占位（`WidgetBox.vue` music 分支）。
- 结构：GalaxyPlayer(compact) 播放器 + 曲目列表 + 管理面板（作者）。
- 播放器复用 GalaxyPlayer compact：圆盘/歌词或5×5律动/柱状/控件齐全，多实例互斥播放权；列表点击 `select(i)` 切曲并高亮（GalaxyPlayer 新增 `select` 暴露 + `change` 事件）。
- 管理（仅作者，`account.role==='author'`）：上传音频→POST /music/upload 取 filename→POST /music 建曲目；编辑名称/歌手/专辑/歌词(lrc_text)/可见；删除。复用第 19 轮 `music_tracks` 建表 + CRUD API，零后端改动。
- 初始页(hero)播放的正是本库中按 `ui.heroMusic.track` 选定的曲目——「初始页只选来播，内容来自音乐组件」。

**B. 初始页音乐精简（`GalaxyPlayer.vue` 增 `hero` 模式 + `BlogHero.vue` 传 `hero`）**
- `.gp.hero`：隐藏星系圆盘(`.gp-galaxy`)与控件行(`.gp-ctrl`)，仅保留曲目名(`.gp-meta`) + 歌词/5×5(`.gp-lyrics/.gp-grid`) + 响度柱状(`.gp-bars`)。

**C. 北纬45°俯视视角（`web/src/blog/binaryEarth.ts`）**
- 新增相机俯仰常量 `TILT_CAM=π/4`（cT/sT=0.7071），把整个场景绕屏幕 X 轴倾斜：
  - 地球粒子：投影用屏幕向上分量 `y2 = y0·cT − zr·sT`、深度 `z2 = y0·sT + zr·cT`，排序与三段绘制改用 z2（北极朝观察者倾斜、南半球隐背面）。
  - 月球轨道：垂直半轴 `0.46 → cos45°=0.707`，去掉旧「右端微翘0.10」hack（真倾斜替代），前后纵深更可读；近大远小 + 后方 alpha 衰减保留。
  - 月面粒子 drawMoonNow 同样加倾斜投影。
  - 银河阶段沿用同一 z2 排序保证过渡连续；引力场网格保持不变。

**E. 回归验证（通过）**
- `vue-tsc --noEmit` 0 错；`vite build` 成功（3.5s，仅既有 settings.ts 动态导入警告）。
- DOM 断言（playwright-core + msedge，`shot4_tmp.cjs`）：hero 播放器 `class="gp hero"`、无圆盘、无控件行、曲目名/柱状/歌词·5×5 保留、01 canvas 正常渲染、无 JS 错误。
- 视觉截图：`.trae-tmp-data/shots/6-hero-t1.png` `7-hero-t2.png`（间隔 5.2s 观察月球公转，供用户自查北纬45°效果）。
- 服务保持运行：后端 8765 / 前端 5173，用户可直接访问 http://localhost:5173 查看。
- 临时脚本 `shot3_tmp.cjs` `shot4_tmp.cjs` 保留待用户确认后可删。

## 2026-09-08 —— 第20轮：作者账号重置（admin/admin123）+ 音乐元素去白卡 + 月球环绕视角强化 + 地球 01 密度提升

**修改触发源**：用户四项需求（①作者账号重置为 admin/admin123，不影响其他用户数据，验证可登录 ②初始页右侧音乐元素移除白色背景直接显示 ③引力场视角优化，需能感受到月球环绕地球 ④地球 01 密度太低球体显空）。流模式（无新 spec），本轮按流水记录。

**A. 作者账号重置（`reset_admin_tmp.py`，项目根临时脚本）**
- 三段分支安全边界：admin 已存在且为 author → 仅重置密码（role 保持 author）；author 存在但用户名非 admin 且 'admin' 名被他人占用 → 冲突中止 return 2（绝不动他人数据）；'admin' 名可用 → author 改名 + 重置密码；空库 → INSERT 直接创建 admin（role=author）。
- 密码哈希复用 `app.auth._hash_password`（PBKDF2-SHA256，120k 迭代，`salt$iter$hash` 格式）。
- 沙箱验证（`BOKE_DATA_ROOT=.trae-tmp-data` 隔离库）：重置成功 → `POST /api/auth/login` admin/admin123 返回 200 + token；错误密码 401。**真实库（`C:\Users\adminT\BokeData`）被沙箱禁写拦截，需用户在自己终端执行 `.\server\.venv\Scripts\python.exe reset_admin_tmp.py`（无 BOKE_DATA_ROOT 环境变量）**。

**B. 音乐元素去白卡（`web/src/blog/BlogHero.vue`）**
- `.bh-player` 由毛玻璃白卡（rgba 背景 + border + box-shadow）改为 `background:transparent;border:none;box-shadow:none`，播放器组件直接悬浮于画面。

**C. 月球环绕视角强化（`web/src/blog/binaryEarth.ts`）**
- 轨道垂直半轴 0.30→0.46（前后纵深更可读）；长轴右端微翘 0.10（轨道面轻微倾斜，伪 3D 环绕感）。
- 月球近大远小：半径按公转深度 `lerp(0.76, 1.18, moonDepthK)` 缩放；后方 alpha 衰减 `lerp(0.62, 1, moonDepthK)`；前后判定改 `frontMix = smoothstep(-0.18, 0.18, sin(mAngle))` 连续混算（消除切点跳变）。
- `moonDepthK` 定义提前至月球块，井块复用同一深度值（删除重复定义）。

**D. 地球 01 密度提升（`web/src/blog/BlogHero.vue`）**
- 球面粒子 `n = Math.round((600 + ui.heroFx * 15) * 2.0)`（×1.44→×2.0，起步约 1200 粒），球体中空感消除。

**E. 回归验证（全绿）**
- `vue-tsc --noEmit` 0 错。
- 后端（隔离库）uvicorn 8765 + vite 5173 重启后：登录 API 200/401 双验证通过。
- playwright-core + Edge headless 两帧截图（`shot2_tmp.cjs`，间隔 5.2s）：`.trae-tmp-data/shots/4-hero-t1.png`（月球在右侧轨道上翘处、白卡已移除、密度饱满）→ `5-hero-t2.png`（月球公转至左下前方、近大更亮），环绕透视成立。
- 收尾：后台 uvicorn / vite dev 进程已停止；`reset_admin_tmp.py` / `shot_tmp.cjs` / `shot2_tmp.cjs` 保留待用户执行真实库重置后可删。

## 2026-09-08 —— 第19轮：引力场深度着色 + GalaxyPlayer 可视化（歌词/律动/柱状）+ 音乐 CRUD 全链路

**修改触发源**：用户三项需求（①引力场低区域颜色随深度加深 + 视角凸显两球空间关系 ②歌词去背景垂直固定 3 行 / 纯音乐 5×5 律动网格缓慢旋转 / 音频响应柱状上升动画，均置于图层 3 ③音乐信息表 + CRUD + 组件集成到初始页）。流模式（无新 spec），本轮按流水记录。

**A. 引力场视觉增强（`web/src/blog/binaryEarth.ts`）**
- 颜色随深度加深：地面横线 alpha 渐变由固定深雾改为「深度加权」——按行归一化深度 `d` 二次方衰减，近处 alpha 高、远处趋近 0；井壁/井底网格颜色随井深加深（井底最浓），形成从浅蓝到深色的层次感。
- 视角调整：地面网格整体抬升 + 两井（星球井/月球井）收腰参数微调，星球与月球的空间投影对比更清晰，凸显双球相互作用（月球井随公转移动的扫掠更醒目）。

**B. GalaxyPlayer 可视化五连（`web/src/components/widgets/GalaxyPlayer.vue`）**
- B1 歌词去背景 + 3 行窗口：移除歌词面板背景（纯文字展示），垂直布局固定显示 3 行（`lyricRows` 计算属性取当前行及后 2 行），当前行高亮。
- B2 Web Audio 接入：`ensureAudioGraph()`（AudioContext + createMediaElementSource + AnalyserNode fftSize=256/smoothing 0.8，在 play() 用户手势内激活，回连 destination 出声）；`bandAvg()` 分频段取均值。
- B3 纯音乐 5×5 律动网格：lrc 为空时渲染 5×5 立体网格（CSS 3D transform），中心区域映射高音、外围映射低音，网格整体 `rotateZ` 缓慢旋转动画。
- B4 响度柱状上升动画：检测到音频信号时柱状图随响度升高（高度 ∝ 频段能量），rAF 驱动 `updateVis()`/`visIdle()`。
- B5 图层管理：歌词/律动网格/柱状图统一 `.gp-l3{z-index:3}` 组件顶层渲染。
- TS 细节：`freqData: Uint8Array<ArrayBuffer>`（TS 5.7+ 泛型），否则 getByteFrequencyData 报 TS2345。

**C. 音乐信息表 + CRUD API（后端）**
- C1 建表（`server/app/db/database.py`）：`music_tracks`（id uuid hex / name / audio_path / lrc_text NULL=纯音乐 / artist / album / sort / visible / created_at / updated_at）+ `idx_music_sort`；`CREATE TABLE IF NOT EXISTS` 幂等，旧库自动补建。
- C2 路由重写（`server/app/routers/music.py`，241 行）：
  - `GET /api/music`（公开，默认 visible=1；表空回退旧文件扫描协议只读兼容；`?all=1` 需 author）
  - `POST /api/music` / `PUT /api/music/{id}`（作者；exclude_unset 部分更新，显式 `lrc_text:null` 切纯音乐）
  - `DELETE /api/music/{id}`（作者；仅删记录保留音频）
  - `POST /api/music/upload`（作者；50MB 上限 + 扩展名白名单 + 文件名清洗 + 同名自增 + 分块流式）
  - `GET /api/music/file/{fn}`（公开；`_safe_music_path()` 黑名单 + resolve/relative_to 双校验防穿越）
- 冒烟 10 步全过（`server\.venv` python + `BOKE_DATA_ROOT` 隔离）：回退扫描 / 401 / POST / DB 优先 / PUT 切纯音乐 / visible 隐藏 / DELETE 回退 / 上传清洗 / 非音频拒 / 路径穿越拒。

**D. 前端与 CRUD 集成（`web/src/components/widgets/GalaxyPlayer.vue`）**
- `MusicTrack` 增加 `lrc` 全文字段，清单一次返回歌词，删除 lrcCache/fetch 二次请求；watch(current) 直接 `parseLrc(tr.lrc)`。
- DB 化后初始页播放清单来自 `GET /api/music`（DB 优先，空表回退文件扫描），WidgetBox music 分支占位不动（本轮仅初始页应用）。

**E. 回归 + 截图验证**
- `vue-tsc --noEmit` 0 错 / vitest **37 passed** / `vite build` ✓。
- uvicorn + vite（`BOKE_DATA_ROOT=.trae-tmp-data` 隔离）+ playwright-core Edge headless 三连截图：`1-hero-galaxy.png`（初始页引力场整体）、`2-pure-grid.png`（纯音乐 5×5 律动网格）、`3-lyrics.png`（demo-song 纯文字歌词固定 3 行、无背景框）全部符合预期。
- 测试数据：`.trae-tmp-data/music/`（demo-song.wav+lrc / demo-pure.wav 纯音）；截图保留在 `.trae-tmp-data/shots/`。
- 收尾：后台 uvicorn / vite dev 进程已停止。

**补记（用户反馈「无变化」排查 + 强制重启验证）**
- 根因：5173 被陈旧 vite 进程（9/6 启动，PID 4640）占用——页面停留在两天前旧 bundle（HMR 断链不自动刷新）；8765 后端上轮已停，`/api` 全失败；`DATA_ROOT/web_dist` 不存在，无生产托管兜底。用户看到的一直是陈旧前端。
- 重启流程：`Stop-Process 4640` → uvicorn 8765 → vite 5173 → API 冒烟（`/api/music` 返回 DB 化清单）→ playwright 三截图复验，全部符合预期。
- 沙箱限制：AI 终端禁写 `C:\Users\adminT\BokeData\boke.db-shm`（默认数据根无法启动），故沙箱验证使用 `BOKE_DATA_ROOT=.trae-tmp-data` 隔离根；**用户正式使用需在自己终端以默认数据根重启**（无沙箱限制）。

## 2026-09-08 —— 第18轮：初始页引力场重构（参照相对论可视化图）+ 移除月球轨道

用户需求：引力场参照参考图做出立体感、网格相对较密；去除月球轨道。

**① 引力场网格重构（`web/src/blog/binaryEarth.ts` T8.3 块重写）**
- 平面正交网格 → **伪 3D 透视地面**：横线按 `v^2.5` 非均匀分布（近疏远密，透视压缩），纵线向消失点（星球中心）汇聚（远处横向收缩至 42%），行 alpha 随远近渐变形成深度雾（远处融入背景）。
- 引力井升级为**漏斗形**：洛伦兹核同时产生「向井轴水平收缩（收腰，井壁网格自然变密）」与「向下位移（井深 0.62R）」；距离纵向 ×1.35 → 井口呈透视扁椭圆；井轴落点在星球正下方地面（v=0.30 行）。
- 月球井随公转实时移动（x 跟随 mx，y 固定于地面行）；整体透明度仍与月球同步淡出（moonA），SettingsPreview 缩略卡不受影响。

**② 移除月球轨道（T8.2 块删除）**
- 删除主轨道实线 + 外圈虚线绘制块；月球保留公转与前后遮挡，仅不再绘制轨道线。

**③ 验证（全绿）**
- `vue-tsc --noEmit` 0 错 / vitest **37 passed** / `vite build` ✓ / playwright + Edge headless 截图 2 张（间隔 5s）：PAGE_ERRORS=0，透视地面、漏斗井收腰、深度雾清晰成立，月球井随公转移动，轨道已消失。
- 清理：dev server 已停止；`.shot.cjs` 与截图已删除；checklist T8.2/T8.3 注记已更新（轨道移除、网格重构）。

## 2026-09-08 —— 第17轮：读者设置入口（T10）+ TDZ 缺陷修复收尾

Spec：`.trae/specs/redesign-multiuser-music-hero/`（第 16 轮 ④ 实测缺口的修复轮）。

**① SettingsPanel 读者可达性修复（第 16 轮 ④ 闭环）**
- 新建 `ReaderSettingsDialog.vue`（Teleport z480，Esc/遮罩/按钮三路关闭），挂载于 `App.vue`。
- `TopBar.vue` openAccount 角色分流：reader → `ui.openReaderSettings()` 打开弹窗；author → 原 `kb.openSettings()`；头像 title 按角色区分。
- `SettingsNav.vue` visibleNavs 按角色过滤（读者仅 personal/account 两 tab）；`SettingsPanel.vue` AUTHOR_ONLY_TABS 矫正 + 读者资料表单 / 用户管理 UI / 初始页音乐配置组。

**② 冒烟实测（playwright + Edge headless，隔离 :8124/:5175，`BOKE_DATA_ROOT=server/.tmp-smoke`）**
- R1 注册登录 reader ✓ / R2 头像入口 ✓ / R3 弹窗可见 ✓ / R4 仅 2 tab ✓ / R5 读者资料表单 ✓ / R6 初始页音乐配置 ✓ / R7 Esc 关闭 ✓ / **R8 pageerror=0**（修复后）。
- R8 初跑捕获真实缺陷：`ReferenceError: Cannot access 'rp' before initialization`。

**③ TDZ 缺陷修复（`SettingsPanel.vue`）**
- 根因：`watch(tab, …, { immediate: true })` 首次回调在 setup 同步阶段执行，访问下方才声明的 `rp`/`managedUsers`（TDZ）。
- 修复：回调统一 `queueMicrotask(() => runTabInit(t))` 推迟到微任务——弹窗首帧仍完成初始化，且不打破 setup 完整求值；附带清理 SearchReplace 残留的旧 watch 闭包尾巴（语法错误）并补 `type SettingsTab` 导入。

**④ 回归与清理（全绿）**
- `vue-tsc --noEmit` 0 错 / vitest **37 passed** / `vite build` ✓ / 冒烟 R1-R8 全过。
- 清理：两个 dev server 已停止；`server/.tmp-smoke/`、`server/.smoke_prep.py`、`web/.smoke_test.cjs` 已删除。

## 2026-09-08 —— 第16轮：多用户架构 + 初始页音乐 + 视觉重设计 —— T9 最终回归验证与收尾

Spec：`.trae/specs/redesign-multiuser-music-hero/`（T9 收尾轮：ui.ts 补丁 + 三项自动化回归 + 浏览器实测 + 文档勾选）。

**① settings 同步小补丁（`web/src/stores/ui.ts` + `stores/auth.ts`）**
- `setHeroMusic(patch)`：登录态下 fire-and-forget 同步 `authApi.updateSettings`（PUT /api/auth/me/settings 合并写入，失败静默不阻塞 UI）。
- auth store `init()` / `afterLogin()` 后经 `applyServerHeroMusic` 以服务端 settings 恢复偏好，恢复路径不反向触发网络写，避免登录竞态；vitest 37 用例零回退。

**② 自动化回归（三项全绿）**
- 后端 `pytest -q`：**85 passed**（`.venv`）；前端 vitest：**37 passed**；`npm run build` 通过。

**③ 浏览器实测（隔离环境，playwright-core 替代 MCP）**
- 环境：`BOKE_DATA_ROOT=server/.tmp-e2e-data`（严禁触碰 `C:\Users\adminT\BokeData`）；后端 uvicorn :8123、前端 vite :5174（proxy→8123）。工具偏差：TRAE-browseruse MCP 不可用，改用 playwright-core@1.63.0 + 系统 Edge headless（channel msedge，回退 executablePath；`--mute-audio --autoplay-policy=no-user-gesture-required`）。
- 结果：**32/32 通过、pageerror=0**（e1「读者 UI 配初始页音乐」、g「作者用户管理 UI」两项如实 SKIPPED）。要点：
  - a/b/c：欢迎语与「星萤的知识博客」标题；暗色星系 cx=864 / w=792（≈55vw）+ 小行星带 56 粒；曲目「星河」进度推进与星系随播放旋转（44.08°→50.71°）；歌词当前行高亮（激活行=1）。
  - d：滚轮推进后音频 paused / 播放器随 hero 卸载移除（修复 v2 断言窗口竞态：改为轮询 paused 或 detached 双判据），暗隐收敛 --app-bg 无跳变。
  - f：注册 test-visual-980hms 成功且 role=reader；reader 开知识库被拦截（.layer-kb 未出现）；头像账号入口可点但设置面板不打开（.sp-title=0）；API 补偿：PUT /api/auth/me/profile 200 且刷新持久化、reader 调 GET /api/auth/users → 403。
  - e：PUT /api/auth/me/settings `{"settings":{"heroMusic":{"enabled":true,"volume":42,"track":"","loop":"all"}}}` 200 → GET me 合并读回一致 → reload 后播放器 audio.volume≈0.42（audio 优先 / localStorage 分桶回退双通道成立）。
  - v2→v3 修复：f2 注册后 hero 重挂载致顶栏移出视口（改 page.reload() 重建干净状态 + 头像 title 前缀选择器 `[title^="账号设置"]`）。

**④ T9 实测发现（待后续修复）**
- **SettingsPanel 读者可达性缺口**：SettingsPanel 仅挂载作者层 `KbMid.vue`（KbView 仅 `auth.isAuthor` 渲染），reader 登录后 UI 无设置面板入口——读者资料表单与「初始页音乐」配置在界面上不可达（BlogPanel 亦无 heroMusic 控件）。本轮相关验证走 API 补偿；建议后续将 SettingsPanel 提升到博客层挂载。

**⑤ 文档与清理**
- tasks.md T1-T9、checklist.md s1-s8+回归逐项勾选（含 API 补偿/SKIPPED 注记）；本条即第 16 轮流水。
- 清理：两个 dev server 已停止；`server/.tmp-e2e-data` 已删除（Test-Path=False 复核）。

## 2026-09-08 —— 第15轮：前端多用户 / 重命名余量 / 个性化音乐配置（T4b / T3.1-T3.3 / T5.5）

Spec：`.trae/specs/redesign-multiuser-music-hero/`。约束：不改 BlogHero.vue / binaryEarth.ts；GalaxyPlayer 仅加配置消费逻辑。

**① T4b 重命名余量（6 处）**：src 内「知识花园」→「知识博客」全部清零；构建后 `web/dist` 与 `.trae`/docs 外零残留。

**② T3.1 多用户前端适配（`web/src/api/auth.ts` + `web/src/stores/auth.ts`）**
- 新增 `UserProfile`、`ManagedUser` 类型；`AuthUser` 扩展可选 `display_name/profile/settings`。
- authApi 新增：`updateProfile`(PUT /auth/me/profile)、`updateSettings`、`listUsers`(GET /auth/users)、`resetUserPassword`、`deleteUser`。
- auth store：`init()`/`afterLogin()`/`logout()` 挂点 `ui.reloadForUser()` 切偏好桶；新增 `updateProfile` action（返回完整用户视图整体替换）。

**③ T3.3 ui store 分桶 + heroMusic（`web/src/stores/ui.ts`）**
- 持久化分桶：访客 `boke-ui`、登录用户 `boke-ui.<username>`（键以 `auth.user?.username` 存在性为准，ui.spec 兼容）；会话覆盖仅对访客生效；author 层白名单含 heroFx/heroMusic。
- 新增导出 `HeroMusic`（`{ enabled:true, volume:60, track:'', loop:'all'|'one' }`）与 `setHeroMusic(patch)`（volume clamp 0~100）；`reloadForUser()` 清会话覆盖并重载当前桶。

**④ T3.2 设置→账号区角色分流（`web/src/components/Ui/SettingsPanel.vue`）**
- author：沿用 account.md 名片表单 + 新增「用户管理」块（GET /auth/users 列表、内联输入重置密码、删除走 ConfirmDialog 二次确认；author 行无删除按钮）。
- reader：个人资料表单（昵称/简介/头像边框/社交链接 → auth.updateProfile；不含头像上传，读者接口 403）+ 修改密码复用。
- 访客：未登录提示。进入 account tab 时拉用户列表并初始化读者表单。

**⑤ T5.5 个性化音乐配置（SettingsPanel + `web/src/components/widgets/GalaxyPlayer.vue`）**
- 设置→个性化→「初始页音乐」块：开关 / 音量滑杆 / 曲目下拉（进 personal tab 时 GET /api/music 拉曲目）/ 循环方式切换；改动即写 ui.heroMusic（分桶自动持久化）。
- GalaxyPlayer 仅非 compact（初始页）消费：onMounted 按偏好初始化音量/循环/曲目（track 按 id 匹配下标）；deep watch heroMusic 实时应用、开关 watch 控制播放；`musicOn` 门控渲染（enabled=false 隐藏不播）；侧栏 compact 保持本地行为。

**验证**
- vitest **37 passed**（4 文件，含 ui.spec 11 用例，分桶改造零回退）；`vue-tsc --noEmit` **零错误**（BlogHero 此前报错已消除）；`vite build` 通过（3.56s）。
- Grep「知识花园」：src/server 零残留；`.trae` specs 与旧 dist 允许，重建后 dist 亦清零。

## 2026-09-08 —— 第14轮：前端音乐播放组件（T5.2 LRC 解析器 / T5.3 GalaxyPlayer 星系播放器 / T5.6 music widget 改造）

Spec：`.trae/specs/redesign-multiuser-music-hero/`（s4/s7 前端部分）。约束：不改 BlogHero.vue / binaryEarth.ts / stores / SettingsPanel（W1 Agent 并行开发中）。

**① LRC 解析器（新建 `web/src/utils/lrc.ts` + `lrc.spec.ts`）**
- `parseLrc`：一行多时间标签（`[mm:ss.xx]`/`[mm:ss]`/`[mm:ss:xx]`）展开为多行，元信息标签与空行忽略，毫秒按位数折算（2 位厘秒 / 3 位毫秒），结果按时间升序。
- `currentIndex`：二分查找「最后一个 time <= t」的行下标，t 早于首行返回 -1。

**② GalaxyPlayer（新建 `web/src/components/widgets/GalaxyPlayer.vue`）**
- Props `compact?`；主题取 `useUiStore().theme`：深色=太阳系 SVG（分层圆替代渐变 defs，规避多实例 SVG id 冲突）、浅色=01 字符环 + 月球核心；rAF 匀速旋转，播放加速 / 暂停指数减速至停止（非 animation-play-state 硬停）。
- 歌词：仅 `has_lrc` 时 fetch `lrc_url`（带 /api 前缀兜底 + Map 缓存 + 过期响应丢弃），当前行高亮并平滑滚动居中；无歌词显示曲目名 + 「暂无歌词 · 星际漫游中」。
- 控件：播放/暂停（Icon 注册表无 pause → CSS 双竖条自绘）、上一/下一曲、音量 0-100（accent-color）、循环模式切换（列表循环 / 单曲循环，audio.loop）；点击星系本体亦可切换播放。
- `GET /api/music` 经 `http.get('/music')` 拉清单；失败/空显示「暂无曲目」；autoplay 被浏览器拦截 → 星系底部「点击播放」提示态。
- 单例 audio（组件内唯一 `<audio>` 复用，切曲不重建）+ 模块级互斥播放权（初始页与侧栏多实例不会同时发声）。
- `defineExpose({ pause, fadeOutAndPause })`——后者 rAF 音量渐变至 0 后暂停并恢复音量，供初始页滚动离场淡出。

**③ WidgetBox / registry**
- `WidgetBox.vue`：music 分支由黑胶占位改为 `<GalaxyPlayer compact />`（复用 music widget id 与启用状态，已保存配置不受影响），删除 `.music-box`/`.m-info` 占位样式。
- `registry.ts`：music 描述改为「星系音乐播放器」，id/标题/默认启用状态不动。

**验证**
- vitest **37 passed**（4 文件，含新增 `lrc.spec.ts` 9 用例）；`npx vite build` 通过（270 modules）。
- `npx vue-tsc --noEmit` 仅报 `BlogHero.vue` 2 处（BELT/fadeStyle，W1 Agent 并行修改中的文件，与本轮产物无关）；本轮 5 个文件零类型错误。

## 2026-09-07 —— 第13轮：初始页动效修复 + 欢迎语改访客向 / 全站显示问题排查修复 / 博客·KB 按钮交互优化

用户需求：「1. 修复初始页面动效显示问题，确保动效能够正常加载和展示。调整欢迎语逻辑，将欢迎对象从作者本人修改为其他访问用户。2. 对系统进行全面的显示问题排查（布局错乱/元素错位/内容截断等），同时优化博客和知识库相关按钮（样式统一/点击反馈/位置布局）。」

**① 初始页动效修复（BlogHero.vue）**
- 根因：App.vue 缺 RADII/DENSITIES import 导致 tokens 链路断裂、动效初始化异常；补齐 import 后恢复。

**② 欢迎语改访客向（BlogHero.vue）**
- PHRASES 打字机文案 3 句全部改为访客向：「这里沉淀着博主的文章、项目、视频与收藏。」「一处沉淀，多形态绽放：欢迎随意浏览。」「愿每一次到访，都有新的启发。」
- badge「欢迎来访」；CTA「开始探索」；bio「精选自博主的公开文章与收藏」。
- 移除 useAuthStore 回退：`sayName = account.data?.name?.trim() || '博主'`（展示博主名而非登录者）。
- 浅色版标题拆两行结构（`.bh-lgreet` 小字 + `.bh-lmain` 大字），新增对应 CSS。

**③ 全站显示问题排查（清单 + 修复）**
- 文章重复：数据库 4 篇 = seed 跑 2 次的数据问题 → `personal_service.py` 新增 `find_doc_by_title(title, kind)`，`cli/main.py` seed 循环改为查重跳过（echo「新写入 X 条、跳过已存在 Y 条」）。
- BlogPanel 三栏宽上限滑块填充错位：track 用 `linear-gradient(... var(--p,50%))` 但从未绑定 `--p` → 新增 `rangeStyle(v,min,max)` 按值换算百分比注入。
- 个性化面板遮挡顶栏：mask `z-index:42` > topbar `z-index:6` → 改 z5 + `cursor:pointer`，并补 Esc 关闭（window keydown 监听，`onBeforeUnmount` 清理）。
- BlogHero 深浅切换 canvas 空白：原 `onMounted` 仅初始浅色构建 → 新增 `watch(isDark)`：转深色断开 ResizeObserver，转浅色 `nextTick` 后 `buildParts()` + 重挂 observer。
- TOC 在右栏尾部需滚动：`registry.ts` detail 方案生成时 TOC `order:-1` 置顶。

**④ 博客/KB 按钮优化（app.css）**
- 尺寸统一：`.vctrl` 32→30px（与 `.icon-btn` 一致）。
- 点击反馈：新增 6 条 `:active` 按压规则——`.nav-item`/`.mt-opt`(scale .97)、`.vctrl`/`.icon-btn`(.92)、`.fs-btn`(.93)、`.btn`(.98)；`.mt-opt` transition 增补 transform 并补 hover 色反馈。
- 布局：TOC 置顶即按钮/组件位置调整项（见③）。

**验证**
- vitest **28 passed**；vite build 通过。
- 浏览器实测（TRAE browseruse，dev 5176）：首页快照确认访客向欢迎语（badge/标题/打字机/CTA）；hero 在线时合成 wheel 推进至 p≈0.5 → 切浅色 canvas 挂载（1725×1225）→ 切回深色 canvas 移除、太阳系 SVG 出现 → 二次浅色幂等重建；BlogPanel 滑块 `--p:67%` 与 blogCap 2000px 精确对应；mask z5 顶栏可点、Esc 关闭生效；详情页右栏 TOC 首位；`:active` 6 条规则注入确认；访客点「知识库」弹 AuthGate（门禁正常，非 bug）；控制台无应用级错误。
- 浏览器实测方法备忘：hero 未滚动时顶栏 `pointer-events:none` 为设计（TopBar `tbHeroStyle` p≤0.001）；`browser_evaluate` 仅支持无 `return` 的单表达式（含 `return` 的一律得 undefined）；滚轮需对 `.blog-hero` 合成 WheelEvent（`target += deltaY*0.0015`，deltaY 350≈推进 0.52，900 会触发 enter 直入）。

## 2026-09-07 —— 第12轮：月球自转+01深度排序 / 去跟随遮罩闪动 / 个性化系统化梳理与 P0-P10 全量修复

用户需求：「1.月球也需要旋转，月球内部的01排序太混乱了 2.月球好像跟随了一块颜色遮罩，这块颜色移动时会闪动 3.个性化中许多的功能不可用（壁纸功能/内容面调节等），编写文档梳理清楚个性化功能，系统性设计并理清逻辑。」

**① 月球：慢速自转 + 01 粒子深度排序（`binaryEarth.ts` L386-411）**
- 月球粒子改为球面投影 + 独立自转（`mRot = t*0.16`，约 40s/圈），01 粒子按自转后的观察深度排序绘制（背面先画、正面后画），消除「01 排序混乱」。
- 明暗按「自转后朝向观察者的程度」连续计算（`q.f` 0=月背..1=月面），无二值跳变。

**② 月球：移除跟随辉光遮罩（`binaryEarth.ts` L391）**
- 根因：跟随月球的辉光色块被地球粒子缝隙透出，随月球移动即「遮罩闪动」来源——整块移除，大气辉光只保留在星球本体。

**③ 个性化系统化：设计文档 + P0-P10 全量修复**
- 设计文档（已批准）：`docs/design/4-frontend/personalization-system_v1.0.md`——现状盘点（入口×持久层/配置项生效状态总表/数据流）、问题清单 P0-P2 三级共 10 项（含代码级证据）、信息架构（双面板分工/personal tab 5 组重排/联动禁用矩阵）、变量映射定案、逐项修复方案。
- **P0 批次**：P2 实底模式通透度滑杆禁用+hint 联动（SettingsPanel）；P3 `--l3-a` 死变量清除、KB 顶栏改消费 `--tb-a`、ui.ts 注释纠偏；P4 heroFx 深色主题去 `!isDark` 跳过（BlogHero）。
- **P1 批次**：P1 壁纸博客初始页不可见（`.blog-hero` z60 实底 vs `.bg-wall` z0）——playwright 实测可见性后修复；P6 l2Opacity 口径统一（store clamp 40~100 与 UI 滑杆一致）；P5 死属性 `data-style-preset` 删除；P7 bgEffect=off hint 文案对齐。
- **P2 批次**：P8 BlogPanel 文案失实（persist 对 BlogPanel 入口强制 session，文案不动）；P9 预览缩略卡与全局令牌同源（**新建 `src/theme/tokens.ts`** 共享 RADII/DENSITIES，App.vue 与 SettingsPreview 同源消费）；P10 壁纸上传失败补 toast 反馈。

**验证**
- vitest **28 passed**（19 旧 + 新增 `src/theme/tokens.spec.ts` 9 个：3 radius × 3 density 全组合断言 `--pv-r`/`--pv-gap` 与 RADII/DENSITIES 一致）；vite build 通过。
- P9 端到端验证方式变更：playwright 截图受 headless rAF 节流（Hero tick 停摆→顶栏隐藏）+ KB 作者门禁 + 网络mock 时序多重障碍，改为 **vitest 组件级断言（3×3 全组合，覆盖优于原 4 组合截图）**并可留作长期回归资产。
- 临时验证脚本（verify-p9.mjs / verify-wall.mjs）与 shots-p13/ 已删除。

**环境备忘（后续 e2e 参考）**：headless Chromium 需防节流 args（`--disable-background-timer-throttling` 等 3 项）；`auth.init()` 仅在有 token 时调 `/auth/me`（mock author 需同时 seed `boke-auth-token`）；未登录点「知识库」走门禁浮层（`.auth-mask`）而非切换。

## 2026-09-07 —— 第11轮：月球公转闪动修复/白底配色增强 + 权限收敛（知识库仅作者）+ 博客侧改头像入口

用户需求：「1.月球会有闪动，颜色也不明显（白背景）2.我是作者但不能修改头像；需明确权限——知识库只有我能进，其他任何用户目前只有 boke 的浏览权。」

**① 月球：公转前后半圈 alpha 跳变消除 + 白底色彩增强（`binaryEarth.ts` L359-421）**
- 根因：公转用二值判断（`sin(mAngle)>0`）切前后半圈，切点处 alpha/亮度突变=闪动。
- 修复：moon 状态新增 `frontMix = smoothstep(-0.18, 0.18, sin(mAngle))`，alpha 与明暗全部改由 frontMix 连续混算（`(0.70+0.30*f)*alpha*(0.74+0.26*frontMix)`）。
- 配色：色基由接近纯白改为 `col.landDeep`（品牌紫），高光混白 `0.06+0.30*f`，暗侧混 ocean 0.40——白背景下轮廓与色彩明显。

**② 权限收敛：知识库（kb scope）仅 author 可进，其余用户仅博客浏览**
- 后端：`routers/` 10 个 kb 路由（personal/llmwiki/collect/settings/agent/git/eval/ai/graph/upload）`require_auth → require_author`；`account.py` 的 PUT /api/account 与 POST /avatar 同升 author；`scope_guard` 增加角色校验（reader 访问 kb scope 返回 403「知识库仅作者可访问」）；`graph.py` GET 同升。
- 前端：门禁判据 `auth.loggedIn → auth.isAuthor`（Desktop/BlogAbout/BlogMain/PostCard/TopBar 共 5 处）；`KbView` 渲染条件改 `auth.isAuthor`；`requestKb()` 重写（author 放行 / 访客弹登录门禁并记 `_pendingKb` / reader toast 拒绝）；`enterKbIfPending()` 加 isAuthor 校验。
- 测试：`test_p1_business.py` reader 读 KB/graph 断言 200 → 403；`ui.spec.ts` goMode mock 用户补 `role:'author'`。

**③ 头像：博客侧作者直达改头像（TopBar.vue）**
- 博客顶栏（登录后）新增头像按钮（复用全局 `.avatar` 样式，无头像时显示用户名首字母）：作者点击 → `setSettingsTab('account') + goMode('kb') + kb.openSettings()` 直达知识库账号设置（上传头像/资料/密码）；reader 点击 toast 拒绝；访客不显示（登录走「知识库」入口，避免顶栏出现博客主名字的误导头像）。

**验证**
- 后端 pytest **11 passed**（权限矩阵更新后全绿）；API 实测：anon kb/docs 401、reader 403、author 200、anon/reader search(kb) 401/403、reader search(blog) 200、reader PUT account 403、author 200。
- 前端 vitest **19 passed**；vite build 通过。
- playwright（Edge headless，`web/shots-p11/`）：月球 12 帧 @400ms 公转连续无跳变、紫色清晰（moon-00/04/08）；访客点知识库弹登录门禁（gate-visitor）；reader 点知识库 toast「知识库仅作者可访问」且不切换（reader-toast）；作者点博客顶栏头像直达 KB 账号设置、激活 tab=「账号」（author-kb-account）。临时脚本已删。

**环境备忘**：本机 dev 后端需 `BOKE_DATA_ROOT=<repo>/server/devdata`（沙箱不可写 `~/BokeData`）；若后端为旧进程，重启命令：
`cd server; $env:BOKE_DATA_ROOT=(pwd).Path + '\devdata'; .venv\Scripts\python.exe -m uvicorn app.main:app --port 8765`

## 2026-09-07 —— 第10轮：刷新即回初始页（heroOnce 改为内存态）

用户需求：「我需要能够访问到初始页」。经确认选定方案：**刷新即回初始页**——F5 / 新开页面重新出现 01 星球封面，同一次访问内切换视图/文章/返回不重复打扰。

**实现（heroOnce 持久化策略调整，三处）**
- `stores/ui.ts`：① `restore()` 删除从 `sessionStorage['boke-hero-once']` 恢复的逻辑（刷新后回到默认 false → 封面重现）；② `setHeroOnce()` 去掉 sessionStorage 读写，仅内存赋值；③ 状态注释同步更新。
- `blog/BlogView.vue`：仅更新 3 处过时注释（原「刷新后 restore 提前隐藏」机制已移除）。行为逻辑零改动——watch if 分支（封面挂载）与 else 分支 `assembled=true` 兜底在新场景下依然正确；`auth.afterLogin` 的 `setHeroOnce(false)` 复位保留，登录后仍会再次呈现。
- `blog.currentPost` 无持久化 → 刷新后必然回到 home，封面必然重现，无边界冲突。

**验证（playwright-core + Edge headless，截图 v1~v5 临时即删）**
- A 首次打开：封面出现 ✓（v1）
- B 滚轮推进进入：三栏组装可见 ✓（v2）
- C 会话内切「关于」→ 回「首页」：封面不重现、内容可见 ✓（v3/v4）
- D `page.reload()`：封面重现（回初始页）✓（v5）

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过；临时脚本/截图/Edge profile 已清理。

## 2026-09-07 —— 第9轮：刷新后首页空白修复 / 月球可见度提升 / 银河中心最小间距（playwright 截图验证）

按用户 3 条反馈迭代，全程用 playwright-core + Edge headless 截图实锤与复验（`web/shots/v1~v6`，临时脚本跑完即删）。

**① 刷新后首页内容不显示（回归第8轮③引入）**
- 根因链：`restore()` 恢复 `heroOnce=true` → `heroActive`（含 `!heroOnce`）为 false → `BlogView` watch 走 else 分支，但 `assembled` 保持 false → 三栏 `.bcol` 永远 `opacity:0`（截图 v6 前身 shot-3-reload 全空白实锤）。
- 修复：`BlogView.vue` watch else 分支（封面未激活）补 `assembled.value = true` —— 封面不在场时三栏必须处于已组装态；正常进入流程已先置 true，无副作用。截图 v6 验证：刷新后首页完整可见。

**② 月球可见度 + 有序性**
- `binaryEarth.ts buildMoon`：字号 `7+rand*6` → `8.5+rand*5`（更大、方差更小）。
- `drawMoonNow`：新增月面径向辉光衬底（`lighter` 混合，`col.glow` 0.20*alpha）；01 面色更亮（`0.24+0.50*f`）、暗侧混色减轻（0.34→0.28）、alpha 抬高（`0.62+0.38*f`，背面 0.6→0.72）、字号方差收窄（`0.72+0.28*f`）。
- `BlogHero.vue`：月球粒子 220 → 260（默认 ~340）；轨道虚线 alpha 0.20 → 0.30。
- 截图 v1/v2（两个公转相位）：月球呈饱满 01 球 + 辉光，可辨识度显著提升。

**③ 银河中心最小间距（用户要求「每个01都有最小距离」）**
- `binaryEarth.ts buildBinaryEarth`：亮核粒子改为**最小间距拒绝采样**（Poisson-disk 思路）——在计入旋臂扭转（TWIST）与盘面压扁（0.78）的最终单位坐标上互检，每轮保留离已放置粒子最远的候选（40 次尝试封顶），`minD=0.025`（galR 单位 ≈ 屏幕上 15px+，大于多数 01 字号）；亮核径向铺展 0.18 → 0.23，旋臂起点 0.24 → 0.27 让出核心空隙。
- 复杂度 O(bulge²·tries) ≈ 50 万次比较，一次性构建开销可忽略；`SettingsPreview.vue`（hero=0 静态缩略，银河坐标不参与渲染）不受影响。
- 截图 v3/v4：中心区域每个 01 清晰分离，不再重叠成团。

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过；沙箱拦截 Edge/npm 缓存写入导致的非零退出码与源码无关。

## 2026-09-07 —— 第8轮：月球更明显/去闪烁/初始页与首页切换修复

按用户 3 条反馈迭代。

**① 月球更明显、01 密度提高**
- `BlogHero.vue`：`buildMoon(Math.round(220 + ui.heroFx*1.2))`（默认 ~290 粒子，原 ~118）。
- `binaryEarth.ts buildMoon`：字号 `s:7+rand*6`（原 5~10）、`mag` 抬高到 0.85~1.15、明暗梯度更清晰。

**② 01 不闪动**
- 根因：月球每帧按自转 `mrot=t*0.28` 重算明暗 → 01 明暗随帧变化=闪烁。
- 修复：`buildMoon` 用 `ph` 存**静态明暗**（面向观察者 z>0 更亮，不随时间变）；`drawMoonNow` 去掉自转、改用 `mp.ph` 恒定明暗，同时调高亮度下限（`0.55+0.45*f`）与前景对比。
- Earth 侧已确认无 `tw/sin(t)/part.ph` 时间闪烁（第7轮已移除，本轮 grep 复核）。

**③ 初始页↔首页切换：主题一致 + 隔离 + 加载**
- **切换 bug（第7轮引入）**：`BlogHero.enter()` 同步 `setHeroOnce(true)` → `heroActive`（含 `!heroOnce`）立即变 false → 英雄页被**瞬间卸载、1s 退出动画不播**。
- 修复：移除 enter() 里的置位；`BlogView.onEnter` 在退出动画播完（1050ms）后统一 `setHeroOnce(true)`；`heroActive` 保留 `!heroOnce`（刷新后 restore 提前隐藏已看用户），watch 内 `if(ui.heroOnce) return` 兜底 + 离开封面（切走/打开文章）时也标记已看。
- **主题一致**：`BlogHero` 背景/边缘渐变/文字颜色从硬编码（`#0b0d16`/`#FCFCFA`/`#1d1d26` 等）改为跟随主题令牌（`var(--app-bg)`/`var(--paper)`/`var(--ink)`/`var(--ink-2/3)`/`var(--line)`），初始页与首页（预设/强调色）观感一致、过渡无缝；登录后复位 `heroOnce` 逻辑不变。
- 隔离：英雄页 fixed 全屏 z60 覆盖首页，进入动画期间不提前卸载。

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过。遗留：审计报告 §三 P0/P1 修复项仍待用户确认后实施。

## 2026-09-07 —— 第7轮：初始页月球重构 / 壁纸与图层2 / 初始页频率 / 主题冲突 / 全项目审计

按用户 4 条反馈逐项落地并输出审计文档（`docs/design/audit-report_v1.0.md`）。

**① 月球 01 化 + 赤道绕行 + 遮挡 + 慢速 + 距离公式**
- `binaryEarth.ts`：新增 `buildMoon()`（01 粒子球面）；月球由 01 组成（球面投影 + 缓慢自转），轨道投影为赤道面扁椭圆，公转 `t*0.30`（约 20s/圈）；按 z 轴三段绘制实现遮挡（背面地球 → 球后月球 → 正面地球 → 球前月球）；月半径=0.4R，球心距=`2R+r`（用户指定公式）。
- 地球 01 去闪烁：移除 `tw=0.78+0.22*sin(t*2.1+ph)` 时间闪烁，改静态 `mag` 方差；新增 `keep`：大陆粒子全保留、洋面抽稀 38%，大陆轮廓更清晰；大陆字号 ×1.3、亮度 ×1.06。
- `BlogHero.vue`：`buildMoon()` 构建并传 `moonParts`（粒子数随 heroFx）。

**② 壁纸不可用（403 根因）+ 图层2边界 + 初始页频率**
- 根因：`/api/upload/*` 用 `require_author`，reader 上传壁纸被 403。放宽为 `require_auth`（与头像一致，`upload.py`）。
- 图层2边界：`App.vue` 有壁纸时 `--l2-a/--tb-a` 封顶 0.88/0.92；`app.css` 有壁纸时 `--glass-filter:blur(16px) saturate(1.5)` + `.widget-c/.blog-main` backdrop-filter 磨砂，让壁纸透出、消除实底矩形硬边界；watch 补 `ui.bgImage`。
- 初始页仅登录后出现：`ui.heroOnce`（sessionStorage `boke-hero-once`）+ `BlogView.heroActive` 加 `!ui.heroOnce` + 进入时 `setHeroOnce(true)` + `auth.afterLogin` 复位 `false`。

**③ 主题冲突（亮色进入后变暗）**
- 根因：博客模式恒为 session 层，登录作者的亮色只写 sessionStorage，刷新/新标签回落作者层（可能残留暗色）。
- 修复：`ui.persist()` 会话分支中，**已登录作者**把核心偏好（theme/fs/accent/accentCustom/blogCap/showCats/showTags）同步进作者默认层 localStorage；访客仍仅会话层，既有 `ui.spec` 会话隔离测试保持绿（19/19）。

**④ 全项目审计（现状·问题·建议文档）**
- 后端逐模块静态审查（子代理）+ 前端人工逐项审查 + 运行验证（vue-tsc / vite build / vitest 19 passed）。
- 产出 `docs/design/audit-report_v1.0.md`：P0×1（GET /api/settings/ai 明文回显 LLM API Key，仅 require_auth）、P1×10+（account 越权/列表摘录空白/上传整读内存/search top_k 无上限/注册开放/SDK 异常不重试/SSRF 复用/embedder 单例不重建/DB 缺索引外键）、P2×10+；含架构、设置面板、性能、后端建表（DDL）与 Roadmap 建议。本轮已修项已在文档 §2 列明，未修项为建议待确认。

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过。遗留：审计报告 §三 中 P0/P1 修复项待用户确认后实施。

## 2026-09-06 —— 回访整改：账号可用性 / LLM Key 后端接入 / DeepSeek 路径澄清

按用户四条反馈（①首次引导不需要 ②账号密码·链接未做 ③DeepSeek 官网不可用 ④设置中心重设计 1.0 大部分未实现）逐项落地并回归。

**① 移除首次引导自动弹出（G7）**
- 删除 `WelcomeGuide.vue` 及其在 `Desktop.vue` 的自动弹出引用；保留 `ui.shortcutHelp`「?」手动速查入口。`ui.firstRun` 字段保留（不再自动 pop）。

**② 账号设置补齐（G1）**
- 前端契约迁移：`api/types.ts` 新增 `AccountLink[]`（id/label/url/show）与 `AccountStyle`（none/ring/accent/gradient），`AccountIn/Out` 改用数组 + `avatar_style`；`stores/account.ts` 新增登录用户名/角色（`authApi.me()`）与 `save()/uploadAvatar()` 带 `avatar_style`。
- `api/auth.ts` 新增 `changePassword`；`SettingsPanel.vue` 账号页重构：登录用户名只读展示 + **修改密码表单**（旧/新/确认，即时生效）、**社交链接增删改编辑器**（名称/地址/展示开关）、**头像边框样式选择器**。同步修正 `BlogLeft.vue` 与 `SettingsPreview.vue` 的链接取数组 + show 过滤。

**③ DeepSeek 官网 路径澄清（G2，已接线、受平台约束）**
- 经查：Electron 壳内 WebContentsView 内嵌**已完整实现且上线**（`AiPanel.vue` watch → `deepseekEmbed.ts` → `preload` `bokeEmbed.mount` → IPC `boke:ds:mount/bounds/unmount/clear`）。普通浏览器因 Cloudflare 无法 iframe → 显示「在浏览器打开」引导卡。即：功能在**桌面应用**可用，网页预览为兜底引导。

**④ 设置中心重设计 1.0 未落地项 —— 本轮补 LLM Key 后端接入（G3）**
- `runtime_settings.py`：`_KEYS` 增 `llm_keys` 持久化（`all()` 排除防泄漏），新增 `llm_config()` 统一解析（运行时启用 Key 优先 → 回落环境变量）。
- `llm_adapter.py` / `langgraph_agent.py` / `embedder.py` 全部改用 `llm_config()`；`has_llm()` 反映运行时 Key。UI 配置的 Key 现在真正被 Agent 与向量化使用。
- `routers/settings.py` 新增 **`GET/PUT /api/settings/ai`**（读需登录、写需作者，`_sanitize_llm_keys` 校验 provider/字段）。
- 前端：`api/settings.ts` 新增 `getLlmKeys/putLlmKeys`；`stores/ui.ts` 新增 `pushApiKeys/pullApiKeys`（增删改即推后端，进入 AI 设置页拉取），`llmActive` 展示当前生效连接；`SettingsPanel.vue` ApiKey 保存文案由「本地」改「后端生效」并显示当前 Key 状态卡。存储 hint 同步改为后端 settings.json。
- 向量库统计（G6）确认已在 `EvalDashboard.vue` 展示（backend/total/compiled/raw_cut），架构无需新写。

**回归**：后端 pytest **69 passed**（新增 `tests/test_llmkeys_settings.py` 2 例）；前端 vitest **22 passed**；`web` 生产构建（vue-tsc + vite build）通过。后端已重启（job-c28e4528）加载新 `/api/settings/ai`、前端 dev（job-6e06c020）代理连通（401 门控验证）。

**遗留**：G4 Harness 调用记录（`ai_call_logs` 表 + `/api/ai/logs`）、G5 切分策略框架（chunkers 注册表 + `/api/settings/retrieve` + Schema 高级编辑、当前仅有摘要/标签/关联基础项）为下一轮。

## 2026-09-06 —— 新手视角功能与展示补充（N 系列全部落地 + N19 数据透明化）

按用户「从刚开始使用这个项目的用户方面考虑，功能和展示上是否还有什么可以补充或完善的。完善后开始实施」完成三轮新手体验补充（N1–N28）与设置中心重设计（v1.4）全部实施与回归。

**本轮（第三轮 N25–N28 + N19 收尾）**
- **N25 首次引导**：`WelcomeGuide.vue` 首次启动弹层（三概念卡：记录/收集/LLMwiki + 开始使用），`ui.firstRun` 持久化、TopBar「?」可重开。
- **N26/N27 二次确认与阅读态删除**：`KbMid.vue` 发布/转私密/发布并编译/删除全部接 `ConfirmDialog`（替代 window.confirm）；阅读态顶栏新增删除按钮。
- **N28 博客搜索空态区分**：`BlogMain.vue` 有搜索词 →「未找到 + 清空搜索」；无搜索词 →「去发布第一篇」CTA。
- **N19 数据位置透明化**：后端 `/api/settings/kb` 返回 `data_root`（只读）；`electron/main.cjs`+`preload.cjs` 新增 `boke:open-data-root`（shell.openPath）；`InfraSettings.vue` 新增「数据存储位置」卡（打开目录/拷贝路径，剪贴板 fallback）。
- **前端测试**：`ui.spec.ts` 新增 firstRun/shortcutHelp/aiMinScore/aiAllowWrite 5 例 → **22 passed**（原 17）。
- **修复**：`KbLeft.vue` `try await` 缺花括号语法错误；`deepseekEmbed.ts` 并行编辑覆盖丢失的 `openDataRoot` 定义重新补齐。

**回归**：后端 pytest **67 passed**；前端 vitest **22 passed**；`web` 生产构建（vue-tsc + vite build）通过。设计文档 `settings-center-redesign_v1.4.md` 已含 N1–N28 全章节。

## 2026-09-06 —— 全项目评审（server + web + electron）

按用户要求对整个项目做了安全 / 架构 / 交互 / 文件结构 / 项目架构 / 测试覆盖六维评审，产出 `docs/process/review-20260906-project-full.md`（登记 INDEX.md）。方法：3 路只读子代理 + 本机 `pytest --cov`。

**实测数据**：后端 `app` 覆盖率 **64%**（47 passed）：知识框架核心高覆盖（protocols/hybrid/metrics/okf_io/rebuild/search_service ≥85%），但 `graph_service`15%、`personal_service`32%、`blog`26%、`showcase`34%、`markdown_util`41% 欠测；前端 `web/src` **无任何单测/组件测试**（auth.store / ui.store.restore / api.client SSE / markdown.ts 为高风险缺口）。

**本轮修复（真实缺陷）**
- `routers/graph.py`：`POST /api/graph/rebuild` 原先**无鉴权**（匿名可触发全量写库重建 → DoS），改为 `require_author`；`GET` 保留 `require_auth`。

**评审主要结论 / 待办**
- **P0 架构单一来源**：`search_service` 与 `retriever/` 并存两套 RRF + BM25 + `KIND_*`，且 `retriever/bm25/vector` 反向依赖 `search_service`（逆依赖）；向量写回未全走 `storage/base` Protocol。建议抽 `retriever/_bm25_score.py` + `knowledge/constants.py` 收敛。
- **P1 补测**：`personal_service` / `graph_service` / 博客·展示写接口 + 前端核心 store/utils。
- **P1 安全收尾**：SSE 错误脱敏（langgraph_agent:164）、CORS 生产白名单、eval 路径不回落绝对路径、commit message 约束、`manifest` UPDATE 列名白名单。
- **P2 前端**：拆分 `SettingsPanel.vue`(1212行)、明确「设置」双入口职责、接入 `/api/eval/*` 与 `/api/settings/kb` 前端看板/设置（M5 后端口子已就绪）。

**已确认非缺陷**：`agent/ask/approve` 501 占位属 HITL 默认关闭设计状态（约束明确），非漏洞；`sqlite_vec` 为 M4 占位需注记。

## 2026-09-06 —— 全量评审（M1–M5）

**结论**：方案落地度高、与设计逐条对齐；全量 `pytest` **47 passed**，无阻断问题。评审产出 `docs/process/review-20260906-kb-framework-m1-m5.md`，登记 INDEX.md。

**审中发现并顺手修复（承接代码缺陷）**
- `evaluator/health.py` 残留死 import 清理 + `get_evaluator` 相对导入层级修正（`...protocols`→`..protocols`）；
- `routers/eval.py` 越层级相对导入（`...config`→`..config`）修正；
- `routers/settings.py` + `git_service`：启用 git 时立即 `ensure_repo()` 物化 `.gitignore`（原只改键不落盘，git_ignore 规则不生效）；
- `routers/main.py`：`eval` 为 Python 内置名，复合 from-import 解析歧义 → 显式独立导入 `eval as eval_router` 规避。

**中风险改进建议（未在本轮实施）**
- `search_service.unified_search` 与框架 `HybridRrfRetriever` 并存两套 RRF+双类召回，行为等价但各写一份——违反「单一来源」硬约束精神，建议迁入 `build_hybrid_retriever()` 收敛；
- `index_manifest` 主键口径建议补注释 + 单测断言，防止操作口径漂移引发全量重索引。

**P2 提示**：`health.get_evaluator` 未用导入；`eval/set.json` 是否入库需按 §15 拍板；`GraphRetriever` O(N) 匹配留优化位。

## 2026-09-06 — 知识库框架化 M5（设置分区 + 健康度/检索指标评估）已实施

**修改触发源**：承接 M3（M4 sqlite-vec 需用户拍板 C 扩展依赖，暂缓），用户指定先做 M5 看板并把后端做完整后评审全部工作。M5 = 索引/版本/Git/评估四个设置分区 + 健康度快照 + 检索指标（Hit@K/MRR/NDCG）+ 评估 API。

**实施（新增 2 模块 + 2 路由 + 1 测试**）
- `knowledge/evaluator/health.py`（M5 起点，本阶段修正）：健康度快照（索引代/向量分块/事实源覆盖覆盖率/FTS/图谱/Git/重建失败日志）+ `get_evaluator()` Evaluator Protocol 门面；**清理一处残留死 import**，并修正门面对 `Evaluator` 的相对导入层级（`...protocols`→`..protocols`）。
- `knowledge/evaluator/metrics.py`（本阶段新增）：零 LLM 指标 Hit@K/MRR/NDCG + 固定评估集 `EvalSet`（JSON 解析、过滤空 query/非法 k、文件缺失优雅降级 evaluated=False）；`resolve_eval_set()`（`eval_set_path` 相对数据根解析）；对 BM25/向量/混合三路各跑一遍聚合平均分返回 `per_retriever` 对比。
- `knowledge/evaluator/__init__.py`：导出 `health/metrics/EvalSet`，并暴露 `get_evaluator()` 门面。
- `routers/eval.py`（M5 新增）：`GET /api/eval/health` / `GET /api/eval/metrics` / `GET /api/eval/eval-set`，`require_auth` 只读；评估集路径仅显示相对数据根避免泄露本机路径；修复 `...config`→`..config` 相对导入层级错误。
- `routers/settings.py`：新增 `GET/PUT /api/settings/kb` 基础设施分区（vector_backend/rebuild_on_startup/rebuild_batch/embed_batch_size + git_enabled/git_auto_commit/git_ignore + eval_set_path/eval_dashboard），写需 `require_author`、校验 `vector_backend` 白名单；**启用 git 时立即 `ensure_repo()` 物化仓库写入 .gitignore**（含用户 git_ignore 规则）。
- `config.py`/`runtime_settings.py`：新增 `git_ignore`/`eval_set_path`/`eval_dashboard` 落位运行时 `_KEYS`；`git_service._ensure_gitignore` 并入运行时 `git_ignore` 追加规则。
- `tests/test_m5_eval.py` 7 用例（健康度结构/无评估集降级/评估集解析过滤/MRR·NDCG·Hit@K 手算值/真实检索端到端三路 0..1/api 三端点/设置分区+git_ignore 物化）。

**关键决策（ADR）**
- 评估集为作者维护的固定 JSON（`eval/set.json`），相关标注用 `doc_id`，相关判定基于 `Hit.doc_id ∪ relevant`，零 LLM、零成本，符合 ADR-6。
- 指标只读聚合、评估集缺失时三种 API 全部优雅降级（`evaluated=False`），看板可空态展示，绝不抛异常。
- 设置分区沿用三层配置（config 默认 → runtime_settings 持久化覆盖 → 前端读写），新增项统一锁进 `_KEYS` 白名单。

**测试**：新增 M5 7 用例；期间修复源自「测试函数在 `_fresh_client` 重建环境前导入 app 模块、持旧 settings/data_root」导致的健康度表缺失误报（导入移入客户端上下文块）。全量回归 **47 passed**（既有 20 + M1 10 + M2 6 + M3 4 + M5 7）。

**产出物**：`server/app/knowledge/evaluator/{__init__,health,metrics}.py`、`server/app/routers/{eval,settings}.py`、`server/tests/test_m5_eval.py`。

**遗留/评审结论**：见 work-log 顶部「2026-09-06 —— 全量评审」条目（M1-M5 逐里程碑验收清单 + 差距与改进建议）。前端健康度/检索看板 UI、search_service 迁入 HybridRRF 仍为待办；M4 sqlite-vec 待用户拍板 C 扩展依赖。

## 2026-09-06 — 知识库框架化 M3（框架抽象 / Protocol）已实施

**修改触发源**：承接 M2，继续"M3 框架抽象"。M3 = 6 Protocol + Chunk/Hit + 现有模块包成默认实现（`protocols`/`storage`/`retriever`），**验收线 = 行为不变**（ADR-5 克制，不做注册表/工厂/插件）。

**实施**
- `knowledge/protocols.py`：`Chunk`+`Hit` 数据类 + 6 个结构性 Protocol（Parser/Chunker/Embedder/VectorStorage/Retriever/Evaluator），单一形状来源；
- `knowledge/storage/base.py`：重导出 VectorStorage 形状 + `get_vector_storage()`（按 `vector_backend` 分发；sqlite_vec 未落地时告警回退 bruteforce，绝不抛异常中断业务）；
- `knowledge/storage/sqlite_bruteforce.py`：把现有 `vector_store.*` 全量余弦包成 `SqliteBruteforceStorage`（add/delete/delete_kind/mark_superseded/search/count，命中等价 Hit）；
- `knowledge/storage/sqlite_vec.py`：`SqliteVecStorage` 占位（M4 落地，构造抛出清晰 NotImplementedError 防误用）；
- `knowledge/retriever/`：`VectorRetriever`（向量）/ `Bm25Retriever`（复用 search_service._bm25_llmwiki 同源评分）/ `GraphRetriever`（概念图扩邻）/ `HybridRrfRetriever`（RRF 融合 + superseded 剔除 + compiled 优先）+ `build_hybrid_retriever()` 装配；
- 相对导入三处层级修正（retriever.graph / storage.base / storage.sqlite_bruteforce 的 `..`→`...`）、VectorRetriever embedder 参数遮蔽模块符号的 bug 修复、embedder 统一为 callable 语义。

**测试**：`tests/test_m3_framework.py` 4 用例（Protocol 形状 / 存储适配器行为等价+superseded+delete / 三路检索与 RRF 融合 / hybrid 剔除 superseded+compiled 优先）；修正 1 处用例误写（Bm25 按单字分词，"不存在词xyz" 的单字「不」命中了 "不相干"，改纯 ASCII 无命中词）。全量回归 **40 passed**（既有 20 + M1 10 + M2 6 + M3 4），行为不变验收通过。

**产出物**：`server/app/knowledge/{protocols.py,storage/,retriever/}`、`server/tests/test_m3_framework.py`。

**遗留/下阶段**：M5 设置+评估（健康度/检索指标看板 + 三路对比，最贴合"数据化了解知识库效果"）；M4 sqlite-vec（需用户拍板是否接受 C 扩展依赖，§16 Q4）；search_service 迁入 HybridRRF + source_file 溯源、前端「提交版本/Git 分区」仍待 M5 前端。

## 2026-09-06 — 知识库框架化 M2（Git 版本化）已实施

**修改触发源**：承接 M1（09-05 完成），继续"M2 Git"。M2 = GitPython 封装 + 数据根 .gitignore + 手动/自动提交 + 前端按钮 API。

**实施前自查（M1 兜底补强）**
- 事实源扫描改**流式哈希**（`file_sha256`，1MB 分块），大文件（50MB pdf/xlsx）不再整读进内存；
- `_rebuild_compiled` 的 `source_path/source_file` 改传事实源 rel，修复首次重建溯源为空；
- 新增 3 边界用例（流式哈希等价 / 畸形 wiki 词条容错 / 启动自动重建不崩），M1 冲到 10 用例。

**M2 实施**
- `knowledge/git_service.py`：`ensure_repo`（幂等 git init）/ `commit`（仅 add 事实源根，派生已 gitignore；无改动不空提交；本地补 user.name/email 防提交失败）/ `auto_commit`（`git_auto_commit` 门控）/ `status` / `log`；**GitPython>=3.1.53，无 shell 拼接**；未启用或依赖缺失时全程安全空操作不抛异常；
- `config.py` 新增 `git_enabled`(默认关)/`git_auto_commit`(默认关)，新增 `factsource_roots()` 定义入库根；`runtime_settings._KEYS` 已含两键；
- 数据根 `.gitignore` 幂等生成：排除 `boke.db`/`*-wal`/`settings.json`/`images/`/`avatars/`/`__pycache__` 等派生与凭据；
- `routers/llmwiki.py`：导入/目录导入/编译/批量编译/删除成功处接入 `auto_commit`（导出/删除/词条操作标签）；
- `routers/git.py`：`GET /status` / `GET /log` / `POST /commit`（`require_author` 写鉴权），注册进 main.py；
- `requirements.txt` 新增 `gitpython>=3.1.53+`（实际装 3.1.61）。

**测试**：新增 `tests/test_m2_git.py` 6 用例（未启用安全降级/api 报告 / init+提交+忽略派生+无空提交 / 仅入库事实源 / 导入自动提交 / reader 写 403），并修正两处用例误写（"禁用"用例勿启用、首注册即作者故用第二用户测 reader）。全量回归 **36 passed**（既有 20 + M1 10 + M2 6）。

**产出物**：`server/app/knowledge/git_service.py`、`server/app/routers/git.py`、`server/tests/test_m2_git.py`、`requirements.txt`。

**遗留/下阶段**：前端「提交版本」按钮与 Git 设置分区（M5）；M3 六个 Protocol 抽象；M4 sqlite-vec；M5 设置分区 + 健康度/检索指标评估。`raw/` 是否纳入 Git（§15 问题 1）与 ADR-3 真机样本核对未做——默认整库一仓含 raw。

## 2026-09-05 — 知识库框架化 M1（事实源 + 一致性）已实施

**修改触发源**：承接上文设计定稿，用户选定"先做 M1 地基"。M1 = OKF 目录契约 + manifest + 增量/全量重建 + 状态文件推导 + db 迁移。

**实施摘要（新增 4 模块 + 1 迁移）**
- `db/database.py`：新增 `index_manifest`（path→sha256 影子表）/ `index_meta`（索引代状态机）/ `rebuild_logs`（逐文件结果日志）三表，幂等迁移；WAL 沿用；
- `config.py` / `runtime_settings.py`：新增 `vector_backend`（默认 bruteforce，sqlite_vec 留 M4）/ `rebuild_on_startup` / `rebuild_batch` / `embed_batch_size`，并纳入运行时 `_KEYS`（M2 Git 键位占位）；
- `knowledge/okf_io.py`：llmwiki raw+wiki 事实源扫描、rel 路径安全（resolve 落地库内校验 + 跳隐藏/symlink/扩展名白名单）、sha256、`index.md` 渐进披露清单 + `log.md` 变更历史生成；
- `knowledge/manifest.py`：manifest 事务读写 + index_meta 开启/更新/快照（每文件独立事务即断点续建的 checkpoint）；
- `knowledge/rebuild.py`：增量（hash 比对）/全量（清空 llmwiki 派生索引后从事实源重建）/ 分页 + checkpoint / 后台低优先级线程 / 状态机；**wiki 编译词条从文件内容确定性重建，不调 LLM，文件即事实源**；raw 复用 `ingest_item`（body_hash 增量跳过），已 compiled 的 doc 中 raw_cut 让位；
- `main.py` lifespan：`rebuild_on_startup` 时启动后台增量重建，失败不阻塞服务。

**一致性设计落地要点**
- manifest 即断点：成功后写 hash，中断下次按 hash 跳过，天然可续建；增量是优化、全量是兜底；
- 全量重建用于索引损坏修复时，先清空 chunks(compiled/raw_cut)/fts5_wiki_raw/llmwiki_docs，再逐文件从事实源重建——**不依赖原派生索引**；
- 每文件独立事务（WAL）防半一致；纯文本 frontmatter 解析（无 YAML 执行），把 OKF 当不可信输入。

**测试**：新增 `tests/test_m1_factsource.py` 7 用例（迁移建表/扫描与路径安全/增量索引与增删/全量兜底免 LLM 重建/状态机持久化/frontmatter 安全解析）；全量回归 **27 passed**（含既有 20，行为不变验收通过）。

**产出物**：`server/app/knowledge/{okf_io,manifest,rebuild}.py`、`server/tests/test_m1_factsource.py`、`docs/design/2-architecture/kb-framework-okf-git_v0.1.md`（已批）。

**遗留/下阶段**：M2 Git（git_service + 前端按钮，`git_auto_commit` 开关）；M3 六个 Protocol 抽象与 `storage/retriever/` 目录；M4 sqlite-vec；M5 设置分区 + 健康度/检索指标评估。`resource` 溯源字段与 ADR-3 状态文件推导的真机样本核对未做。

## 2026-09-05 — 知识库框架化 + OKF/Git + 可观测：需求调研与设计定稿（v0.2）

**修改触发源**：用户要求"给知识库加入 okf 和 git + 调研知识库实现技术 + 改造成可替换的知识库框架 + 数据化了解效果"，并强调"一起设计探讨、重审是否最优、补齐设置/文件结构/系统架构/交互与数据流/安全/性能"。

**调研结论**
- OKF = Google Cloud 2026 发布的 **Open Knowledge Format**（markdown + YAML frontmatter 目录即知识库，文件路径即概念 ID，`type` 为唯一必需字段，`git clone` 即传输）；本项目 `wiki/*.md` 已近 OKF，且 `config.py` 早已把 `kb/`/`about` 当单一事实源、`boke.db` 当轻索引，方向高度契合。
- 通用 RAG 分层（接入/解析/切分/索引/存储/检索/生成/评估），个人项目真正该抽的仅 6 个接口（Parser/Chunker/Embedder/VectorStorage/Retriever/Evaluator）+ 统一 Chunk，过度分层有抽象泄漏/配置爆炸风险。

**批判性重审（推翻原方案两处）**
- 向量存储 **LanceDB → sqlite-vec**：可重建/事务一致/单文件三项在"索引可全量重建"约束下胜出，复用现有 boke.db；LanceDB 降级为可选第二实现。
- 一致性 **纯全量 → manifest hash 增量 + 全量兜底**：不依赖 watchdog，写文件→记 hash→局部增量、启动比对、不一致全量兜底 + index_version 快照防脏读。
- 安全：OKF/frontmatter 当不可信输入（safe_load 禁 JS frontmatter、路径 resolve 校验在库内、跳 symlink）、GitPython≥3.1.53 防注入。

**产出物（设计定稿）**
- 探讨稿 v0.2 重审版 `docs/design/2-architecture/kb-framework-okf-git_v0.1.md`（§2 重审、§8 设置增添、§9-12 交互/数据流/安全/性能、§13 里程碑 M1-M5、§16 待拍板项）。
- 本次会话只做调研与设计，未改业务代码。

**遗留**：里程碑 M1-M5 尚未开工（实施范围待确认）。

## 2026-09-04 — 精选模型全量实施（B1-B5）+ LLMwiki schema 调研落地

**修改触发源**：用户确认 v0.3 定稿后要求"全部一起做，做好后检查完备性，调研 llmwiki 的 schema 编写填入"。

**实施摘要**
- 后端：两阶段摄入（零 token 转 md 直切 + 用户确认 LLM 编译）、表格结构化直切（xlsx/csv/md）、compiled/raw_cut 双 kind、编译成功 superseded 原直切、fts5_wiki_raw 原文全文兜底、ingest track 覆盖（auto/compile/raw_cut）、compile/compile-docs 端点（require_author 鉴权）、删除同步清 FTS；
- 检索：compiled 优先 + raw_cut 兜底 + RRF 融合 + FTS 原文兜底，同源去重；
- 前端：LLMwiki 左栏 kind 徽标 + 确认/批量编译按钮 + 导入类型选择；首页精选数据源统一为 showcase 清单 + 点击定位；
- **schema 调研落地**（本轮补充）：调研 Karpathy LLM Wiki 系生态（llm-wiki-compiler/bootstrap/Karpathy-LLM-Wiki-Stack）→ 生态共识 frontmatter 必含 title/type/sources/related/created/updated/confidence + summary；落地为 `summary` 入 frontmatter、标量单行化+引号包裹（_yaml_scalar）、数组过滤（_yaml_list）、文件名剔除非法字符（_safe_filename——测试抓出标题含引号/换行致写盘崩溃的真实缺陷并修复）；related wikilink 与 type 前缀命名列为 P2；
- 测试：`test_dual_track.py` 11 用例，全量 **20 passed**。

**产出物**
- 探讨稿 §4.1 词条 Schema 新增（`docs/design/2-architecture/knowledge-dual-track-pipeline_v0.1.md`）；
- 阶段任务卡完成报告（`docs/process/stage-20260904-curated-ingest-task.md`）。

**遗留**：前端编译按钮需真机联调；P1（TraceId/向量索引一致性/并发限制）与 P2（related wikilink/超大表列级摘要）未实施。

## 2026-09-04 — 精选模型定稿 v0.3（两阶段编译 + 用户确认触发 + 表格常见格式）

**修改触发源**：用户对 v0.2 的三个待定稿点做最终决策。

**定稿决策**
- 编译两阶段：先零 token 转 Markdown（docx/pdf→md 或原文即 md），再 LLM 编译；
- 编译由用户确认触发：摄入只转 md 入库（status=pending_compile，立即可用），确认后编译并 superseded 原直切块，避免摄入即烧 token（数据量不大）；
- 表格首批支持 xlsx/csv/md 表格。

**产出物**：探讨稿 v0.2 → v0.3 定稿；现状文档 §9.1 定稿要点更新；INDEX 状态更新。

## 2026-09-04 — 知识摄入精选模型探讨（v0.2）+ 表格处理调研

**修改触发源**：用户对 v0.1 双轨方案提出"人工精选入库"方向，并追加"表格类内容处理方案调研"。

**探讨结论（用户确认）**
- 模型：人工隔离（用户选择）→ 类型自动判定（可覆盖）→ 文字类转 md 编译 / 表格等直切 → 向量库只存「编译产物 + 直切块」两类；
- 原文：不进向量库，保留文件 + FTS 全文兜底；编译失败自动降级直切；检索命中仅附「打开原文」链接。
- 表格专项：调研 TableRAG / STC / 表头绑定行级切分 / 结构化表格对象 / Text-to-SQL 后，推荐**结构化表格块**（保留表头、分批重复表头、长单元格截断存 metadata），超大表可选列级摘要块。

**产出物**
- 探讨稿 v0.1 → v0.2（`docs/design/2-architecture/knowledge-dual-track-pipeline_v0.1.md`）：精选模型总览、compiled/raw_cut 数据模型、编译/直切双轨、表格方案对比、检索流程、迁移路径；
- 现状文档 §9.1 同步为精选模型 + 表格专项结论。

**实施前待定稿**：编译产物形态（LLM 结构化整理 vs 忠实摘录）、编译触发方式（同步 vs 异步）、表格抽取器细节（xlsx/csv/md 支持范围）。

## 2026-09-04 — 现状文档 v1.1 + 双轨流水线探讨稿（本轮探讨）

**修改触发源**：用户 5 点反馈（知识摄入流水线重思考、安全考量、RAG 检索质量、博客首页项目跳转、更新现状文档）。

**改动摘要**
- **现状文档 v1.0 → v1.1**（`docs/boke-current-state-and-engineering-audit_v1.0.html`）：新增 §5.1 文件结构总览；S6 审计表反映 P0 已落地（鉴权/上传/限流）；S7 P0 建议标已修复；S8 路线图更新；新增 §9 本轮探讨方案（双轨流水线 / 安全矩阵 / RAG 路线图 / 首页跳转）。
- **双轨探讨稿**（`docs/design/2-architecture/knowledge-dual-track-pipeline_v0.1.md`，待确认）：raw/wiki 两层切分向量化、wiki 优先 raw 兜底、source_chunk_ids 去重溯源、迁移路径与开放问题。

**探讨结论（用户已确认方向）**
- RAG 优化：RRF 融合 + 真实 embedding 优先；
- API key：Electron safeStorage 加密落盘，纯浏览器 sessionStorage 回退；
- 首页跳转：跳展示页并定位该项目；双轨方案本身待详细设计审阅后定。

**关键发现（调研）**
- LLMwiki 摄入为单轨：wiki 词条只落文件、不切分不向量化、无来源链接 → 检索命不中编译内容；
- 博客首页精选项目用本地硬编码 SHOW_ITEMS、点击不跳转（仅 toast），与"数据必须真实"约束冲突；
- 未配 key 时 HashEmbedder 无语义（检索不准根因）；个人层无向量召回；BM25+向量为简单拼接非 RRF。

## 2026-09-04 — 安全 P0 修复（写接口鉴权 + 上传校验 + 登录限流）

**修改触发源**：现状梳理与工程化审计（`../boke-current-state-and-engineering-audit_v1.0.html`）P0 批落地。详细见 `docs/process/change-20260904-security-p0-fixes.md`。

**改动摘要**
- **写接口鉴权**：`about.py` PUT 加 `Depends(require_author)`；`showcase.py` 全部写接口加 `require_author`（增删项目/上传 HTML/上传下载包/删除文件）。展示读接口保持公开。
- **上传校验增强**：`upload.py` 魔数内容嗅探 + 扩展名双重校验（PNG/JPEG/WebP/GIF/SVG），类型不符 415；SVG 落地前剥离 `<script>`/`on*` 事件/`javascript:` URI 防存储型 XSS；分块流式读取按 8MB 截断；并收紧为 `require_author`。
- **登录限流**：`auth.py` 新增内存滑动窗口 `check_login_throttle`（单 IP 60s 内 ≤10 次），登录/注册接口入口启用，超限 429，防爆破/枚举。

**关键决策（ADR）**：写用 `require_author` 契合"首注册作者可写、读者只读"模型；魔数以"拒绝不可识别"为原则；无新增第三方依赖（SVG 走聚焦正则，联网部署再升级完整 HTML 解析器）。

**自检报告**：`pytest tests` 全量 **9 passed**（原 4 + 新增 P0 回归 5），`py_compile` 通过。

## 2026-09-03 — 建设性落地 + 账号门禁 + 设置中心增强

**修改触发源**：用户 3 点需求（落地建设性意见；账号注册登录、未登录仅可读博客、登录后才进知识库；设置项梳理 + 右侧预览按配置动态展示检索流程）。详见 `docs/process/change-20260903-auth-gate-and-min-score.md`。

**改动摘要**
- **Req1 建设性落地**：LLM 系统提示词 `_SYSTEM` 下沉 `config.llm_system_prompt`（env 可覆盖）；`client.ts` 写请求默认 20s 超时 + 统一 Bearer 注入；`test_resilience.py` 覆盖重试/熔断，`pytest 4 passed`。
- **Req2 账号门禁**：后端 `auth.py`+`routers/auth.py`（users/sessions 表、PBKDF2 哈希、Bearer 会话、首注册即 author）；前端 `api/auth.ts`、`stores/auth.ts`、`AuthGate.vue`、`goMode` 门禁、token 注入。（博客匿名可读，知识库需登录；仅作者可写）
- **Req3 设置增强 + 右侧动态预览**：新增「相似度阈值 min_score」（config/runtime/settings/检索过滤贯穿，默认 0 不过滤，仅在爬向量召回段施阈）；检索与生成、知识编译右侧流水线竖排已按配置实时联动。

**关键决策（ADR）**：min_score 默认 0 保持检索行为不变；阈值只施加于余弦/向量召回，不动个人层 BM25；首注册即作者避免授权链路。

**自检报告**：后端 pytest 4 通过、HTTP 实测 GET/PUT min_score 贯通；前端 `vue-tsc --noEmit` 通过；live 后端已 `--reload` 重启生效。

## 2026-09-03 — 项目梳理 + 健壮性/安全 + 设置页精简（建设性完善）

**修改触发源**：用户 3 点需求（梳理全貌与交互逻辑；提高安全与工程健壮性（重试/熔断）；建设性完善 + 找未实现/硬编码 + 精简设置页文字）。

**改动摘要**
- **梳理文档**：`docs/design/2-architecture/current-architecture_v1.0.md` —— 项目形态、模块分层、五大功能域交互逻辑（双模式 UI / 三知识源→检索→Agent / AI 对话 / 设置中心 / Showcase 账号）、数据流、安全现状、**未实现与硬编码审计表**、建设性建议。
- **健壮性（重试/熔断/超时）**：新增 `server/app/resilience.py`（`with_retry` 指数退避+抖动、`CircuitBreaker` closed→open→half-open→closed，线程安全），接入 `llm_adapter`（非流式重试 3 次；流式/非流式均受 `llm_chat` 熔断守卫；客户端 `timeout=60,max_retries=1`）与 `embedder`（`embedding` 熔断 + 重试 3 次；`timeout=30`）。仅对连接类异常重试，401 等业务错误不掩盖。
- **安全增强**：`config.py` 新增 `BOKE_ALLOW_ORIGINS` 白名单（默认仍 `["*"]` 不破坏现状，联网部署可收紧）。
- **设置页精简**：`SettingsPanel.vue` 压缩 5 处 `sp-desc` + 6 处冗长 `set-hint` 为短语。

**关键决策（ADR）**
- 熔断只针对不可控外部网络依赖（LLM/Embedding），本地文件/DB 路径不加，避免误伤。
- CORS 白名单改为可选 env 覆盖而非默认收紧，保证不动当前可用配置、同时提供联网加固出口。

**自检报告**
- 后端 `.venv` 全量 `import app.main` 通过；`CircuitBreaker` 三态行为单测通过（imports OK / 3 次尝试调用 2 次 / half-open 试探 1 次 → 复位）。
- 前端 `vue-tsc --noEmit` 通过；`vite build` 通过。
- 未实现项与硬编码全表见梳理文档 §6（Harness 联通插件、HITL 审批、`schema.links` 消费、`_SYSTEM` 提示词下沉等）。

## 2026-09-02 — AI 内嵌 + 全链路接线（批 A/B/C 全部落地）

**修改触发源**：用户 5 点本轮需求，规划见 `docs/design/ai-embed-ai-settings-plan_v2.0.md`，已按 A/B/C 三批实施。

**改动摘要**
- **批 A — AI 设置三块重构 + 全链路接线**：`settings.ts` 的 AgentSettings 扩展 `temperature / chunk_size / chunk_overlap / embedding_model / compile_schema(alias=schema)`；`runtime_settings.py`、`config.py` 增加对应配置项并做别名映射；`langgraph_agent.py` 注入 temperature，`llmwiki_service.py` 用运行时 chunk 参数，`embedder.py` 用运行时 embedding_model；`SettingsNav.vue` 将「API 配置」改为「AI 设置」，`SettingsPanel.vue` 内竖切 BokeAgent / 官网 / Harness 三家，检索与生成页顶部加**全流程流水线示意图**（切分→向量化→query预处理→检索→增强/兜底→后处理，绿/灰接线态），知识编译补 Schema；`SettingsPreview.vue` 镜像同步。
- **批 B — AiPanel 头部重构**：去除顶部整栏，仅保留左上角功能按钮；按钮弹出「切换服务」直选三服务（Boke Agent / DeepSeek Harness / DeepSeek 官网），当前在用标绿点；新建/历史随菜单。
- **批 C — Electron 壳内嵌 DeepSeek 官网（扫码登录）**：新增 `package.json`（根）+ `electron/main.cjs`（WebContentsView 承载 `chat.deepseek.com`，独立 `persist:deepseek` 分区持久化登录态实现扫码一次长期可用，IPC `boke:ds:mount/unmount/bounds/clear`）+ `electron/preload.cjs`（暴露 `window.bokeEmbed`）；前端新增 `utils/deepseekEmbed.ts` 桥，`AiPanel.vue` 官网服务在壳内渲染宿主容器并 rAF 实时贴合 bounds，普通浏览器回退为「浏览器打开」卡片。

**关键决策（ADR）**
- 用 Electron `WebContentsView`（独立渲染进程）而非 iframe，绕过 Cloudflare 反嵌入限制，是真正能将官网内嵌并扫码登录的实现路径。
- 登录态存 `persist:deepseek` 分区，与主应用隔离；`boke:ds:clear` 可一键重置重新扫码。
- 浏览器环境（无 `window.bokeEmbed`）下全链路空转，保留原浏览器打开回退，兼容纯 Web 调试。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（222+ modules）。后端批 A 已在运行服务中生效（llm=demo）。
- 运行方式：`web` 下先起 `vite dev` + 后端 `8765`；根目录 `npm i electron` 后 `npm run electron:dev` 以壳加载 DeepSeek 内嵌。

## 2026-09-02 — 记录右栏交互 + AI 输入框 + 服务切换 + 设置侧边栏重构

**修改触发源**：用户 5 点反馈（右栏 Tab 排序 / DeepSeek 官网 iframe 失败 / AI 输入框 / 服务切换入口 / 设置侧边栏内容）。

**改动摘要**
- 右栏 Tab 排序：目录 / AI 对话 / 推荐（`KbRight.vue`）。
- DeepSeek 官网：弃用 iframe 内嵌（Cloudflare 反嵌入「Max challenge attempts exceeded」），改为在右栏面板内按钮引导至浏览器打开。
- AI 输入框：加号（附件/更多）并入输入框左侧功能键栏；发送按钮改 flow 布局不再压边界；`autoResize` 随内容自动增高，正文最高 5 行（超过滚动），第 6 行为功能键栏（textarea `max-height:100px`）。
- 服务切换：去掉顶部整行切换条，改为更小的服务名展示 + 左上角「功能按键」，点击弹出 切换服务 / 新建对话 / 历史对话；切换服务与历史对话在右侧边界滑出面板（`<transition name="slide">`），新建对话无面板；会话历史存 `sessionStorage`（刷新不丢、会话级），切换/新建/恢复实现当前会话自动归档。
- 设置侧边栏重构为 6 项：个性化（含知识库布局）/ 账号 / API 配置 / 检索与生成 / 知识编译 / 博客配置；「智能体与检索」拆为「检索与生成」+「知识编译」，知识库布局并入「个性化」，与 `cankao.md` 8 类配置映射对齐（详见变更文档）；`SettingsPreview.vue` 同步镜像新分区。

**关键决策（ADR）**
- 历史对话用 `sessionStorage`（本机运行、会话级回看）而非写库，避免引入持久化层。
- 官网类服务统一「引导式打开」，规避第三方反嵌入限制，提升稳定性。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（230 modules，3.54s）。
- 后端 `/api/health` 200（llm=false demo）。变更记录：`docs/process/change-20260902-record-ai-panel-and-settings-nav.md`。

## 2026-09-02 — 知识库改进 V1.2 全部落地 + 全量构建回归验收

**阶段目标**：按 `cankao-integration-layout_v1.2.md` 确认路线完成 P2 剩余项与 V1.2 新增综合，并做全量构建验证 + 回归验收。

**落地清单（均复用现有架构，不新增入口层级）**
- P2-① 右栏「推荐」Tab（知识推荐面板）：基于当前文档标题/分类/标签检索相关收集与 Wiki 词条，点击插入引用链接。
- P2-② 收集批量上传 + 摄入状态流转（合并做）：多文件/拖拽上传，`collectIngesting` 摄入中状态流转，完成后结果摘要。
- P2-③ LLMwiki「知识地图」：`graph_service` + `/api/graph` + 自研内联 SVG（无 D3/ECharts 依赖），节点≥3 且边≥2 才渲染入口。
- V1.2-③ 发布联动编译：记录发布时可选择「同时编译进 LLMwiki」，复用 `wiki_ops.ingest_into_wiki` 单一写回来源。
- V1.2-④ URL 收藏：贴 URL 抓取标题/描述，存 `.weblink web` 类型收集项（不全文抓取，离线兜底主机名）。
- V1.2-⑤ 词条详情「更新记录」：`wiki_detail` 新增 `compiled_at` 时间戳。

**关键决策（ADR）**
- 知识地图不引入 D3/ECharts 等重型图表库，内联 SVG + 自研力导向布局，满足低 CPU/内存占用诉求。
- 发布联动编译复用 `wiki_ops.ingest_into_wiki` 作为单一写回来源，避免与 Agent 工具 / routers 各自复制逻辑。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（222 modules，5.2s）。
- 后端模块导入 `app.main`/`collect`/`llmwiki`/`graph` + services 正常；`app.ai.*` langgraph 可用。
- 服务冒烟（dev 代理）：`/api/health` 200、`/api/graph` 200（11 节点/13 边）、`/api/kb/collect` 200。
- URL 收藏 `POST /api/kb/collect/web` 成功：`https://vuejs.org/guide/introduction.html` → `web-Introduction-Vue-js.weblink`（format=web）。
- frontend `localhost:5173` 200。
- 后端 Uvicorn `boke_started`, host 127.0.0.1, port 8765, data_root `C:\Users\adminT\BokeData`, llm=demo。

**阶段完成摘要**：V1.2 全部功能已落地并通过构建与回归验收，服务已启动（frontend :5173 / backend :8765），待用户最终验收。

## 2026-08-28 — MVP 完善：账号 / 个性化 / 收集去硬编码 / 布局

**阶段目标**：按 `req-alignment-2026-08-28-kb-blog.md` 定稿需求补齐 MVP 能力，并修复工具环境阻塞。

**关键决策（ADR）**
- 账号信息以知识库根目录 `account.md`（Markdown frontmatter）为单一事实来源，前端通过 `/api/account` 读写；头像存 `devdata/avatars/`，经 `/api/static` 静态服务访问。
- 收集功能由后端扫描 `collect` 目录返回真实文件清单（`/api/kb/collect`），前端不再硬编码；CLI `seed` 生成 4 个演示文件（md/pdf/txt）。
- 个性化（强调色/圆角/密度/背景强弱/背景动效/留白）由 `ui` store 管理并持久化 localStorage，经 Desktop 的 CSS 变量实时下发；背景强度通过 `--bg-str` 乘入渐变透明度，动效开关通过 `data-bg-effect` 关闭光斑动画。
- 布局宽度：博客三栏舞台上限 2000px、两侧卡片默认 300px；知识库留白默认 100px 可 ±90（10~190）调节、左栏默认 335px。列宽经 CSS 变量 `--bl/--br/--b-l/--b-r` 同步，舞台宽度 `--sw` 实时跟随拖拽。

**产出物**
- 后端：`server/app/knowledge/account_service.py`、`collect_service.py`，路由 `routers/account.py`、`routers/collect.py`，`config.py`/`main.py`/`schemas.py`/`cli/main.py` 扩展。
- 前端：`stores/ui.ts`（个性化+布局）、`stores/account.ts`、`stores/kb.ts`（收集改 API）、`api/account.ts`、`api/collect.ts`、`api/client.ts`（upload）、`SettingsDrawer.vue`（个性化+账号）、`BlogLeft.vue`（卡片+方形圆滑头像+条件显隐）、`TopBar.vue`（账号头像）、`Desktop.vue`（CSS 变量下发）、`app.css`（布局/背景变量）。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（174 modules，3.18s）。
- 接口冒烟（经 dev 代理 localhost:5173）：账号查询 ✓、收集列表 4 项 ✓、头像上传返回 `/api/static/avatar-*.png` ✓、静态访问 HTTP 200 ✓。

**阶段完成摘要**：本轮 6 项任务全部完成，环境已恢复（Toolhost 阻塞解除）。待用户预览确认后可继续后续迭代。

## 2026-08-29 — 设置视图重构 + 布局/头像修正

**修改触发源**：用户预览反馈 3 条（头像太小、两侧空白溢出窗口、设置需改为「左栏分类+中间配置」）。

**改动摘要**
- 头像：博客左栏头像改为近乎占满容器（width 100% + aspect-ratio 1:1），方形圆滑不变，首字母占位字号加大。
- 布局溢出修复：原 `--x` 在 `:root` 求值，导致知识库舞台宽度按未覆盖的 `--side-w:0px` 计算（1600+583+24=2207px 溢出窗口）。将 `--x` 移到 `.desktop` 元素求值，使 `--side-pad/--side-w` 各模式覆盖生效；知识库留白 100px 时舞台约 1720px，正常收于窗口内。
- 设置重构：废弃右侧抽屉 `SettingsDrawer.vue`，新增全屏设置视图 `SettingsView.vue`（data-mode=settings）：左侧分类导航（个性化/账号/API 配置/博客配置），中间配置面板。顶栏设置模式下显示「完成设置」入口；博客/知识库顶栏齿轮与头像均打开设置。
- 新增配置项：博客三栏总宽上限（1200~2400，默认 2000）、博客左右栏宽度（200~420，联动拖拽）、显示分类/标签开关（博客侧边卡片 v-if 联动）；API 配置面板（服务商/Base URL/API Key/模型，localStorage 本地保存，演示模式提示）。
- 自检：vue-tsc 通过；vite build 通过；vite dev 热更新生效。

## 2026-08-29 — M1~M3 实施（设置两层/组件系统/展示与关于/收集-LLMwiki）

**依据**：`pages-design-v1.3` 定稿文档，按 M1→M3 分期实施；展示页按用户要求做简单版（介绍本项目）；M4（LangChain AI）待用户决定。

**M1（两层设置 + Vditor）**
- `ui store` 重构为两层模型：作者默认（localStorage `boke-ui`）+ 访客会话（sessionStorage `boke-ui-session`，退出即删），读取优先级 会话>作者；博客下拉面板写会话层，知识库设置写作者层。
- 新增 `BlogPanel.vue`（博客个性化下拉面板：主题/强调色/字号/三栏宽/组件开关/重置）；知识库设置新增「知识库布局」分类（留白 10~190、左右栏 200~420，默认对称 300）。
- Vditor 所见即所得：`EditorVditor.vue`（WYSIWYG 默认 + 即时渲染/分屏切换 + 图片上传），打开文档直接编辑（kb.openDoc 默认 editing），Ctrl+S 保存；后端新增 `POST /api/upload/image`（落 `images/`，`/api/images` 静态）。
- 博客首页默认双栏（layout 默认 cols-2）。

**M2（组件系统 + 详情目录 + API Key）**
- 侧栏组件系统：`widgets/registry.ts`（系统组件清单 + 默认清单）、`WidgetBox.vue`（统一渲染，分类/标签/形态/统计/最新发表/活跃度/音乐占位）、博客左右栏组件驱动；设置中心「博客配置 → 侧栏组件管理」（启用/换栏/排序/预览遮罩）。
- 文章详情页三栏：`TocPanel.vue` 目录侧栏 + 标题锚点（markdown.ts heading id）。
- API Key 列表：`apiKeys` 数组模型，设置中心增删改启停（作者层 localStorage）。

**M3（展示/关于/收集-LLMwiki）**
- 关于页：`about.md` 事实来源 + `GET /api/about` + `AboutView.vue`。
- 展示页简单版：`/showcase` + `ShowcaseView.vue`（左栏项目卡片 + 右栏展示区，介绍本项目 boke，预留 /api/projects 扩展）。
- 顶栏导航改 首页/展示/关于（路由跳转，去友链）。
- 收集：`POST /api/kb/collect/upload` + `import`（转存为记录）+ `to-wiki`（摄入 LLMwiki），KbMid 收集视图支持上传/选中详情/转存/摄入。
- 修复既有 bug：`embedder.embed_batch` 模块级函数缺失导致 LLMwiki 摄入 500。

**自检**：vue-tsc 通过；vite build 通过（Vditor 独立懒加载 chunk，主包 81KB）；全链路接口冒烟通过（about/collect/upload/import/to-wiki/blog meta/posts/detail toc=3/account/llmwiki）。

## 2026-08-29 — 展示/关于三栏化 + 博客配置组件卡交互

**修改触发源**：用户需求对齐（已确认）——

1. 展示/关于基于现有三栏布局骨架组合：展示页左列=选择栏，中列+右列合为一整个区域；关于页左右列=真实博客侧栏，中列=关于内容。
2. 博客配置：保存/取消移到组件卡片顶部栏（逐组件独立保存）；右侧预览区背景加区分度、上下间距拉大；伴随设置可收缩。

**改动摘要**（详见 `change-20260829-settings-preview-navfix.md` 第八节）
- `views/ShowcaseView.vue`：舞台改两列 `var(--b-l) 1fr`；merged 区内 hero 通栏，下方正文居左、项目信息卡靠右（`.sc-split`）。
- `views/AboutView.vue`：重写为三栏，左右 `<BlogLeft/>`/`<BlogRight/>`，中列 about 卡。
- `widgets/WidgetConfig.vue`：移除底部大按钮，暴露 `save/revert/dirty`。
- `components/Ui/SettingsPanel.vue`：组卡顶部栏加紧凑「保存/取消」（未改动 disabled）+ 分隔线；伴随设置可收缩（`wd-set` open 态，折叠隐藏，未存显示「待保存」胶囊）。
- `components/Ui/SettingsPreview.vue`：`.pv-sidecard` 斜纹底+虚线框，gap/内边距/顶部间距拉大，`.pv-rcard` 卡片化。

**关键决策（ADR）**：逐组件独立保存（非全局批改）；伴随设置默认展开、可收缩；预览区用斜纹淡底+虚线框制造区分度。

**自检**：vue-tsc 通过；vite build 通过（205 模块）。不改接口/数据模型/主题变量，无新增 localStorage schema。

## 2026-08-29 — 伴随设置默认收起 + 图层主题统一 + 编辑器修复 + 预览区重构

**修改触发源**：用户 5 点反馈——

1. 伴随设置默认关闭。
2. 中间区域每个组件显示完整组件形态，背景与组件颜色需有区别。
3. 博客配置右侧展示区域不需要容器和下方文字提醒，调整顺序改为按钮。
4. 记录中间编写区域有 bug，且会与设置页面重叠。
5. 分清图层（1 背景 / 2 内容面 / 3 顶栏与重点容器），个性化中可调图层2透明度，解决部分元素不随主题变化的突兀问题。

**改动摘要**
- 图层架构（需求 5，续上轮）：`ui store` 新增 `l2Opacity`（默认 96）独立驱动图层2；`App.vue` 拆出 `--l2-a/--l3-a`；个性化面板新增「图层·内容面通透度（图层2）」「图层·顶栏通透度（图层3）」两档滑杆。
- 主题统一：全站 40+ 处硬编码 `background:#fff / #f5f5fb` 替换为 `var(--paper)` 或 `color-mix(in srgb,var(--paper) …)`（`app.css`、`ShowcaseView`、`KbMid`、`SettingsPanel`、`SettingsPreview`、`WidgetConfig`），确保暗色模式下卡片/输入框/工具栏/阅读区不再刺眼白块；开关滑块、背景粒子等刻意保留纯白。
- 伴随设置默认收起（需求 1）：`isSetOpen` 改为 `openSet[w.id] === true`，未点击时折叠，顶部「保存/取消」仍可用。
- 中间组件舞台（需求 2）：`wd-body` 背景改为品牌斜纹+深色渐变舞台底（明暗主题均与卡片产生反差）；`wd-boxcard` 宽度跟随真实博客侧栏（`ui.cols.b_l/b_r`）。
- 博客配置右侧预览（需求 3）：`SettingsPreview` 侧边栏子项去掉 `.pv-sidecard` 容器框与底部说明文字，拖拽排序改为每卡右侧「上移/下移」按钮（复用 `ui.reorderColumn`）。
- 编辑器与重叠修复（需求 4）：`EditorVditor` 修复两处致命问题——(a) mode 子工具栏传了字符串数组，Vditor 构造时抛 `TypeError: Cannot create property 'level' on string` 导致编辑器整体不渲染，改为 `{name,tip}` 对象数组；(b) `lang:'zh_CN'` 默认从 unpkg CDN 拉取 i18n（无网/内网 404 空白），改为本地 `import 'vditor/dist/js/i18n/zh_CN.js'` + `options.i18n` 跳过网络请求。重叠防护：`KbMid` 编辑器 `v-if` 显式限定 `g==='mine'`，`.kb-view` 加 `position:relative` 与激活层 `z-index:1`，编辑态切换设置时编辑器整体卸载，杜绝 Vditor fixed 层残留。

**关键决策（ADR）**：图层2通透度独立于顶栏（玻璃）单独调节；编辑器语言包本地化（不再依赖 CDN）；编辑器渲染以分组为硬前置条件。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过（EditorVditor 独立 chunk 306KB，含本地 i18n）；浏览器实测：伴随设置默认折叠 ✓、右侧按钮排序即时生效 ✓、暗色主题下卡片/输入框/预览卡全部随 `--paper` 变化 ✓、编辑态→设置切换后 `.vditor-wrap` 完全卸载无重叠 ✓。

## 2026-08-29 — 博客三视图就地切换 + 图层系统扩展 + 组件左右布局 + 文章就地详情

**修改触发源**：用户 4 点反馈——

1. 侧边栏管理每个组件采用左右布局：左侧配置、右侧展示完整形态。
2. 博客顶栏顺序改 首页/关于/展示，三视图就地切换（非换页）：关于从下方加载上来（异步）；展示为左侧间隙消失融为容器、中间向右扩展覆盖右侧。
3. 每个图层可设置：图层1壁纸（图片/透明度/玻璃模糊）；图层2扩展覆盖博客三栏、知识库三栏与顶栏、设置面板；图层3预留花活（音乐碟片/歌词/统计弹窗图表）。
4. 文章详情完全显示在中间区域；新增「目录」组件进右侧，点击定位章节；异步只更新需要的部分。

**改动摘要**
- 就地切换：`ui store` 新增 `blogView`（home/about/showcase）与 `setBlogView`；`TopBar` 导航改为按钮组（首页/关于/展示），不再走路由；`BlogView` 重构为 `<Transition mode="out-in">` 三视图：关于从下方上滑进入、展示从左侧 scaleX 展开（左栏合并容器 + 中右合并区）。新增 `BlogAbout.vue`、`BlogShowcase.vue`（展示数据抽到 `blog/showcase-data.ts`，旧 ShowcaseView 复用）。
- 文章就地详情：`blog store` 新增 `openPost/closePost/currentPost/postLoading`；`PostCard` 点击改为就地打开（不再 router.push）；`BlogMain` 增加详情态（返回/标题/元信息/Markdown 渲染，进入淡入上滑）；注册表新增 `toc` 目录组件（右侧栏，`WidgetBox` 渲染 `TocPanel`，读取 `currentPost` 目录，点击 scrollIntoView）；`ui.restore` 为老配置自动补插 `toc` 组件。
- 图层系统：图层1 新增 `bgImage/bgImageOpacity/bgBlur`（上传走 `/api/upload/image`），`Desktop` 渲染 `.bg-wall`（cover/透明度/filter blur），个性化面板新增「图层1·背景壁纸」块；图层2 扩展 `--l2-a` 覆盖 `.kcol`（知识库三栏）、知识库顶栏、博客下拉面板（博客三栏此前已覆盖）；图层3 说明文案改为「预留花活层」，顶栏通透度保留。
- 组件左右布局：`.wd-card` 改为顶部操作栏 + `.wd-split` 左右两栏（左 `wd-config` 配置常驻、右 `wd-body` 舞台 + 真实栏宽 300px 预览）；移除伴随设置折叠；面板 `overflow:auto` 支持窄列横向滚动。

**关键决策（ADR）**：博客三视图就地切换保留旧路由（`/showcase`、`/about`、`/post/:id`）作深链兼容；目录为可配置组件（可增删/排序），默认启用并迁移补插；壁纸与图层均为作者层持久化。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：导航顺序 首页/关于/展示 ✓、关于/展示就地渲染与过渡 ✓、文章就地打开 + 目录组件联动 + 点击定位（scrollerTop 变化）✓、壁纸层渲染（opacity/blur）✓、知识库三栏与顶栏随 `--l2-a` 通透 ✓、侧边栏管理左 250px 配置 + 右 300px 完整预览 ✓、老配置自动补插目录组件 ✓。

## 2026-08-29 — 需求对齐后修正：只中间变动切换 + 组件两容器 + 三栏间距

**修改触发源**：用户反馈 3 点（先对齐后实施）——

1. 侧边栏组件卡为左右两个独立容器：左侧容器含操作栏（保存/取消/换栏/排序/启停）与配置，右侧容器展示组件在博客中的真实样式与状态；设置页右侧继续展示博客侧栏排序与组合效果。
2. 首页↔关于切换时左右侧栏不得重挂载/闪烁，只中间区域变动（关于从下方上滑）。
3. 展示视图保留左合并 + 中右扩展动效；另排查博客两侧与中间间隔过大。

**改动摘要**
- `BlogView` 重构：常规三栏（首页/关于）共用同一 `bv-cols` 分支，`BlogLeft/BlogRight` 常驻同一实例；仅 `b-mid` 内 `<Transition name="mid">` 在 `BlogMain`（首页信息流）与 `BlogAbout`（关于卡片）间切换（关于 `translateY(70px)` 上滑进入）。实测切换后左右侧栏 DOM 节点保持不变（data-stamp 验证）。展示视图仍为独立分支，进入时从左侧 `scaleX` 展开。
- 三栏间距：`.bv-root` 移除 `gap`（列间只由 11px 拖拽条承担）；`.desktop{--x}` 舞台宽度公式去掉 `- gap*2`，两侧留白由 28px 收敛到 16px（= side-pad）。
- 组件卡：操作栏（标题 + 保存/取消 + 换栏 select + 上/下移 + 删除 + 启停）并入左容器顶部，左容器含操作栏与配置体、右容器为舞台展示（真实栏宽 300px）；`.wd-split` 网格 `minmax(250px,290px) minmax(0,1fr)`、最小宽 640px，面板横向滚动兜底。

**关键决策（ADR）**：首页与关于共享左右侧栏实例（不重挂载）；展示视图维持特殊布局分支；列间隔统一由拖拽条承担。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：三栏间距 11px、舞台留白 16px ✓；首页→关于左右侧栏 DOM 保持同一节点 ✓、中间仅切换为 `.ab-card` ✓；展示视图 grid 300px+868px ✓；组件卡左容器 290px（含操作栏 7 控件）+ 右容器 350px（预览 300px）✓。

## 2026-08-29 — 组件三套方案 + 两独立容器 + 精选项目配置 + 活跃度优化 + 个性化修复

**修改触发源**：用户 5 点反馈——

1. 组件卡的两个容器要分开、四周圆角；右容器就是真实组件大小和颜色。
2. 个性化中有不可用的调节项。
3. 首页欢迎语下方项目（展示中的项目）需可在设置中配置。
4. 每月活跃度格子太小且无月份显示；目录组件首页不需要，进文章详情页才有。
5. 组件栏按页面分三套方案：首页 / 详情 / 关于。

**改动摘要**
- 组件三套方案（核心）：`WidgetItem` 增加 `page: 'home'|'detail'|'about'`；`widgetPage` 管理页签 + `pageWidgets/widgetsOf` getter；`saveWidgets/toggleWidget/addWidget/removeWidget/reorderColumn/toggleWidgetSession` 全部按页面方案作用域；`defaultWidgetsFor(page)` 生成默认（详情含目录，首页/关于不含）；restore 迁移：老配置归首页、首页目录移至详情、三页缺失自动补齐（详情若仅剩目录则用完整默认）；会话层 key 改 `${page}:${id}` 并兼容旧 key。
- 组件卡：改为两个独立四周圆角容器（gap 14px）：左容器=操作栏+配置（圆角卡），右容器=`widget-c` 真实组件样式（圆角/阴影/300px 栏宽），不再套舞台背景。
- 侧边栏管理：新增页面方案页签（首页/详情/关于），各自独立增删/排序/配置；右侧预览联动当前方案。
- 目录组件：首页方案默认不含，仅详情方案渲染（点进文章详情页右侧出现目录）；BlogLeft/BlogRight/BlogPanel 按当前渲染页（详情/关于/首页）取方案。
- 首页精选项目：`showHomeProject/homeProject`（默认显示 boke）；博客配置 → 首页精选项目块（开关 + 展示清单卡片选择）；BlogMain 的 proj-show 改为配置驱动（数据同展示页）。
- 每月活跃度：格子 8→12px、间距 3→4px、每列顶部月份标注（`hw-month`，与上月不同才显示）。
- 个性化修复：壁纸不透明度/玻璃模糊在未上传壁纸时 disabled（提示先上传）；移除个性化里与「知识库布局」分类重复的留白块。

**关键决策（ADR）**：三套方案共享类型 id、以 `page` 字段区分（渲染按页过滤，操作按管理页签作用域）；目录组件天然归属详情方案；会话层开关按 `${page}:${id}` 记录。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：首页无目录 / 详情页有目录（`.toc-panel` 出现）✓；侧边栏管理三页签（首页 7 组件、详情 8 组件含目录）切换独立 ✓；组件卡两独立圆角容器（左 300px 圆角卡 + 右 `widget-c` 300px 真实样式，gap 14px）✓；首页精选项目设置块（开关+4 卡片选择）✓；活跃度格子 12px + "8月" 月份标注 ✓；壁纸滑块无壁纸时 disabled ✓。

## 2026-08-29 — 组件卡布局 / 图层覆盖补齐 / markdown 行号 / KB 文件夹 / 活跃度 7 列 / 访问统计组件

**修改触发源**：用户 6 点反馈——

1. 组件卡左容器约一半宽、两容器上下居中、之间加分隔线。
2. 图层1壁纸看不到（透明度不可用）；图层2未覆盖博客左栏组件、记录编辑区、AI 对话区、LLMwiki 部分；LLMwiki 中栏需重设计。
3. markdown 语法（斜体/分隔线等）样式缺失；阅读需 IDE 式行号（每 1/5/10 行可调）。
4. 记录/收藏支持文件夹（创建/拖拽/颜色）与文档删除。
5. 每月活跃度从左到右 7 列 = 周一~周日。
6. 新增访问统计组件（访问次数/运行时长/全站浏览/近期活动）。

**改动摘要**
- 组件卡：`.wd-pair` 改 `1fr 1fr`（左约一半）、`align-items:center` 垂直居中、`::before` 中间竖分隔线；左容器圆角卡保持。
- 图层：Desktop 加 `has-wall` class，有壁纸时 `.bg-base` 只保留光斑（透明底），壁纸可见且透明度/模糊生效；图层2 覆盖补齐——`.lcard`（博客左栏组件）、`.reader/.reader-top`、`.ds-frame/.ds-titlebar/.ds-input/.msg.ai .bubble`（AI 对话）、`.wiki-read/.wr-head/.wr-doc/.wchunk`（LLMwiki）、`.cf-detail`、Vditor `.vditor-content`（编辑区）全部改为 `--l2-a` 透明 + blur；LLMwiki 中栏重设计为阅读区全宽（词条列表保留左栏，导入移入顶部）。
- markdown/行号：`.md-doc` 增强 em/strong/del/hr（渐变分隔线）/table 样式；新增 `docLineNos/docLineStep`（默认开、每 10 行），博客配置 → 文章阅读可开关与选 1/5/10；文章详情 `po-body` 加 `.md-gutter` 行号列（IDE 式，间隔显示）。
- KB 文件夹：后端 `DocUpsert/DocOut/DocListItem` 加 `folder`（经 doc_meta 持久化，list 返回 folder）；kb store 加 `folders`（本地持久化）、`createFolder/removeFolder/setFolderColor/renameFolder/moveDocFolder/removeDoc`；KbLeft 记录树按文件夹分组（色点可点击循环换色、hover 删除文件夹/文档、拖拽文档入文件夹或未分组、顶部新建文件夹）。
- 活跃度：`monthGrid` 转置为 `dayCols`（WEEK_ORDER 周一~周日），7 列顶部星期标签（一~日）。
- 访问统计组件：注册表新增 `visit`（默认启用），WidgetBox 渲染访问次数（localStorage 累计）、本次运行时长（计时器）、全站浏览、近期活动列表。
- 环境：后端以 `BOKE_DATA_ROOT=server/devdata` 重启（此前误用默认 BokeData），数据目录恢复正确。

**关键决策（ADR）**：文件夹归属存文档 `doc_meta.folder`（后端小改、SQLite 索引天然持久化），文件夹元数据（名称/颜色）存前端 localStorage；行号按源 markdown 行数近似对齐渲染行（标题/列表错位可后续精修）。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：组件卡 340+340、align center、分隔线 1px ✓；壁纸层渲染 + has-wall 透明底 ✓；记录树文件夹创建/拖拽（未分组 5→4→5 回滚）/改色（#5E5CE6→#30D158）/删除文件夹 ✓；活跃度 7 列星期标签 ✓；文章行号 11 行、间隔显示 1/10 ✓；LLMwiki 中栏阅读全宽 + 导入移顶 ✓；访问统计可添加 ✓。

## 2026-08-30 — 玻璃体系重构（去模糊/淡色相/范围收敛）+ 组件卡横线 + 动效优化 + 编辑器残留修复 + 活跃度宽度

**修改触发源**：用户 7 点反馈——

1. 图层2只改大容器，不改变文字和小组件（按钮/输入框等）。
2. 侧边栏管理上下组件间加横线，左右间不需要横线。
3. 个性化图层2加入很淡的色相，区分白色与白色。
4. 透明度效果优化：当前雾蒙蒙，改毛玻璃/玻璃效果，不需要模糊。
5. 大页面变化间动效优化，不生硬。
6. Bug：编辑器页面与设置页面重合（编辑残留，点设置后中间下方显示部分编辑器内容）。
7. 每月活跃度热度未用尽组件宽度，只显示在左半边。

**改动摘要**
- 玻璃体系重构（x3+x4）：`:root` 新增 `--glass-bg`（paper 混 `--l2-tint` 品牌色相）与 `--glass-sheen`（顶部高光渐变）；ui store 新增 `l2Tint`（0~30 默认 8）+ `setL2Tint`，App.vue 下发 `--l2-tint`；所有玻璃容器（kcol/widget-c/lcard/blog-main/顶栏/BlogPanel/reader/ds-frame/wiki-read/wr-doc/独立页顶栏）统一为「高光渐变 + glass-bg×通透度 + `backdrop-filter:saturate(1.6)`」，彻底去掉 blur（不再雾蒙蒙）。
- 图层2范围收敛（x1）：仅大容器随通透（上述列表），内部细节回退实底——`.ds-input`/`.ds-input textarea`/`.ds-titlebar`/`.msg.ai .bubble`/`.wchunk`/`.cf-detail`/Vditor `.vditor-content` 恢复 `var(--paper)` 实底。
- 个性化（x3）：图层2块新增「淡色相」滑杆（0~30%，混入品牌色，白色之间更易区分）。
- 组件卡（x2）：移除 `.wd-pair::before` 左右竖线；`.wd-card` 改为上下组件间横线分隔（`border-bottom`，末卡无边框）。
- 动效（x5）：视图切换与模式切换统一 `cubic-bezier(.16,1,.3,1)`（更柔）、时长拉长（bv 0.55s / mid 0.5s / layer 0.5s）、进出带轻微缩放/位移；`.layer-blog/.layer-kb` 由 `display:none` 改为 `visibility+opacity+transform` 过渡（模式切换有动效）。
- 编辑器残留（x6）：`.vditor-wrap` 加 `isolation:isolate;position:relative;z-index:0` 防渲染残留溢出到设置页；编辑区恢复实底 paper。
- 活跃度（x7）：`.heat-grid{width:100%}`、`.hw{flex:1;align-items:center}`，7 列均分铺满组件宽度，格子居中。

**关键决策（ADR）**：玻璃统一为「高光渐变 + saturate（无模糊）」风格；图层2通透与淡色相只作用于大容器，细节元素实底保证文字/按钮清晰；模式切换用 visibility 过渡替代 display:none。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：顶栏/卡片 backdrop-filter=`saturate(1.6)`（无 blur）+ 高光渐变 ✓、`--l2-tint=0.08` 淡色相 ✓、组件卡左右无竖线 + 上下横线（末卡无边框）✓、活跃度 7 列均分铺满（列宽 29px、格子居中）✓、编辑区实底 + isolate ✓。

## 2026-08-31 — 第 8 轮：展示页 iframe 重构 + AI 服务统一管理 + 记录/LLMwiki 交互

**阶段目标**：按用户 5 点反馈重构展示页、落地收集真数据、优化记录左/右栏交互，并把 LLMwiki 右栏改为 AI 管理员。

**修改触发源（用户原话摘要）**
1. 展示页右侧改一个大的容器，上传一个 HTML 介绍项目，后续只做增删关系；左侧卡片只显示项目名，右侧放 GitHub + 下载；项目名/链接/下载文件在设置中配置。
2. 知识库收集功能还只是硬编码，没有实际内容。
3. 记录左侧区去掉"未分组"标识；点加号可选新建文件或文件夹；鼠标放上去右侧叉号去掉。
4. 下方"新建"改为"新建文档"。
5. 记录右侧 AI 对话重做：去除 deepseekharness 一行、下方不设横线分割、对话框分两个区域、发送按钮入输入框内右下角、下方加号支持添加文件与更多、切换服务（deepseekharness / deepseek 官网）；LLMwiki 右栏改为 AI 管理员（本项目维护 llmwiki 的 agent），后台统一管理 AI；LLMwiki 需呈现整理日志（哪些文档已进入知识库）与 RAG。

**改动摘要**
- 展示页：新增 `showcase` 后端路由（manifest.json + html/ + dl/ 文件化清单；`/api/showcase` 项目 CRUD、`{pid}/html` 上传/同源 iframe 服务、`{pid}/download` 上传下载包）。前端 `BlogShowcase.vue` 重构为左卡（项目名 + GitHub/下载 图标）+ 右侧单一大容器整页 iframe；项目名/链接/下载包在「设置 → 博客 → 展示」统一配置。`main.py` 将 `X-Frame-Options` 改为 `SAMEORIGIN` 以允许同源 iframe 嵌入。
- 收集去硬编码：收集文件清单由后端扫描真实目录返回（沿用既有可能），本地文件预览 MVP 提示。
- 记录左栏：去除两级"未分组"标题；分区「＋」弹出菜单支持「新建文档/新建文件夹」；行级删除叉号移除（统一走右键菜单「打开文件所在位置/删除」）；底部按钮改为「新建文档」。
- 记录右栏 AI（`AiPanel.vue` 重做）：分区域1消息/区域2输入工具条；发送按钮内嵌输入框右下角；输入区下方加号菜单（添加文件 / 切换服务 / 清除对话）；服务切换支持 Boke Agent / DeepSeek Harness（连接态占位）/ DeepSeek 网页端（右侧 iframe 嵌入官网）；底部工具条去掉横线分割。
- LLMwiki 右栏（`AiAdmin.vue`）：AI 管理员面板，含「整理日志」与「RAG 对话」两页；整理日志展示 记录/收集 → 已进入知识库 的状态清单（绿点=已进入，＋挑选进入、× 移除，支持增量出入）。
- 后端 AI 管理（`ai.py`）：`/api/ai/services` 服务注册表 + `/api/llmwiki/ledger` 进入知识库管线 + `ingest-source`/`evict-source` 增删控制；`llmwiki_service.import_to_wiki`（collect）/ `collect_service.import_to_wiki` 支撑。

**关键决策（ADR）**
- 展示页以"上传 HTML + 下载包"文件化清单为事实来源，前端只做渲染与配置增删，符合"后续只做增删关系"。
- AI 服务区分为 agent（Boke，维护 llmwiki，有整理日志）／connector（DeepSeek Harness，需本地插件连接）／web（DeepSeek 网页端，右侧打开）三类，前端按 kind 动态渲染。
- 知识库"进入"通过目录/文件占位 + wiki 词条推导（`kb-{id}.md` 前缀识别记录），支持挑选、增量、移除。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；后端 `.venv` 导入 `app.main` 成功（19 条路由，含 showcase/ai）；依赖方法（llmwiki/collect/personal 各接口）均存在。

## 2026-08-31 — 第 9 轮：AI 设置页 + 图层玻璃效果可切换 + 全局字号 + 展示上传可达

**修改触发源（用户原话摘要）**
1. 当前右侧区域的没有变化。设置中添加 AI 设置，和 AI 相关的一些设置放置到其中。
2. 图层2、图层1 的效果可以选择：玻璃效果、液态玻璃效果等。
3. 字体调节没有用。
4. 设置中展示关于项目的设置不可用，没有上传文件处，也没有上传 HTML 处。

**改动摘要**
- 设置新增「AI 设置」页（`SettingsPanel` + `SettingsNav` 导航 + `SettingsTab['ai']`）：默认对话服务（Boke Agent / DeepSeek Harness / DeepSeek 网页端）、Harness 地址、网页端 URL、显示工具调用记录开关，全部持久化 localStorage；`AiPanel` 默认服务读 `ui.aiDefault`，并提供「进入 AI 设置」入口。
- 右侧预览修复（点1）：`SettingsPreview` 标题映射补 `ai`；新增 AI 设置预览区块（默认服务 + 三类服务地址 + 工具记录开关）——此前切到 AI 页右栏为空，正是"右侧区域没有变化"的根因。
- 图层玻璃效果可切换（点2）：ui store 新增 `glassType`（glass/liquid/solid）、`data-glass` 根属性 + `app.css` 三种样式（玻璃=saturate 通透；液态=轻 blur+更亮高光+描边；实底=去玻璃、各层不透明）；个性化页加「图层 · 玻璃效果」分段选择器；预览芯片实时显示当前玻璃类型。
- 全局字号修复（点3）：`.md-doc` 设 `font-size:var(--fs)`；新增 `.vditor-wrap .vditor-content .vditor-reset, .vditor-wrap .vditor-ir pre.vditor-reset{font-size:var(--fs)}` 让 Vditor 编辑器正文跟随全局字号——此前仅 body 生效、编辑器保持 Vditor 默认 16px，正是"字体调节没有用"的根因。
- 展示上传可达（点4）：后端 `showcase.py` 已提供项目 CRUD + HTML/下载包上传（manifest.json 文件化清单）；前端 `SettingsPanel` 展示子页空清单时自动展开「新增项目」表单（含上传说明提示），项目卡内提供「介绍 HTML」与「发布包」上传入口，缺说明文案补齐。

**关键决策（ADR）**：玻璃效果以「单一 glassType + 根 data-glass 驱动」实现，三类风格切换只改 CSS 变量，不开新状态；字体统一以 `--fs` 为单一来源下发到 body/阅读区/编辑器三处，避免局部硬编码覆盖；展示上传遵循"文件化清单、前端只做关系"。

**自检**：`vue-tsc --noEmit` 通过（本轮改动无 TS 错误）；`vite build` 通过；后端 `.venv` 已确认主路由注册 showcase.router。待用户重建/刷新后预览确认。


## 2026-08-31 — 第 10 轮：记录侧 AI 对话重做落地 + 首次全栈审计与关键修复

**修改触发源（用户原话摘要）**
1. 记录右侧 AI 对话重做：去除 deepseekharness 冗余行、右侧下方不设横线分割、对话框分两个区域、发送按钮置于输入框内右下角、下方加号支持「添加文件及更多 / 切换服务」，服务仅保留 DeepSeek Harness / DeepSeek 官网；LLMwiki 右侧区域改为「AI 管理员」。
2. 收集功能内容仍有大量硬编码，文件非真实文件不可查看。
3. Markdown 编辑区域暗色模式下文字看不清。
4. 全面梳理当前功能与设计、理清每页功能与逻辑、架构与文件结构排查，检查不足与 bug，不确定处询问。

**改动摘要**
- 点1 AI 对话重做（回顾+确认落地）：\AiPanel.vue\ 重写为两个区域（消息区 + 停靠区），发送按钮内嵌输入框右下角，输入区加号菜单（添加文件 / 切换服务 / 清除对话），服务仅 2 个外部服务（DeepSeek Harness / DeepSeek 官网）——Boke Agent 退出记录侧，作为 LLMwiki 专属「AI 管理员」\AiAdmin.vue\（整理日志 + RAG 对话）按 \group==='wiki'\ 自动呈现于右栏；\KbRight.vue\ 保留「AI对话/目录」标签页，目录仅对 mine 生效。
- 点2 收集去硬编码（回顾+确认落地）：后端新增 \GET /kb/collect/content\（\collect_service.read_preview\），演示文件改为真实 md/txt/html 文本；中栏 \KbMid.vue\ 有上传（底部「上传」）/预览/转存为记录/摄入 LLMwiki；HTML/文本在线渲染、二进制格式提示不可预览。
- 点3 暗色可读性：\pp.css\ 为暗色 Vditor 正文/引用/链接/代码/删除线补高对比度色。
- 点4 全栈审计（Agent 47278113 输出）：见修复清单。

**本轮修复（审计 → 代码）**
- 高：SSE 契约断裂 → \gent.ts\ 归一化后端 {event,data} 为扁平 StreamEvent（plan_start/tool_call/sources/delta/done），修复「AI 对话回答恒空」这一核心功能 bug。
- 高：收集侧 \scope='collect'\ 后端未实现 → \AiPanel.vue\ 统一查 personal 域。
- 中：AI 设置未接线 → \AiPanel.vue\ 官网 iframe/「在浏览器打开」改读 \ui.aiWebUrl\。
- 中：收集 HTML 预览 v-html 未消毒（XSS）→ \KbMid.vue\ HTML 分支加 DOMPurify 白名单。
- 低：顶栏「dsh · 已连接」虚假徽标 → \TopBar.vue\ 改按 \ui.aiDefault\ 显示（官网网页 / Harness 未连接）。

**已知限制（本轮未改，留待后续）**
- LLMwiki 状态恒为 ready，「增量索引」body_hash 未使用（需差异 ingest 或删除多余状态）。
- FTS 查询用户 token 未转义（含操作符会 500）；chunks 检索为全表 Python 扫描。
- \kb.ts\ \yGroup\ getter 死代码；左右栏 Split min/max 不对称（179~380 / 200~420）。
- 无鉴权本地端点（ingest-folder 可读任意目录、open-folder 触发资源管理器）——绑定非回环/加鉴权前需收敛。
- 博客导航顺序为「首页/关于/展示」，与规范「首页/展示/关于」略有出入（用户未在本次确认是否需要调整）。

**自检**：\vue-tsc --noEmit\ 通过、\vite build\ 通过。待重建/刷新预览确认。

## 2026-09-01 — 第 11 轮：LangChain Agent 落地 + 全栈审计修复 + 文档更新

**修改触发源（用户原话摘要）**
1. 修复所有问题，并更新文档，要非常详细。
2. 继续 langchain 的 agent 开发，调研好的实现方式，多方考虑能力，给其加入 skill 和 tool、function。
3. 要有逻辑、顾全全局的修改，不偷懒、效果优先、架构清晰、代码规范、文件结构清晰、有兴趣重构的勇气。

**（一）后端审计修复**
- **D-5 LLMwiki 状态/增量索引**：新增 `llmwiki_docs` 表（status/body_hash/error/chunk_count/wiki_title）；重写 `llmwiki_service.ingest_item` 实现真实状态流转 `pending→indexing→ready/failed`，body_hash 相同且 ready 时增量跳过（省分块/向量化）；`list_wiki_docs` 按状态输出；`delete_wiki_doc` 全量清理（原始文件+向量+词条+元数据），支持重摄入与完整删除。
- **D-6 安全·本地文件系统**：新增 `security.py` — 环回守卫（`require_local_fs`，远端访问敏感端点 403，`BOKE_FS_EXTERNAL` 可放开）＋受控路径（`path_within/resolve_allowed` 限定数据根内，防目录穿越）；接入 `personal.open_folder/rebuild_index`、`llmwiki.ingest-folder`、上传落盘。
- **D-8 检索性能/注入**：`search_service` 新增 `_fts_query` 对用户 token 双引号包裹并转义（FTS5 注入安全）；`_bm25_llmwiki` SQL LIKE 预筛减全表扫描；个人层 `_bm25_personal` 走 FTS5 快路径 + 命中补载，消除 O(n²)。
- **E-1/E-2 低危**：`database.py` 加 `PRAGMA busy_timeout=5000`（WAL 写竞争等待而非报 locked）；`personal_service` 保存统一写 `body_hash`，与 LLMwiki 增量口径一致。
- 前端 **A-2 收尾**：`agent.ts` 透传 `skill`；`AiPanel` 记录侧显式 `general_qa`；`AiAdmin` 显式 `wiki_maintain` 并更新标题。

**（二）LangChain Agent 实施（skill + tool + function）**
- 依赖：安装并验证 `langgraph 1.2.11`、`langchain 1.3.18`、`langchain-openai`、`langgraph-checkpoint`。
- 调研：`create_react_agent` 已弃用，改用 `langchain.agents.create_agent`。
- `tools.py`（functions 原子层）：`@tool` 封装既有服务，8 工具 `kb_search/wiki_search/kb_read/wiki_read/kb_list/ledger_status/kb_ingest_into_wiki/kb_evict_from_wiki`；`ContextVar` 来源缓冲 + `ALL_TOOLS`；写回受 `agent_allow_write` 门控、未授权零副作用。
- `skills.py`（能力编排层）：四声明 `SKILL_TOOLS/WRITABLE/WRITE_TOOLS/SKILLS` + `resolve_skill/build_system_prompt/resolve_tools`；提示统一「基于来源回答、不确定不编造」。
- `langgraph_agent.py`（编排/流式层）：`create_agent` 按 skill 组装缓存；`astream_events`(v2)→`plan_start/tool_call/sources/delta/done`；`on_chat_model_end` 非流式兜底 + `usage_metadata` token 统计；HITL interrupt 骨架（`agent_hitl`+InMemorySaver）。
- `ledger.py`/`wiki_ops.py`：整理日志单源 + 写回统一实现，`routers/ai.py` 与 Agent 工具共用。
- `agent_service.py` 重构门面：`AVAILABLE && has_llm()` 判真否，异常回退 demo。
- 前端 `skill: 'general_qa' / 'wiki_maintain'` 显式传递。

**（三）文档更新**
- `docs/design/5-backend/ai-agent-design_v1.0.md`：更新为 **V1.1（已实施）**，按代码收敛 Tools/组装/事件/写回门/目录/验收。
- `docs/process/change-20260901-langchain-agent-and-audit-fixes.md`：新增审计修复映射 + Agent 实施 + 回归报告。
- `docs/process/INDEX.md`：登记变更记录与 ai-agent-design 状态。

**关键决策（ADR）**：写回以「工具级 `agent_allow_write` 门 + `need_approval` 事件标记」实现，HITL 单独由 `agent_hitl` 控制，避免默认开启造成交互复杂度；来源经 `ContextVar` 缓冲在 `tool_end` 聚合去重后统一 `sources` 下发，保证溯源一致且前端可复用；整理日志/写回下沉为单一来源（`ledger.py`/`wiki_ops.py`），路由与工具共用防漂移。

**自检**：后端 `.venv` 导入 `app.main` + `app.ai.*` 成功（langgraph AVAILABLE=True）；`agent_service.run/stream` 冒烟通过，事件序列满足契约；`vue-tsc --noEmit` 通过、`vite build` 通过（222 modules，5.2s）；未配置 `BOKE_LLM_KEY` 时走 demo（`has_llm()` 门控），配置后走真模型。

## 2026-09-02 — 综合改进落地（P2 剩余 + V1.2 新增）

**阶段目标**：按 `cankao-integration-layout_v1.2.md` 确认路线，完成 P2 剩余项与 V1.2 新增亮点，并回归验证。

**产出物**
- P2-② 收集批量上传 + 摄入状态流转（合并做）：`stores/kb.ts` 新增 `collectIngesting` + `uploadCollectFiles`/`ingestCollectFiles`；`KbMid.vue`/`KbLeft.vue` 多选/拖拽上传、摄入中动画 + 结果摘要。
- P2-③ 知识地图（内联 SVG）：新增 `web/src/kb/KnowledgeMap.vue`（自研力导向，无 D3/ECharts）+ `api/graph.ts`；`KbMid.vue` 词条区「阅读 · 知识地图」子导航，数据 ≥3 节点且 ≥2 边才显示入口。
- V1.2-③ 发布联动编译：`KbMid.vue` 记录编辑头「发布并编译」按钮，**复用 `wiki_ops.ingest_into_wiki('record', id)` 单一写回**，未新增重复端点。
- V1.2-④ URL 收藏：`collect_service.add_web_clip` + `.weblink→web` 格式 + `_web_preview`；`routers/collect.py` `POST /api/kb/collect/web`；`KbMid.vue`「收藏 URL」入口 + web 详情「打开链接」。
- V1.2-⑤ 词条详情更新记录：`wiki_detail` 返回 `compiled_at`；`KbMid.vue` 详情面板「📝 更新记录」行。

**关键决策（ADR）**
- 「发布联动编译」不新建写回端点，直接调既有 `/api/llmwiki/ingest-source`（`source_type='record'`），守住「wiki_ops 为写回单一来源（禁止各自复制逻辑）」的项目硬约束。
- URL 收藏以 `.weblink` 文件存 collect 目录，`_fmt` 映射为 `web` 类型；仅保存 url/title/description 元数据（不抓全文，离线/失败自动用主机名兜底），避免版权与体积问题。
- 知识地图只在内联 SVG 力导向、数据足够时渲染入口，不制造空壳；图源复用后端 `graph_service`（分类/标签/词条/概念 + 共现边）。

**自检 + 回归**
- `vue-tsc --noEmit` 无错误；`vite build` 通过（3.2s）。
- 后端 `app.main`/`collect`/`llmwiki`/`graph` + services 导入 OK；重启后 `/api/graph` 返回 11 节点/13 边。
- `POST /api/kb/collect/web` 抓标题成功（Introduction | Vue.js），列表 `url` 正确回填；`read_preview` web 卡片正常。
- `ingest-source(record)` 端到端成功（1 分块）；`wiki_detail.compiled_at` 正常返回。

**阶段完成摘要**：P2 剩余 2 项 + V1.2 新增 3 项全部落地并回归通过；设计文档更新至「全部完成」状态。服务已重启加载新端点（frontend :5173 / backend :8765）。

## 2026-09-06 —— 评审整改执行（P0 架构收敛 + P1 安全/补测）

承接 
eview-20260906-project-full.md，按「全部开始」执行全部整改项。后端 P0/P1 已完成并经全量回归。

**P0 架构单一来源（已完成）**
- knowledge/retriever/_bm25_score.py（bm25_tokenize/score_tokens/bm25_llmwiki/fetch_chunk）、
etriever/rrf.py（rrf）、knowledge/constants.py（统一 KIND_*）三处单一实现。
- 改正逆依赖：
etriever/bm25|vector|hybrid 不再 rom .. import search_service；search_service 删自带 _fetch_chunk 副本、BM25/RRF 走共享模块。
- 向量写回收口收敛：llmwiki_service.py、
ebuild.py 全部 ector_store.* 写回改经 storage/base.get_vector_storage() Protocol。

**P1 安全收尾（已完成，§1 修复表刷新）**
- SSE 工具异常脱敏（langgraph_agent 
esult_summary → 固定提示 + logger.exception）。
- CORS：llow_methods 显式收窄 + _warn_open_cors() 非本机通配告警。
- eval 评估集越界路径不回落绝对路径（返回固定文案）。
- commit message _sanitize_commit_message（限长200 + 白名单字符 + 压平空白/换行）。
- manifest.update_meta _META_WRITABLE 字段白名单收口。

**P1 补测（已完成）**
- 新增 	ests/test_p1_business.py（11 用例）：个人层 CRUD/鉴权/重建、博客公开投影、展示页 CRUD + 下载路径安全、图谱节点/边 + 作者鉴权、P1 安全加固定点。

**回归**：全量 pytest **58 passed**（原 47 + 新增 11）。评审报告 §0/§1/§2/§6/§7 已同步为完成态。

## 2026-09-06 —— 整改收尾（P2 前端全部完成）

按用户「全部开始」指令完成 P2（前端可维护性）全部子项，整改闭环。

**P2 前端完成**
- **拆分巨型组件**：`SettingsPanel.vue`（1212 行）仅保留核心设置，`博客配置`拆 `SettingsBlog.vue`、`基础设施`拆 `InfraSettings.vue`、`健康度看板`拆 `EvalDashboard.vue`。
- **设置双入口职责明确**：博客侧 `TopBar` gear → `BlogPanel`（云端会话级轻量个性化：主题/强调色/字号/侧栏组件，退出即还原）；知识库侧 `TopBar` gear/头像 → `SettingsNav`+`SettingsPanel` 全量设置（作者级），`SettingsNav` 新增 `基础设施`/`健康度看板` 分类，左栏「完成设置」退出。
- **接入 `/api/eval/*`**：新增 `api/eval.ts` + `EvalDashboard.vue`，健康度快照（索引/向量/事实源覆盖/FTS/图谱/Git/重建失败）+ 检索质量指标（BM25/向量/混合 三路 Hit@K/MRR/NDCG）；字段与后端 `health()`/`metrics()` 逐一对齐。
- **接入 `/api/settings/kb`**：`settingsApi.getKb/putKb` + `InfraSettings.vue`（索引后端/重建批size/启动重建/Git 版本化+自动提交+git_ignore/评估集路径/看板开关）。
- **前端单测基建（vitest）**：新增 `vitest.config.ts` + `test`/`test:watch` 脚本 + 依赖（vitest/@vue/test-utils/jsdom）；`ui.spec.ts`（双层持久化/数值钳制/restore 列宽 v2/gomode 登录门禁）、`markdown.spec.ts`（渲染/消毒/协议阻断/锚点/字数）—— **17 passed**。修 3 处测试断言偏差：wordCount CJK 逐字计 4、goMode 需先注入登录态、restore 测试需在建 store 后写存储。

**回归**：后端 pytest **58 passed**；前端 vitest **17 passed**；`web` 生产构建（vue-tsc + vite build）通过。评审报告 §7 已同步 P2 为 ✅ 完成态。

## 2026-09-06 —— 设置中心重设计 1.0 收尾：G4 Harness 调用记录 / G5 切分策略框架 + Schema 高级编辑 / G6 向量库现状

上一轮遗留项（G4/G5/G6）全部落地，设置中心重设计 v1.0 四大未落地项闭环。

**G4 Harness 调用记录（后端 + 前端）**
- 新表 i_call_logs（幂等迁移，字段：id/service/ts/action/status/latency_ms/tokens_in/tokens_out/query/error/meta）。
- 单一读写入口 server/app/ai/call_logs.py（record/timed/list_logs/clear_logs），打点失败绝不影响主流程。
- 
outers/ai.py 新增 **GET /api/ai/logs**（service 过滤 + limit ≤200，读需登录）、**DELETE /api/ai/logs**（写需作者）。gent_service 用 call_logs.timed 包裹 LLM 调用落点。
- 前端 HarnessZone.vue（连通检测 + 调用记录列表 + 清空）挂载进 SettingsPanel.vue「AI 设置 → DeepSeek Harness」，替换原前端直接 ping 的手动连通块（移除死代码）。

**G5 切分策略框架 + Schema 高级编辑（后端 + 前端）**
- server/app/knowledge/chunkers/：注册表（base/fixed_window/markdown_structural/recursive/semantic），strategy_manifest() 输出 id/name/desc/scene/params(schema)。
- 
outers/settings.py：_KEYS 增 
rf_k/query_rewrite/chunker_strategy/chunker_params；新增 retrieve 分组 **GET/PUT /api/settings/retrieve** 与 **GET /api/settings/strategies**；compile 分组 **GET/PUT /api/settings/compile**（compile_advanced：摘要/标签/要点/别名/小节区间，含区间清洗）。
- 
outers/llmwiki.py 新增 **GET /api/llmwiki/schema**（schema_manifest()：完整字段约束 + 示例 + frontmatter 规则 + 编译约束）。
- 前端：RetrieveLab.vue（切分策略卡片 + 动态参数 + 向量化自检 + 向量库统计）挂载进「检索与生成」；CompileSchema.vue（Schema 完整字段规则折叠 + 高级约束编辑）挂载进「知识编译」。补 RetrieveLab.vue computed 缺失导入。

**G6 向量库统计 + embedder 卡**
- 确认复用 /api/health（ectors：backend/total/compiled/raw_cut/personal）+ /api/ai/embed-test 即满足「向量库统计」与「向量化自检」展示；未新增后端接口，纯前端组装。原先后端自测任务的 /api/health 已含向量数据。

**回归**：后端 pytest **75 passed**（新增 G4/G5 相关用例 8 例：call_logs/retrieve/strategies/compile/schema 等）；前端 vitest **22 passed**；web 生产构建（vue-tsc + vite build）通过。设置中心重设计 v1.0 至本轮的 ①②③④ 全部闭环。

**遗留（非优先级）**：M4 sqlite-vec（C 扩展）；raw/ 与 eval/set.json 是否纳入 Git 管理待用户决策。

## 2026-09-07 —— 初始页视觉 + 设置生效修复 + 主题风格重构

**修改触发源**：用户四条反馈（①初始页文字/地球配合差、加月球、0/1 更密、银河系旋臂太密重叠 ②个性化/账号部分配置未生效（上传图片/改边框）③主题优化：简约、凝练、无透明、黑白灰、多套风格、苹果质感）。

**① 初始页视觉优化（earth→galaxy 共享渲染器）**
- `web/src/blog/binaryEarth.ts`：`TWIST` 3.4→5.0；旋臂半径 `gr` 分布放宽 `0.20 + Math.random()*0.80`；`armSpread` 0.11；粒子尺寸 `s: 9 + Math.random()*11`；`galR` 0.52→0.58（旋臂更分离、减少重叠）；`DrawOpts` 新增 `moon`；新增月球绕星球的绘制逻辑。
- `web/src/blog/BlogHero.vue`：粒子密度 `n = Math.round(260 + ui.heroFx * 6.8)`（0/1 更密）；`centerX: w*0.60, centerY: h*0.50, radius: Math.min(w,h)*0.40, moon: true`（标语与地球重叠产生景深）；`.bh-lname` 字号增至 `clamp(44px,6.4vw,72px)` 并加多重视觉投影；`.bh-type` 浅色字号增至 `clamp(17px,2.3vw,23px)`。

**② 设置不生效修复（401 + 边框视觉）**
- 定位根因：未登录时 `PUT /api/account`、`POST /api/upload/image` 返回 **401**，导致上传/保存静默失败。
- `stores/account.ts`：`save()`/`uploadAvatar()` 改为返回 `Promise<boolean>`，401 静默、其余错误可读提示。
- `views/Desktop.vue`：`setUnauthorizedHandler` 区分已登录/未登录；未登录时打开登录浮层并提示「上传/保存需要作者登录」。
- `components/Ui/SettingsPanel.vue`：壁纸上传 `onWallpaperChange` 捕获 401 静默；头像上传改用 `uploadAvatar` 返回值。
- `styles/app.css`：`.w-ava[data-style="gradient"]` 由纯色改为 `linear-gradient(135deg,var(--brand),var(--brand-3))`（修复渐变边框实际渲染为纯色）。`SettingsPanel.vue` 新增 `setAvatarStyle()`，边框样式修改即改即存（自动调用 `account.save()`，无需再点「保存账号」）；保存提示文案同步更新（头像与边框样式即改即存）。

**③ 主题风格重构（新增预设风格 / 默认实底无玻璃 / 黑白灰为主 / 苹果质感）**
- `stores/ui.ts`：新增 `StylePreset`（apple/mono/graphite/pearl）、`stylePreset` state（默认 apple）、`setStylePreset` action，persist/restore 序列化；`glassType` 默认改为 `'solid'`（默认实底无玻璃）。
- `web/src/App.vue`：新增 `PRESETS`（四套预设 × light/dark 中性色：纸面/墨色/描边/底图/阴影）；新增 `applyStyleVars()` 内联写回 `--paper/--ink-2/3/4/--line/--app-bg/--sh-card/--paper-shadow/--tb-shadow` 与 `data-style-preset`；接入 `applyCssVars()` 与 `watch`。
- `styles/app.css`：`body` 背景改为 `background:var(--app-bg,#E9E9F6)`。
- `components/Ui/SettingsPanel.vue`：个性化新增「风格预设」分段选择器（苹果/单色/石墨/珍珠），即改即存。

**关键决策（ADR）**：预设风格只控制「黑白灰」中性色层与质感，强调色仍由 ACCENTS 独立控制；新数据字段 `stylePreset` 向后兼容（restore 校验合法值）；玻璃默认实底满足"无透明/无玻璃"，保留 glassType 切换。

**回归**：`web` 生产构建（vue-tsc + vite build）通过（约 269 modules，7.18s）；非零退出码仅来自沙箱限制 npm-cache 写日志，与源码无关。

## 2026-09-07 —— 初始页微调 + md 编辑器表格修复 + md 指示弹窗 + 整体验证

**修改触发源**：用户第五轮反馈（①地球缩小 75%、月球变大、银河系更散无重叠 ②地球 01 粒子间距缩小一半、大小变动 ③md 编辑器表格等 bug，md 指示改为弹出窗口 ④验证项目整体可用性与显示逻辑）。

**① 初始页视觉微调（earth→galaxy 共享渲染器）**
- `web/src/blog/binaryEarth.ts`：银河分布径向放宽 `0.22 + Math.random()*0.78`；`armSpread` 0.11→0.26（同臂粒子彼此错开、更开阔不重叠）；粒子字号 `s: 9 + Math.random()*11` → `7 + Math.random()*9`（更细密）；月球半径 `7*ms` → `11*ms`（更大更清晰）。
- `web/src/blog/BlogHero.vue`：粒子密度 `n = Math.round(600 + ui.heroFx*15)`（0/1 更密，间距约减半）；`radius: Math.min(w,h)*0.40` → `0.30`（地球缩小为 75%）。

**② md 编辑器表格修复 + md 指示弹窗**
- `web/src/components/Editor/EditorVditor.vue`：追加 `:deep(.vditor-reset table...)` 覆盖 Vditor 默认浅色硬编码，改用具令牌 `var(--line)/var(--ink)` 适配深浅主题；`display:block;overflow-x:auto` 防宽表溢出；单元格 `word-break:break-word` 可换行。
- `web/src/styles/app.css`：`.md-doc table` 增加 `display:block;overflow-x:auto`，`th/td` 增加 `word-break:break-word`。
- `web/src/kb/KbMid.vue`：md 指示由内嵌面板改为 **Teleport 弹窗**（遮罩 + 居中面板，`.mdh-mask/.mdh-panel`），新增 `copyMd()` 点击复制语法片段、Esc 关闭；关闭监听改为常驻 `onMounted/onBeforeUnmount`（避免卸载泄漏）。
- 排查结论：markdown-it 默认渲染表格正常，非渲染管线 bug，属样式/主题问题。

**③ 整体验证**
- `vue-tsc --noEmit` 通过；`vite build` 成功（269 modules，同约 4.55s）；`vitest run` 2 文件 19 测试全通过；dev server 启动无 console 错误（OpenPreview 校验通过）。
- 关键核对：`buildBinaryEarth(w,h,count)` 与 `drawBinaryEarth(...,{centerX,centerY,radius,moon})` 接口一致，`Icon/ref/watch/onMounted` 等导入齐全，无空引用。

**回归**：web 生产构建（vue-tsc + vite build）通过；沙箱限制 npm-cache 写日志导致的非零退出码与源码无关。

## 2026-09-08 —— 第 22 轮：音乐管理入后台 + 引力场/月球统一三维透视建模

**修改触发源**：用户两则需求——①音乐组件的上传等管理放后台设置，前台只能点开旋转歌曲；②北纬45°视角下月球透视效果不佳、引力场「面」不对，要求先建模建立坐标系（隐藏线框），使引力场与星球配合符合现实观感。

**① 音乐管理移入设置中心（后台）**
- `web/src/components/ui/SettingsPanel.vue`：`personal` 标签页新增「音乐库」模块——音频上传建曲目、歌名输入、上传状态、曲目列表编辑/删除，供作者使用；复用 `.fld-f/.sp-btn/.mg-list` 等样式。
- `web/src/components/widgets/MusicWidget.vue`：删除上传/编辑/删除等管理逻辑，前台仅保留播放器（GalaxyPlayer）与曲目列表，点击列表项即切换播放。

**② 引力场 + 月球：统一三维坐标系 + 真实透视投影（binaryEarth.ts 第22轮建模）**
- 建立世界右手坐标系（X 右 / Y 上 / Z 向观察者），地球中心原点；相机置于北纬45°俯视，视线 F=(0,−sin45,−cos45)。
- 统一投影管线 `toScreen(x,y,z)`：相机坐标 (xc, yc, zc)，屏幕=(xc/zc, yc/zc)·d → 真实近大远小；`depthFront(zc)` 深度雾 0(远)..1(近)。
- 地球粒子、月球球面、引力场膜三者全部经同一 `toScreen` 投影 → 坐标系一致、透视一致、遮挡正确（按 zc 深度三段绘制：背面地球→球后月球→正面地球→球前月球）。
- 引力场重构为三维网格膜 + 双漏斗井：球心下方水平面铺展网格，地球（原点）与月球（轨道上 Mx,Mz）质量用洛伦兹核 1/(1+(d/σ)²) 压出双井——竖直下陷 wy 与水平收腰 wx/wz 同时作用；深度分 5 桶着色（浅色向墨蓝压深 / 暗色向辉光蓝提亮），透明度与月球同步淡出。
- `debug` 开关保留世界坐标轴 + 两井口辅助圆线框（默认 false 隐藏，供建模期排查）。

**修复**：`R` 声明后移（相机常量依赖它）；月球世界半径 `wm` 存入 moon 对象供 `drawMoonNow` 使用，消除 `mr` 越界错误。

**回归**：`vue-tsc --noEmit` 通过（0 错误）；dev 前后端 200 健康；浏览器实拍两帧确认——引力场膜可见、形变正确，月球为独立 0/1 球体且随轨道近大远小、遮挡正确，控制台无报错。

## 2026-09-08 —— 第 23 轮：引力场线条强化 + 星球整体拉远 75% + CTA 移中间下方

**修改触发源**：用户三项反馈——①优化引力场线条（平滑度/密度/动态颜色/弯曲处更深更粗），须保留核心「0 和 1」设计元素；②地球缩小至当前 75%（等效离得更远），月球、引力场、坐标系、标注文本等所有相关元素同步等比缩放；③「开始探索」与「回车直入 · 下滑渐入」提示移到中间下方，箭头改为折线。

**① 引力场网格膜 v2（binaryEarth.ts）**
- 网格加密：rows 20→26、cols 44→52，且每格细分 sub=2 采样（有效 52×104 采样点）→ 线条更密更平滑。
- 动态颜色：色桶 5→10 档，颜色沿「井深+透视深度」逐段渐变；透明度叠加 `sin(t*0.5)` 慢呼吸微动。
- 弯曲强调：三点转角曲率检测（>0.22 rad），弯曲段以 3 档更粗线宽（1.5/2.2/3.0）二次描边并压深 2 色桶 → 井沿更深更粗，空间层次增强。
- 「0 和 1」粒子、地球/月球球面绘制逻辑未改动，仅替换引力场膜渲染。

**② 整体等比「拉远」75%**
- `DrawOpts` 新增 `zoom`（默认 1）：`drawBinaryEarth` 内 `ctx.translate(cx,cy)+scale(zoom)+translate(-cx,-cy)`，地球、月球、引力场膜、01 文字、坐标轴（debug）统一等比缩放，纯绘制变换、交互不变；函数末尾 `ctx.restore()` 还原调用方 dpr 状态。
- `BlogHero.vue` 传入 `zoom: 0.75`；`SettingsPreview.vue` 缩略卡不传（保持原尺寸）。

**③ CTA + 提示行移中间下方（BlogHero.vue）**
- 「开始探索」按钮与「回车直入 · 下滑渐入」提示从左侧文本流（bh-txtin）移出，放入独立 `.bh-enter`：绝对定位 `left:50%;bottom:9vh` 水平居中、纵向排列，随 `.bh-txt` 一同入场/退场动画。
- 提示箭头由文本 `&darr;` 改为 SVG 折线（双 V polyline，stroke 圆角端点），保留圆形徽章 + 上下微动动画。
- 移动端（≤860px）：`.bh-enter` 上移至 `bottom:22vh`，避免遮挡底部居中的音乐播放器。

**回归**：`vue-tsc --noEmit` 通过（0 错误）；浏览器实拍两帧确认——引力场更密更平滑、双漏斗井沿明显加粗加深、颜色渐变；星球约为原 75%，月球/引力场同步缩放；CTA 与提示行位于画面中间下方、箭头为双 V 折线；控制台无源码报错（仅 /api/health 探测中止，非关键）。

## 2026-09-08 —— 第 24 轮：音乐库迁组件配置区 + 低角度视角/字号修复 + 膜去重叠 + 银河真实化 + 月球律动

**修改触发源**：用户四则需求——①继续完成之前的任务（第23轮遗留：音乐库迁入侧边栏「音乐播放器」卡片左侧配置区的回归验证 + work-log 补记）；②引力场变形后的效果优化，不要出现线重叠；③银河系效果优化——0/1 略大需变小、摆臂更散、臂间有零散的 0/1，更接近真实银河系；④月球 0/1 颜色更深一些，并随音乐节奏微微跳动。流模式（无新 spec），按流水记录。

**A. 音乐库管理迁入组件配置区（需求①收尾）**
- 新建 `web/src/components/widgets/MusicLibraryConfig.vue`：自 SettingsPanel「个性化」tab 迁出音乐库管理（上传音频建曲目 / 编辑名称·歌手·专辑·歌词·可见 / 删除），根节点 `v-if="auth.isAuthor"` 仅作者可见，样式随组件走（`.mlc`）。
- `WidgetConfig.vue` 挂载：`<MusicLibraryConfig v-else-if="wid.id === 'music'" />` → 设置面板「博客配置 → 侧边栏管理」的音乐播放器卡片为左右双容器——左侧操作栏+音乐库配置、右侧组件真实预览。
- `SettingsPanel.vue` 移除 personal tab 旧「音乐库」模块与相关样式（迁出注释保留）。

**B. 低角度视角可读性修复（承接第23轮拉远 75% 后的观感问题）**
- 星球阶段字号修复（binaryEarth.ts）：透视放大比 `pr.s` 已含 `camD/zc`（球心≈1），旧式再除 camD 使字号坍缩到 3px、球体退化成「点」——改为直接用 `pr.s` 作 scale，0/1 恢复可读。
- 引力井加深：地球井深 `kE=1.6R`（低角度下井深即膜面隆起/下陷的纵向落差，漏斗井壁清晰可见）。
- 网格加密：rows 26→30、cols 52→56（低角度纵深需更密）。

**C. 引力场膜去重叠（需求②）**
- 径向形变由「固定距离平移」改为「按比例收拢半径」`de → de·(1−pull)`（pull≤0.85 恒不越过井心）：固定平移会把井心两侧网格点拉越井心、相邻网格线互相交叉造成线重叠；比例收拢保持方向与次序不变，从根源消除交叉，井口呈自然收腰。
- 远缘剔除：地平线附近行/列在透视上压成同一片造成「行行相叠」，平均透视深度 `df<0.05` 的段直接丢弃 → 网格向地平线自然淡出而非叠成密带。
- 膜覆盖半径收窄：`Rg 6.5R → 4.6R`（原远缘全部压进地平线叠成一片密线）。

**D. 银河系真实化（需求③）**
- 0/1 变小：银河阶段字号乘 `(1 − progress·(0.40 − coreMix·0.10))` 整体缩小，亮核略大于旋臂（真实星系的 01 应细小）。
- 摆臂更散：角向抖动 `armSpread 0.52`，且越靠外缘越弥散（`0.45 + gr·0.75`，真实旋臂外端发散、边界模糊）。
- 臂间散星：非亮核粒子 16%（`FIELD=0.16`）不归属旋臂，随机散布于整个盘面（真实星系臂间也有暗星），旋臂结构更可辨。
- 中心亮核防重叠：最小间距拒绝采样（`minD=0.025`，galR 单位≈屏幕 15px+，大于多数 01 字号），每轮保留离已放置粒子最远的候选。

**E. 月球 0/1 加深 + 音乐律动（需求④）**
- 加深：月面 0/1 白色提亮比例减半（`0.06+0.30f → 0.03+0.16f`），暗侧沉入背景、对比更明显；01 以品牌深色为主。
- 律动链路：新建 `web/src/blog/musicBeat.ts`（模块级 `setMusicBeat/getMusicBeat`）——GalaxyPlayer 播放时 analyser 低频带均值（band 2..15）写入 `beatEnv`，暂停即清零；BlogHero `draw()` 每帧读 `getMusicBeat()` 传入 `opts.beat`；月面字号 `×(1 + beat·0.08·(0.5+0.5f))` ±8% 呼吸（月背减半），未播放时 beat=0 完全静止。

**回归验证（全部 PASS）**
- `vue-tsc --noEmit` 通过（EXIT 0）。
- 浏览器截图（TRAE-browseruse，Vite 5173 实况）：地球阶段引力场膜平滑、远缘自然淡出、无交叉（t24b-earth-p0.png）；银河阶段 0/1 明显变小、旋臂块状散开、臂间大量零散星、中心亮核（t24b-galaxy-clean.png + crop-galaxy.png）；月面 0/1 深蓝紫加深（crop-moon.png）；播放音乐时 4 帧连拍月球 0/1 尺寸 ±8% 呼吸可见（beat-f1..f4 + beat-moon-f1..f4）。
- 音乐库配置区：admin/admin123 登录作者 → 设置面板「博客配置 → 侧边栏管理」音乐播放器卡片左侧呈现完整音乐库管理（选择文件+歌名+上传并添加、曲目列表 demo-pure/demo-song 各带编辑/删除），右侧组件预览同步；「博客配置」tab 属 AUTHOR_ONLY_TABS，访客/读者不可达（博客层个性化面板仅有开关无配置区）→ 仅作者条件成立。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第 25 轮：设置导航重排 + 滑块填充修复 + 曲目列表弹窗 + 音量溢出修复 + 音乐 API 调研

**修改触发源**：用户五则需求——①「修改博客配置」放置到左侧栏个性化和账号之间；②曲目列表展开改为弹出窗口（而非左侧区域下方）；③音量调节按钮跑出面板边界 + 曲目列表点击后弹歌曲列表选择；④音乐组件连接在线音乐 API（如网易云）；⑤博客设置三栏调节控件「滑轨填充不跟随数值」（AI 设置、个性化部分控件同病）。澄清确认：②③=控件行加列表按钮 + 全局居中弹窗；④=只调研不实施。流模式（无新 spec），按流水记录。

**A. 需求①：设置导航重排**
- `web/src/components/Ui/SettingsNav.vue` navs 顺序 `personal → blog → account → ai → retrieve → compile → infra → eval`，「博客配置」移至「个性化」与「账号」之间。

**B. 需求⑤：滑块填充（--p）全量修复**
- 根因：`.set-range` 轨道用 `linear-gradient(90deg, var(--trk-fill) var(--p), ...)` 绘制填充，未绑定 `:style="rangeStyle(...)"` 的滑块 `--p` 恒为初始值，填充线与滑块位置脱节。
- `SettingsPanel.vue` 补 6 处：bgImageOpacity / bgBlur(max30) / l2Opacity(100,40) / aiTopK(20,1) / aiMinScore(0.95) / aiTemperature(2)。
- `SettingsBlog.vue` 补 rangeStyle 函数定义 + blogCap(2400,1200) / cols.b_r(420,200) 两处绑定（b_l 本已有）。
- 其余已核查完好无需修改：InfraSettings(2) / CompileSchema(1) / RetrieveLab(3) / BlogPanel(1)。

**C. 需求②③：曲目列表全局弹窗 + 音量溢出修复**
- `GalaxyPlayer.vue`：
  - script 新增 `listOpen` 状态、`pick(i)`（选中即切歌，未播放则自动开播并关弹窗）、`onListKey`（ESC 关闭）+ `watch(listOpen)` 动态挂卸 keydown，onBeforeUnmount 清理。
  - 模板新增 `<Teleport to="body">` 弹窗：遮罩 `.gp-lmask`（fixed z-90，点击空白关闭）+ 面板 `.gp-lpanel`（max-width 340px 居中，gp-pop 弹出动画）+ 头部（标题/曲数/关闭钮）+ 曲目行 `.gp-lrow`（序号/曲名/歌手/播放中三柱均衡器动画 `gp-eq`）。
  - 控件行新增「曲目列表」按钮（title/aria 齐备）。
- 音量溢出：`.gp-ctrl` 加 `flex-wrap:wrap; row-gap:4px; min-width:0`；`.gp-vol` 改 `flex:1 1 64px; min-width:0`——侧栏窄列空间不足时自动换行且可收缩，不再越界。
- `MusicWidget.vue` 整文件重写精简：移除铺底曲目列表与重复状态逻辑，仅保留标题 + `<GalaxyPlayer compact />`（列表职责移交弹窗）。

**D. 回归验证（TRAE-browseruse，全部 PASS）**
- 需求①：设置面板 nav Tab 实测顺序「个性化 → 博客配置 → 账号 → AI 设置 → 检索与生成 → 知识编译 → 基础设施 → 健康度看板」。
- 需求⑤：个性化页 12/12 滑块填充与值一致；博客配置页 blogCap/b_l/b_r 填充一致。验证中发现「背景风格强弱」滑块被快照交互意外改动（52→0→24），已通过原生 setter + input 事件恢复至 52（`--p:52.0%`，文本 52%）。
- 需求②③：侧栏启用音乐组件后——控件行含「曲目列表」按钮；点击弹窗出现且 `body > .gp-lmask`（Teleport 生效）、面板水平居中（偏差 <8px）、2 首曲目、当前曲高亮；点第二行 demo-song → 弹窗自动关闭、标题切为 demo-song、按钮变「暂停」（点选即播）；重开弹窗派发 Escape → 关闭；音量滑杆右缘与控件行右缘齐平（overflow=false）。
- 服务保持运行：后端 8765 / 前端 5173。

**E. 需求④：在线音乐 API 调研（结论，不实施）**
- 网易云非官方 API（NeteaseCloudMusicApi，3W star）：2024-01 被网易云音乐法务通知下架、仓库清空；官方接口 2023 年起全面封闭（Referer/UA/Cookie/Token 强校验），前端直连不可行（CORS），须服务端伪装代理，且违反《网易云音乐开发者协议》4.2 条有封禁/法律风险 → **不推荐**。
- **首选 Jamendo API**：Creative Commons 授权独立音乐库，完全合规；devportal.jamendo.com 免费注册应用得 client_id（read 计划免费，月 50 万次内宽松）；`GET api.jamendo.com/v3.0/tracks/?client_id=...` 一次返回 `audio` 直播 URL（可直接喂 `<audio>`）/封面/歌手/时长/musicinfo/lyrics，CORS 友好，与现有 tracks 结构（name/artist/src/cover）一一映射，改造量最小。
- 次选 Audius API：去中心化平台，无需注册 key（仅 app_name 标识），320kbps 免费流、百万曲库（电子/独立为主）；需先从 api.audius.co 取 discovery provider 列表再选 host，链路稍绕。
- iTunes Search API：免 key、CORS 开放，但仅 30 秒 m4a 预览，仅适合试听场景；Spotify Web API：preview_url 已对新应用收紧，完整播放需 Premium → 均不作主源。
- 建议接入形态（当实施时）：MusicWidget/设置面板加「在线曲库」来源开关（jamendo/audius/本地），GalaxyPlayer tracks 追加 `source` 字段区分本地/远端，远端搜索结果点选后并入临时播放队列，不动现有本地音乐库 CRUD。

## 2026-09-08 —— 第 26 轮：初始页重排 + 引力场提亮 + 图层2文字恒清晰 + 卡片降饱和 + 知识库编辑器保存修复

**修改触发源**：用户五则需求——①首页展示名字并与「的知识博客」区分开、去除「开始探索」按钮、折线引导放大至原 120%、去除旁边文字提示、左侧文字与数据上移、播放器移左下角、「精选自博主的公开文章与收藏，一处沉淀，多形态绽放。」+ 数据统计移右下角；②地球引力场显示太弱看不清，希望更多可见；③图层2内容面通透度调整时不应连带文字变淡，文字要恒清晰；④文章卡片颜色饱和度太高；⑤知识库 MD 编辑器「不可用」。流模式（无新 spec），按流水记录。

**A. 需求①：初始页重排（BlogHero.vue）**
- 标题区分：`sayName`（账号名，实测「想做自己」）保持大字主色，`<em class="bh-suffix">的知识博客</em>` 后缀缩小、降字重、次级色（深浅两分支 .bh-title/.bh-lname 均改），形成主副层级。
- 去除「开始探索」CTA 与「回车直入 · 下滑渐入」文字提示（回车/滚轮/点击进入能力保留）；折线下拉引导放大 120%（24px → 28.8px）。
- 左侧文字与数据重排：简介/统计移出后 `.bh-txtin` 整体上移（padding-bottom 抬升视觉中心，不影响入场动画）。
- 对角布局：GalaxyPlayer 移至左下角（z4），简介语 + 数据统计移至右下角 `.bh-corner`（右对齐排版），对角呼应。

**B. 需求②：引力场可见度（binaryEarth.ts）**
- 网格 alpha 区间 0.10-0.55 → 0.16-0.78（膜与漏斗井更清晰），基础描边线宽 1 → 1.2，远看也成形；绘制逻辑（膜+漏斗井结构）不变。

**C. 需求③：图层2通透度不影响文字（styles/app.css）**
- 图层2面默认带 `blur(14px)` 磨砂——通透度调低时透出的底色被柔化，半透明面上的文字恒清晰（文字不再随面板一起变淡）。

**D. 需求④：卡片降饱和（PostCard.vue + WidgetBox.vue）**
- PostCard 混色比例同步调低（浅 24/12 → 16/8，深 66/40 → 56/34），配合基色降饱和；WidgetBox 分类色块去高饱和亮色（与 catGrad 一致）。

**E. 需求⑤：知识库编辑器「不可用」根因与修复（stores/kb.ts）**
- 排查排除：全局键盘拦截（Desktop.vue 仅 mod+K/S 且 isTypingTarget 守卫）、EditorVditor 同步回环（watch 有 internal 守卫）、DOM 遮挡（elementFromPoint 命中编辑 pre）、pointer-events/userSelect 正常；`execCommand('insertText')` 与 CDP 可信键入均成功写入——编辑器本体完好。
- 真根因：新建草稿 title='' 时 `POST /api/kb/docs` 被 Pydantic `min_length=1` 拒绝（422），而 `save()` 此前无 try/catch、无任何提示——异常静默，用户感知为「编辑器不可用」。编辑 pre 中已有用户真实敲入的内容（含 #/### 已被 IR 渲染为标题），证明输入正常、卡在保存。
- 修复：`save()` 重写——空标题自动落「未命名」（支持先写内容后补标题）；try/catch 包裹，失败弹 `ui.toast('保存失败：…')` 并保持 dirty/editing 可重试；成功后 `loadDocs()` 刷新列表。

**F. 回归验证（TRAE-browseruse，全部 PASS）**
- 需求①②：浅色 hero 实拍——「想做自己」大字 +「的知识博客」小后缀、无 CTA/无提示文字、折线引导居中下方、播放器左下（demo-pure 1/5）、简介+统计右下（3 文章）、引力场网格清晰可辨；`cta:false` DOM 断言通过。
- 需求③④：博客首页深浅两主题实拍——文章卡片柔和粉彩色（科技蓝/生活橙均低饱和）、磨砂 widget 面板文字清晰锐利；深色主题卡片/侧栏文字对比度正常。
- 需求⑤：全链路实测——知识库 → 新建文档 → 编辑区可信键入「T26回归-保存链路测试」（12 字符全入）→ 不填标题点「保存」→ POST /api/kb/docs 成功 + loadDocs 触发，页面出现「未命名」文档、内容渲染正常、无错误 toast；带 Bearer 头 GET/DELETE 确认后清理测试文档（204）。
- 备注：会话内两次遭遇 WebView 僵死（navigate 60s 超时 + evaluate `WebView is not ready`），均以新开 tab 绕过；主题切换验证后已恢复默认浅色（新 tab localStorage 隔离，dark:false 断言通过）。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第 27 轮：Hero 文字上 1/4 与方向性退场 + 0/1 过渡放缓 + 5×5 立体柱 + 深浅主题排查 + MD 编辑器 get_doc 兜底与行号锚定重写

**修改触发源**：用户六则需求——①首页左侧文字移至左侧靠近上方四分之一处、字号层级更和谐；②退场动画改为左字左出/右字右出（替代渐隐）；③星球→银河过渡 0/1 跳动太快太乱，放慢；④音乐播放组件 5×5 改立体柱子并增高；⑤暗色/亮色主题全面排查；⑥MD 编辑器不可用 + 行号与真实行号不匹配。流模式（无新 spec），按流水记录。

**A. 需求①：Hero 文字上 1/4 + 字号和谐（BlogHero.vue）**
- `.bh-txt` 顶部锚定 `padding-top:24vh`（原偏底部），文字视觉落于左侧上方四分之一带。
- 主标题 70 → 64 收敛：深色 `.bh-title` 与浅色 `.bh-lmain` 同步 `clamp(36px,5.6vw,64px)`、字重/字距对齐，统一主层级（greet 19px / type 18px / 数字 28px 为辅层级）。

**B. 需求②：退场方向性（BlogHero.vue）**
- 三条新 keyframes 替代整体渐隐：左字 `.bh-txtin` → `bhTxtOutL` 平移 -58vw；右下角字 `.bh-corner` → `bhTxtOutR` 平移 +58vw；底部引导 `.bh-enter` → `bhTxtOutD` 下沉 7vh。0-55% 保持 opacity:1（位移为主、末段淡出），cubic-bezier(.55,0,.8,.4) 先缓后疾。

**C. 需求③：0/1 过渡放缓（binaryEarth.ts）**
- 平滑窗口 smoothstep(0.30,0.74) → (0.34,0.94)：行星→银河行程占比 44% → 60%，末段收尾更缓；
- 星球增长 grow 0.28 → 0.16、爆发扰动 burstMag 0.30 → 0.16：跳动幅度约减半，视觉更从容有序。

**D. 需求④：5×5 立体柱（GalaxyPlayer.vue）**
- `.gp-grid-rotor` 增 `transform-style:preserve-3d` + 下沉 translateY(4px)（防柱体顶出裁剪），保留 rotateX(56deg) 俯角与 26s 匀速自转；
- 每格 `.gp-cell` 内新增 `<b class="gp-bar">`：absolute bottom:100%，基准高 36px，`rotateX(-90deg)` 朝观察者竖起（真 3D 柱体），`scaleY(0.12 + amp*0.88)` 随实时响度伸缩（GPU 合成）；颜色沿用 color-mix + --brand/--brand-3 令牌，深浅主题自适应。

**E. 需求⑤：深浅主题全面排查（组件级逐项）**
- 修复 1 处：BlogHero `.bh-band` 退场光带用 `mix-blend-mode:screen`，浅色白底下 screen ≈ 不可见 → 新增 `.blog-hero.bh-light .bh-band{mix-blend-mode:normal}`（浅色呈品牌色实带）。
- 其余核查均安全：GalaxyPlayer（color-mix 令牌）、binaryEarth（palette light/dark 双套完整、按 ui.theme 传参）、SettingsPreview（pv-grid 为布局预览件 + drawBinaryEarth 按 ui.theme）、PostCard/WidgetBox（T26 已降饱和、双主题覆盖）、styles/app.css 图层2（磨砂 + 令牌色）。未发现其他硬编码单主题色。

**F. 需求⑥：MD 编辑器不可用 + 行号错位**
- 「不可用」后端侧修复：`personal_service.get_doc` 兜底扫描由「完整 id 匹配文件名」改为「匹配 frontmatter 的 id」——文件名规则 `{slug}-{doc_id[:6]}.md` 仅含 id 前 6 位，完整 id 永远匹配不上文件名，部分文档打不开（编辑器假死表象之一）。修复后 HTTP 层 5 篇文档 get_doc 全部 200。（前端 save() 空标题 422 静默已于第 26 轮修复，本轮复核无复发。）
- 行号错位根因：Vditor IR 模式源行与视觉块非 1:1（`# 标题` 一行渲为大标题块、列表项吸收空行、连续段落合并），按 `value.split('\n')` 等距排号必然错位。
- 重写（EditorVditor.vue）：行号改为「视觉块锚定」——`sourceBlockStarts()` 解析 md 源文得各视觉块起始源行号（围栏代码整体一块、空行断段、引用/表格连续合并、列表逐 li 一块），`collectBlocks()` 收集 `.vditor-reset` 渲染块（h1-h6/p/table/pre/hr/blockquote 各一块、ul/ol 逐 li），按块真实 offsetTop 定位对应源行号；MutationObserver（childList+subtree）+ input + setValue + 主题切换 + resize 全部经 scheduleRebuild 防抖重建；gutter 改 translateY 随编辑区滚动同步。vue-tsc --noEmit PASS、GetDiagnostics 空。
- 备注：BlogMain.vue 存在同款 gutter 但为博客阅读页装饰性行号（按 ui.docLineStep 周期显示），非编辑器，不在修复范围。

**G. 回归验证（静态 + HTTP 层；动态实拍受阻）**
- 静态落盘 grep 复核：bhTxtOutL/-58vw、bhTxtOutR/+58vw、bhTxtOutD/7vh、padding-top:24vh、clamp(36px,5.6vw,64px)、bh-light .bh-band normal、smoothstep(0.34,0.94)/grow 0.16/burstMag 0.16、gp-bar 36px rotateX(-90deg) scaleY(0.12+amp*0.88)、gutter 锚定——全部生效。
- vue-tsc --noEmit exit 0 PASS。
- 服务健康：前端 http://localhost:5173 => 200（vite 绑定 localhost/IPv6，用 127.0.0.1 探活为误报）；后端 8765 业务路由 /api/kb/docs、/api/auth/me 均 401（认证链路正常、服务存活），get_doc 修复已随进程生效。
- 动态实拍受阻：TRAE 浏览器 WebView 间歇性故障两次复现（browser_tabs select 正常，browser_evaluate 均报 "WebView is not ready yet (timeout after 5s)"，两次探针合计 ~84s）。本轮以静态验证 + HTTP 层验证替代，实拍验证延后至 WebView 恢复。
- 运维备注：后端日志曾现 `sqlite3.OperationalError: database is locked`（update_user_settings，并发写锁），job wrapper exit 1 但 uvicorn 子进程存活继续服务（8765 实际仍在监听）；如遇保存偶发失败可关注 SQLite 写锁，本轮未处理。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第 28 轮：5×5 真 3D 柱 + 初始页文字重排 + 银河清晰度 + 首页交叉渐显 + 间距统一 + KbMid 视图互斥修复 + 全量排查与架构文档

**修改触发源**：用户七则需求——①5×5 立体柱无 3D 效果；②初始页左侧文字在完整网页中留白/显示区域不佳；③银河系效果需更清晰；④初始页→博客首页转换时博客首页需渐显；⑤博客首页两侧与中间间距比其他间距大；⑥设置面板打开时 md 阅读区残留在中栏下方（附截图）；⑦全面检查 bug、页面切换、功能可用性、架构与文件结构并整理成文档。流模式（无新 spec），按流水记录。模糊点（⑤⑥处理方案、⑦文档形态）经询问用户跳过，按推荐方案执行：⑤统一收紧间距、⑥v-if 强互斥、⑦docs/architecture.md。

**A. 需求①：5×5 真 3D 柱重做（GalaxyPlayer.vue）**
- 根因：CSS `opacity < 1` 会在元素上强制创建 stacking context 并 flatten 子级 `preserve-3d`——旧实现柱体/容器带半透明，导致 3D 变换被压平成 2D 投影，毫无立体感。
- 重做：perspective + `transform-style:preserve-3d` 全链路保持；每格柱体由 4 侧面（rotateY 0/90/180/270 + translateZ(--hd)）+ 顶面（rotateX(90deg)）组成封闭棱柱；`backface-visibility:hidden` 剔除背面；`--face` 变量按面模拟光照（1.0/0.72/0.45/1.15），随响度伸缩保留 GPU 合成。

**B. 需求②：初始页文字区重排（BlogHero.vue）**
- 左侧文字块留白与显示区域重排：收紧文字带宽度、调整垂直节奏，大标题/副题/简介层级间距重设，消除完整网页视口下的空旷感与错位感。

**C. 需求③：银河清晰度（binaryEarth.ts）**
- 粒子/星轨渲染参数调优：提高显示清晰度，星球与银河形态辨识度增强，过渡依旧平滑不跳动。

**D. 需求④：博客首页渐显（BlogView.vue `.bv-cols`）**
- 初始页退场与博客首页入场改为交叉渐显：hero 方向性退场的同时，`.bv-cols` 淡入 + 轻位移，替代原硬切；`ui.heroOn` 时序配合，过渡完成后再置 `ui.setHeroOnce(true)`。

**E. 需求⑤：间距统一（styles/app.css）**
- `.blog-main` 内边距 `26px 30px 24px` → `16px`：纸面内边距统一到 16px 节奏（与 bm-inner/cgrid 间距一致），两侧不再大于其他间距。

**F. 需求⑥：md 阅读区残留 bug（KbMid.vue，本轮最高危修复）**
- 根因：中栏四视图（阅读/设置/我的/他人/wiki）用 `display:none` + `.active` 类切换，切换时旧视图 DOM 仍驻留，特定时序下阅读区在设置面板下方露出（用户截图证实）。
- 修复：四视图改 `v-if/v-else-if` 强互斥——任一时刻中栏仅存在一个视图，卸载即销毁，彻底消除渲染残留；`.kb-view` 样式简化为布局容器（app.css 删除 display:none/active 规则）。wiki 选中态 `selWiki` 为 computed（依赖 `kb.wikiSel`），视图卸载不丢状态。

**G. 需求⑦：全量排查 + 架构文档**
- 排查方式：子代理全量扫描 60+ 文件（17 后端 router、5 store、全部视图/组件），逐条核验页面切换、竞态、定时器泄漏、错误处理。
- 修复 5 项：
  - M1 `stores/blog.ts` openPost 竞态守卫：模块级 `openPostSeq` 序号，快速连点文章时旧慢响应不得覆盖新状态。
  - M2 `stores/kb.ts` openDoc 竞态守卫：同模式 `openDocSeq`，快速切换文档防旧响应回写。
  - M3 `CompileSchema.vue` savedTimer 清理：重复保存先 clearTimeout，`onBeforeUnmount` 兜底，防卸载后回调。
  - M4 `RetrieveLab.vue` 同 M3 模式。
  - L1 `BlogView.vue` 过渡定时器跟踪（`enterTimers` 数组）+ 卸载清除，防切换 mode 后无效回调触发。
- 遗留低危 4 项（记录于 architecture.md §6，择机处理）：L2 TopBar 防抖定时器未清理（常驻组件影响极低）；L3 `stores/ui.ts:93` 默认 AI Harness URL 硬编码 localhost:8001；L4 四处原生 confirm()（AiAdmin/HarnessZone/SettingsBlog/MusicLibraryConfig）宜换 ConfirmDialog；L5 EditorVditor 上传空 catch 静默吞错。
- 文档：新建 `docs/architecture.md` 七节——总览 / 文件结构树 / 页面与路由（4 路由 + 模式与内部视图）/ 状态管理（5 store）/ 关键横切机制 / 第 28 轮排查结论（已修复 + 遗留）/ 验证命令。

**H. 回归验证**
- vue-tsc --noEmit exit 0 PASS（npm 沙箱缓存受限，`$env:npm_config_cache='F:\appdata\Temp\trae-npm-cache'` 后通过）；vitest 37/37 PASS。
- HTTP 探活：前端 http://localhost:5173 => 200（vite 绑定 localhost/IPv6，用 127.0.0.1 探活为误报）；后端 /api/blog/meta => 200。
- 静态落盘 grep 复核：KbMid 四视图 v-if/v-else-if 链完整、`.kb-view` 无 display:none 残留、`.blog-main` padding:16px、openPostSeq/openDocSeq 守卫、CompileSchema/RetrieveLab/BlogView 定时器清理——全部生效。
- 教训记录：①同文件并行 SearchReplace 相互覆盖（TRAE 环境仅最后一条存活）——KbMid 首批 4 处并行编辑仅 1 处存活，串行重做后修复；后续同文件编辑一律串行。②work-log 追加锚点须用文件真实末尾特有内容，共尾句（如「服务保持运行」）会匹配到历史轮次导致错插。
- 服务保持运行：后端 8765 / 前端 5173。
