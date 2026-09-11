// boke-desktop 主进程：用 WebContentsView 内嵌 DeepSeek 官网对话。
// 原理：WebContentsView 是独立渲染进程，可绕过 iframe/HTTP 头的反嵌入限制，
//      其登录 Cookie 持久化到专用 partition，实现“扫码登录一次、长期可用”。
const { app, BrowserWindow, WebContentsView, ipcMain, shell } = require('electron')
const path = require('path')

const DEEPSEEK_URL = 'https://chat.deepseek.com'
// 独立持久分区：让 DeepSeek 登录态与主应用隔离，互不污染、可单独清除
const DS_PARTITION = 'persist:deepseek'

// 记录素材来源 cookie 的 session，供“清除登录”使用
let dsSession = null
let mainWin = null
let dsView = null

function registerDeepseekView() {
  if (dsView) return
  dsView = new WebContentsView({
    webPreferences: {
      session: dsSession,
      contextIsolation: true,
    },
  })
  dsView.setBounds({ x: 0, y: 0, width: 0, height: 0 })
  dsView.webContents.loadURL(DEEPSEEK_URL)
  // 外部链接不在内嵌层里丢，交给系统浏览器
  dsView.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith(DEEPSEEK_URL)) dsView.webContents.loadURL(url)
    else shell.openExternal(url)
    return { action: 'deny' }
  })
  mainWin.contentView.addChildView(dsView)
}

function removeDeepseekView() {
  if (dsView && mainWin) mainWin.contentView.removeChildView(dsView)
  dsView = null
}

function createWindow() {
  const devUrl = process.env.BOKE_DEV_URL
  mainWin = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 700,
    backgroundColor: '#10131D',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  if (devUrl) mainWin.loadURL(devUrl)
  else mainWin.loadFile(path.join(__dirname, '..', 'web', 'dist', 'index.html'))

  mainWin.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith(DEEPSEEK_URL)) registerDeepseekViewUrl(url)
    else if (url.startsWith('http')) shell.openExternal(url)
    return { action: 'deny' }
  })
}

function registerDeepseekViewUrl(url) {
  registerDeepseekView()
  dsView.webContents.loadURL(url)
}

// ---------- IPC：主应用（renderer）控制内嵌 DeepSeek ----------
ipcMain.on('boke:ds:mount', (_e, url) => registerDeepseekViewUrl(url || DEEPSEEK_URL))
ipcMain.on('boke:ds:unmount', removeDeepseekView)
ipcMain.on('boke:ds:bounds', (_e, b) => {
  if (dsView) dsView.setBounds({ x: Math.max(0, b.x | 0), y: Math.max(0, b.y | 0), width: Math.max(0, b.width | 0), height: Math.max(0, b.height | 0) })
})
// 清除 DeepSeek 登录态（重新扫码）
ipcMain.on('boke:ds:clear', async () => {
  removeDeepseekView()
  try {
    const cookies = await dsSession.cookies.get({})
    await Promise.all(cookies.map((c) => dsSession.cookies.remove(c.url, c.name)))
  } catch { /* ignore */ }
})

// 渲染进程请求主进程信息（网页内判断是否运行于 Electron 壳）
ipcMain.handle('boke:ping', () => ({ isElectron: true }))
// 打开数据根目录（N19 数据位置透明化；路径由渲染进程从 /api/settings/kb 传入）
ipcMain.handle('boke:open-data-root', async (_e, p) => {
  if (typeof p !== 'string' || !p.trim()) return { ok: false, error: 'empty path' }
  try {
    const err = await shell.openPath(p.trim())
    return err ? { ok: false, error: err } : { ok: true }
  } catch (e) {
    return { ok: false, error: String(e) }
  }
})

app.whenReady().then(() => {
  dsSession = require('electron').session.fromPartition(DS_PARTITION)
  createWindow()
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow() })
})

app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit() })

// 关闭时清理内嵌视图
app.on('before-quit', removeDeepseekView)