// LRC 歌词解析：支持一行多时间标签（[mm:ss.xx] / [mm:ss] / [mm:ss:xx]），
// 忽略 [ti:]/[ar:]/[offset:] 等元信息标签与空行；供 GalaxyPlayer 逐行高亮歌词使用。
// 双语（第 41 轮）：同一时间戳相邻两行视为「原文 + 译文」；同行用「 / 」或「 // 」分隔亦可。
// 只解析 LRC 自带译文——无自带译文的曲目不做任何翻译请求（见改动文档 v0.5 §5.3）。

export interface LrcLine {
  time: number   // 行起始时间（秒，含小数毫秒）
  text: string   // 歌词文本（已去除时间标签与首尾空白）
  trans?: string // 自带译文（仅双语 LRC 有）；无则 undefined
}

// 行首连续时间标签 + 后续文本；元信息标签（[ti:x]）非纯数字时间 → 不匹配即整行忽略
const TIME_LINE = /^((?:\[\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?\])+)([\s\S]*)$/
const TIME_TAG = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g
// 同行原文/译文分隔：两侧须有空白，避免误伤 "AC/DC" 这类普通斜杠
const INLINE_SEP = /^(.*?)(?:\s*\/\/\s*|\s+\/\s+)(.+)$/

interface RawEntry { time: number; body: string }

// 把 LRC 文本拆为「时间 + 文本体」原始条目（多时间标签展开，按时间升序）
function rawEntries(text: string): RawEntry[] {
  const out: RawEntry[] = []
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
      out.push({ time: mm * 60 + ss + frac, body })
    }
  }
  return out.sort((a, b) => a.time - b.time)
}

// 单语解析：原文文本（保留旧接口，行为不变）
export function parseLrc(text: string): LrcLine[] {
  return rawEntries(text).map((e) => ({ time: e.time, text: e.body }))
}

// 双语配对容差（秒）：相邻两行时间差在此范围内视为「原文 + 译文」对
export const LRC_TRANS_TOLERANCE = 0.3

function splitInline(body: string): { text: string; trans?: string } {
  const m = INLINE_SEP.exec(body)
  if (m && m[1].trim() && m[2].trim()) return { text: m[1].trim(), trans: m[2].trim() }
  return { text: body }
}

// 双语解析：单语时等同于 parseLrc（trans 恒 undefined）。
// 配对规则：① 同行分隔符 → 直接拆原文/译文；② 否则若下一行时间差 ≤ 容差 → 作为当前行译文并跳过该行。
export function parseLrcBilingual(text: string): LrcLine[] {
  const raw = rawEntries(text)
  const out: LrcLine[] = []
  for (let i = 0; i < raw.length; i++) {
    const cur = raw[i]
    const inline = splitInline(cur.body)
    if (inline.trans) { out.push({ time: cur.time, text: inline.text, trans: inline.trans }); continue }
    const nxt = raw[i + 1]
    if (nxt && Math.abs(nxt.time - cur.time) <= LRC_TRANS_TOLERANCE) {
      // 下一行紧邻同时间戳 → 视为译文（取其对子文本，若含同行分隔则只取前半）
      out.push({ time: cur.time, text: inline.text, trans: splitInline(nxt.body).text })
      i++
      continue
    }
    out.push({ time: cur.time, text: inline.text })
  }
  return out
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
