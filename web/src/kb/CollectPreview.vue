<script setup lang="ts">
// 收集文件预览（第63轮）：按文件类型选择「最合适的渲染方式」，而不是一律当纯文本。
// 为什么单独成组件：预览分支多（图片/音视频/PDF/HTML/Word/Excel/PPT/Markdown），
// 留在 KbMid 里会把「列表 + 详情 + 分类」挤成一团；这里独立后 KbMid 只负责选中态。
import { computed, ref, watch } from 'vue'
import DOMPurify from 'dompurify'
import { collectApi, type CollectPreview } from '@/api/collect'
import type { CollectFile } from '@/api/types'
import { renderMarkdown } from '@/utils/markdown'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{ file: CollectFile }>()

const data = ref<CollectPreview | null>(null)
const busy = ref(false)
const failed = ref(false)
const activeSheet = ref(0)
// 竞态保护：快速连点不同文件时，慢响应不得覆盖当前文件
let seq = 0

const raw = computed(() => collectApi.rawUrl(props.file.path))
const ext = computed(() => (props.file.format || props.file.name.split('.').pop() || '').toUpperCase())
const kind = computed(() => data.value?.kind || (props.file.format === 'web' ? 'web' : 'binary'))
const sheets = computed(() => data.value?.sheets || [])
const curRows = computed(() => sheets.value[activeSheet.value]?.rows || [])
// 旧式 .doc/.ppt/.xls 没有结构化数据，只能提示下载
const downloadable = computed(() => kind.value === 'binary')

const fmtSize = computed(() => {
  const n = props.file.size || 0
  if (!n) return ''
  return n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
})
// 文件类型徽标色：与列表里的格式色保持同一套语义
const badgeColor = computed(() => {
  const f = (props.file.format || '').toLowerCase()
  if (f === 'pdf') return 'var(--brand)'
  if (f === 'doc' || f === 'docx') return 'var(--brand-2)'
  if (f === 'xls' || f === 'xlsx') return 'var(--brand-3)'
  if (f === 'ppt' || f === 'pptx') return 'var(--warm)'
  if (f === 'web') return 'var(--teal)'
  if (f === 'png' || f === 'jpg' || f === 'jpeg' || f === 'gif' || f === 'webp') return 'var(--pink)'
  return 'var(--ink-3)'
})

async function load() {
  const id = ++seq
  activeSheet.value = 0
  data.value = null
  failed.value = false
  busy.value = true
  try {
    const r = await collectApi.content(props.file.path)
    if (id === seq) data.value = r
  } catch {
    if (id === seq) failed.value = true
  }
  if (id === seq) busy.value = false
}
watch(() => props.file.path, load, { immediate: true })

// 网页速记存的是后端清洗后的卡片 HTML：仍然过一遍白名单，避免历史数据里的坏片段
const webHtml = computed(() =>
  DOMPurify.sanitize(data.value?.text || '', {
    USE_PROFILES: { html: true },
    FORBID_TAGS: ['style', 'script', 'iframe', 'form', 'input', 'button'],
    FORBID_ATTR: ['style', 'onerror', 'onload', 'onclick', 'srcdoc'],
  }),
)
const isMarkdown = computed(() => ['md', 'markdown'].includes((props.file.format || '').toLowerCase()))
const mdHtml = computed(() => renderMarkdown(data.value?.text || ''))
</script>

