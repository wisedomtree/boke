# 音乐视觉特效 · 初始页 3D 交互 · 全局质感 改动文档 v0.5

> 状态：**待确认（尚未实施）** ｜ 日期：2026-10-12 ｜ 版本：v0.5（收敛版）
> 参考项目：`H:\mineradio\Mineradio-paused-main\Mineradio-paused-main`（Electron 音乐播放器，原生 JS 模块 + Three.js）
> 关联：[motion-design.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/4-frontend/motion-design.md)、[personalization-system_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/4-frontend/personalization-system_v1.0.md)
> 历史版本：v0.1 / v0.2 / v0.3 / v0.4（保留备查，本文为当前版本）

**v0.5 相对 v0.4 的修订**（依你的三条定案收敛）：
1. **歌词翻译定案**：**只显示 LRC 自带双语；无自带译文则只显示原文** —— **不做 AI 翻译、不做译文缓存/后端存储**（§5.3 三级来源简化为一级）。（你的答复 2）
2. **图层 2 玻璃定案**：**默认关、可选开**（重申，方案不变）。（你的答复 1）
3. **E2 平台定案**：**优先支持酷狗**公开歌单。（你的答复 3）
4. 删除与 AI 翻译相关的配置项、文件改动与风险条目；待确认由 4 项收敛为 **2 项**。
5. 其余（效果规格书、参数对照表、验收判据、缺口清单）保留 v0.4 补强内容。

> v0.4 的审视结论：新增 **§0 审视结论 + 缺口清单**、**§5 效果规格书（定义·构成·参数·可量化验收）**、**§2.9 参考→本项目参数对照表**、**§8.7 默认=现状开关矩阵**。

---

## 0. 审视结论（完备性自评）

### 0.1 需求覆盖核对

| # | 你的需求 | 覆盖处 | 关键定案 |
| :-- | :--- | :--- | :--- |
| 1 | 学参考项目「音域回响」 | §2.1 | 复用 `player.ts` analyser，仅新增聚合 |
| 2 | 学「背景星河」 | §2.2 | three.js 420 粒子 + 同款 uniform |
| 3 | 学「下方控制栏玻璃」 | §2.5 | SVG displacement：`blur(11px)` + 双渐变 + `difference` + `feOffset` |
| 4 | 学「酷狗等账号信息获取」 | §2.8 | 学机制；本轮**只读取公开歌单（优先酷狗）**，不落地登录态音源 |
| 5 | 主题风格应用到图层 2 + 可增配置 | §7.1 | **可选项、默认关**；降级链 + 面积保护 |
| 6 | 音域/星河与音乐组件结合，主要为点击后弹窗 | §6 | 弹窗内星河 + 音域 + 歌词 |
| 7 | 播放时鼠标靠近左侧边缘出现歌单队列 | §9 | 进 `48` / 出 `380` / 延迟 `500ms`；仅播放中 |
| 8 | 音乐组件更完备（歌词、特效分高中低、性能、小组件小升级） | §5 / §7.2 / §14 | 特效规格书 + token 级质感清单 |
| 9 | 架构预留升级空间 | §4 | `FxModule` 契约 + 扩展点表 |
| 10 | 初始页去音乐组件律动（保留音乐设置） | §8.1 | 仅去 canvas 对 `musicBeat` 消费 |
| 11 | 初始页 3D 交互（滚轮/单击进入、左键拖动转视角） | §8.2 | 交互语义表 + 验收判据 |
| 12 | 引力场改圆 + 保留两模式 + 边缘渐隐 | §8.5 | 极坐标采样 + `alpha*=1-smoothstep(.75,1,d)` |
| 13 | 01 效果细化 + 一点点律动 | §8.6 | 自身节拍（不接音乐） |
| 14 | 整体项目质感提升 | §7.2 | token 级清单 |
| 15 | ctrl+滚轮调远近、文字随视角、进场动效调整 | §8.3 / §8.4 | CSS 3D transform + `camPush` 段 |
| 16 | 需要读取歌单 | §10 | E1 本地文件 + E2 酷狗公开歌单 |

### 0.2 审视发现并已修复的问题

- **P0｜缺验收判据** → §5 每个效果都有可量化判据。
- **P0｜3D 歌词机制空泛** → §2.3 补全（THREE.js mesh + 相机相对布局 + 距离衰减公式）。
- **P1｜质量档未对齐** → §2.7/§4.1 对齐（参考 `low/balanced/ultra` ↔ 本项 `low/medium/high`）。
- **P1｜参数无出处** → §2.5/§2.6 补精确数值与行号。
- **P1｜歌词翻译口径** → 收敛为「仅 LRC 自带」（§5.3）。
- **P2｜缺参数对照 / 缺回退矩阵** → §2.9 / §8.7。

### 0.3 目标态一句话

> 在**不改默认观感、不改播放逻辑**的前提下，为音乐组件补齐「弹窗星河 + 音域回响 + 双语歌词（仅用自带译文）」，为图层 2 提供**可选**玻璃，为初始页提供 **3D 视角交互 + 圆形/方形引力场（边缘渐隐）+ 01 细化**，并把特效统一收进**可分档、可插拔、单 rAF** 的前端特效层。

---

## 1. 已确认决策

### 1.1 你已确认的 9 条

| # | 决策 | 定案 |
| :-- | :--- | :--- |
| 1 | 图层 2 玻璃 | **可选项，默认关、可选开**（不改默认视觉 → 不与 ADR-33 冲突） |
| 2 | 星河依赖 | **允许新增 `three.js`** → 弹窗星河用 three.js（**动态 import 懒加载**） |
| 3 | 质量档 | 默认 **`auto`**（自动探测） |
| 4 | 歌词 | 默认 **3 行**，**需要翻译** → 收敛为**仅显示 LRC 自带双语**（见 1.2-10） |
| 5 | 初始页视角 | **`ctrl + 滚轮`调远近**；**文字跟随视角**（同参考项目歌词）；**进入首页动效需相应改动** |
| 6 | 引力场 | **保留 `circle` / `square` 两模式**，**边缘做渐隐** |
| 7 | 初始页音乐 | **只去除「律动」**；**保留音乐设置**（不改原文保留 `GalaxyPlayer` 与 `ui.heroMusic`） |
| 8 | 交互语义 | **单击进入**、**滚轮进入**；**双击不做**；**左键按住拖动 → 只转视角，不进入** |
| 9 | 歌单 | **需要读取歌单**（本地歌单文件 + 平台公开歌单；**E2 优先酷狗**） |

### 1.2 本次补定

