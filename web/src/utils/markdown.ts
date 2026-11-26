// Markdown → HTML：渲染后经 DOMPurify 白名单消毒（XSS 防线在渲染边界，对齐后端 BOKE_XSS_SANITIZE）。
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
import hljs from 'highlight.js/lib/core'
import typescript from 'highlight.js/lib/languages/typescript'
import javascript from 'highlight.js/lib/languages/javascript'
import python from 'highlight.js/lib/languages/python'
import java from 'highlight.js/lib/languages/java'
import cpp from 'highlight.js/lib/languages/cpp'
import c from 'highlight.js/lib/languages/c'
import css from 'highlight.js/lib/languages/css'
import json from 'highlight.js/lib/languages/json'
import bash from 'highlight.js/lib/languages/bash'
import shell from 'highlight.js/lib/languages/shell'
import sql from 'highlight.js/lib/languages/sql'
import xml from 'highlight.js/lib/languages/xml'
import markdown from 'highlight.js/lib/languages/markdown'

// 按需注册常用语言，避免打包全部 190+ 语言导致的巨型 chunk
hljs.registerLanguage('typescript', typescript)
hljs.registerLanguage('ts', typescript)
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('js', javascript)
hljs.registerLanguage('python', python)
hljs.registerLanguage('py', python)
hljs.registerLanguage('java', java)
hljs.registerLanguage('cpp', cpp)
hljs.registerLanguage('c', c)
hljs.registerLanguage('css', css)
hljs.registerLanguage('json', json)
hljs.registerLanguage('bash', bash)
hljs.registerLanguage('shell', shell)
hljs.registerLanguage('sql', sql)
hljs.registerLanguage('xml', xml)
hljs.registerLanguage('html', xml)
hljs.registerLanguage('markdown', markdown)

let md: MarkdownIt | null = null

// ---- 正文着色（第60轮）----
// 为什么不直接开 `html:true` 让作者写 <span style="color:…">：
// ① 现有白名单明确禁 style，放开等于把整篇内容交给 DOMPurify 兜底，风险面变大；
// ② 任意 hex 在深浅主题下很难同时可读。
// 这里只放行两套受控语法，输出固定 class，颜色由 CSS 令牌决定（自动适配主题）：
//   ==文字==        → 荧光高亮（浅底）
//   {rose|文字}     → 文字着色，颜色名固定 rose/blue/green/amber/gray
const TEXT_COLORS = ['rose', 'blue', 'green', 'amber', 'gray']

function markRule(state: { src: string; pos: number; posMax: number; push: (type: string, tag: string, nesting: number) => { content: string; attrSet: (k: string, v: string) => void }; pending: string }, silent: boolean) {
  const { src, pos } = state
  if (src.charCodeAt(pos) !== 0x3d || src.charCodeAt(pos + 1) !== 0x3d) return false
  const start = pos + 2
  const end = src.indexOf('==', start)
  // 空内容 / 未闭合 / 跨行都不算高亮，避免把正文里的 == 误吞
  if (end < 0 || end === start) return false
  if (src.slice(start, end).includes('\n')) return false
  if (!silent) {
    const open = state.push('md_hl_open', 'span', 1)
    open.attrSet('class', 'md-hl')
    state.push('text', '', 0).content = src.slice(start, end)
    state.push('md_hl_close', 'span', -1)
  }
  state.pos = end + 2
  return true
}

function colorRule(state: { src: string; pos: number; posMax: number; push: (type: string, tag: string, nesting: number) => { content: string; attrSet: (k: string, v: string) => void }; pending: string }, silent: boolean) {
  const { src, pos } = state
  if (src.charCodeAt(pos) !== 0x7b /* { */) return false
  const m = /^\{([a-z]{2,6})\|/.exec(src.slice(pos, pos + 8))
  if (!m || !TEXT_COLORS.includes(m[1])) return false
  const start = pos + m[0].length
  const end = src.indexOf('}', start)
  if (end < 0 || end === start) return false
  if (src.slice(start, end).includes('\n')) return false
  if (!silent) {
    const open = state.push('md_color_open', 'span', 1)
    open.attrSet('class', `md-c-${m[1]}`)
    state.push('text', '', 0).content = src.slice(start, end)
    state.push('md_color_close', 'span', -1)
  }
  state.pos = end + 1
  return true
}

function getMd(): MarkdownIt {
  if (md) return md
  md = new MarkdownIt({
    html: false, // 禁用内联 HTML，防注入口
    linkify: true,
    breaks: true,
    highlight(str: string, lang: string) {
      if (lang && hljs.getLanguage(lang)) {
        try {
          return `<pre><code class="hljs language-${lang}">${hljs.highlight(str, { language: lang, ignoreIllegals: true }).value}</code></pre>`
        } catch { /* 落回纯文本 */ }
      }
      return `<pre><code class="hljs">${md!.utils.escapeHtml(str)}</code></pre>`
    },
  })
  // 自定义行内语法必须插在默认 `text` 规则之前，否则整段会被当纯文本吞掉
  md.inline.ruler.before('emphasis', 'md_hl', markRule as never)
  md.inline.ruler.before('emphasis', 'md_color', colorRule as never)
  // 标题锚点 id（供目录跳转）
  md.renderer.rules.heading_open = (tokens, idx, options, env, self) => {
    const inline = tokens[idx + 1]
    const text = inline ? inline.content : ''
    tokens[idx].attrSet('id', slug(text))
    return self.renderToken(tokens, idx, options)
  }
  // 外链新窗口 + noopener 防反向标签攻击
  const defaultRender = md.renderer.rules.link_open || ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options))
  md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
    const href = tokens[idx].attrGet('href') || ''
    if (/^https?:\/\//.test(href)) {
      tokens[idx].attrSet('target', '_blank')
      tokens[idx].attrSet('rel', 'noopener noreferrer')
    }
    return defaultRender(tokens, idx, options, env, self)
  }
  return md
}

/** 渲染 Markdown 为已消毒的 HTML 字符串。 */
export function renderMarkdown(text: string): string {
  const html = getMd().render(text || '')
  return DOMPurify.sanitize(html, {
    USE_PROFILES: { html: true },
    FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'form', 'input', 'button'],
    FORBID_ATTR: ['style', 'onerror', 'onload', 'onclick', 'srcdoc'],
  })
}

/** 目录解析（可在前端兜底；后端 /posts/:id 已返回 toc，首选后端）。 */
export function parseToc(text: string) {
  const out: { level: number; text: string; anchor: string }[] = []
  for (const line of (text || '').split('\n')) {
    const m = /^(#{1,6})\s+(.+)$/.exec(line.trim())
    if (!m) continue
    const t = m[2].trim()
    out.push({ level: m[1].length, text: t, anchor: slug(t) })
  }
  return out
}

function slug(s: string) {
  return (s.replace(/[^\w\u4e00-\u9fa5]+/g, '-').replace(/^-|-$/g, '').toLowerCase()) || 'sec'
}

export function wordCount(text: string) {
  return (text.match(/[\u4e00-\u9fff]|[A-Za-z0-9_]+/g) || []).length
}