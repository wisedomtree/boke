import { describe, expect, it } from 'vitest'
import { parseToc, renderMarkdown, wordCount } from './markdown'

describe('renderMarkdown', () => {
  it('渲染标题并为外链加 rel=noopener noreferrer', () => {
    const html = renderMarkdown('# 你好\n\n[链接](https://example.com)')
    expect(html).toContain('<h1')
    expect(html).toContain('你好')
    // 外链防反向标签攻击：DOMPurify 可能剥离 target，但 rel=noopener 为该防线核心
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it('对外部站点链接不新开窗口', () => {
    const html = renderMarkdown('[内部](/posts/1)')
    expect(html).not.toContain('target="_blank"')
  })

  it('剥离 script / style，防止 XSS 注入', () => {
    const markdownItHtml = renderMarkdown('<script>alert(1)</script>\n\n<style>*{display:none}</style>')
    expect(markdownItHtml).not.toMatch(/<script/i)
    expect(markdownItHtml).not.toMatch(/<style/i)
    // markdown 内联 HTML 被转义为文本，而非可执行标签
    expect(markdownItHtml).toContain('&lt;script&gt;')
  })

  it('阻断 javascript: 协议链接', () => {
    const html = renderMarkdown('# t\n\n[点我](javascript:void(0))')
    expect(html).not.toContain('onclick')
    // javascript: 协议被 markdown-it 判定为非法链接 → 回落为纯文本，不离析为可点击 href
    expect(html).not.toContain('href="javascript:')
  })

  // 第60轮：正文着色语法只输出固定 class，不放开内联 HTML/style（见 utils/markdown.ts 注释）
  it('==文字== 渲染为 md-hl 高亮', () => {
    const html = renderMarkdown('这是 ==重点== 内容')
    expect(html).toContain('class="md-hl"')
    expect(html).toContain('重点')
  })

  it('{rose|文字} 渲染为对应颜色 class', () => {
    const html = renderMarkdown('{rose|红字} 与 {blue|蓝字}')
    expect(html).toContain('class="md-c-rose"')
    expect(html).toContain('class="md-c-blue"')
    expect(html).not.toContain('{rose|')
  })

  it('未知颜色名 / 未闭合标记保持原样，不误吞正文', () => {
    expect(renderMarkdown('{pink|没有这个颜色}')).toContain('{pink|没有这个颜色}')
    expect(renderMarkdown('a == 未闭合')).toContain('==')
  })
})

describe('parseToc', () => {
  it('提取一到六级标题及锚点', () => {
    const toc = parseToc('# 第一章\n\n正文\n\n## 第一节\n### 子节')
    expect(toc).toHaveLength(3)
    expect(toc[0]).toMatchObject({ level: 1, text: '第一章' })
    expect(toc[1].level).toBe(2)
    expect(toc[2].level).toBe(3)
  })

  it('对中文标题生成可用锚点 id', () => {
    const toc = parseToc('## 你好世界')
    expect(toc[0].anchor).toBe('你好世界')
  })

  it('非标题行忽略', () => {
    expect(parseToc('普通文本\n\n# 只有这个')).toHaveLength(1)
  })
})

describe('wordCount', () => {
  it('统计中文（逐字计）与英文单词', () => {
    // 实现为「CJK 逐字 + 拉丁词」，故「你好」计 2
    expect(wordCount('你好 world hello')).toBe(4)
    expect(wordCount('')).toBe(0)
  })
})