| # | 项 | 定案 | 依据 |
| :-- | :--- | :--- | :--- |
| 10 | 歌词翻译 | **只用 LRC 自带双语**：自带则原文 + 译文两行显示；**无自带译文 → 只显示原文，不请求翻译、不缓存译文**（不做 AI 翻译） | 你的答复 2「没有自备译文的就不用管了」 |
| 11 | 图层 2 玻璃默认 | `l2GlassEnabled = false`（默认关、可选开） | 你的答复 1 |
| 12 | E2 平台优先级 | **优先支持酷狗**公开歌单 | 你的答复 3 |
| 13 | 3D 文字层实现 | **CSS 3D transform**（`perspective` + `rotateY/rotateX` + `translateZ`）跟随相机，**不**改用 canvas | 保留文本可选中/样式令牌/无障碍 |
| 14 | 质量档命名 | 沿用 `auto/high/medium/low`，**映射**参考 `balanced/ultra` | 与本项目既有 UI 文案一致 |

---

## 2. 参考项目调研（精确参数 + 出处）

### 2.1 音域回响
- `public/js/modules/05-playback/08-audio-graph-controls.js`
- `AudioContext` → `createMediaElementSource`（失败降级 `captureStream`）→ **两个** `AnalyserNode`：主 `fftSize=FFT_SIZE`、`smoothing=0.58`；节拍 `fftSize=BEAT_FFT_SIZE`、`smoothing=0.10`
- `getByteTimeDomainData` + `getByteFrequencyData`，256 点步长求能量和
- 可配：灵敏度、频段起止、阈值、脉冲、低/中/高频权重、空气颗粒
- **本项目差异**：`player.ts` 用 `fftSize=256`、`smoothing=0.8`、`bars=24`、`bandAvg(lo,hi)`；**无需重建**，仅新增聚合导出（§4.1）

### 2.2 背景星河
- `02-visual/03-lyrics-star-river.js`：Three.js `BufferGeometry`（**420 粒子**）+ `ShaderMaterial`
- attribute：`seed` / `lane` / `deepSeed`（三层视差）
- uniform：`uTime / uBass / uBeat / uWidth / uHeight / uColorA / uColorB / uOpacity`
- vertex：流动 + 曲线 + 呼吸 + 深度压暗 + 大小衰减；fragment：双色混合 + `uBeat` 闪烁
- **歌词驱动**：随歌词文本宽度/发光强度调 `uWidth / uHeight / uOpacity`

### 2.3 3D 歌词与相机（v0.3 缺口 → 补全）★

参考项目的 3D 歌词**不是 HTML**，而是 Three.js 场景内、**相机相对布局**的文字 mesh：

| 机制 | 位置 | 关键事实 |
| :-- | :--- | :--- |
| 文字 mesh 构建 | `02-visual/13-lyrics-mesh-build.js` L34-90 | 每行 → `THREE.Group` + `THREE.PlaneGeometry(worldW, worldH)`；`renderOrder=43.4`；`group.position.y += enterDir * lineWorldStep`（换行进入位移） |
| 主 shader | `02-visual/11-lyrics-shaders.js` L64-141 | uniform：`uMap / uOpacity / uProgress / uFeather / uGlowColor / uSolarColor / uSweep / uShimmer / uGlitch / uEdgeBoost` |
| **随相机**（关键） | `02-visual/02-lyrics-state-layout.js` L52-75 | 读 `camera.getWorldDirection()` + `quaternion` → `lyricCameraDir/right/up`，按相机右/上/前**偏移歌词位置** → 文字贴合当前视角 |
| 相机适配锁 | 同上 L94-110 | `viewportFit`，**最大缩放 `0.80`**（`LYRIC_CAMERA_LOCK_MAX_SCALE`） |
| **行距离衰减**（关键） | `02-visual/12-lyrics-row-layers.js` L108-130 | 深度 `lyricRowDepthZ = 0.055 - abs^1.06*0.145`；缩放 `clamp(1-abs*0.026, 0.84, 1.02)` |
| 上下边缘遮罩 | `02-visual/10-lyrics-mask-textures.js` L2-18 | `topBand / bottomBand / midBoost` 按 `strength` 生成顶/底透明过渡 + 中部增强 |
| 字距/行高 | `02-visual/05-lyrics-fonts-texture.js` L118-123 | `lyricLetterSpacingPx`、`lyricLineHeightFactor` |
| 自由相机 | `01-scene/01-orbit-free-camera.js` L34-143 | `focusEase / radiusEase / camPunch / beatCam` |
| 聚焦编排 | 同上 L177-225 | `activateFocusZone` 设 `theta/phi/radius/lookAt`（shelf/queue 等区域） |
| 节拍相机 | `01-scene/02-beat-camera-runtime.js` L35-47 | `primeCinemaAfterTrackStart` 设 `beatCam.punch/radiusKick/phiKick/thetaKick` |

**本项目怎么用**：不引入 mesh 歌词方案；**吸收两条公式** —— ① 行距离衰减/缩放（用于弹窗 `LyricsStage`，§5.3）；② 相机相对偏移（用于初始页 3D 文字层，§8.3）。

### 2.4 进入 / 退场动效编排
- `10-shell/03-splash.js` L19-27：缓动 `splashSmoothstep`、`splashEaseOutCubic`
- 同上 L122-177：splash shader **时间线分段** `intro → bloomIn → climax → afterglow → calm → settle`
- 启发：进入动效应**分段编排**。本项目 `HERO_SEQ` 已是进度驱动分段，仅**新增相机前推段**（§8.4）。

### 2.5 控制栏玻璃（精确数值）
- `05-playback/15-control-glass-animations.js` L11-78：
  - `controlGlassChromaticOffset`（默认 **50**）归一化 → `feOffset` **三向色差**
  - `generateControlGlassDisplacementMap()`：`glass-red` / `glass-blue` **双层渐变** + `mix-blend-mode:difference` + 内矩形 **`blur(11px)`**
- `00-state/04-fx-defaults.js` L67-72：`controlGlassChromaticOffset=50`、`playlistPanelGlassBlur=14`、`playlistPanelGlassDensity=0.55`
- `00-state/06-fx-runtime-layout.js` L26-68：clamp 后注入 CSS 变量 `--playlist-sticky-blur`、`--playlist-toolbar-blur`
- 歌单面板：`backdrop-filter: blur(40px) saturate(1.4)`（`public/css/index.css`）

### 2.6 左侧歌单队列 peek（精确数值）
- `10-shell/01-viewport-resize-shortcuts.js`：**x<48 进入（立即）**、**x>380 离开（延迟 500ms）**
- `10-shell/02-peek-panels-upload.js` L71-119：`setPeek(el,true,'pl')` 加 `peek` 类；关闭加 `playlist-panel-closing` 类并延迟移除
- 同上 L199-208：阈值常量 `PLAYLIST_PANEL_EDGE_TRIGGER_X` / `..._FULLSCREEN_...` / `..._HOME_...`

