# 展示页框架规范（Showcase Framework Spec）

> 版本：v1 · 适用范围：博客「展示」页（`web/src/blog/BlogShowcase.vue`）
> 目标：让「以后对网站进行项目的更新」只需要**改数据**，不需要动组件。

## 1. 架构总览（三层）

```
┌─────────────────────────────────────────────────────────────┐
│ ① 数据层  showcase-data.ts   ← 日常增改项目只动这里          │
│    SHOW_ITEMS: ShowItem[]                                    │
├─────────────────────────────────────────────────────────────┤
│ ② 框架层  showcase-data.ts 顶部导出                          │
│    类型 ShowItem / ShowStatus / ShowLink / ShowMetric        │
│    工具 statusMeta() / accentOf()                            │
├─────────────────────────────────────────────────────────────┤
│ ③ 渲染层  BlogShowcase.vue（只读数据，不写死任何项目）         │
│    左栏卡片导航 → Hero → 正文 → 项目信息卡                    │
└─────────────────────────────────────────────────────────────┘
```

渲染层**不允许**出现具体项目名/标签/颜色硬编码；所有展示内容来自 `SHOW_ITEMS`。

## 2. 数据模型（ShowItem）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | 是 | 唯一 id，选中态与将来路由锚点使用 |
| `name` | string | 是 | 项目名称（Hero 大标题 / 左栏卡片） |
| `tagline` | string | 是 | 一句话介绍（Hero 副标题 / 卡片摘要） |
| `tags` | string[] | 是 | 技术/属性标签 |
| `emoji` | string | 是 | Hero 右上大号水印，1 个字符 |
| `grad` | string | 是 | Hero 沉浸式主视觉渐变（CSS background） |
| `accent` | string | 否 | 强调色（按钮/指标/圆点/标签），缺省品牌色 |
| `status` | 'active'\|'wip'\|'archived' | 否 | 活跃 / 进行中 / 归档，渲染为徽标 |
| `year` | string | 否 | 起始年份，如 `'2026'` |
| `category` | string | 否 | 分类，如 `工具 / 知识库 / 站点` |
| `metrics` | ShowMetric[] | 否 | 亮点指标带（Hero 底部数据条） |
| `links` | ShowLink[] | 否 | 自定义外链按钮（GitHub 之外可追加） |
| `github` | string | 否 | GitHub 地址（渲染 GitHub 按钮，设置可隐藏） |
| `note` | string | 是 | 右侧「项目信息」补充说明 |
| `desc` | string | 是 | 正文：普通行为段落，`- ` 开头行为要点 |

辅助类型：

```ts
ShowStatus = 'active' | 'wip' | 'archived'
ShowLink   = { label: string; url: string; icon?: 'github' | 'link' | 'download' | 'rss' }
ShowMetric = { label: string; value: string }
```

## 3. 如何新增一个项目（3 步）

1. 打开 `web/src/blog/showcase-data.ts`，在 `SHOW_ITEMS` 数组末尾追加一个对象。
2. 至少填写：`id / name / tagline / tags / emoji / grad / note / desc`。
3. 可选增强：`status / year / category / metrics / links / github / accent`。

示例（新增一个名为「小工具集」的项目）：

```ts
{
  id: 'toolbox', name: '小工具集', tagline: '一些日常用到的小脚本与在线工具',
  tags: ['Python', 'CLI'], emoji: '🧰',
  grad: 'linear-gradient(135deg,#26264f,#0A84FF 60%,#64D2FF)',
  accent: '#0A84FF',
  status: 'wip', year: '2026', category: '工具',
  metrics: [
    { label: '语言', value: 'Python' },
    { label: '形态', value: 'CLI' },
  ],
  github: 'https://github.com/',
  note: '随用随写，按需沉淀。',
  desc: [
    '把零散需求做成可复用的小工具。',
    '- 一键批量重命名；',
    '- Markdown 批量转文档。',
  ].join('\n'),
}
```

保存后页面自动出现新项目，无需改动任何组件。

## 4. 如何更新现有项目

直接修改 `SHOW_ITEMS` 中对应条目的字段即可：

- 改描述 → 改 `desc` / `note`；
- 改状态 → 改 `status`（`wip → active` 后徽标自动变化）；
- 加链接 → 往 `links` 追加 `{ label, url, icon? }`；
- 换主视觉 → 改 `grad` 与 `accent`（同一项目两处颜色需协调）。

## 5. 视觉规范（沉浸式 Hero）

- **Hero**：大渐变背景 + 右上大 emoji 水印（旋转 6°）+ 左上状态/年份/分类胶囊 + 标题/副标题/标签 + 底部指标带。
- **强调色规则**：按钮、指标数值、要点圆点、右侧标签使用 `accent`；未设置时回退品牌色。`accent` 应与 `grad` 中某一颜色同源，保证整体和谐。
- **渐变建议**：135° 对角渐变，2~3 个色标，深色打底（如 `#26264f`），保证白色文字可读。
- **状态色**：active=绿、wip=橙、archived=灰（渲染层已内置，数据层只传枚举值）。
- **指标带**：`metrics` 保持 2~4 项，`value` 短（≤10 字符），`label` 短（≤6 字符）。
- **正文格式**：`desc` 用 `- ` 开头表达要点，普通行表达段落；总长度控制在 8 行以内。
- **emoji 约束**：1 个字符、语义贴合项目，避免与现有项目重复。

## 6. 扩展点（后续演进）

- **新字段**：在 `ShowItem` 接口中加字段（可选），渲染层按 `v-if` 增量渲染；老数据缺省不渲染，向前兼容。
- **后端动态清单**：预留 `/api/projects` 接入点。将来可新增后端路由返回同构 JSON，前端在 `onMounted` 中 `try { const list = await fetch('/api/projects') }` 合并进 `SHOW_ITEMS`；接口字段与 `ShowItem` 保持一致即可无缝切换。
- **路由锚点**：`id` 已为锚点预留，将来可给项目页分配 `#/showcase/{id}` 深链。
- **副主题**：如某项目需要完全不同的布局（如截图墙），可给 `ShowItem` 增加 `layout?: 'default' | 'gallery'` 字段，渲染层分支处理；默认值保持 `default`，老数据不受影响。

## 7. 铁律

1. 渲染组件里**永不硬编码**项目数据；
2. 新增字段必须**可选**，保证老数据不渲染异常；
3. `grad`/`accent` 双字段必须同时提供并同源，否则视觉会脱节；
4. 修改后运行 `npm run build`（在 `web/` 下）确认无 TS 类型错误。
