// 侧栏组件注册表：系统组件内建 + 增量组件可插拔（manifest 静态注册，未来可动态加载）
import type { Component } from 'vue'
import type { WidgetItem, WidgetPage } from '@/stores/ui'
import CatsWidget from './CatsWidget.vue'
import TagsWidget from './TagsWidget.vue'
import TypesWidget from './TypesWidget.vue'
import StatsWidget from './StatsWidget.vue'
import RecentWidget from './RecentWidget.vue'
import ActivityWidget from './ActivityWidget.vue'
import TocWidget from './TocWidget.vue'
import VisitWidget from './VisitWidget.vue'
import MusicWidget from './MusicWidget.vue'

export interface WidgetDef {
  id: string
  type: 'system' | 'plugin'
  title: string
  slot: 'left' | 'right'
  defaultEnabled: boolean
  desc: string
  // 可配置项：各组件差异化的默认 config（作者层可在设置面板编辑）
  defaultConfig?: Record<string, unknown>
  // 第29轮 n3：组件实现（统一接口 props { wid: WidgetItem }）。WidgetBox 按 registry 动态挂载，
  // 新增组件 = 新建 .vue + 在此注册一行，视图层（WidgetBox/弹窗）零改动。
  component?: Component
}

// 内容形态的默认类型清单（存组件 config，可编辑）
export interface TypeOption { k: string; ico: string }
export const DEFAULT_TYPES: TypeOption[] = [
  { k: '全部', ico: '▦' }, { k: '文章', ico: '🖋' }, { k: '项目', ico: '🚀' },
  { k: '视频', ico: '🎬' }, { k: '音乐', ico: '♪' }, { k: '链接', ico: '↗' },
]

// 系统组件：数据高度依赖本系统（分类/标签均由公开文章真实聚合，不写死）
export const SYSTEM_WIDGETS: WidgetDef[] = [
  { id: 'cats', type: 'system', title: '分类', slot: 'left', defaultEnabled: true, desc: '按公开文章的分类真实聚合，点击筛选', defaultConfig: { max: 12, showCount: true }, component: CatsWidget },
  { id: 'tags', type: 'system', title: '标签', slot: 'left', defaultEnabled: true, desc: '标签云（真实文章标签聚合），点击筛选', defaultConfig: { max: 24, showCount: true }, component: TagsWidget },
  { id: 'types', type: 'system', title: '内容形态', slot: 'left', defaultEnabled: true, desc: '文章/项目/视频/音乐/链接形态筛选，形态清单可编辑', defaultConfig: { types: DEFAULT_TYPES }, component: TypesWidget },
  { id: 'stats', type: 'system', title: '文章统计', slot: 'right', defaultEnabled: true, desc: '文章数 / 总字数 / 分类数', component: StatsWidget },
  { id: 'recent', type: 'system', title: '最新发表', slot: 'right', defaultEnabled: true, desc: '最近发布的文章列表', defaultConfig: { max: 8 }, component: RecentWidget },
  { id: 'activity', type: 'system', title: '每月活跃度', slot: 'right', defaultEnabled: true, desc: 'GitHub 式贡献热力图，颜色深浅表当日发文量', component: ActivityWidget },
  { id: 'visit', type: 'system', title: '访问统计', slot: 'right', defaultEnabled: true, desc: '访问次数 / 运行时长 / 全站浏览 / 近期活动', component: VisitWidget },
  { id: 'toc', type: 'system', title: '目录', slot: 'right', defaultEnabled: true, desc: '显示当前打开文章的目录，点击标题定位到对应章节', component: TocWidget },
  { id: 'music', type: 'plugin', title: '音乐播放器', slot: 'right', defaultEnabled: false, desc: '星系音乐播放器', component: MusicWidget },
]

// 默认组件清单（作者层初始值，按页面方案生成：详情页含目录，首页/关于不含）
export function defaultWidgetsFor(page: WidgetPage): WidgetItem[] {
  return SYSTEM_WIDGETS
    .filter((w) => (page === 'detail' ? true : w.id !== 'toc'))
    .map((w, i) => ({
      id: w.id, type: w.type, title: w.title, slot: w.slot, page,
      enabled: w.defaultEnabled,
      // 详情页：目录是核心导航，置于右栏首位（默认清单尾部需滚动才能看到）
      order: page === 'detail' && w.id === 'toc' ? -1 : i,
      config: w.defaultConfig ? { ...w.defaultConfig } : {},
    }))
}

// 兼容旧调用：默认首页方案
export function defaultWidgets(): WidgetItem[] {
  return defaultWidgetsFor('home')
}

export function widgetDef(id: string): WidgetDef | undefined {
  return SYSTEM_WIDGETS.find((w) => w.id === id)
}
