// 音乐账号绑定接口封装（第 42 轮）：扫码登录酷狗 → 读取账号歌单与歌曲 → 懒解析播放地址。
// 所有接口均需作者令牌（后端 require_author 门禁）；响应不含 token（后端只回展示字段）。
import { http, authToken } from './client'

export interface AccountInfo {
  userid: string
  nickname: string
  avatar: string
}

export interface ProviderState {
  id: string
  name: string
  bound: boolean
  account?: AccountInfo
}

export interface QrData {
  key: string
  image: string          // data:image/png;base64,...（上游已给图，无需 QR 库）
  url: string
  expires_in: number
}

export type QrState = 'waiting' | 'scanned' | 'confirmed' | 'expired'

export interface QrCheck {
  state: QrState
  account?: AccountInfo
}

export interface AccountPlaylist {
  id: string
  name: string
  cover: string
  song_count: number
  creator?: string
}

export interface AccountSong {
  name: string
  artist?: string | null
  album?: string | null
  cover?: string | null
  duration?: number
  hash: string
  audio_id: string
}

export interface SongUrl {
  url: string | null
  quality: 'standard' | null
}

export const musicAccountApi = {
  /** 平台能力与绑定状态 */
  providers: () => http.get<{ providers: ProviderState[] }>('/music/account/providers'),

  /** 生成登录二维码 */
  createQr: (provider: string) => http.post<QrData>(`/music/account/${provider}/qr`),

  /** 轮询扫码状态（间隔由前端控制，建议 2s） */
  checkQr: (provider: string, key: string) =>
    http.get<QrCheck>(`/music/account/${provider}/qr/check${http.qs({ key })}`),

  /** 退出登录（清凭据） */
  unbind: (provider: string) => http.del<{ ok: boolean }>(`/music/account/${provider}`),

  /** 账号歌单列表 */
  playlists: (provider: string) =>
    http.get<{ playlists: AccountPlaylist[] }>(`/music/account/${provider}/playlists`),

  /** 歌单内歌曲元数据 */
  playlistSongs: (provider: string, listid: string, page = 1, pagesize = 300) =>
    http.get<{ total: number; songs: AccountSong[] }>(
      `/music/account/${provider}/playlists/${encodeURIComponent(listid)}/songs${http.qs({ page, pagesize })}`),

  /** 懒解析播放地址（无可用地址返回 url=null） */
  songUrl: (provider: string, hash: string, audioId = '') =>
    http.get<SongUrl>(`/music/account/${provider}/song-url${http.qs({ hash, audio_id: audioId })}`),

  /**
   * 账号音源同源代理地址（第 44 轮）：<audio> 直连上游 CDN 会因跨域/混合内容静默失败，
   * 且无法接入 Web Audio（CORS 污染导致完全静音、无频谱），故播放一律走服务端代理。
   * 令牌经查询参数 t 传递——<audio> 由浏览器原生发起，无法设置 Authorization 头。
   */
  streamSrc: (provider: string, hash: string, audioId = '') => {
    const t = authToken()
    return `/api/music/stream${http.qs({ provider, hash, audio_id: audioId, t: t || '' })}`
  },

  /** 懒取歌词全文（当前曲切到时才请求；无歌词返回 lyric=null） */
  lyric: (provider: string, hash: string, audioId = '', duration = 0) =>
    http.get<{ lyric: string | null }>(
      `/music/account/${provider}/lyric${http.qs({ hash, audio_id: audioId, duration })}`),
}
