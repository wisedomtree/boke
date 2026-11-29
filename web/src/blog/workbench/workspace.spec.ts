import { describe, expect, it } from 'vitest'
import { createPanelBus } from './usePanelContext'
import { defaultLayout, parseLayout, useWorkspace } from './useWorkspace'
import { LAYOUT_VERSION, MAX_PANES, STORAGE_KEY, type WorkbenchContext } from './types'

function seed(width = 1280) {
  localStorage.clear()
  sessionStorage.clear()
  // 基准布局：趋势 + 对话。用于验证增删/替换规则；「初始桌面（0 槽）」单独用 seedEmpty 测。
  localStorage.setItem(STORAGE_KEY, JSON.stringify({
    ...defaultLayout(width),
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
    mode: 'split',
    libraryOpen: true,
    panes,
    activePaneId: 'trending-1',
    ...extra,
  }
}

describe('默认布局', () => {
  it('默认是空桌面：不预置面板，面板库展开', () => {
    const l = defaultLayout(1280)
    expect(l.panes).toEqual([])
    expect(l.activePaneId).toBe('')
    expect(l.libraryOpen).toBe(true)
    expect(l.mode).toBe('split')
  })

  it('窄屏也是空桌面，但面板库收起', () => {
    const l = defaultLayout(760)
    expect(l.panes).toEqual([])
    expect(l.libraryOpen).toBe(false)
  })
})

describe('布局校验与回退', () => {
  it('拒绝非对象 / 错误版本 / 未知模式', () => {
    expect(parseLayout(null)).toBeNull()
    expect(parseLayout('x')).toBeNull()
    expect(parseLayout(rawLayout([], { version: 2 }))).toBeNull()
    expect(parseLayout(rawLayout([], { mode: 'grid' }))).toBeNull()
  })

  it('槽位数量允许 0..MAX_PANES；超上限判脏', () => {
    // 0 槽 = 初始桌面，是合法布局
    const empty = parseLayout(rawLayout([]))
    expect(empty).not.toBeNull()
    expect(empty?.panes).toEqual([])
    expect(empty?.activePaneId).toBe('')
    const four = [
      { paneId: 'trending-1', panelId: 'trending', flex: 0.3 },
      { paneId: 'web-1', panelId: 'web', flex: 0.25 },
      { paneId: 'web-2', panelId: 'web', flex: 0.25 },
      { paneId: 'chat-1', panelId: 'chat', flex: 0.2 },
    ]
    expect(MAX_PANES).toBe(3)
    expect(parseLayout(rawLayout(four))).toBeNull()
  })

  it('拒绝未知面板、重复 paneId、应用超单例上限', () => {
    expect(parseLayout(rawLayout([{ paneId: 'x-1', panelId: 'unknown', flex: 1 }]))).toBeNull()
    expect(
      parseLayout(
        rawLayout([
          { paneId: 'dup', panelId: 'trending', flex: 1 },
          { paneId: 'dup', panelId: 'chat', flex: 1 },
        ]),
      ),
    ).toBeNull()
    const threeWebs = [
      { paneId: 'web-1', panelId: 'web', flex: 1 },
      { paneId: 'web-2', panelId: 'web', flex: 1 },
      { paneId: 'web-3', panelId: 'web', flex: 1 },
    ]
    expect(parseLayout(rawLayout(threeWebs))).toBeNull()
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
    expect(l).not.toBeNull()
    expect(l?.panes.map((p) => p.paneId)).toEqual(['web-1', 'web-2'])
    expect(l?.activePaneId).toBe('web-2')
  })

  it('预置面板统一挪到最右；旧数据的多个预置只保留第一个', () => {
    const l = parseLayout(
      rawLayout([
        { paneId: 'chat-1', panelId: 'chat', flex: 0.4 },
        { paneId: 'trending-1', panelId: 'trending', flex: 0.6 },
        { paneId: 'draft-1', panelId: 'draft', flex: 0.5 },
      ]),
    )
    expect(l?.panes.map((p) => p.panelId)).toEqual(['trending', 'chat'])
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
    // 旧布局没有 libraryWidth → 用默认宽度，不判脏
    expect(l?.libraryWidth).toBe(236)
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

  it('应用有空槽时插到预置列之前并聚焦', () => {
    const ws = seed(1280)
    ws.openPanel('web', { url: 'https://a' })
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending', 'web', 'chat'])
    expect(ws.layout.activePaneId).toBe('web-1')
    ws.dispose()
  })

  it('槽位已满时替换当前激活的应用槽（保留原宽度比例）', () => {
    const ws = seed(1280)
    ws.openPanel('web', { url: 'https://a' })
    ws.setPaneFlex('web-1', 0.7)
    ws.openPanel('web', { url: 'https://b' })
    expect(ws.layout.panes).toHaveLength(3)
    expect(ws.layout.panes.filter((p) => p.panelId === 'web')).toHaveLength(1)
    const active = ws.layout.panes.find((p) => p.paneId === ws.layout.activePaneId)
    expect(active?.params).toEqual({ url: 'https://b' })
    expect(active?.flex).toBeCloseTo(0.7)
    ws.dispose()
  })

  it('网页最多 2 个实例；第 3 次聚焦最近实例并更新参数（不覆盖已有内容）', () => {
    const ws = seed(1280)
    ws.closePanel('trending-1') // 只剩预置列，给网页腾出两个槽
    ws.openPanel('web', { url: 'https://a' })
    ws.openPanel('web', { url: 'https://b' })
    expect(ws.layout.panes.filter((p) => p.panelId === 'web')).toHaveLength(2)
    ws.openPanel('web', { url: 'https://c' })
    const webs = ws.layout.panes.filter((p) => p.panelId === 'web')
    expect(webs).toHaveLength(2)
    // 最近聚焦的是第二个实例：第三次只更新它，第一个保持不变
    expect(webs[0].params).toEqual({ url: 'https://a' })
    expect(webs[1].params).toEqual({ url: 'https://c' })
    expect(ws.layout.activePaneId).toBe(webs[1].paneId)
    ws.dispose()
  })

  it('关闭激活槽后焦点移到相邻槽', () => {
    const ws = seed(1280)
    ws.openPanel('web', { url: 'https://a' })
    ws.closePanel('web-1')
    expect(ws.layout.panes).toHaveLength(2)
    expect(ws.layout.activePaneId).toBe('chat-1')
    ws.dispose()
  })

  it('关闭最后一个面板 → 回到空桌面（0 槽）', () => {
    const ws = seed(1280)
    ws.closePanel('chat-1')
    expect(ws.layout.panes).toHaveLength(1)
    ws.closePanel('trending-1')
    expect(ws.layout.panes).toHaveLength(0)
    expect(ws.layout.activePaneId).toBe('')
    ws.flush()
    expect(parseLayout(JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'))?.panes).toEqual([])
    ws.dispose()
  })

  it('空桌面直接打开面板；clearPanels 回到桌面', () => {
    const ws = seedEmpty(1280)
    expect(ws.layout.panes).toHaveLength(0)
    ws.openPanel('trending')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending'])
    expect(ws.layout.activePaneId).toBe('trending-1')
    ws.openPanel('web', { url: 'https://a' })
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending', 'web'])
    ws.clearPanels()
    expect(ws.layout.panes).toHaveLength(0)
    expect(ws.layout.activePaneId).toBe('')
    ws.dispose()
  })

  it('顶栏预置：点已激活的关闭，再点重新打开且固定在末尾', () => {
    const ws = seed(1280)
    ws.togglePreset('chat')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending'])
    ws.togglePreset('chat')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending', 'chat'])
    ws.dispose()
  })

  it('顶栏预置：切换内容保留原有宽度并保持最右', () => {
    const ws = seed(1280)
    ws.setPaneFlex('chat-1', 0.8)
    ws.togglePreset('draft')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['trending', 'draft'])
    expect(ws.layout.panes[1].flex).toBeCloseTo(0.8)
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

  it('拖拽换位只发生在应用槽之间：预置列固定最右', () => {
    const ws = seed(1280)
    ws.openPanel('web', { url: 'https://a' })
    ws.setPaneFlex('web-1', 0.9)
    ws.movePane('web-1', 'trending-1')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['web', 'trending', 'chat'])
    expect(ws.layout.activePaneId).toBe('web-1')
    expect(ws.layout.panes[0].flex).toBeCloseTo(0.9)

    // 预置列不参与换位；无效来源/自我投放都是无操作
    ws.movePane('trending-1', 'chat-1')
    ws.movePane('chat-1', 'trending-1')
    ws.movePane('missing', 'chat-1')
    ws.movePane('chat-1', 'chat-1')
    expect(ws.layout.panes.map((p) => p.panelId)).toEqual(['web', 'trending', 'chat'])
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

  it('flush 后布局可被重新解析（持久化格式自洽）', () => {
    const ws = seed(1280)
    ws.setPaneFlex('chat-1', 0.7)
    ws.flush()
    const restored = parseLayout(JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'))
    expect(restored).not.toBeNull()
    expect(restored?.panes.find((p) => p.paneId === 'chat-1')?.flex).toBeCloseTo(0.7)
    expect(restored?.panes.at(-1)?.panelId).toBe('chat')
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
    ws.openPanel('web', { url: 'https://b' }) // 激活的是第二个网页
    const [first, second] = ws.layout.panes.filter((p) => p.panelId === 'web')

    const seenFirst: WorkbenchContext[] = []
    const seenSecond: WorkbenchContext[] = []
    ws.registerContext(first.paneId, (c) => seenFirst.push(c))
    ws.registerContext(second.paneId, (c) => seenSecond.push(c))

    ws.sendContext('web', { kind: 'open-web', url: 'https://c' })
    expect(seenFirst).toHaveLength(0)
    expect(seenSecond).toHaveLength(1)
    ws.dispose()
  })

  it('注销后不再接收，重新注册可收到排队意图', () => {
    const ws = seed(1280)
    const paneId = ws.layout.panes.find((p) => p.panelId === 'chat')!.paneId
    const got: WorkbenchContext[] = []
    const off = ws.registerContext(paneId, (c) => got.push(c))
    off()

    ws.sendContext('chat', { kind: 'ask', question: 'q1' })
    expect(got).toHaveLength(0)
    ws.registerContext(paneId, (c) => got.push(c))
    expect(got.map((c) => (c.kind === 'ask' ? c.question : ''))).toEqual(['q1'])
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
