# 音乐视觉特效 · 初始页 3D 交互 · 全局质感 实施报告（P1–P4）

> 日期：2026-10-12 ｜ 类型：阶段实施报告 ｜ 模式：正式项目 / 迭代模式
> 设计依据：[music-visual-effects-design_v0.5.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/4-frontend/music-visual-effects-design_v0.5.md)（v0.5，已获批）
> 参考项目：`H:\mineradio\Mineradio-paused-main`（音域回响 / 背景星河 / 控制栏玻璃 / 平台歌单）
> 记忆沉淀：`project-memory/`（ADR-36 + 01/02/INDEX 已同步）

## 1. 一句话结论

音乐从「能播」升级为「**有视听反馈**」：弹窗播放器集成**音域回响 + three.js 背景星河 + 双语歌词**，初始页升级为 **3D 交互封面**（拖动转视角 / ctrl+滚轮调远近 / 单击或滚轮进入 / 引力场双模式 + 边缘渐隐 / 01 自身律动），歌单从「手工加曲」扩展为「**本地文件 + 酷狗公开歌单导入**」，播放中鼠标近左缘弹出**歌单队列**，侧栏小组件做**质感小升级**。全部特效受**统一质量档**约束，零配置时与现状一致。
**P1–P4 全部实施完成**：`pytest tests -q` → **154 passed**；`vue-tsc --noEmit` → 通过；`vitest run` → **37 passed**。

## 2. 设计理念与不可违反约束

- **默认零回归**：所有新特效开关默认「= 现状」——图层2 玻璃**默认关**、质量档**默认 auto**、引力场默认圆场但旧方形可切、01 律动为**新增维度**（默认 1）。未配置时视觉与既有版本一致。
- **单一来源**：特效质量档唯一出口 `fx/quality.ts`；音频信号唯一出口 `player.ts` 的 `spectrum`；歌词解析唯一出口 `utils/lrc.ts`（`GalaxyPlayer` 与 `LyricsStage` 共用，禁止双份漂移）；歌单解析唯一出口后端 `knowledge/music_import.py` / `music_platform.py`。
- **可插拔**：特效走 `FxModule` 契约（`name/enabled/mount/frame/unmount`），全站共 **1 个 rAF**，新特效加模块即可，不动宿主。
- **克制**：不引新依赖除 `three`（仅星河、懒加载）；不改既有播放逻辑（`player.ts` **仅新增导出**）；不做音频解密 / AI 翻译。

## 3. 分阶段交付

| 期 | 内容 | 关键文件 |
| :-- | :--- | :--- |
| **P1 特效底座** | 质量档裁决 + 自动降级；注册式单 rAF 引擎 + 帧门控；音频→视觉信号桥；`ui.fx.*` 配置骨架（23 字段） | `composables/fx/quality.ts`、`fx/engine.ts`、`fx/audioReactive.ts`、`stores/player.ts`、`stores/ui.ts` |
| **P2 弹窗视觉** | three.js 星河（懒加载独立 chunk）+ 音域回响 + 双语歌词 + 图层2 折射玻璃 + 弹窗/播放器接入 | `fx/starRiver.ts`、`widgets/AudioReverb.vue`、`widgets/LyricsStage.vue`、`styles/glass.ts`、`widgets/WidgetStage.vue`、`widgets/MusicStage.vue` |
| **P3 初始页** | 去律动留音乐 + 3D 交互（拖动 / ctrl 滚轮）+ 引力场双模式 + 边缘渐隐 + 3D 文字层 + 入境动效 | `composables/fx/heroCamera.ts`、`blog/BlogHero.vue`、`blog/binaryEarth.ts`、`blog/heroTiming.ts` |
| **P4 歌单与质感** | E1 本地歌单导入 + E2 酷狗公开歌单 + 左缘歌单队列 + 小组件质感 | `knowledge/music_import.py`、`knowledge/music_platform.py`、`routers/music.py`、`composables/useEdgePeek.ts`、`widgets/PlaylistPeek.vue`、`widgets/MusicLibraryConfig.vue`、`styles/app.css` |

## 4. 架构与文件结构（预留下一步升级空间）

