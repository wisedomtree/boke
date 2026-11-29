import { describe, expect, it } from 'vitest'
import { createPanelBus } from './usePanelContext'
import { defaultLayout, parseLayout, useWorkspace } from './useWorkspace'
import { LAYOUT_VERSION, MAX_PANES, STORAGE_KEY, type WorkbenchContext } from './types'

function seed(width = 1280) {
  localStorage.clear()
  sessionStorage.clear()
  // 基准布局：趋势 + 对话，停在工作区。用于验证增删/替换/切换规则。
  localStorage.setItem(STORAGE_KEY, JSON.stringify({
    ...defaultLayout(width),
    surface: 'workspace',
    panes: [
      { paneId: 'trending-1', panelId: 'trending', flex: 0.45 },
      { paneId: 'chat-1', panelId: 'chat', flex: 0.55 },
    ],
    activePaneId: 'trending-1',
  }))
  return useWorkspace()
}

function seedEmpty(width = 1280) {
  localStorage.clear()
  sessionStorage.clear()
  localStorage.setItem(STORAGE_KEY, JSON.stringify(defaultLayout(width)))
  return useWorkspace()
}

function rawLayout(panes: unknown[], extra: Record<string, unknown> = {}) {
  return {
    version: LAYOUT_VERSION,
    surface: 'workspace',
    mode: 'split',
    libraryOpen: true,
    panes,
    activePaneId: 'trending-1',
    ...extra,
  }
}

describe('默认布局', () => {
  it('默认是首页桌面：0 槽，工作区不可见', () => {
    const l = defaultLayout(1280)
    expect(l.surface).toBe('home')
    expect(l.panes).toEqual([])
    expect(l.activePaneId).toBe('')
    expect(l.libraryOpen).toBe(true)
    expect(l.mode).toBe('split')
  })

  it('窄屏也是首页桌面，但左栏收起', () => {
    const l = defaultLayout(760)
    expect(l.surface).toBe('home')
    expect(l.libraryOpen).toBe(false)
  })
})