### 2.7 质量档 / 帧调度（精确）
- `00-state/08-desktop-render-power.js` L41-99：依据 `hardwareConcurrency` / `deviceMemory` / `devicePixelRatio` / **渲染面积** 判定 `low | balanced | ultra` → 映射 `runtimePerfBudgetLevel` + `runtimePerfScale`
- `00-state/04-fx-defaults.js` L186-189：默认 `performanceQuality='eco'`、`performanceBackground='release'`、`foregroundFpsMode='vsync'`
- `00-state/10-frame-scheduler.js` L15-47：统一 **frame gate**（按 `targetFps` 算最小间隔、跳过不足帧、统计 `runs/skips`）
- `11-main-loop.js` L77-153：`isDeepBackgroundMode()`（`document.hidden`）→ 后台降帧
- **本项目怎么用**：档位名 `high/medium/low`（=参考 `ultra/balanced/low`）；**单 rAF + 帧门控 + `document.hidden` 即停**（§4.2）

### 2.8 第三方账号与歌单

| 平台 | 文件 | 登录态字段 | 风险 |
| :-- | :--- | :--- | :--- |
| **酷狗（本轮优先）** | `kugou-api.js` | `userid / token / mid / dfid` → `loggedIn`；带 `KUGOU_SIGN_KEY_SALT` | 高 |
| 汽水 | `qishui-*.js`、`qishui-audio-decryptor/` | `session_cookie`（扫码轮询） | 极高（含音频解密） |
| QQ 音乐 | `qq-vip-api.js` | Cookie 文件 | 高 |
| Spotify | `spotify-api.js` | OAuth `refresh_token` | 低（官方） |

统一形态：`/api/<平台>/login/{status,cookie,qrcode,check}`。
> **本项目范围（决策 9 + 补定 12）**：只做**歌单读取** —— E1 本地文件 + **E2 酷狗公开歌单**；**不做音频解密/直取播放地址**（E3）。

### 2.9 参考项目 → 本项目 参数对照表 ★

| 能力 | 参考项目参数 | 本项目落点 | 本项目参数（定案） |
| :-- | :--- | :--- | :--- |
| 音频分析 | 主 `smoothing=0.58`；节拍 `0.10` | `player.ts` 复用 | 保留 `256/0.8`，**新增** `spectrum{bass,mid,high,level,beat}`；节拍沿用 `beatEnv` |
| 星河粒子 | 420 | `fx/starRiver.ts` | `high 420 / medium 240 / low 120 或静态`；attributes 同名沿用 |
| 星河 uniform | `uTime/uBass/uBeat/uWidth/uHeight/uColorA/uColorB/uOpacity` | 同上 | 同名沿用；`uColorA/B` ← `--brand/--brand-3` |
| 歌词行衰减 | 深度 `0.055-abs^1.06*0.145`；缩放 `clamp(1-abs*0.026,.84,1.02)` | `LyricsStage.vue` | **采用同公式**，映射为 `translateY/scale/opacity` |
| 歌词相机适配 | 最大缩放 `0.80` | 初始页 3D 文字层 | 文字层 `maxScale=1.0`，远近视差 `fxHeroDrag` |
| 玻璃折射 | `blur(11px)` + 双渐变 + `difference` + `feOffset`（色差 50） | `styles/glass.ts` | `l2GlassBlur=11`、`l2GlassChroma=50`、`l2GlassScale=12` |
| 歌单面板玻璃 | `blur=14`、`density=0.55`；面板 `blur(40px) saturate(1.4)` | `PlaylistPeek.vue` | `--pk-blur:40px`、`--pk-sat:1.4` |
| 边缘 peek | 进 `x<48`、出 `x>380`、延迟 `500ms` | `useEdgePeek.ts` | 同名默认值，可配 |
| 质量档 | `low/balanced/ultra`（核数/内存/DPR/面积） | `fx/quality.ts` | `low/medium/high`（= low/balanced/ultra），`auto` 同因子探测 |
| 帧调度 | frame gate（`targetFps` + skip + runs/skips） | `fx/engine.ts` | 单 rAF + 每模块 `targetFps` 门控 + `document.hidden` 即停 |
| 进入编排 | splash `intro→bloomIn→climax→afterglow→calm→settle` | `heroTiming.ts` | 沿用 `HERO_SEQ`，**新增** `camPush` 段 |
| 歌单解析 | `applyBuiltInPlaylistSnapshot` + `normalizeBuiltInPlaylistRows` | `server/.../music_import.py` | 归一化输出 `{name, artist, album, url?}` |
| 酷狗歌单 | `kugou-api.js` 公开接口 | `server/.../music_platform.py` | **优先酷狗**公开歌单→归一化列表（不落地登录态音源） |

---

## 3. 本项目现状盘点与缺口

### 3.1 现状盘点

| 能力 | 现状（文件） | 差距 |
| :-- | :--- | :--- |
| 音频分析 | ✅ `player.ts`：`analyser`(256/0.8)、`barAmp`(24)、`gridAmp`(5×5)、`beatEnv`、`musicBeat` | 缺聚合 `spectrum{bass,mid,high,level,beat}` |
| 歌词 | ⚠️ `utils/lrc.ts`：`LrcLine{time,text}` + `parseLrc` + `currentIndex`；`GalaxyPlayer` 固定 3 行硬切 | **无译文**（无 `trans`）；无平滑滚动/点击定位 |
| 弹窗 | ✅ `WidgetStage`（遮罩 + `min(500px)` 卡片 + `--l3-a`）、`MusicStage`（圆盘/传输/进度/模式/音量/列表） | 无背景动效；卡片纯实底 |
| 图层 | ✅ `l2Opacity(96)`/`l2Tint(8)`/`l3Opacity(100)` → `--l2-a/--surf-a/--tb-a/--l3-a`；`--glass-bg/--glass-sheen/--glass-filter` | L2 无玻璃质感（`--glass-filter` 恒 `none`） |
| 初始页 | ✅ `BlogHero.vue`（Teleport body, `z60`；`@click=play`、`@wheel=进度`、`@pointermove=--px/--py` 20px；`HERO_SEQ` 进度驱动；`GalaxyPlayer hero` 左下）+ `binaryEarth.ts`（透视管线 `el=22°`、`camD=6.2R`；**方形引力场** `Rg=4.6R`、`rows30×cols56×sub2`、`warpW` 洛伦兹核、`BUCKETS=5`、`bucketWidth=1.8+w*2.4`、`bucketAlpha=.75+.25w`、`gridFade`、`galaxyRot`、`zoom`） | 无拖动转视角；引力场**方形无渐隐**；文字为平面覆盖；canvas 消费 `getMusicBeat()` |
| 小组件 | ✅ `registry` 9 个（cats/tags/types/stats/recent/activity/visit/toc/music） | 质感朴素 |
| 前端特效 | ❌ 无统一抽象 | 无法分档/扩展 |
| 音乐后端 | ✅ `/api/music`：列表/新建/`from-url`/更新/删除/`upload`/`file/{fn}`（`server/app/routers/music.py`） | 无歌单文件解析；无平台歌单读取 |
| 依赖 | `web/package.json`：**无 three.js** | 需新增（决策 2） |

