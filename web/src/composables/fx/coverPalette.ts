// 专辑封面调色板（第48轮用户第5点）：让 3D 地形颜色跟着当前封面走。
// 为什么放前端取色：酷狗封面带 CORS 头（Access-Control-Allow-Origin: *），
// canvas 可直接读像素；走服务端代理会多一次往返、还要落盘缓存，得不偿失。
//
// 设计取舍：
//  - 只缓存「采样结果」不缓存图片，避免长期持有 Image 造成内存增长；
//  - 采样在 24×24 的小画布上做（缩略图的平均色彩足够决定氛围，且几乎不耗性能）；
//  - 快速切歌时用 currentUrl 守卫，旧曲采样结果不会覆盖新曲。

export interface CoverPalette {
  cool: string      // 主色（最鲜明的一簇）
  warm: string      // 次色（与主色有明显色相差）
  accent: string    // 点缀色（第三簇，不够则取主色提亮）
}

const CACHE_MAX = 64
const cache = new Map<string, CoverPalette | null>()
let current: CoverPalette | null = null
let currentUrl = ''

/** 当前生效的封面调色板（同步读；未采样完成/无封面时为 null） */
export function paletteNow(): CoverPalette | null {
  return current
}

export function activeCoverUrl(): string {
  return currentUrl
}

/** 切歌时调用：传封面地址（可空）。命中缓存立即生效，否则先清空再异步采样。 */
export function setCoverPalette(url: string | null | undefined): void {
  const u = (url || '').trim()
  if (u === currentUrl) return
  currentUrl = u
  if (!u) { current = null; return }
  if (cache.has(u)) { current = cache.get(u) ?? null; return }
  current = null   // 不复用上一首的颜色，避免「歌变了、地形色没变」的错觉
  void sample(u).then((p) => {
    if (cache.size >= CACHE_MAX) cache.delete(cache.keys().next().value as string)
    cache.set(u, p)
    if (u === currentUrl) current = p
  })
}

type Lch = { h: number; c: number; l: number; r: number; g: number; b: number; w: number }

function rgb2hsl(r: number, g: number, b: number): { h: number; s: number; l: number } {
  const R = r / 255, G = g / 255, B = b / 255
  const max = Math.max(R, G, B), min = Math.min(R, G, B)
  const l = (max + min) / 2
  if (max === min) return { h: 0, s: 0, l }
  const d = max - min
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
  let h: number
  if (max === R) h = ((G - B) / d + (G < B ? 6 : 0)) / 6
  else if (max === G) h = ((B - R) / d + 2) / 6
  else h = ((R - G) / d + 4) / 6
  return { h: h * 360, s, l }
}

function hsl2hex(h: number, s: number, l: number): string {
  const k = (n: number) => (n + h / 30) % 12
  const a = s * Math.min(l, 1 - l)
  const f = (n: number) => {
    const v = l - a * Math.max(-1, Math.min(Math.min(k(n) - 3, 9 - k(n)), 1))
    return Math.round(255 * v)
  }
  return '#' + [f(0), f(8), f(4)].map((v) => v.toString(16).padStart(2, '0')).join('')
}

// 把 24×24 缩略图按色相分桶，挑出三簇有区分度的颜色。
// 刻意跳过近黑/近白/极低饱和像素：它们多是封面留白、文字与阴影，采进来只会得到灰。
function extract(img: HTMLImageElement): CoverPalette | null {
  const S = 24
  const cv = document.createElement('canvas')
  cv.width = S; cv.height = S
  const ctx = cv.getContext('2d', { willReadFrequently: true })
  if (!ctx) return null
  ctx.drawImage(img, 0, 0, S, S)
  let data: Uint8ClampedArray
  try { data = ctx.getImageData(0, 0, S, S).data } catch { return null }   // 跨域被拒 → 无调色板
  const buckets: Lch[] = new Array(24).fill(null).map(() => ({ h: 0, c: 0, l: 0, r: 0, g: 0, b: 0, w: 0 }))
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 200) continue
    const { h, s, l } = rgb2hsl(data[i], data[i + 1], data[i + 2])
    if (s < 0.18 || l < 0.12 || l > 0.9) continue
    // 权重：饱和度为主、中间明度为辅（过暗的鲜艳色放进地形会糊成一坨）
    const w = s * (0.35 + l * (1 - l) * 2.2)
    const bi = Math.floor(h / 15) % 24
    const bk = buckets[bi]
    bk.h += h * w; bk.r += data[i] * w; bk.g += data[i + 1] * w; bk.b += data[i + 2] * w; bk.w += w
  }
  const peaks = buckets.filter((b) => b.w > 0.6)
    .map((b) => ({ ...b, h: b.h / b.w, r: b.r / b.w, g: b.g / b.w, b: b.b / b.w }))
    .sort((a, b) => b.w - a.w)
  if (peaks.length === 0) return null

  // 选三簇：与已选色相隔 ≥ 35° 色相，保证地形三色不会是同一块色
  const far = (a: number, b: number) => Math.min(Math.abs(a - b), 360 - Math.abs(a - b))
  const picked: typeof peaks = []
  for (const p of peaks) {
    if (picked.every((q) => far(p.h, q.h) > 35)) picked.push(p)
    if (picked.length === 3) break
  }
  // 采样色直接用于地形：略提饱和 + 明度收在中段，避免纯黑/纯白在 shader 里失去体积感
  const hex = (p: typeof peaks[number]) => {
    const hsl = rgb2hsl(p.r, p.g, p.b)
    return hsl2hex(hsl.h, Math.max(0.35, Math.min(0.9, hsl.s * 1.15)), Math.max(0.38, Math.min(0.66, hsl.l)))
  }
  const cool = hex(picked[0])
  const warm = picked[1] ? hex(picked[1]) : cool
  // 第三簇缺失时，用主色色相偏移 24° + 提亮，得到仍有对比的点缀色
  const accent = picked[2] ? hex(picked[2]) : (() => {
    const hsl = rgb2hsl(picked[0].r, picked[0].g, picked[0].b)
    return hsl2hex(hsl.h + 24, Math.min(0.9, hsl.s + 0.1), Math.min(0.7, hsl.l + 0.1))
  })()
  return { cool, warm, accent }
}

function sample(url: string): Promise<CoverPalette | null> {
  return new Promise((resolve) => {
    let settled = false
    const done = (p: CoverPalette | null) => { if (!settled) { settled = true; resolve(p) } }
    // 4s 兜底：上游 CDN 偶发挂起时不能一直等（地形会一直用品牌色，可接受）
    const timer = window.setTimeout(() => done(null), 4000)
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.referrerPolicy = 'no-referrer'
    img.onload = () => { window.clearTimeout(timer); done(extract(img)) }
    img.onerror = () => { window.clearTimeout(timer); done(null) }
    img.src = url
  })
}
