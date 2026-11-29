// SVG 线性图标注册表（1.7px 描边、圆角端点，对齐原型）
import { h } from 'vue'
import type { Component } from 'vue'

export type IconName =
  | 'search' | 'gear' | 'moon' | 'blog' | 'kb' | 'check' | 'plus' | 'close'
  | 'folder' | 'file' | 'note' | 'pencil' | 'eye' | 'heart' | 'clock' | 'calendar'
  | 'doc' | 'link' | 'tag' | 'cat' | 'chat' | 'toc' | 'send' | 'arrow-r' | 'arrow-back'
  | 'download' | 'chart' | 'github' | 'rss' | 'mail' | 'star' | 'music' | 'play' | 'video' | 'undo' | 'redo' | 'image' | 'list' | 'grid' | 'sort' | 'quote' | 'code' | 'bold' | 'italic' | 'user' | 'key' | 'logout' | 'expand' | 'collapse' | 'minus' | 'repeat' | 'repeat-one' | 'panel-right' | 'volume'
  | 'trending' | 'news' | 'activity' | 'dots' | 'alert' | 'menu'

interface IconDef { viewBox?: string; els: (string | [string, Record<string, string | number>])[] }

const I: Record<IconName, IconDef> = {
  search: { els: [['circle', { cx: 11, cy: 11, r: 7 }], ['path', { d: 'M21 21l-4.3-4.3' }]] },
  gear: { els: [['circle', { cx: 12, cy: 12, r: 3 }], ['path', { d: 'M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.8.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z' }]] },
  moon: { els: [['path', { d: 'M12 3a9 9 0 0 0 0 18 6 6 0 1 1 0-18z' }]] },
  blog: { els: [['path', { d: 'M4 19.5A2.5 2.5 0 0 1 6.5 17H20' }], ['path', { d: 'M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z' }]] },
  kb: { els: [['rect', { x: 3, y: 3, width: 18, height: 18, rx: 3 }], ['path', { d: 'M9 3v18' }], ['path', { d: 'M3 9h6' }], ['path', { d: 'M3 15h6' }]] },
  check: { els: [['path', { d: 'M20 6L9 17l-5-5' }]] },
  plus: { els: [['path', { d: 'M12 5v14M5 12h14' }]] },
  close: { els: [['path', { d: 'M18 6 6 18M6 6l12 12' }]] },
  minus: { els: [['path', { d: 'M5 12h14' }]] },
  folder: { els: [['path', { d: 'M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z' }]] },
  file: { els: [['path', { d: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z' }], ['path', { d: 'M14 2v6h6' }]] },
  note: { els: [['path', { d: 'M9 11l3 3L22 4' }], ['path', { d: 'M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11' }]] },
  pencil: { els: [['path', { d: 'M12 20h9' }], ['path', { d: 'M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z' }]] },
  eye: { els: [['path', { d: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z' }], ['circle', { cx: 12, cy: 12, r: 3 }]] },
  heart: { els: [['path', { d: 'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z' }]] },
  clock: { els: [['circle', { cx: 12, cy: 12, r: 9 }], ['path', { d: 'M12 7v5l3 2' }]] },
  calendar: { els: [['rect', { x: 3, y: 4, width: 18, height: 17, rx: 3 }], ['path', { d: 'M16 2v4M8 2v4M3 10h18' }]] },
  doc: { els: [['path', { d: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z' }], ['path', { d: 'M14 2v6h6' }], ['path', { d: 'M9 15h6' }]] },
  link: { els: [['path', { d: 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7' }], ['path', { d: 'M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7' }]] },
  tag: { els: [['path', { d: 'M12 3l2 4.5 4.8.6-3.4 3.4.9 4.7L12 14l-4.3 2.2.9-4.7-3.4-3.4 4.8-.6z' }]] },
  cat: { els: [['path', { d: 'M3 7a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z' }]] },
  chat: { els: [['path', { d: 'M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z' }]] },
  toc: { els: [['path', { d: 'M4 6h16M4 12h16M4 18h10' }]] },
  send: { els: [['path', { d: 'M22 2L11 13' }], ['path', { d: 'M22 2l-7 20-4-9-9-4z' }]] },
  'arrow-r': { els: [['path', { d: 'M5 12h14M12 5l7 7-7 7' }]] },
  'arrow-back': { els: [['path', { d: 'M19 12H5' }], ['path', { d: 'M12 19l-7-7 7-7' }]] },
  download: { els: [['path', { d: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4' }], ['path', { d: 'M17 8l-5-5-5 5' }], ['path', { d: 'M12 3v12' }]] },
  chart: { els: [['path', { d: 'M12 20h9' }], ['path', { d: 'M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z' }]] },
  github: { els: [['path', { d: 'M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22' }]] },
  rss: { els: [['path', { d: 'M4 11a9 9 0 0 1 9 9' }], ['path', { d: 'M4 4a16 16 0 0 1 16 16' }], ['circle', { cx: 5, cy: 19, r: 1.5, fill: 'currentColor', stroke: 'none' }]] },
  mail: { els: [['rect', { x: 2, y: 4, width: 20, height: 16, rx: 3 }], ['path', { d: 'm2 7 10 6 10-6' }]] },
  star: { els: [['path', { d: 'M12 3l2 4.5 4.8.6-3.4 3.4.9 4.7L12 14l-4.3 2.2.9-4.7-3.4-3.4 4.8-.6z' }]] },
  music: { els: [['path', { d: 'M9 18V5l12-2v13' }], ['circle', { cx: 6, cy: 18, r: 3 }], ['circle', { cx: 18, cy: 16, r: 3 }]] },
  play: { els: [['path', { d: 'M8 5v14l11-7z', fill: 'currentColor', stroke: 'none' }]] },
  video: { els: [['rect', { x: 2, y: 6, width: 14, height: 12, rx: 2 }], ['path', { d: 'M16 10l6-3v10l-6-3' }]] },
  undo: { els: [['path', { d: 'M3 7v6h6' }], ['path', { d: 'M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13' }]] },
  redo: { els: [['path', { d: 'M21 7v6h-6' }], ['path', { d: 'M3 17a9 9 0 0 1 9-9 9 9 0 0 1 6 2.3L21 13' }]] },
  image: { els: [['rect', { x: 3, y: 3, width: 18, height: 18, rx: 3 }], ['circle', { cx: 9, cy: 9, r: 2 }], ['path', { d: 'm21 15-4-4-9 9' }]] },
  list: { els: [['path', { d: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01' }]] },
  // 网格视图：四宫格（与 list 成对，用于中栏文件浏览器的视图切换）
  grid: { els: [['rect', { x: 3, y: 3, width: 7, height: 7, rx: 1.5 }], ['rect', { x: 14, y: 3, width: 7, height: 7, rx: 1.5 }], ['rect', { x: 3, y: 14, width: 7, height: 7, rx: 1.5 }], ['rect', { x: 14, y: 14, width: 7, height: 7, rx: 1.5 }]] },
  // 排序：三条递减横线（表示排序条件）
  sort: { els: [['path', { d: 'M4 6h16M7 12h10M10 18h4' }]] },
  quote: { els: [['path', { d: 'M3 21c3 0 7-1 7-8V5c0-1.25-.756-2.017-2-2H4c-1.25 0-2 .75-2 1.972V11c0 1.25.75 2 2 2 1 0 1 0 1 1v1c0 1-1 2-2 2s-1 .008-1 1.031V20c0 1 0 1 1 1z' }], ['path', { d: 'M15 21c3 0 7-1 7-8V5c0-1.25-.757-2.017-2-2h-4c-1.25 0-2 .75-2 1.972V11c0 1.25.75 2 2 2h.75c0 2.25.25 4-2.75 4v3c0 1 0 1 1 1z' }]] },
  code: { els: [['path', { d: 'M16 18l6-6-6-6M8 6l-6 6 6 6' }]] },
  bold: { els: [['path', { d: 'M6 4h8a4 4 0 0 1 0 8H6z' }], ['path', { d: 'M6 12h9a4 4 0 0 1 0 8H6z' }]] },
  italic: { els: [['path', { d: 'M19 4h-9M14 20H5M15 4L9 20' }]] },
  user: { els: [['circle', { cx: 12, cy: 8, r: 4 }], ['path', { d: 'M4 21a8 8 0 0 1 16 0' }]] },
  key: { els: [['circle', { cx: 8, cy: 15, r: 4 }], ['path', { d: 'M10.85 12.15 19 4M18 5l2 2M15 8l2 2' }]] },
  logout: { els: [['path', { d: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4' }], ['path', { d: 'M16 17l5-5-5-5' }], ['path', { d: 'M21 12H9' }]] },
  expand: { els: [['path', { d: 'M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7' }]] },
  // 全屏 ↔ 窗口：与 expand 同一视觉语言（箭头朝内收拢）
  collapse: { els: [['path', { d: 'M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7' }]] },
  repeat: { els: [['path', { d: 'M17 2l4 4-4 4' }], ['path', { d: 'M3 11v-1a4 4 0 0 1 4-4h14' }], ['path', { d: 'M7 22l-4-4 4-4' }], ['path', { d: 'M21 13v1a4 4 0 0 1-4 4H3' }]] },
  'repeat-one': { els: [['path', { d: 'M17 2l4 4-4 4' }], ['path', { d: 'M3 11v-1a4 4 0 0 1 4-4h14' }], ['path', { d: 'M7 22l-4-4 4-4' }], ['path', { d: 'M21 13v1a4 4 0 0 1-4 4H3' }], ['path', { d: 'M11 10h1.5l1.5 3v3' }], ['path', { d: 'M11 16h4' }]] },
  'panel-right': { els: [['rect', { x: 3, y: 4, width: 18, height: 16, rx: 2.5 }], ['path', { d: 'M15 4v16' }]] },
  volume: { els: [['path', { d: 'M11 5 6 9H3v6h3l5 4z' }], ['path', { d: 'M15.5 8.5a5 5 0 0 1 0 7' }], ['path', { d: 'M18.5 5.5a9 9 0 0 1 0 13' }]] },
  // 工作台面板图标：统一线性语言，替换原先的 emoji 字符（emoji 会带平台彩色，破坏纸面气质）
  trending: { els: [['path', { d: 'M3 17l6-6 4 4 7-8' }], ['path', { d: 'M16 7h4v4' }]] },
  news: { els: [['rect', { x: 3, y: 4, width: 18, height: 16, rx: 2.5 }], ['path', { d: 'M7 8h6v5H7z' }], ['path', { d: 'M16 8h1M16 12h1M7 16h10' }]] },
  activity: { els: [['path', { d: 'M3 12h4l3 8 4-16 3 8h4' }]] },
  dots: { els: [['circle', { cx: 9, cy: 6, r: 1.2, fill: 'currentColor', stroke: 'none' }], ['circle', { cx: 15, cy: 6, r: 1.2, fill: 'currentColor', stroke: 'none' }], ['circle', { cx: 9, cy: 12, r: 1.2, fill: 'currentColor', stroke: 'none' }], ['circle', { cx: 15, cy: 12, r: 1.2, fill: 'currentColor', stroke: 'none' }], ['circle', { cx: 9, cy: 18, r: 1.2, fill: 'currentColor', stroke: 'none' }], ['circle', { cx: 15, cy: 18, r: 1.2, fill: 'currentColor', stroke: 'none' }]] },
  alert: { els: [['path', { d: 'M12 3 2.5 20h19z' }], ['path', { d: 'M12 9v5' }], ['circle', { cx: 12, cy: 17, r: 1, fill: 'currentColor', stroke: 'none' }]] },
  menu: { els: [['path', { d: 'M4 6h16M4 12h16M4 18h16' }]] },
}

export interface IconProps { name: IconName; size?: number; cls?: string; stroke?: number }

const Icon: Component = (props: IconProps) => {
  const def = I[props.name] || I.tag
  const size = props.size || 16
  const children = def.els.map((e) => {
    const isArr = Array.isArray(e)
    const tag = isArr ? (e[0] as string) : 'path'
    const attrs = (isArr ? e[1] : { d: e }) as Record<string, string | number>
    return h(tag, { ...attrs })
  })
  return h('svg', {
    viewBox: def.viewBox || '0 0 24 24',
    class: ['svg-line', props.cls].filter(Boolean).join(' '),
    width: size,
    height: size,
    'stroke-width': String(props.stroke || 1.7),
  }, children)
}

export default Icon