### 3.2 缺口清单（实施前必须解决）

| 级别 | 缺口 | 解决处 |
| :-- | :--- | :--- |
| P0 | 无质量档 → 高低端机同帧率拖垮 | §4.1 |
| P0 | 多特效各自 rAF 抢主线程（已有「合成层超预算→顿挫」教训） | §4.2 |
| P0 | 特效无契约 → 新增即改调用方 | §4.3 |
| P0 | 歌词无译文/无平滑滚动 | §5.3 |
| P1 | 初始页文字不随视角、引力场方形 | §8.3 / §8.5 |
| P1 | 图层 2 无玻璃可选 | §7.1 |
| P1 | 无歌单读取 | §10 |
| P2 | 小组件质感 | §7.2 |

---

## 4. 特效架构（预留升级空间）

### 4.1 质量档裁决（`web/src/composables/fx/quality.ts`）

```ts
export type FxQuality = 'auto' | 'high' | 'medium' | 'low'
export type FxLevel = 'high' | 'medium' | 'low'   // auto 解析后的实际档位
export interface FxContext { level: FxLevel; reduced: boolean; dpr: number; targetFps: number }
```

| 档 | 判定 | 星河粒子 | 音域刷新 | 玻璃折射 | 场采样 |
| :-- | :--- | :-- | :-- | :-- | :-- |
| `high` | 手动 / `hardwareConcurrency ≥ 8` 且非省电 | 420（three） | 每帧 | SVG 折射可用 | 100%（`60×120`） |
| `medium` | `auto` 常见落点 / 4~8 核 | 240 | 每 2 帧 | 降级 `backdrop-filter` | 60% |
| `low` | 手动 / `≤4` 核 / `prefers-reduced-motion` / 省电 | 120 或静态 | 每 3 帧 | 关 | 30% |

- `auto` 探测（对齐 §2.7）：`hardwareConcurrency`、`deviceMemory`、`devicePixelRatio`、`matchMedia('(update: slow)')`、`prefers-reduced-motion`、**首屏 30 帧耗时采样**；
- **运行时自动降级**：连续 3 帧 `>16ms` → 降一档，**只降不升**；用户手动档位优先；
- `targetFps`：`low=30`，其余 `0`（跟 vsync）。

### 4.2 单 rAF 引擎（`fx/engine.ts`）

- 全局**唯一** rAF；各模块按各自 `targetFps` 门控调用（frame gate，对齐 §2.7）；
- `document.hidden === true` → 立即停 rAF，恢复可见再启；
- **空闲自停**（v0.5 补齐）：某帧内**无任何模块 `enabled()`**（如播放暂停后音域能量已衰减干净）→ 不排下一帧，彻底停表；
- **`wakeFx()`**：模块 `enabled()` 由「假」变「真」且该边沿**不经过 `registerFx`**（如播放恢复）时，模块侧须显式唤起，否则引擎已停表、该模块将不再绘制。新增模块须自检这一条；
- 每帧记录 `dt` 与耗时，供 `quality.ts` 判定降级。

### 4.3 模块契约（可插拔）

```ts
export interface FxModule {
  name: string
  enabled(ctx: FxContext): boolean          // 参与本帧？（受质量档/用户开关约束）
  mount(el: HTMLElement | null, ctx: FxContext): void | Promise<void>
  frame(ctx: FxContext, dt: number, t: number): void
  unmount(): void
}
```
- 新增特效 = **加一个模块文件 + 注册一行**，调用方零改动。

### 4.4 数据流

```
<audio> → player.ts(AnalyserNode) → spectrum{bass,mid,high,level,beat}
                                    ├→ AudioReverb（音域环）
                                    ├→ starRiver（uBass/uBeat/uOpacity）
                                    └→ LyricsStage（发光 + 行切换脉冲）

ui.fxQuality → quality.ts → engine.ts → 各 FxModule.enabled/采样
ui.l2Glass*  → glass.ts   → L2 卡片/顶栏 filter
hero 指针/ctrl+滚轮 → heroCamera.ts → binaryEarth(camYaw/camPitch/camDist) + 3D 文字层
```

### 4.5 扩展点（为什么留）

| 未来需求 | 扩展点 | 改动量 |
| :-- | :--- | :--- |
| 新增场形状 | `fxFieldShape` 枚举 + `binaryEarth` 采样分支 | 加一个 case |
| 新增弹窗特效 | 实现 `FxModule` 并注册 | 1 文件 + 1 行 |
| 接入更多平台歌单 | `music_platform.py` 按 `provider` 分派 | 加一个适配函数 |
| 弹窗换三维场景 | `starRiver` 已隔离在 `fx/` | 限域替换 |

---

## 5. 效果规格书（定义 · 构成 · 参数 · 验收）★

### 5.1 音域回响 `AudioReverb.vue`

- **效果定义**：把当前音乐的低/中/高频能量实时映射为圆盘外圈的环形律动。
- **视觉构成**：`GalaxyDisc` 外圈叠加 Canvas 2D 层；`ring` 为主形态（同心环振幅 ∝ `bass`），另有 `bars` / `wave` / `off`。
- **参数**：`fxReverbStyle='ring'`、`fxReverbGain=1`（0.4~2）；频段：低 `bin 0~8%` / 中 `8~35%` / 高 `35~100%`。
- **验收判据**：① 播放时三频分量可见分离；② **暂停后 400ms 内**幅度衰减 `<0.02` 且 rAF 停（Engine 帧计数不再增长）；③ `low` 档刷新降为每 3 帧，`off` 零开销（不注册）。

### 5.2 背景星河 `fx/starRiver.ts`（three.js）

- **效果定义**：弹窗内一层纵深星河，随音乐起伏、随歌词行切换脉冲。
- **视觉构成**：`BufferGeometry` 粒子（`seed/lane/deepSeed` 三层视差）+ `ShaderMaterial`；`uColorA/B` ← `--brand/--brand-3`。
- **参数**：粒子按档 420/240/120；DPR ≤2；`fxStarDensity=1`（0.4~1.6）。
- **验收判据**：① `three` 为**独立 chunk**（首屏不加载）；② 暂停 **1.2s 内** `uBass→0`；③ `reduced-motion` → **静态一帧**；④ `ResizeObserver` 同步 `setSize + camera.aspect`，无拉伸。

### 5.3 双语歌词 `LyricsStage.vue`（★ 依你的答复 2 收敛）

- **效果定义**：把当前歌词做成「上一行 / 当前行 / 下一行」居中窗口，当前行高亮放大，**有自带译文时同屏显示译文**。
- **视觉构成**：窗口行数 3/5/7（**默认 3**）；当前行品牌色渐变 + 发光；**行衰减采用参考公式**（§2.3）：`depthZ = 0.055 - abs^1.06*0.145`、`scale = clamp(1-abs*0.026, 0.84, 1.02)`，映射为 `translateY/scale/opacity`。
- **译文来源（**单一**）**：
  - **仅解析 LRC 自带双语** —— 自带 → 原文行下显示译文行；**无自带译文 → 只显示原文**；
  - **不做 AI 翻译、不做译文缓存、不做后端译文存储**。