describe('布局校验与迁移', () => {
  it('拒绝非对象 / 未知版本 / 未知模式', () => {
    expect(parseLayout(null)).toBeNull()
    expect(parseLayout('x')).toBeNull()
    expect(parseLayout(rawLayout([], { version: 99 }))).toBeNull()
    expect(parseLayout(rawLayout([], { mode: 'grid' }))).toBeNull()
  })

  it('v1 布局自动升级：有面板 → 工作区；无面板 → 首页', () => {
    const withPanes = parseLayout({
      version: 1,
      mode: 'split',
      libraryOpen: true,
      activePaneId: 'trending-1',
      panes: [{ paneId: 'trending-1', panelId: 'trending', flex: 0.45 }],
    })
    expect(withPanes?.version).toBe(LAYOUT_VERSION)
    expect(withPanes?.surface).toBe('workspace')
    const empty = parseLayout({ version: 1, mode: 'split', panes: [] })
    expect(empty?.surface).toBe('home')
  })

  it('槽位数量允许 0..MAX_PANES；超上限判脏', () => {
    const empty = parseLayout(rawLayout([]))
    expect(empty).not.toBeNull()
    expect(empty?.panes).toEqual([])
    expect(empty?.surface).toBe('home')
    const four = [
      { paneId: 'trending-1', panelId: 'trending', flex: 0.3 },
      { paneId: 'web-1', panelId: 'web', flex: 0.25 },
      { paneId: 'web-2', panelId: 'web', flex: 0.25 },
      { paneId: 'chat-1', panelId: 'chat', flex: 0.2 },
    ]
    expect(MAX_PANES).toBe(3)
    expect(parseLayout(rawLayout(four))).toBeNull()
  })

  it('拒绝未知面板、重复 paneId、单例多开', () => {
    expect(parseLayout(rawLayout([{ paneId: 'x-1', panelId: 'unknown', flex: 1 }]))).toBeNull()
    expect(
      parseLayout(
        rawLayout([
          { paneId: 'dup', panelId: 'trending', flex: 1 },
          { paneId: 'dup', panelId: 'chat', flex: 1 },
        ]),
      ),
    ).toBeNull()
    expect(
      parseLayout(
        rawLayout([
          { paneId: 'chat-1', panelId: 'chat', flex: 1 },
          { paneId: 'chat-2', panelId: 'chat', flex: 1 },
        ]),
      ),
    ).toBeNull()
  })

  it('网页面板允许 2 个实例', () => {
    const l = parseLayout(
      rawLayout(
        [
          { paneId: 'web-1', panelId: 'web', params: { url: 'https://a' }, flex: 1 },
          { paneId: 'web-2', panelId: 'web', params: { url: 'https://b' }, flex: 1 },
        ],
        { activePaneId: 'web-2' },
      ),
    )
    expect(l?.panes.map((p) => p.paneId)).toEqual(['web-1', 'web-2'])
    expect(l?.activePaneId).toBe('web-2')
  })

  it('面板顺序完全按保存值（不再强制预置面板在最右）', () => {
    const l = parseLayout(
      rawLayout([
        { paneId: 'chat-1', panelId: 'chat', flex: 0.4 },
        { paneId: 'trending-1', panelId: 'trending', flex: 0.6 },
        { paneId: 'draft-1', panelId: 'draft', flex: 0.5 },
      ]),
    )
    expect(l?.panes.map((p) => p.panelId)).toEqual(['chat', 'trending', 'draft'])
  })

  it('旧布局里的检索面板迁移为对话面板，不整体判脏', () => {
    const l = parseLayout(
      rawLayout([
        { paneId: 'trending-1', panelId: 'trending', flex: 0.45 },
        { paneId: 'search-1', panelId: 'search', flex: 0.55 },
      ]),
    )
    expect(l?.panes.map((p) => p.panelId)).toEqual(['trending', 'chat'])
  })

  it('激活槽缺失时回退到第一个槽；坏参数/坏宽度逐项归一化', () => {
    const l = parseLayout({
      version: 1,
      mode: 'split',
      libraryOpen: true,
      activePaneId: 'missing',
      panes: [
        { paneId: 'trending-1', panelId: 'trending', params: { owner: 1, name: 2 }, flex: -3 },
        { paneId: 'web-1', panelId: 'web', params: { url: 123 }, flex: 'wide' },
      ],
    })
    expect(l).not.toBeNull()
    expect(l?.activePaneId).toBe('trending-1')
    expect(l?.panes[0].params).toBeUndefined()
    expect(l?.panes[0].flex).toBeCloseTo(0.45)
    expect(l?.panes[1].params).toBeUndefined()
    expect(l?.panes[1].flex).toBeCloseTo(0.5)
    expect(l?.libraryWidth).toBe(236)
  })
})

