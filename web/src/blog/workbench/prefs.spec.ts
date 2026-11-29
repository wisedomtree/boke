import { describe, expect, it } from 'vitest'
import {
  defaultPrefs,
  desktopKey,
  favKey,
  keyFavId,
  keyPanelId,
  nextFreeCell,
  parsePrefs,
  reflowDesktop,
} from './prefs'

describe('默认偏好', () => {
  it('应用全部固定、面板全部上桌面、壁纸为纸纹', () => {
    const p = defaultPrefs()
    expect(p.pinned).toEqual(['trending', 'web', 'briefing', 'agent'])
    expect(p.desktop.map((i) => i.key)).toContain(desktopKey('trending'))
    expect(p.desktop.map((i) => i.key)).toContain(desktopKey('chat'))
    expect(p.wallpaper).toMatchObject({ kind: 'paper', pattern: 'grain' })
  })
})

describe('偏好校验', () => {
  it('非对象回退默认', () => {
    expect(parsePrefs(null)).toEqual(defaultPrefs())
  })

  it('固定项过滤未知面板、预置面板并去重', () => {
    const p = parsePrefs({ pinned: ['web', 'chat', 'unknown', 'web'] })
    expect(p.pinned).toEqual(['web'])
  })

  it('收藏：丢弃非法协议/重复地址，图标回退为 link', () => {
    const p = parsePrefs({
      favorites: [
        { id: 'a', title: '正常', url: 'https://a.com', icon: 'star' },
        { id: 'b', title: '坏协议', url: 'javascript:alert(1)' },
        { id: 'c', title: '重复', url: 'https://a.com' },
        { id: 'd', url: 'https://d.com', icon: 'http://evil' },
      ],
      desktop: [{ key: 'fav:a', x: 0, y: 0 }],
    })
    expect(p.favorites.map((f) => f.id)).toEqual(['a', 'd'])
    expect(p.favorites[1].icon).toBe('link')
    expect(p.favorites[1].title).toBe('https://d.com')
  })

  it('桌面：丢弃未知 key / 重复 key，坐标钳制在范围内', () => {
    const p = parsePrefs({
      desktop: [
        { key: 'panel:trending', x: -5, y: 99 },
        { key: 'panel:trending', x: 1, y: 1 },
        { key: 'panel:unknown', x: 0, y: 0 },
        { key: 'fav:none', x: 0, y: 0 },
      ],
    })
    expect(p.desktop).toEqual([{ key: 'panel:trending', x: 0, y: 59 }])
  })

  it('显式清空桌面不会被默认值覆盖', () => {
    expect(parsePrefs({ desktop: [] }).desktop).toEqual([])
  })

  it('应用外观：非法图标丢弃、空条目丢弃', () => {
    const p = parsePrefs({
      apps: {
        trending: { title: ' 热点 ', icon: 'star' },
        chat: { title: '', icon: '' },
        nope: { title: 'x', icon: 'star' },
      },
    })
    expect(p.apps.trending).toEqual({ title: '热点', icon: 'star' })
    expect(p.apps.chat).toBeUndefined()
    expect((p.apps as Record<string, unknown>).nope).toBeUndefined()
  })

  it('壁纸：非法上传地址回退纸样，dim 钳制 0..0.7', () => {
    const p = parsePrefs({ wallpaper: { kind: 'upload', pattern: 'grid', src: 'javascript:alert(1)', dim: 5 } })
    expect(p.wallpaper.kind).toBe('paper')
    expect(p.wallpaper.pattern).toBe('grid')
    expect(p.wallpaper.dim).toBe(0.7)
    const ok = parsePrefs({ wallpaper: { kind: 'upload', src: '/api/images/a.png', dim: 0.3 } })
    expect(ok.wallpaper.kind).toBe('upload')
  })
})

describe('桌面摆放工具', () => {
  it('key 解析', () => {
    expect(keyPanelId('panel:web')).toBe('web')
    expect(keyPanelId('fav:123')).toBeNull()
    expect(keyFavId('fav:123')).toBe('123')
    expect(keyFavId('panel:web')).toBeNull()
  })

  it('nextFreeCell 跳过已占用格', () => {
    const icons = [
      { key: 'panel:trending', x: 0, y: 0 },
      { key: 'panel:web', x: 1, y: 0 },
    ]
    expect(nextFreeCell(icons)).toEqual({ x: 2, y: 0 })
  })

  it('reflowDesktop 按顺序重排为 5 列', () => {
    const icons = Array.from({ length: 6 }, (_, i) => ({ key: `panel:${i}`, x: 9, y: 9 }))
    expect(reflowDesktop(icons).map((i) => `${i.x},${i.y}`)).toEqual(['0,0', '1,0', '2,0', '3,0', '4,0', '0,1'])
  })

  it('favKey 与 desktopKey 生成稳定 key', () => {
    expect(desktopKey('web')).toBe('panel:web')
    expect(favKey('f1')).toBe('fav:f1')
  })
})