- **解析**（`utils/lrc.ts` 扩展，`GalaxyPlayer` 与 `LyricsStage` **共用**）：
  - `LrcLine { time, text, trans? }` + `parseLrcBilingual()`；
  - 同时间戳（容差 ≤0.3s）成对 → 第一行 `text`、第二行 `trans`；孤行只填 `text`；
  - 兼容同行分隔 `[mm:ss.xx]原文 / 译文`、`原文 // 译文`。
- **交互**：点击行 → `ps.seek(行时间)`（误差 target <0.2s）；hover 显示时间；无歌词 → 5×5 律动网格（复用 `gridAmp`）。
- **验收判据**：① 3/5/7 行窗口切换生效，当前行恒居中；② 自带双语配对正确率 `≥95%`（测试集：双语文 LRC 20 首 + 单语 20 首）；③ 滚动为**平滑过渡**（`--ease-out`），非硬切；④ **单语歌词只显示原文、无占位/空行**。

### 5.4 图层 2 玻璃 `styles/glass.ts`（**可选项，默认关**）

- **效果定义**：给「内容面」（弹窗卡片 / `WidgetBox` 卡片 / 顶栏）一层**折射式玻璃**（非简单模糊），作为多种质感中的一种**可选项**。
- **视觉构成**（对齐 §2.5）：动态注入 SVG `<filter>` —— 双层渐变 `glass-red/glass-blue` + `mix-blend-mode:difference` + `feGaussianBlur(11px)` 生成 displacement map + `feOffset` 三向色差。
- **参数**：`l2GlassEnabled=false`、`l2GlassBlur=11`、`l2GlassScale=12`、`l2GlassChroma=50`(0~100)、`l2GlassSaturate=1.4`、`l2GlassSheen=0.5`。
- **降级链**：SVG 折射 → `backdrop-filter: blur(var(--l2-blur)) saturate(var(--l2-sat))` → 纯实底（现状）。
- **面积保护**：元素面积 `> 640×480` → 自动走 `backdrop-filter`。
- **多目标实现**（v0.5 补齐）：弹窗卡片 / 侧栏组件卡片（`BlogLeft`/`BlogRight`）/ 顶栏三处共用 `composables/useL2Glass.ts` 挂载；**每个元素持有独立 `<filter>`**——若共用同一份 `feImage` map，各元素尺寸/圆角不同会互相覆盖导致折射错乱。元素不再使用（关玻璃 / 卸载 / 降级）时立即回收其 filter，defs 内无 filter 时整体移除隐藏 `<svg>`，故「卸载后 DOM 无残留」由结构保证。
- **验收判据**：① 开启后边缘可见**色散/折射**（开关前后截图差异 ≥ 阈值）；② 关闭后**逐像素等价于现状**；③ 卸载后 DOM **无残留 `<filter>`**；④ `low` 档自动 `backdrop-filter`。

### 5.5 初始页 3D 交互 · 引力场 · 01
见 §8（验收判据集中在 §8.2~§8.6）。

### 5.6 左侧歌单队列 `PlaylistPeek.vue`

- **效果定义**：播放音乐时，鼠标靠近屏幕**左缘**自动滑出歌单/队列，离开后延迟收起。
- **视觉构成**：左侧滑出面板（`translateX(-100%)→0` + `opacity`，`--ease-out`）；`backdrop-filter: blur(40px) saturate(1.4)`；列表项 = 当前曲目 + `player.tracks`。
- **参数**：`fxPeekEnter=48`、`fxPeekLeave=380`、`fxPeekDelay=500`(ms)；**仅 `player.playing===true` 启用**；`<768px` 或触摸设备禁用。
- **验收判据**：① `x<48` 立即出现、`x>380` 延迟 500ms 收起；② 暂停时**不触发**；③ 点列表项 `ps.pick()` 生效且不误触顶栏/内容；④ `low` 档玻璃降级仍可用。

---

## 6. 弹窗音乐组件完善（结构 + 职责）

```
WidgetStage（遮罩 + 卡片 L3）
├─ 背景层：starRiver（three.js；pointer-events:none；随 spectrum 律动）
├─ 主体：MusicStage
│    ├─ GalaxyDisc（保留）+ AudioReverb（叠加）
│    └─ 传输/进度/模式/音量（保留）
└─ 歌词区：LyricsStage（新增，替换现有固定 3 行硬切）
```

| 组件 | 职责 | 不做 |
| :-- | :--- | :--- |
| `WidgetStage.vue` | 遮罩+卡片；挂背景星河；应用 L2 玻璃（若开） | 不持有播放状态 |
| `MusicStage.vue` | 组装圆盘/音域/传输/歌词 | 不做音频解析（用 `player.spectrum`） |
| `AudioReverb.vue` | 频谱→视觉（Canvas 2D） | 不建 AudioContext |
| `LyricsStage.vue` | 歌词窗口 + 自带双语 + 滚动 + 点击定位 | 不请求翻译（仅 `lrc.ts` 解析） |
| `GalaxyPlayer.vue` | 侧栏/初始页播放器（保留既有布局） | 歌词区复用 `LyricsStage` 能力，**不重复实现解析** |

---

## 7. 图层 2 玻璃与全局质感

### 7.1 图层 2 玻璃

同 §5.4。位置：设置 > 个性化 > **图层** 下新增「图层 2 · 玻璃质感」组（**默认关、可选开**）。

### 7.2 全局质感提升（token 级清单，克制、不重构）

| 对象 | 升级 | 影响面 |
| :-- | :--- | :--- |
| 全局变量 | 收敛复用 `--r/--line/--sh-card` 与过渡时长，**不新增曲线** | 全站 |
| `WidgetBox` 卡片 | hover 抬升 1px + 描边高光微亮；标题左侧 2px 品牌色细条 | 侧栏 9 组件 |
| `StatsWidget` | 数字进入时**一次性**计数动画 | 单组件 |
| `ActivityWidget` | 格子 hover tooltip（日期/篇数） | 单组件 |
| `RecentWidget` | 列表项 hover 左侧品牌色指示条 + 日期淡入 | 单组件 |
| `VisitWidget` | 迷你趋势线（**自绘 SVG，不引依赖**） | 单组件 |
| 弹窗卡片 | 顶缘 1px 高光（`--glass-sheen`）+ 圆角统一 | WidgetStage |
| 全局 | 新动效只用 `--ease-out/--ease-soft` + `--dur-*` 三档（对齐 `motion-design.md`） | 新增代码 |

> 全部受 `fxQuality` 约束（`low` 关微动效）。

---