<template>
  <section class="cvp">
    <!-- 头：文件身份 + 下载。预览区自持头部，避免每个分支重复写标题 -->
    <header class="cvp-hd">
      <span class="cvp-badge" :style="{ background: badgeColor }">{{ ext || 'FILE' }}</span>
      <div class="cvp-id">
        <span class="cvp-nm" :title="file.name">{{ file.name }}</span>
        <span class="cvp-sub">{{ file.folder || '未归类' }}<template v-if="fmtSize"> · {{ fmtSize }}</template></span>
      </div>
      <span v-if="busy" class="cvp-busy"><i class="spin"></i>解析中…</span>
      <a class="cvp-dl" :href="raw" :download="file.name" target="_blank" rel="noopener" title="下载原文件">
        <Icon name="download" :size="14" />
      </a>
    </header>

    <div class="cvp-vp" :class="'vk-' + kind">
      <div v-if="busy" class="cvp-skel">
        <span class="sk sk-l"></span><span class="sk"></span><span class="sk sk-s"></span>
      </div>

      <!-- 图片：直接吃 raw 流，点开原图 -->
      <a v-else-if="kind === 'image'" class="cvp-imgwrap" :href="raw" target="_blank" rel="noopener">
        <img class="cvp-img" :src="raw" :alt="file.name" />
      </a>

      <!-- 音视频：浏览器原生控件最稳，不引入播放器依赖 -->
      <video v-else-if="kind === 'video'" class="cvp-video" :src="raw" controls preload="metadata" />
      <div v-else-if="kind === 'audio'" class="cvp-mediacard">
        <span class="cvp-mediaic"><Icon name="music" :size="22" /></span>
        <span class="cvp-medianm">{{ file.name }}</span>
        <audio :src="raw" controls preload="metadata" />
      </div>

      <!-- PDF：原生阅读器（分页/缩放/检索都由浏览器负责） -->
      <iframe v-else-if="kind === 'pdf'" class="cvp-frame" :src="raw" :title="`PDF · ${file.name}`" />

      <!-- HTML：sandbox iframe 隔离渲染，既保留网页自身样式，也不污染主应用 -->
      <iframe v-else-if="kind === 'html'" class="cvp-frame" :srcdoc="data?.text || ''" sandbox=""
        :title="`HTML · ${file.name}`" />

      <!-- Word：按结构块排版（标题/段落/列表/表格），读起来像文档而不是日志 -->
      <article v-else-if="kind === 'docx' && data" class="cvp-doc" :class="{ center: false }">
        <template v-for="(b, i) in data.blocks || []" :key="i">
          <p v-if="b.t === 'h'" class="d-h" :class="'d-h' + Math.min(4, b.lv || 1)">{{ b.text }}</p>
          <p v-else-if="b.t === 'li'" class="d-li">{{ b.text }}</p>
          <div v-else-if="b.t === 'table'" class="d-tblwrap">
            <table class="d-tbl">
              <tbody>
                <tr v-for="(row, ri) in b.rows || []" :key="ri">
                  <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="d-p">{{ b.text }}</p>
        </template>
      </article>

      <!-- Excel：工作表页签 + 真正的表格（首行当表头） -->
      <div v-else-if="kind === 'xlsx' && data" class="cvp-sheets">
        <div v-if="sheets.length > 1" class="sh-tabs">
          <button v-for="(s, i) in sheets" :key="i" class="sh-tab" :class="{ on: activeSheet === i }"
            @click="activeSheet = i">{{ s.name }}</button>
        </div>
        <div class="sh-body">
          <table class="d-tbl xls">
            <tbody>
              <tr v-for="(row, ri) in curRows" :key="ri">
                <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="!curRows.length" class="cvp-hint">这个工作表没有可显示的单元格</div>
        </div>
      </div>

      <!-- PPT：按页拆分，标题 + 要点，像缩略幻灯片而不是一整段文字 -->
      <div v-else-if="kind === 'pptx' && data" class="cvp-slides">
        <div v-for="(s, i) in data.slides || []" :key="i" class="slide">
          <span class="slide-no">{{ i + 1 }}</span>
          <div class="slide-title">{{ s.title }}</div>
          <ul v-if="s.lines.length" class="slide-lines">
            <li v-for="(l, li) in s.lines" :key="li">{{ l }}</li>
          </ul>
        </div>
      </div>

      <!-- 网页速记卡片 -->
      <article v-else-if="kind === 'web'" class="cvp-doc md-doc" v-html="webHtml"></article>

      <!-- Markdown / 纯文本 -->
      <article v-else-if="kind === 'text' && isMarkdown" class="cvp-doc md-doc" v-html="mdHtml"></article>
      <article v-else-if="kind === 'text'" class="cvp-doc"><pre class="d-pre">{{ data?.text }}</pre></article>

      <!-- 旧版二进制 / 不可预览：给出明确下一步 -->
      <div v-else-if="downloadable || data?.preview === false" class="cvp-na">
        <span class="na-ic"><Icon name="file" :size="26" /></span>
        <b>.{{ ext }}</b> 是旧版二进制格式，浏览器无法直接渲染。
        <span class="na-sub">可以下载后用本机应用打开，或「摄入 LLMwiki」由后端提取内容。</span>
        <a class="na-btn" :href="raw" :download="file.name" target="_blank" rel="noopener">
          <Icon name="download" :size="13" />下载原文件
        </a>
      </div>

      <div v-else class="cvp-na">
        <span class="na-ic"><Icon name="file" :size="24" /></span>
        {{ failed ? '读取失败：文件可能已被移动或删除。' : '文件为空或暂时无法读取。' }}
      </div>
    </div>
  </section>
