import { describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useUiStore, type Accent, type SettingsTab } from './ui'
import { useAuthStore } from './auth'

const LS_KEY = 'boke-ui'
const LS_SESSION = 'boke-ui-session'
const LS_COLS = 'boke-cols'

function freshStore() {
  setActivePinia(createPinia())
  localStorage.clear()
  sessionStorage.clear()
  return useUiStore()
}

describe('ui store 默认态', () => {
  it('默认博客模式、浅色主题、会话写入层', () => {
    const ui = freshStore()
    expect(ui.mode).toBe('blog')
    expect(ui.theme).toBe('light')
    expect(ui.layer).toBe('session')
    expect(ui.settingsTab).toBe('')
  })
})

describe('ui store 设置切换', () => {
  it('setSettingsTab 仅接受非空 tab', () => {
    const ui = freshStore()
    ui.setSettingsTab('infra' as SettingsTab)
    expect(ui.settingsTab).toBe('infra')
    ui.setSettingsTab('' as SettingsTab)
    expect(ui.settingsTab).toBe('infra') // 空值不改动
  })
})

describe('ui store 双层持久化（作者默认 vs 访客会话）', () => {
  it('作者层 setAccent 写入 localStorage「boke-ui」', () => {
    const ui = freshStore()
    ui.layer = 'author'
    ui.setAccent('vermilion' as Accent)
    const saved = JSON.parse(localStorage.getItem(LS_KEY) || 'null')
    expect(saved).not.toBeNull()
    expect(saved.accent).toBe('vermilion')
  })

  it('会话层持久化写入 sessionStorage「boke-ui-session」而不污染作者默认', () => {
    const ui = freshStore()
    ui.layer = 'session'
    ui.setAccent('ink' as Accent)
    expect(localStorage.getItem(LS_KEY)).toBeNull()
    const s = JSON.parse(sessionStorage.getItem(LS_SESSION) || 'null')
    expect(s).not.toBeNull()
    expect(s.accent).toBe('ink')
  })

  it('goMode(kb) 登录态切到作者层，goMode(blog) 回会话层', () => {
    const ui = freshStore()
    // goMode 进入知识库有作者门禁，须先注入已登录的作者
  useAuthStore().user = { id: '1', username: 'tester', role: 'author' } as never
    ui.goMode('kb')
    expect(ui.mode).toBe('kb')
    expect(ui.layer).toBe('author')
    // goMode(session) 未触发门禁（仅 kb 受控），直接回落会话层
    useAuthStore().user = null
    ui.goMode('blog')
    expect(ui.mode).toBe('blog')
    expect(ui.layer).toBe('session')
  })
})

describe('ui store 数值钳制', () => {
  // 第47轮：用户要求「通透度能调到非常透」——下限从 40 放开到 0（0 = 完全透明）
  it('setL2Opacity / setL3Opacity 限制在 0~100', () => {
    const ui = freshStore()
    ui.setL2Opacity(120)
    expect(ui.l2Opacity).toBe(100)
    ui.setL2Opacity(10)
    expect(ui.l2Opacity).toBe(10)
    ui.setL2Opacity(-5)
    expect(ui.l2Opacity).toBe(0)
    ui.setL3Opacity(120)
    expect(ui.l3Opacity).toBe(100)
    ui.setL3Opacity(10)
    expect(ui.l3Opacity).toBe(10)
  })

  it('setAiTopK 限制在 1~20', () => {
    const ui = freshStore()
    ui.setAiTopK(999)
    expect(ui.aiTopK).toBe(20)
    ui.setAiTopK(-1)
    expect(ui.aiTopK).toBe(1)
  })
})

describe('ui store 检索阈值与写回门控（N10）', () => {
  it('setAiMinScore 钳制在 0~0.95', () => {
    const ui = freshStore()
    ui.setAiMinScore(2)
    expect(ui.aiMinScore).toBe(0.95)
    ui.setAiMinScore(-1)
    expect(ui.aiMinScore).toBe(0)
  })

  it('setAiAllowWrite 默认关闭，作者层开启后持久化', () => {
    const ui = freshStore()
    expect(ui.aiAllowWrite).toBe(false)
    ui.layer = 'author'
    ui.setAiAllowWrite(true)
    const saved = JSON.parse(localStorage.getItem(LS_KEY) || 'null')
    expect(saved.aiAllowWrite).toBe(true)
  })
})