## 8. 初始页改造（`BlogHero.vue` + `binaryEarth.ts` + `heroTiming.ts`）

### 8.1 音乐：只去律动，保留设置（决策 7）

- **保留**：`GalaxyPlayer hero` 挂载、`ui.heroMusic`（`enabled/volume/track/loop`）全部字段与设置项、`musicBeat` 模块、侧栏律动网格。
- **去除**：初始页 canvas 对 `musicBeat` 的消费 —— `BlogHero` 不再每帧 `getMusicBeat()`；`binaryEarth` 的 `beat` 入参**保留但传 0**（便于回退）。

### 8.2 3D 交互（决策 5 / 8）

`DrawOpts` 新增（默认值 = 现状，零回归）：

```ts
camYaw?: number     // 相机水平角（度）：左键拖动 → 绕 Y 轴
camPitch?: number   // 相机俯仰（度）：限 ±25°，防翻面
camDist?: number    // 相机距离倍率：ctrl+滚轮 0.7~1.6
interact?: boolean  // 交互中：暂停进度推进，避免与「进入」冲突
```

| 操作 | 行为 | 实现 |
| :-- | :--- | :--- |
| 单击 | **进入首页**（进度 →1） | `click`（非拖动、非播放器内）→ `play()` |
| 滚轮 | **进入首页**（进度累加、跟手定格） | 保留现 `onWheel`（`ui.heroWheelSens`） |
| ctrl + 滚轮 | **调远近**（不推进进度） | `wheel` + `ctrlKey` → `camDist` |
| 左键按住拖动 | **只转视角，不进入** | `pointerdown(button 0)` → `setPointerCapture` → 累加 `camYaw/camPitch`（灵敏度 `fxHeroDrag`）→ `pointerup`；光标 `grab/grabbing` |
| 双击 | **不做** | — |
| 键盘 | 保留（Enter/Space/↓/→） | 现状 |

- **拖动抑制 click**：`pointerup` 累计位移 `>6px` → 抑制随后的 `click`。
- 视差 `--px/--py`（20px）与相机偏移**合并进同一 `heroCamera` 模型**，避免叠加打架。

**验收判据**：拖动 100px → `camYaw` 变化 ≈ `100 × fxHeroDrag × 0.25°`；`camPitch ∈ [-25°, +25°]`；`camDist ∈ [0.7, 1.6]`；位移 >6px 时拖动结束**不进入**。

### 8.3 3D 文字层（决策 5，补定 13）

- 标题/副标题由「平面覆盖」改为**随视角变化**：按 `camYaw/camPitch/camDist` 计算 `perspective + rotateY/rotateX + translateZ + scale`（CSS transform）；
- 语义对齐参考歌词（§2.3）：文字贴合当前视角、有透视缩放；**不**改用 canvas（保留可选中/样式令牌/无障碍）。
- **验收判据**：拖动视角时文字有明确透视位移与缩放；`camDist` 变化时文字近大远小；层级始终在图形之上（`z-index:3` 不变）。

### 8.4 进入首页动效调整（决策 5 后半）

- 现状：`HERO_SEQ` 进度驱动（文字退场 → 图形 → 左右栏 → 中栏），`commitEnter()` 卸载 Hero。
- 调整（参考 splash 分段编排，§2.4）：
  1. **视角归位**：`pTarget→1` 时 `camYaw/camPitch` 以 `TAU_SETTLE` 收敛到 0，`camDist→1`；
  2. **相机前推**：新增 `camPush` 段（`camDist 1→0.85` 视差前推 + 图形轻微放大），与元素退场**并行**，替代原「银河静止淡出」的割裂点；
  3. **与三栏衔接**：`p=1` 时 Hero 卸载、三栏 `--hp-*` 已达终值 → 数值一致无跳变。
- `heroTiming.ts` 新增 `camPush` 区间（可调）。

**验收判据**：进入过程无卡顿、无元素残留；全程流畅（无中间停滞）；拖动过视角后进入仍回正无跳变。

### 8.5 引力场：双模式 + 边缘渐隐（决策 6）

- **保留两模式**：`fxFieldShape = 'circle' | 'square'`（默认 `circle`）
  - `circle`：**极坐标圆盘采样** —— 同心环 `RINGS` 圈（`r = Rg·(k/RINGS)^1.35`，内疏外密）+ 辐射线 `SPOKES` 条（θ 等分）；
  - `square`：现状方形网格（保留对比/回退）；
  - 井形变 `warpW(x,z)` 洛伦兹核**公式不变**；`BUCKETS`/`bucketWidth`/`bucketAlpha`/远缘剔除**沿用**。
- **边缘渐隐**（两模式通用）：归一化距离 `d`（`circle → r/Rg`；`square → max(|x|,|z|)/Rg`），`alpha *= 1 - smoothstep(0.75, 1.0, d)` → **外缘自然消隐，无硬边**；可选极淡「膜边界」描边（`ringEdge`，≤0.25）。
- 采样量：`high` 与现 `60×120` 同量级；`medium/low` 减半/四分之一。

**验收判据**：两模式可切；外缘在 `d>0.75` 起透明度连续降至 0（无硬边/断线）；两模式在**同一井心**处形变一致（同一 `warpW`）；切换模式无闪烁。

### 8.6 01 效果细化 + 轻微律动（决策 7 后：律动改为自身节拍）

- 升级：**流光**（按位置相位差 `sin(t·ω+φ)` 扫描）、**呼吸**（周期 4~6s、幅度 ±3%）、**闪烁**（少量重点字符低频）、**轻微律动**（**自身固定节拍**，等效 ~60 BPM 柔和起伏，**不接 `musicBeat`**，受 `fxQuality` 与 `fxHeroPulse` 控制）。
- 实现：`drawBinaryEarth` 的 01 分支加相位项；`low` 档仅保留呼吸。
- **验收判据**：`fxHeroPulse=0` 时字符完全静止；`>0` 时柔和起伏但**与音乐无关**（暂停音乐后起伏仍在）；`low` 档无流光/闪烁。

### 8.7 逐项「默认 = 现状」开关矩阵（零回归保证）

| 项 | 配置默认 | 默认时行为 | 回退方式 |
| :-- | :--- | :--- | :--- |
| 3D 视角交互 | `fxHeroDrag=1`（需拖动才生效） | 不拖动即与现状一致 | 拖动静默不影响 |
| 3D 文字层 | 开启 | 静止时视觉接近现状 | 需完全平面可加 `fxHeroText3d=false` |
| 引力场形状 | `circle`（**默认改变**） | 圆形场 | 切 `square` 回现状 |
| 边缘渐隐 | `on`（**默认改变**） | 外缘消隐 | 关则回硬边 |
| 01 律动 | `fxHeroPulse=1`（**默认改变**） | 自身节拍柔和起伏 | 设 0 = 完全静止 |
| 初始页律动（音乐） | **去除** | 星球/月球/01 不再随音乐跳 | `beat` 入参保留，可回退 |
| 图层 2 玻璃 | `l2GlassEnabled=false` | 完全现状 | 开/关 |
| 弹窗星河/音域/歌词 | `on` / `ring` / `3` | **仅弹窗内新增**，不影响默认浏览 | 各自开关 |
| 歌单队列 | `fxPeek*` 默认值 | **仅播放中**左缘触发 | 阈值调大/关 |

