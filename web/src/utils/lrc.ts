// LRC 歌词解析：支持一行多时间标签（[mm:ss.xx] / [mm:ss] / [mm:ss:xx]），
// 忽略 [ti:]/[ar:]/[offset:] 等元信息标签与空行；供 GalaxyPlayer 逐行高亮歌词使用。

export interface LrcLine {
  time: number   // 行起始时间（秒，含小数毫秒）
  text: string   // 歌词文本（已去除时间标签与首尾空白）
}

// 行首连续时间标签 + 后续文本；元信息标签（[ti:x]）非纯数字时间 → 不匹配即整行忽略
const TIME_LINE = /^((?:\[\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?\])+)([\s\S]*)$/
const TIME_TAG = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g

// 解析 LRC 文本：多时间标签展开为多行，结果按时间升序排序
export function parseLrc(text: string): LrcLine[] {
  const out: LrcLine[] = []
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim()
    if (!line) continue                       // 空行
    const m = TIME_LINE.exec(line)
    if (!m) continue                          // 元信息 / 非歌词行
    const body = m[2].trim()
    if (!body) continue                       // 仅时间标签无文本，视同空行
    TIME_TAG.lastIndex = 0
    let tag: RegExpExecArray | null
    while ((tag = TIME_TAG.exec(m[1])) !== null) {
      const mm = Number(tag[1])
      const ss = Number(tag[2])
      // 毫秒段按位数折算：2 位 = 厘秒（/100）、3 位 = 毫秒（/1000）
      const frac = tag[3] ? Number(tag[3]) / 10 ** tag[3].length : 0
      out.push({ time: mm * 60 + ss + frac, text: body })
    }
  }
  return out.sort((a, b) => a.time - b.time)
}

// 二分查找 t 所属歌词行（最后一个 time <= t 的下标）；t 早于首行或无歌词时返回 -1
export function currentIndex(lines: LrcLine[], t: number): number {
  if (lines.length === 0 || t < lines[0].time) return -1
  let lo = 0
  let hi = lines.length - 1
  while (lo < hi) {
    const mid = lo + Math.ceil((hi - lo) / 2)
    if (lines[mid].time <= t) lo = mid
    else hi = mid - 1
  }
  return lo
}
