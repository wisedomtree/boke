import { describe, expect, it } from 'vitest'
import { PANEL_REGISTRY, libraryPanels, panelDef, presetPanels, sortedPanels } from './registry'
import { PANEL_IDS } from './types'

describe('面板注册表', () => {
  it('每个面板 id 恰好注册一次', () => {
    const ids = PANEL_REGISTRY.map((p) => p.id)
    expect(new Set(ids).size).toBe(ids.length)
    expect(ids.sort()).toEqual([...PANEL_IDS].sort())
  })

  it('必填字段合法', () => {
    for (const p of PANEL_REGISTRY) {
      expect(p.title.length).toBeGreaterThan(0)
      expect(p.desc.length).toBeGreaterThan(0)
      expect(p.icon.length).toBeGreaterThan(0)
      expect(['preset', 'app']).toContain(p.kind)
      expect(p.order).toBeGreaterThan(0)
      expect(p.defaultFlex).toBeGreaterThan(0)
      expect(p.minWidth).toBeGreaterThan(0)
      expect(p.maxInstances).toBeGreaterThanOrEqual(1)
      expect(p.component).toBeTruthy()
    }
  })

  it('分类：预置 = 对话/记录；应用 = 趋势/网页/简报/观测', () => {
    expect(libraryPanels().map((p) => p.id)).toEqual(['trending', 'web', 'briefing', 'agent'])
    expect(presetPanels().map((p) => p.id)).toEqual(['chat', 'draft'])
  })

  it('排序结果按 order 升序且返回新数组', () => {
    const sorted = sortedPanels()
    expect(sorted.map((p) => p.order)).toEqual([...sorted].map((p) => p.order).sort((a, b) => a - b))
    expect(sorted).not.toBe(PANEL_REGISTRY)
  })

  it('单例限制：网页面板允许 2 个实例，其余 1 个', () => {
    for (const p of PANEL_REGISTRY) {
      expect(p.maxInstances).toBe(p.id === 'web' ? 2 : 1)
    }
  })

  it('panelDef 命中/未命中', () => {
    expect(panelDef('chat')?.title).toBe('对话')
    expect(panelDef('draft')?.kind).toBe('preset')
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    expect(panelDef('nope' as any)).toBeUndefined()
  })
})