> `circle` / `edgeFade` / `01 律动` 三项**主动偏离现状**（你明确要的效果）；其余「默认=现状」。

---

## 9. 左侧歌单队列（`PlaylistPeek.vue`）

- `composables/useEdgePeek.ts`：`mousemove`(passive) + `pointerType` 判定（触摸/窄屏 `<768px` 禁用）；
- 阈值对齐参考（§2.6）：`fxPeekEnter=48`、`fxPeekLeave=380`、`fxPeekDelay=500`；**仅 `player.playing===true` 启用**；
- 内容：当前曲目 + 队列（`player.tracks`），点击 `ps.pick()`；
- 动画：`translateX(-100%)→0` + `opacity`，`--ease-out`；关闭加 `closing` 类延迟移除（对齐参考 `playlist-panel-closing`）；
- 玻璃：`backdrop-filter: blur(var(--pk-blur,40px)) saturate(var(--pk-sat,1.4))`（受 `fxQuality` 降级）；
- 挂载：`BlogView`/`Desktop` 层，`z-index` 低于 L3 弹窗（`z96`）。

---

## 10. 歌单读取（决策 9 + 补定 12：优先酷狗）

| 档 | 内容 | 实现要点 | 风险 |
| :-- | :--- | :--- | :--- |
| **E1（必做）** | **本地歌单文件导入** | 解析 `.m3u/.m3u8/.txt/.csv/.json` → 新增 `POST /api/music/import-playlist`（`server/app/knowledge/music_import.py`）→ 复用 `music_dir` 与 `/api/music` 列表；归一化输出 `{name, artist, album, url?}`（对齐参考 `normalizeBuiltInPlaylistRows`） | 无 |
| **E2（本期做，优先酷狗）** | **酷狗公开歌单读取** | ① 纯 Web：仅支持**酷狗公开分享链接**解析（公开接口/页面，不含登录态）；② Electron：沿用本项目既有范式（`WebContentsView` + 独立 `persist:kugou` 分区，同记忆中 DeepSeek 做法）登录后读取**用户自己的公开歌单**；`server/app/knowledge/music_platform.py` 按 `provider` 分派 | 中（接口易变；纯 Web 受限） |
| **E3（不做）** | 音频解密 / 直取播放地址 | — | **高**（逆向 + 版权） |

> E2 仅落地**歌单元数据**（歌名/歌手/专辑/封面/外链），**不落地受版权保护音源**；无可用直链时以「外链引用」加入（复用既有 `POST /api/music/from-url` 语义）。

---

## 11. 配置项 schema（`stores/ui.ts`）

| 字段 | 默认 | 含义 | 落点 |
| :-- | :-- | :--- | :--- |
| `fxQuality` | `'auto'` | auto/high/medium/low | 音乐特效组 |
| `l2GlassEnabled` | `false` | L2 玻璃折射开关（**默认关、可选开**） | 玻璃质感组 |
| `l2GlassBlur` | `11` | 模糊强度 | 玻璃质感组 |
| `l2GlassScale` | `12` | 折射强度 | 玻璃质感组 |
| `l2GlassChroma` | `50` | 色差 0~100（映射 `feOffset`） | 玻璃质感组 |
| `l2GlassSaturate` | `1.4` | 饱和度 | 玻璃质感组 |
| `l2GlassSheen` | `0.5` | 顶部高光 | 玻璃质感组 |
| `fxStarRiver` | `'on'` | 弹窗星河开关 | 音乐特效组 |
| `fxStarDensity` | `1` | 星河密度 0.4~1.6 | 音乐特效组 |
| `fxReverbStyle` | `'ring'` | ring/bars/wave/off | 音乐特效组 |
| `fxReverbGain` | `1` | 音域灵敏度 0.4~2 | 音乐特效组 |
| `fxLyricRows` | `3` | 歌词行数 3/5/7（**默认 3**） | 音乐特效组 |
| `fxLyricTrans` | `'auto'` | 译文显示 `auto`/`off`（**auto：仅 LRC 自带即显示**） | 音乐特效组 |
| `fxLyricGlow` | `1` | 发光强度 | 音乐特效组 |
| `fxFieldShape` | `'circle'` | 引力场形状 circle/square | 初始页 tab |
| `fxFieldEdgeFade` | `'on'` | 引力场边缘渐隐 | 初始页 tab |
| `fxHeroDrag` | `1` | 拖动灵敏度 | 初始页 tab |
| `fxHeroPulse` | `1` | 01 自身律动强度 | 初始页 tab |
| `fxPeekEnter` | `48` | 歌单浮层进入阈值 | 音乐特效组 |
| `fxPeekLeave` | `380` | 离开阈值 | 音乐特效组 |
| `fxPeekDelay` | `500` | 离开延迟(ms) | 音乐特效组 |

- 持久化：沿 `ui.ts` 既有写法（`persist` 字段清单 + `restore` 分支 + `setXxx` clamp）；旧桶缺字段 → 默认值（无需版本迁移）。
- UI：**图层** tab 新增「图层 2 · 玻璃质感」「音乐视觉特效」两组；初始页相关并入 **初始页** tab。

---

## 12. 文件清单

**新增**

| 文件 | 职责 |
| :-- | :--- |
| `web/src/composables/fx/quality.ts` | 质量档裁决 + 自动降级 |
| `web/src/composables/fx/engine.ts` | 注册式单 rAF 调度 + 帧门控 |
| `web/src/composables/fx/starRiver.ts` | 星河（three.js，懒加载） |
| `web/src/composables/fx/audioReactive.ts` | 音频→视觉信号桥 |
| `web/src/composables/fx/heroCamera.ts` | 初始页相机模型（yaw/pitch/dist + 阻尼） |
| `web/src/composables/useEdgePeek.ts` | 边缘触发 |
| `web/src/composables/useL2Glass.ts` | 图层2 玻璃通用挂载（单元素 / 列表元素差量应用） |
| `web/src/components/widgets/AudioReverb.vue` | 音域回响 |
| `web/src/components/widgets/LyricsStage.vue` | 歌词（自带双语 / 窗口 / 滚动 / 点击定位） |
| `web/src/components/widgets/PlaylistPeek.vue` | 左侧歌单队列 |
| `web/src/styles/glass.ts` | SVG 玻璃注入与生命周期 |
| `server/app/knowledge/music_import.py` | 歌单文件解析（E1） |
| `server/app/knowledge/music_platform.py` | 平台公开歌单读取（E2，**优先酷狗**） |