</template>

<style scoped>
/* 预览占满中栏剩余高度：阅读文档时高度就是可读性 */
.cvp{flex:1;min-height:0;display:flex;flex-direction:column;background:var(--surface-2)}
.cvp-hd{flex:none;display:flex;align-items:center;gap:9px;padding:9px 14px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.cvp-badge{flex:none;width:30px;height:30px;border-radius:8px;display:grid;place-items:center;color:#fff;
  font-size:8.5px;font-weight:800;letter-spacing:.02em}
.cvp-id{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.cvp-nm{font-size:12.5px;font-weight:700;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cvp-sub{font-size:10px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cvp-busy{display:inline-flex;align-items:center;gap:6px;font-size:10px;color:var(--ink-3)}
.cvp-busy .spin,.cvp-skel .spin{width:11px;height:11px;border:2px solid color-mix(in srgb,var(--brand) 22%,transparent);
  border-top-color:var(--brand);border-radius:50%;animation:spin .7s linear infinite}
.cvp-dl{flex:none;display:grid;place-items:center;width:28px;height:28px;border-radius:8px;color:var(--ink-2);
  border:1px solid var(--line);transition:color var(--dur-fast),border-color var(--dur-fast),background var(--dur-fast)}
.cvp-dl:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 45%,transparent);
  background:color-mix(in srgb,var(--brand) 7%,transparent)}

.cvp-vp{flex:1;min-height:0;overflow:auto;padding:16px 18px 22px}
/* 图片/视频用中性衬底，避免白底图片看不出边界 */
.cvp-vp.vk-image,.cvp-vp.vk-video,.cvp-vp.vk-audio{padding:0;display:flex;align-items:center;justify-content:center;
  background:color-mix(in srgb,var(--ink) 5%,transparent)}
.cvp-vp.vk-pdf,.cvp-vp.vk-html{padding:0;overflow:hidden;background:var(--surface-3)}

.cvp-imgwrap{display:grid;place-items:center;width:100%;height:100%;padding:18px}
.cvp-img{max-width:100%;max-height:100%;object-fit:contain;border-radius:8px;box-shadow:0 6px 24px -8px rgba(31,35,60,.3)}
.cvp-video{width:100%;height:100%;background:#000}

.cvp-mediacard{display:flex;flex-direction:column;align-items:center;gap:12px;padding:28px;text-align:center}
.cvp-mediaic{display:grid;place-items:center;width:52px;height:52px;border-radius:16px;color:#fff;
  background:linear-gradient(135deg,var(--brand),var(--brand-3))}
.cvp-medianm{font-size:12px;color:var(--ink-2);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cvp-mediacard audio{width:min(420px,100%)}

.cvp-frame{width:100%;height:100%;border:0;display:block;background:#fff}

/* Word：一张居中「纸」，行宽限制在可读区间 */
.cvp-doc{max-width:760px;margin:0 auto;padding:34px 40px;border:1px solid var(--line);border-radius:12px;
  background:var(--paper);box-shadow:var(--sh-card)}
.cvp-doc .d-h{margin:0 0 6px;color:var(--ink);font-weight:800;line-height:1.35}
.cvp-doc .d-h1{font-size:22px;margin-top:0}
.cvp-doc .d-h2{font-size:18px;margin-top:22px}
.cvp-doc .d-h3{font-size:15.5px;margin-top:18px}
.cvp-doc .d-h4{font-size:13.5px;margin-top:16px}
.cvp-doc .d-p{margin:0 0 9px;font-size:13px;line-height:1.85;color:var(--ink-2);white-space:pre-wrap;word-break:break-word}
.cvp-doc .d-li{position:relative;margin:0 0 6px;padding-left:16px;font-size:13px;line-height:1.8;color:var(--ink-2)}
.cvp-doc .d-li::before{content:'';position:absolute;left:5px;top:.78em;width:4px;height:4px;border-radius:50%;background:var(--brand)}
.cvp-doc .d-pre{margin:0;white-space:pre-wrap;word-break:break-word;font-family:var(--mono);font-size:12.5px;
  line-height:1.8;color:var(--ink-2)}
/* 表格统一视觉：浅色表头 + 细线，窄屏可横向滚动 */
.d-tblwrap{overflow-x:auto;margin:6px 0 14px;border:1px solid var(--line);border-radius:9px}
.d-tbl{width:100%;border-collapse:collapse;font-size:12px;color:var(--ink-2)}
.d-tbl td{padding:7px 10px;border-bottom:1px solid var(--line);border-right:1px solid var(--line);
  text-align:left;vertical-align:top;white-space:pre-wrap;word-break:break-word}
.d-tbl td:last-child{border-right:0}
.d-tbl tr:last-child td{border-bottom:0}
.d-tbl tr:first-child td{background:color-mix(in srgb,var(--ink) 4%,transparent);font-weight:700;color:var(--ink)}

/* Excel：满宽表格 + 粘性表头，滚动时不丢列名 */
.cvp-sheets{display:flex;flex-direction:column;gap:8px}
.sh-tabs{display:flex;gap:4px;flex-wrap:wrap;position:sticky;top:-16px;z-index:2;padding:2px 0 8px;
  background:var(--surface-2)}
.sh-tab{height:24px;padding:0 10px;border-radius:7px;border:1px solid var(--line);background:transparent;
  font-size:11px;font-weight:600;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.sh-tab:hover{color:var(--ink);border-color:color-mix(in srgb,var(--ink) 25%,transparent)}
.sh-tab.on{background:var(--brand);border-color:var(--brand);color:#fff}
.sh-body{overflow:auto;border:1px solid var(--line);border-radius:10px;background:var(--paper)}
.d-tbl.xls td{white-space:nowrap}
.d-tbl.xls tr:first-child td{position:sticky;top:0;z-index:1}
.cvp-hint{padding:14px;font-size:12px;color:var(--ink-3);text-align:center}

/* PPT：每页一张卡片，页码做成角标 */
.cvp-slides{display:flex;flex-direction:column;gap:10px;max-width:820px;margin:0 auto}
.slide{position:relative;padding:18px 20px 18px 22px;border:1px solid var(--line);border-radius:12px;
  background:var(--paper);box-shadow:var(--sh-card)}
.slide-no{position:absolute;left:-1px;top:-1px;width:26px;height:26px;display:grid;place-items:center;
  border-radius:12px 0 10px 0;background:color-mix(in srgb,var(--brand) 12%,transparent);
  color:var(--brand);font-size:10px;font-weight:800}
.slide-title{font-size:14px;font-weight:800;color:var(--ink);margin:0 0 8px;padding-left:22px}
.slide-lines{margin:0;padding-left:36px;font-size:12.5px;line-height:1.9;color:var(--ink-2)}
.slide-lines li{list-style:disc}

/* 骨架屏：解析期间给出「内容即将出现」的心理预期 */
.cvp-skel{max-width:760px;margin:0 auto;display:flex;flex-direction:column;gap:10px}
.cvp-skel .sk{height:12px;border-radius:6px;background:linear-gradient(90deg,
  color-mix(in srgb,var(--ink) 5%,transparent) 25%,color-mix(in srgb,var(--ink) 10%,transparent) 37%,
  color-mix(in srgb,var(--ink) 5%,transparent) 63%);background-size:400% 100%;animation:cvpShimmer 1.2s infinite}
.cvp-skel .sk-l{width:62%;height:18px}
.cvp-skel .sk-s{width:84%}
@keyframes cvpShimmer{0%{background-position:100% 0}100%{background-position:0 0}}

.cvp-na{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;
  padding:28px;text-align:center;font-size:12.5px;line-height:1.8;color:var(--ink-2)}
.cvp-na b{color:var(--brand)}
.na-ic{display:grid;place-items:center;width:50px;height:50px;border-radius:15px;color:var(--ink-3);
  background:color-mix(in srgb,var(--ink) 6%,transparent)}
.na-sub{font-size:11.5px;color:var(--ink-3)}
.na-btn{display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 14px;margin-top:4px;border-radius:8px;
  background:var(--brand);color:#fff;font-size:12px;font-weight:700;transition:background var(--dur-fast)}
.na-btn:hover{background:var(--brand-d)}
.cvp-doc.md-doc{max-width:760px}
@media (max-width:900px){
  .cvp-doc{padding:22px 18px}
}
</style>