describe('首页与工作区', () => {
  it('打开面板自动进入工作区；回首页保留全部面板，再进工作区还在', () => {
    const ws = seedEmpty(1280)
    expect(ws.layout.surface).toBe('home')
    ws.openPanel('trending')
    expect(ws.layout.surface).toBe('workspace')
    ws.goHome()
    expect(ws.layout.surface).toBe('home')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending'])
    ws.enterWorkspace()
    expect(ws.layout.surface).toBe('workspace')
    ws.dispose()
  })

  it('空工作区无法进入；关掉最后一个面板自动回首页', () => {
    const ws = seed(1280)
    ws.closePanel('trending-1')
    ws.closePanel('chat-1')
    expect(ws.layout.panes).toHaveLength(0)
    expect(ws.layout.surface).toBe('home')
    ws.enterWorkspace()
    expect(ws.layout.surface).toBe('home')
    ws.dispose()
  })

  it('首页状态下刷新（重新读取）仍保留面板', () => {
    const ws = seed(1280)
    ws.goHome()
    ws.flush()
    const restored = parseLayout(JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'))
    expect(restored?.surface).toBe('home')
    expect(restored?.panes.map((p) => p.panelId)).toEqual(['trending', 'chat'])
    ws.dispose()
  })
})

describe('槽位操作', () => {
  it('单例已打开时只聚焦，不新增槽位', () => {
    const ws = seed(1280)
    ws.openPanel('trending')
    expect(ws.layout.panes).toHaveLength(2)
    expect(ws.layout.activePaneId).toBe('trending-1')
    ws.dispose()
  })

  it('新面板插到最前并聚焦', () => {
    const ws = seed(1280)
    ws.openPanel('web', { url: 'https://a' })
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['web', 'trending', 'chat'])
    expect(ws.layout.activePaneId).toBe('web-1')
    ws.dispose()
  })

  it('槽位已满时替换当前激活槽并挪到最前（保留宽度比例）', () => {
    const ws = seed(1280)
    ws.setPaneFlex('trending-1', 0.7)
    ws.openPanel('web', { url: 'https://a' }) // 空槽 → 最前
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['web', 'trending', 'chat'])
    ws.focusPanel('trending-1')
    ws.closePanel('web-1')
    ws.openPanel('web', { url: 'https://b' })
    ws.setPaneFlex(ws.layout.activePaneId, 0.7)
    ws.openPanel('briefing') // 满槽：替换当前激活槽
    const active = ws.layout.panes.find((p) => p.paneId === ws.layout.activePaneId)
    expect(active?.panelId).toBe('briefing')
    expect(active?.flex).toBeCloseTo(0.7)
    expect(ws.layout.panes[0].panelId).toBe('briefing')
    ws.dispose()
  })

  it('网页最多 2 个实例；第 3 次聚焦最近实例并更新参数', () => {
    const ws = seed(1280)
    ws.closePanel('trending-1')
    ws.openPanel('web', { url: 'https://a' })
    ws.openPanel('web', { url: 'https://b' })
    expect(ws.layout.panes.filter((p) => p.panelId === 'web')).toHaveLength(2)
    ws.openPanel('web', { url: 'https://c' })
    const webs = ws.layout.panes.filter((p) => p.panelId === 'web')
    expect(webs).toHaveLength(2)
    // 最近聚焦的是第二份（b）：第三次只更新它，第一份保持不变
    expect(webs[0].params).toEqual({ url: 'https://c' })
    expect(webs[1].params).toEqual({ url: 'https://a' })
    const activePane = ws.layout.panes.find((p) => p.paneId === ws.layout.activePaneId)
    expect(activePane?.params).toEqual({ url: 'https://c' })
    ws.dispose()
  })

  it('关闭激活槽后焦点移到相邻槽', () => {
    const ws = seed(1280)
    ws.openPanel('web', { url: 'https://a' })
    ws.closePanel('web-1')
    expect(ws.layout.panes).toHaveLength(2)
    expect(ws.layout.activePaneId).toBe('trending-1')
    ws.dispose()
  })

  it('宽度比例钳制在 0.1..10，非法值忽略', () => {
    const ws = seed(1280)
    ws.setPaneFlex('trending-1', 0)
    expect(ws.layout.panes[0].flex).toBeCloseTo(0.1)
    ws.setPaneFlex('trending-1', 99)
    expect(ws.layout.panes[0].flex).toBeCloseTo(10)
    ws.setPaneFlex('trending-1', Number.NaN)
    expect(ws.layout.panes[0].flex).toBeCloseTo(10)
    ws.resetPaneFlex('trending-1')
    expect(ws.layout.panes[0].flex).toBeCloseTo(0.45)
    ws.dispose()
  })

  it('拖拽换位对任意槽位生效，宽度比例随面板移动', () => {
    const ws = seed(1280)
    ws.setPaneFlex('chat-1', 0.9)
    ws.movePane('chat-1', 'trending-1')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['chat', 'trending'])
    expect(ws.layout.panes[0].flex).toBeCloseTo(0.9)
    expect(ws.layout.activePaneId).toBe('chat-1')
    ws.movePane('missing', 'chat-1')
    ws.movePane('chat-1', 'chat-1')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['chat', 'trending'])
    ws.dispose()
  })

  it('左栏宽度限制在 180..360 并随布局持久化', () => {
    const ws = seed(1280)
    ws.setLibraryWidth(100)
    expect(ws.layout.libraryWidth).toBe(180)
    ws.setLibraryWidth(999)
    expect(ws.layout.libraryWidth).toBe(360)
    ws.setLibraryWidth(260)
    ws.flush()
    const restored = parseLayout(JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'))
    expect(restored?.libraryWidth).toBe(260)
    ws.dispose()
  })
})