**修改**

| 文件 | 改动 |
| :-- | :--- |
| `web/package.json` | 新增 `three`（+ `@types/three`） |
| `web/src/stores/player.ts` | 导出聚合 `spectrum{bass,mid,high,level,beat}`；**不改播放行为** |
| `web/src/stores/ui.ts` | §11 字段 + 持久化/恢复/clamp |
| `web/src/utils/lrc.ts` | `LrcLine.trans` + `parseLrcBilingual()`（兼容单语） |
| `web/src/components/widgets/WidgetStage.vue` | 星河背景层 + L2 玻璃开关（改用 `useL2Glass`） |
| `web/src/components/TopBar.vue` | 顶栏接入 L2 玻璃（`useL2Glass`） |
| `web/src/blog/BlogLeft.vue` / `BlogRight.vue` | 侧栏组件卡片接入 L2 玻璃（`useL2Glass`） |
| `web/src/components/widgets/MusicStage.vue` | 接入 `AudioReverb` + `LyricsStage` |
| `web/src/components/widgets/GalaxyPlayer.vue` | 歌词区复用 `LyricsStage` 能力（不重复实现解析） |
| `web/src/components/Ui/SettingsPanel.vue` | 图层/初始页 tab 新增分组 |
| `web/src/views/BlogView.vue`（或 `Desktop.vue`） | 挂载 `PlaylistPeek` |
| `web/src/blog/BlogHero.vue` | 去律动（留音乐）+ 拖动/ctrl 滚轮交互 + 3D 文字层 + 入境动效 |
| `web/src/blog/binaryEarth.ts` | 圆形/方形双模式 + 边缘渐隐 + 相机参数 + 01 律动（自身节拍）+ 去 `beat` 消费 |
| `web/src/blog/heroTiming.ts` | 新增 `camPush` 入境区间 |
| `web/src/components/widgets/WidgetBox.vue` 等 | §7.2 质感小升级 |
| `web/src/styles/*` | `--l2-*` / `--pk-*` 变量 |
| `server/app/routers/music.py` | `POST /import-playlist`（E1）、酷狗歌单读取（E2） |

---

## 13. 分期与验收门

| 期 | 内容 | 验收门 |
| :-- | :--- | :--- |
| **P1 特效底座** | §4 架构 + §11 配置骨架 | auto/high/medium/low 可切且自动降级生效；`vue-tsc` 通过；**无配置时视觉与现状逐像素一致**（零回归） |
| **P2 弹窗视觉** | 星河(three) + 音域 + 歌词 + 图层 2 玻璃 | §5.1~§5.4 判据通过；three 为独立 chunk；暂停即停 rAF |
| **P3 初始页** | 去律动(留音乐) + 3D 交互 + 双模式引力场 + 边缘渐隐 + 3D 文字层 + 入境动效 | §8.2~§8.6 判据通过；单击/滚轮进入；拖动只转视角不进入；ctrl+滚轮变远近；文字随视角；场圆/方可切且边缘渐隐；进入连贯无残留 |
| **P4 歌单与质感** | 歌单读取(E1/E2 酷狗) + 左侧队列 + 小组件质感 | E1 导入可用；酷狗公开歌单可读；仅播放中弹层生效（48/380/500ms）；小组件质感可见 |
| **P5 可选** | 更多平台公开歌单、需登录态歌单（若接受 Electron 方案） | 另行定义 |

每期回归：`web` 下 `npx vue-tsc --noEmit` + `npx vitest run`；后端在 `server` 下 `.venv\Scripts\python.exe -m pytest tests -q`。

---

## 14. 性能预算与降级

| 项 | 预算 | 手段 |
| :-- | :-- | :--- |
| 单 rAF | 全部特效共 1 个 rAF | `engine.ts`；帧门控；`document.hidden` 即停 |
| three 星河 | `high` 420 粒子 ≤1.5ms/帧 | DPR ≤2；`medium` 240；`low` 120/静态；动态 import 分 chunk |
| 音域 | 每帧 1 次 `getByteFrequencyData` | 与 `player.ts` 现有 analyser 共用 |
| SVG 玻璃 | 仅小面积元素 | 面积保护（>640×480 走 `backdrop-filter`）+ 降级链；`low` 关 |
| 初始页场 | 环×辐条 ≈ 现 `60×120` 同量级 | 质量档减半/四分之一；拖动时按需提采样 |
| 自动降级 | 连续 3 帧 >16ms → 降一档 | 只降不升 |

---

## 15. 冲突与风险

1. **ADR-33 玻璃实底**：本方案把玻璃做成**可选项（默认关）**，默认视觉不变 → **不冲突**（决策 1）。
2. **新增依赖**：`three` 仅用于弹窗星河，**动态 import** 不影响首屏；体积约 +600KB（gzip 后更小），可接受（决策 2）。
3. **交互语义**：已按决策 8 定案；需用位移阈值（>6px）抑制「拖动后的 click」（§8.2）。
4. **酷狗接口易变**：仅取公开歌单元数据，不做音频解密；接口失效时降级为「手动粘贴链接」。
5. **初始页改动面较大**（相机 + 文字层 + 场形状 + 动效）：严格保持 §8.7 的「默认 = 现状」矩阵（除你明确要的三项），逐项验收，可回退。
6. **歌词解析复用**：`GalaxyPlayer` 与 `LyricsStage` **必须共用** `lrc.ts` 的解析，禁止各自复制（避免双份逻辑漂移）。
7. **歌词译文边界**：仅支持 LRC 自带双语；对无自带译文的曲目**不做任何翻译请求**（无网络/无成本副作用）。

---

## 16. 仍需你确认的小项（已由 4 项收敛为 2 项）

1. **E2（酷狗）落地形态**：纯 Web 仅能做**酷狗公开链接解析**；是否接受「登录读取自己的公开歌单」仅在 Electron 环境提供？
2. **3D 文字层**：已补定为 **CSS 3D transform**（保留可选中）；如需与星球同管线的 canvas 绘制，请说明。

> 已解决（不再列为待确认）：① 歌词 AI 翻译 —— **不做**；② 译文持久化 —— **不需要**（仅 LRC 自带）；③ 平台优先级 —— **酷狗**。

---

## 17. 明确不做

- 不实现第三方音频解密/签名破解/付费绕过（E3）。
- **不做 AI 翻译、不做译文缓存/后端译文存储**（仅显示 LRC 自带双语）。
- 不改动既有播放逻辑（`player.ts` 仅**新增**导出）。
- 初始页**不重写为完整引擎**：在既有自绘 canvas 上**参数化扩展**（圆形场/相机/渐隐），保持可回退。
- 不做双击进入（决策 8）。
- 不删除初始页音乐组件与 `ui.heroMusic` 设置（决策 7）。
- 不引入参考项目的 mesh 歌词方案（弹窗歌词保持 HTML；仅吸收其公式，§2.3）。