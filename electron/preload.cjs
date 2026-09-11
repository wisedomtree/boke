// boke-desktop 预加载脚本：把主进程的内嵌 DeepSeek 能力安全暴露给渲染进程
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('bokeEmbed', {
  isElectron: true,
  mount(url) { ipcRenderer.send('boke:ds:mount', url) },
  unmount() { ipcRenderer.send('boke:ds:unmount') },
  bounds(b) { ipcRenderer.send('boke:ds:bounds', b) },
  clearLogin() { ipcRenderer.send('boke:ds:clear') },
  openDataRoot(p) { return ipcRenderer.invoke('boke:open-data-root', p) },
})