describe('任务栏单击语义', () => {
  it('未开 → 打开；已开非当前 → 切换；当前 → 关闭', () => {
    const ws = seed(1280)
    // 当前是 trending-1：再点 trending 等于关闭
    ws.togglePanel('trending')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['chat'])
    // chat 成了当前：再点 trending（未开）→ 打开
    ws.togglePanel('trending')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending', 'chat'])
    expect(ws.layout.activePaneId).toBe('trending-1')
    // 切到 chat
    ws.focusPanel('chat-1')
    ws.togglePanel('trending')
    expect(ws.layout.panes).toHaveLength(2)
    expect(ws.layout.activePaneId).toBe('trending-1')
    ws.dispose()
  })

  it('在首页时点击任务栏只会回到工作区，不会关闭当前面板', () => {
    const ws = seed(1280)
    ws.goHome()
    ws.togglePanel('trending')
    expect(ws.layout.surface).toBe('workspace')
    expect(ws.layout.panes).toHaveLength(2)
    ws.dispose()
  })
})

describe('上下文总线与投递', () => {
  it('目标面板未打开：先打开，挂载后补投排队意图', () => {
    const ws = seed(1280)
    const ctx: WorkbenchContext = { kind: 'ask', question: '总结一下' }
    ws.sendContext('draft', ctx)
    const draft = ws.layout.panes.find((p) => p.panelId === 'draft')
    expect(draft).toBeTruthy()

    const got: WorkbenchContext[] = []
    ws.registerContext(draft!.paneId, (c) => got.push(c))
    expect(got).toEqual([ctx])
    ws.dispose()
  })

  it('同类型多实例投给最近聚焦的实例', () => {
    const ws = seed(1280)
    ws.closePanel('trending-1')
    ws.openPanel('web', { url: 'https://a' })
    ws.openPanel('web', { url: 'https://b' }) // 最新的排在最前，也是最近聚焦
    const [latest, older] = ws.layout.panes.filter((p) => p.panelId === 'web')

    const seenLatest: WorkbenchContext[] = []
    const seenOlder: WorkbenchContext[] = []
    ws.registerContext(latest.paneId, (c) => seenLatest.push(c))
    ws.registerContext(older.paneId, (c) => seenOlder.push(c))

    ws.sendContext('web', { kind: 'open-web', url: 'https://c' })
    expect(seenLatest).toHaveLength(1)
    expect(seenOlder).toHaveLength(0)
    ws.dispose()
  })

  it('总线队列只保留最近 QUEUE_LIMIT 条，dispose 清空', () => {
    const bus = createPanelBus()
    for (let i = 0; i < 5; i++) {
      bus.deliver('pane', { kind: 'ask', question: String(i) })
    }
    const pending = bus.pending('pane')
    expect(pending.map((c) => (c.kind === 'ask' ? c.question : ''))).toEqual(['2', '3', '4'])

    const seen: WorkbenchContext[] = []
    const off = bus.register('pane', (c) => seen.push(c))
    expect(seen).toHaveLength(3)
    off()
    bus.deliver('pane', { kind: 'ask', question: 'after' })
    bus.dispose('pane')
    expect(bus.pending('pane')).toEqual([])
  })
})
