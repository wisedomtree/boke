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
    ui.setAccent('rose' as Accent)
    const saved = JSON.parse(localStorage.getItem(LS_KEY) || 'null')
    expect(saved).not.toBeNull()
    expect(saved.accent).toBe('rose')
  })

  it('会话层持久化写入 sessionStorage「boke-ui-session」而不污染作者默认', () => {
    const ui = freshStore()
    ui.layer = 'session'
    ui.setAccent('sky' as Accent)
    expect(localStorage.getItem(LS_KEY)).toBeNull()
    const s = JSON.parse(sessionStorage.getItem(LS_SESSION) || 'null')
    expect(s).not.toBeNull()
    expect(s.accent).toBe('sky')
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
  it('setGlass 限制在 0~80', () => {
    const ui = freshStore()
    ui.setGlass(120)
    expect(ui.glass).toBe(80)
    ui.setGlass(-3)
    expect(ui.glass).toBe(0)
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