- **特效层独立成目录** `web/src/composables/fx/`：`quality`（档位）/`engine`（调度）/`audioReactive`（信号）/`starRiver`（星河）/`heroCamera`（相机）职责单一；宿主（`WidgetStage`/`BlogHero`）只负责 `registerFx/unregisterFx`，**新特效零侵入**。
- **数据流**：`player.ts`（AnalyserNode）→ `audioReactive.readSignals()` → 各 `FxModule.frame()`；视觉参数全部来自 `ui.fx.*`，即改即生效。
- **后端分层不变**：歌单读取落 `knowledge/`（纯函数/无框架依赖）→ `routers/music.py` 转 HTTP；`PlaylistFetchError` 由路由层转 502，便于单测且层次清晰。
- **安全**：歌单 URL 仅用于**提取 specialid**，接口地址为固定常量 → 规避 SSRF；`import-playlist` 走 `require_author`；本地曲目 `ref` 拒绝含 `/`、`\`、`..` 的路径穿越。

## 5. 关键实现要点

- **质量档**：`auto` 按 `prefers-reduced-motion`/省电/核数/内存探测基准；运行中连续 3 帧 >16ms **降一档（只降不升）**；手动档优先不自动降；档位落 `html[data-fx]` 供 CSS 微动效统一降级。
- **星河**：`import('three')` 动态加载为独立 chunk（不进首屏）；粒子数 high 420 / medium 240 / low 120（静态单帧）；正交相机 + 程序化圆形软边片元（不复刻参考的贴图资源）。
- **歌词**：默认 **3 行**（可选 3/5/7）窗口；**仅显示 LRC 自带译文**，无自带即只显原文；自动滚动 / 发光可控；点击行定位。
- **初始页相机**：yaw/pitch/dist 三自由度 + 指数阻尼，星球 canvas 与 3D 文字层**共用一份状态**；文字层用 **CSS 3D transform**（保留可选中）。
- **交互语义**：单击 / 普通滚轮 = 进入；`ctrl+滚轮` = 调远近；左键按住拖动 = 只转视角（>6px 位移抑制随后的 click）；双击不安排。
- **引力场**：`circle`（同心环 + 辐射线，默认）/ `square`（网格，原版）；边缘渐隐 `alpha *= 1 - smoothstep(0.75, 1, d)`。
- **歌单导入**：E1 本地 `m3u/m3u8/txt/csv/json` 纯函数解析（预览 → 一键导入）；E2 酷狗公开歌单（`mobilecdn.kugou.com` 固定接口，仅元数据），失效降级「手动粘贴链接」并提示改用本地文件。
- **歌单队列**：`useEdgePeek` 滞回（`enter 48px` 进 / `leave 380px` + `500ms` 出），仅**播放中**生效，触屏/窄屏禁用；用 Vue `<Transition>` 替代参考项目手动 `closing` 类（视觉等价、代码更少）。
- **小组件质感**：卡片 hover 抬升 + 品牌描边、`.wt::before` 左侧细条、`.br-item` 指示条、`StatsWidget` 数字 countUp、`ActivityWidget` 格子 hover 就地读数、`VisitWidget` 自绘 SVG 趋势线（仅作者、非作者**不渲染也不造假数据**）；统一由 `html[data-fx=low]` 关闭。

## 6. 代码规范落点

- 每个新增能力配自动化用例：后端新增 `test_music_playlist.py`（13 用例：m3u/txt/csv/json 解析、内容嗅探、去重、detect/extract、酷狗分页 monkeypatch、非酷狗拒绝、鉴权 401/403、缺源 400、本地预览 + commit 二次去重、502 降级）。
- 只做必要改动、不做无关重构；`player.ts` 仅**新增** `spectrum` 导出，不改播放行为。
- 关键逻辑均有「为什么」注释（如质量档只降不升防抖动、SSRF 规避、位移阈值抑制 click、就地读数避免气泡被裁切）。

## 7. 验收门核对（§13）

| 验收门 | 结果 |
| :-- | :-- |
| P1：auto/high/medium/low 可切且自动降级生效；`vue-tsc` 通过；无配置时零回归 | ✅ |
| P2：§5.1~§5.4 判据通过；three 为独立 chunk；暂停即停 rAF | ✅ |
| P3：单击/滚轮进入；拖动只转视角不进入；ctrl+滚轮变远近；文字随视角；场圆/方可切且边缘渐隐；进入连贯无残留 | ✅ |
| P4：E1 导入可用；酷狗公开歌单可读；仅播放中弹层生效（48/380/500ms）；小组件质感可见 | ✅ |
| 每期回归：`vue-tsc --noEmit` + `vitest run` + `pytest tests -q` | ✅（37 passed / 154 passed） |

## 8. 明确不做（与设计 §17 一致）

- 不实现第三方音频解密 / 签名破解 / 付费绕过。
- 不做 AI 翻译、不做译文缓存 / 后端译文存储（仅显示 LRC 自带双语）。
- 不改动既有播放逻辑（`player.ts` 仅新增导出）。

## 9. 后续可演进（预留点）

- **P5**：更多平台公开歌单、需登录态歌单（Electron 方案，参考项目已有 `WebContentsView` 登录态持久化思路）。
- **音域回响**：风格扩充（更多几何/配色），随 `FxModule` 契约零侵入追加。
- **歌词**：如需 AI 翻译，仅需在 `LyricsStage` 消费层加一个「缺失译文则请求」的分支，不改解析与存储。
