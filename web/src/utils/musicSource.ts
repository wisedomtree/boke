// 音乐播放来源（组件配置）：本地曲目 / 账号歌单。作者在「音乐播放器」组件配置中选择，
// 选择结果本地持久化（localStorage），由 player store 消费决定加载哪条队列。
// 为什么单独持久化而非并入 ui store：来源属于音乐组件自身的配置，独立 key 可避免改动
// ui store 的多处 persist/restore 分支，降低对既有偏好桶的耦合风险。
export type MusicSource =
  | { kind: 'local' }
  | { kind: 'account'; provider: string; playlistId: string; playlistName: string }

const KEY = 'boke-music-source'

export const DEFAULT_MUSIC_SOURCE: MusicSource = { kind: 'local' }

export function loadMusicSource(): MusicSource {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return { ...DEFAULT_MUSIC_SOURCE }
    const v = JSON.parse(raw) as Partial<MusicSource> & { kind?: string }
    if (v && v.kind === 'account' && v.playlistId && v.provider) {
      return { kind: 'account', provider: String(v.provider),
               playlistId: String(v.playlistId), playlistName: String(v.playlistName || '账号歌单') }
    }
  } catch { /* 坏值/隐私模式：回落本地来源 */ }
  return { ...DEFAULT_MUSIC_SOURCE }
}

export function saveMusicSource(src: MusicSource): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(src))
  } catch { /* 隐私模式：本次会话内仍生效，仅不持久化 */ }
}

/** 两条来源是否指向同一队列（避免重复加载）。 */
export function sameMusicSource(a: MusicSource, b: MusicSource): boolean {
  if (a.kind !== b.kind) return false
  if (a.kind === 'account' && b.kind === 'account') {
    return a.provider === b.provider && a.playlistId === b.playlistId
  }
  return true
}