describe('ui store 主题方案（第51轮）', () => {
  it('保存后应用可还原整套外观，且不动阅读布局（列宽）', () => {
    const ui = freshStore()
    ui.layer = 'author'
    ui.setAccent('vermilion' as Accent)
    ui.setRadius('lg')
    ui.setBgStrength(20)
    const r = ui.saveTheme('夜读')
    expect(r.ok).toBe(true)
    expect(ui.themeMatches(ui.savedThemes[0])).toBe(true)

    // 手调几项外观 + 列宽，再应用快照
    ui.setAccent('ink' as Accent)
    ui.setRadius('sm')
    ui.setBgStrength(90)
    ui.setL2Opacity(20)
    ui.setCol('bl', 240)
    expect(ui.themeMatches(ui.savedThemes[0])).toBe(false)

    expect(ui.applyTheme(r.id)).toBe(true)
    expect(ui.accent).toBe('vermilion')
    expect(ui.radius).toBe('lg')
    expect(ui.bgStrength).toBe(20)
    expect(ui.l2Opacity).toBe(100)
    // 列宽不属于「外观快照」：切主题不得打乱阅读布局
    expect(ui.cols.bl).toBe(240)
  })

  it('同名保存需 overwrite；超过 12 套拒绝新增', () => {
    const ui = freshStore()
    ui.layer = 'author'
    const first = ui.saveTheme('主题A')
    expect(first.ok).toBe(true)
    const dup = ui.saveTheme('主题A')
    expect(dup.ok).toBe(false)
    expect(dup.reason).toBe('exists')
    expect(ui.savedThemes.length).toBe(1)
    expect(ui.saveTheme('主题A', true).ok).toBe(true)
    expect(ui.savedThemes.length).toBe(1)

    for (let i = 2; i <= 12; i++) expect(ui.saveTheme(`主题${i}`).ok).toBe(true)
    expect(ui.savedThemes.length).toBe(12)
    expect(ui.saveTheme('主题13').reason).toBe('limit')
  })

  it('restore 丢弃坏条目，字段级非法值回落默认', () => {
    const ui = freshStore()
    localStorage.setItem(LS_KEY, JSON.stringify({
      savedThemes: [
        { id: 'a', name: '坏快照', snapshot: { theme: '紫色', l2Opacity: 999, glass: { blur: 999 } } },
        { id: '' },
        { id: 'b', name: '', snapshot: { theme: 'dark' } },
      ],
    }))
    ui.restore()
    expect(ui.savedThemes.length).toBe(2)
    const a = ui.savedThemes[0].snapshot
    expect(a.theme).toBe('light')
    expect(a.l2Opacity).toBe(100)
    expect(a.glass.blur).toBe(30)
    expect(ui.savedThemes[1].name).toBe('主题 2')
    expect(ui.savedThemes[1].snapshot.theme).toBe('dark')
  })
})

describe('ui store restore 与列宽', () => {
  it('restore 采纳新版(v2)列宽 schema', () => {
    const ui = freshStore()
    // 先建 store（内部清空 localStorage），再写入目标值，避免被 freshStore 清除
    localStorage.setItem(LS_COLS, JSON.stringify({ version: 2, cols: { bl: 220, br: 244 } }))
    ui.restore()
    expect(ui.cols.bl).toBe(220)
    expect(ui.cols.br).toBe(244)
  })

  it('restore 忽略旧版(v1)/损坏的列宽，保留默认对称 300px', () => {
    const ui = freshStore()
    localStorage.setItem(LS_COLS, JSON.stringify({ version: 1, cols: { bl: 111 } }))
    ui.restore()
    expect(ui.cols.bl).toBe(300)
    expect(ui.cols.br).toBe(300)
  })
})