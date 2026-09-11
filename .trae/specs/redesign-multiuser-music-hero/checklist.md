# Checklist

## s2 账号数据
- [x] `account.md` 脏数据已恢复（name=「星萤」+ 默认 bio/links，无 `updated_at: x`）
- [x] `GET /api/account` 返回「星萤」；首页欢迎语正常
- [x] 已向用户答复：无内置默认账号；作者账号为 `minste`；密码重置命令 `python -m app.cli reset-password minste <新密码>`

## s1 多用户
- [x] users 表迁移后旧库可启动，5 个既有账号数据完整（username/role/created_at 不变）
- [x] `GET /api/auth/me` 返回 display_name/profile/settings
- [x] 登录读者可编辑自己的资料（PUT /api/auth/me/profile 或放宽后的 /api/account）
  - 注：API 层验证通过（PUT /api/auth/me/profile 200 + 刷新持久化）；UI 入口已由 T10 闭环——ReaderSettingsDialog 挂 App.vue，TopBar 头像按角色分流打开（冒烟 R3/R5 通过）。
- [x] 作者可见用户管理：列表/重置读者密码/删除读者
  - 注：功能已实现（SettingsPanel 作者区）+ pytest 权限用例覆盖；浏览器 UI 实测因隔离环境无作者登录跳过。
- [x] 权限边界：reader 调用用户管理 API 返回 403；不可删除 author/自己
- [x] 访客视角博客展示名仍为作者资料
- [x] 偏好 localStorage 按 uid 分桶：登录用户与访客互不串配置
- [x] pytest：users 迁移 + 权限测试通过

## s3 命名
- [x] `grep 知识花园`（排除 web/dist、.trae、docs）结果为 0
- [x] 浏览器标签页标题与初始页标题均显示「知识博客」

## s4/s7 音乐
- [x] `DATA_ROOT/music/` 放入音频后 `GET /api/music` 能列出曲目
- [x] 初始页可播放音乐；自动播放被浏览器拦截时有明确的点击播放提示
- [x] 滚动进入博客时音乐淡出停止
- [x] 播放器视觉为转动星系（深色太阳系/浅色 01 星系），无黑胶唱片元素
- [x] 同名 .lrc 存在时右侧歌词逐行高亮滚动；无歌词时显示占位提示
- [x] 个性化可配置：开关/音量/默认曲目/循环，刷新后保留
  - 注：持久化经 API 补偿验证（PUT /api/auth/me/settings volume=42 → 合并读回一致 → reload 后播放器音量 0.42）；控制 UI 在 SettingsPanel「初始页音乐」区，读者经 ReaderSettingsDialog 可达（T10 闭环，冒烟 R6 通过）。
- [x] 侧栏「音乐播放器」widget 启用后渲染同款星系+歌词布局

## s5 主题一致性
- [x] 深浅两主题初始页元素集合一致（徽章/两行标题/打字机/简介/统计/CTA/提示）
- [x] 两主题文字块同一锚点位置，浅色不再沉底错位

## s6 暗色星系
- [x] 星系中心右移至约 60%、尺寸明显放大且不与文字重叠
- [x] 行星细节/小行星带/太阳辉光分层可见，无杂色
- [x] 滚轮推进时背景渐进压暗（暗隐），进入博客首页无跳变色差

## s8 亮色月球
- [x] 月球半径为地球 30%（原 40% 的 75%）
- [x] 月球轨道线清晰可见
  - 注：T8.2 初版已实现；后续用户明确要求去除轨道 → 已删除轨道线（月球保留公转，仅不再绘制轨道），见 work-log 第 18 轮。
- [x] 画面下方有时空弯曲网格，地球/月球位置网格下陷形变
  - 注：初版为平面正交网格；后续按用户参考图重构为伪 3D 透视地面（近疏远密 + 深度雾 + 纵线汇聚）+ 漏斗引力井（井壁收腰变密、井口透视扁椭圆），月球井随公转移动，见 work-log 第 18 轮。
- [x] 浅色背景有浅淡多彩渐变过渡（低饱和、不喧宾夺主）

## 回归
- [x] 后端 pytest 全绿
- [x] 前端 vitest 全绿（既有 28 用例不回归）
  - 注：当前共 37 passed（含 ui.spec 分桶/heroMusic 用例），零回退。
- [x] `npm run build` 通过
- [x] 浏览器实测清单全部通过
  - 注：playwright-core + 系统 Edge headless 实测 32/32（含 2 项如实 SKIPPED：读者初始页音乐 UI 配置入口、作者用户管理 UI），pageerror=0。其中「读者 UI 配置入口」已由 T10 闭环（冒烟 R1-R8 全过、pageerror=0，见 work-log 第 17 轮）；「作者用户管理 UI」由 pytest 权限用例覆盖。
- [x] work-log 已追加第 14 轮条目
  - 注：实际按流水编号记为第 16 轮（多用户架构 + 初始页音乐 + 视觉重设计 —— T9 最终回归验证与收尾）；T10 补漏与 TDZ 修复记为第 17 轮。
