<script setup lang="ts">
// 知识地图：内联 SVG 力导向图谱（复用 /api/graph，不引 D3/ECharts）。
import { computed, onMounted, ref, watch } from 'vue'
import type { GraphEdge, GraphNode } from '@/api/graph'

const props = defineProps<{ graph: { nodes: GraphNode[]; edges: GraphEdge[] } }>()
// 域折叠视图下追加「域」图例（普通条目级图谱不显示）
const hasDomain = computed(() => props.graph.nodes.some((n) => n.kind === 'domain'))

const W = 760
const H = 520

// 节点配色（分类/标签/主题/概念），与前端主色板一致
const KIND_COLOR: Record<string, string> = {
  category: '#1E3A5F',
  tag: '#2F5D50',
  topic: '#B23A2E',
  concept: '#8A6A3B',
  domain: '#C77BFF',   // 域节点（P5 域折叠视图）
  default: '#5A5C6E',
}
const kindColor = (k: string) => KIND_COLOR[k] || KIND_COLOR.default

// ---- 轻量力导向布局 ----
interface PNode extends GraphNode { x: number; y: number; deg: number }
type PEdge = { a: number; b: number; w: number }

const placed = ref<{ nodes: PNode[]; edges: PEdge[] }>({ nodes: [], edges: [] })

function runLayout(g: { nodes: GraphNode[]; edges: GraphEdge[] }) {
  const n = g.nodes.length
  if (!n) return { nodes: [], edges: [] }
  const idx = new Map(g.nodes.map((x, i) => [x.id, i]))
  const deg = new Map<string, number>()
  for (const e of g.edges) {
    deg.set(e.source, (deg.get(e.source) || 0) + 1)
    deg.set(e.target, (deg.get(e.target) || 0) + 1)
  }
  const nodes: PNode[] = g.nodes.map((x) => ({
    ...x, deg: deg.get(x.id) || 0, x: 0, y: 0,
  }))
  const edges: PEdge[] = g.edges
    .map((e) => ({ a: idx.get(e.source)!, b: idx.get(e.target)!, w: Math.max(1, e.weight) }))
    .filter((e) => e.a !== undefined && e.b !== undefined)

  // 初始圆周散布
  const R = Math.min(W, H) * 0.36
  const cx = W / 2, cy = H / 2
  nodes.forEach((nd, i) => {
    const a = (2 * Math.PI * i) / n
    nd.x = cx + R * Math.cos(a)
    nd.y = cy + R * Math.sin(a)
  })

  const rep = 2400, attr = 0.03, center = 0.012, dt = 0.28
  for (let it = 0; it < 160; it++) {
    const vx = nodes.map(() => 0)
    const vy = nodes.map(() => 0)
    // 斥力（所有节点对）
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        let dx = nodes[j].x - nodes[i].x
        let dy = nodes[j].y - nodes[i].y
        let d2 = dx * dx + dy * dy
        if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = dx * dx + dy * dy }
        const f = rep / Math.max(d2, 1)
        const d = Math.sqrt(d2)
        const fx = (dx / d) * f, fy = (dy / d) * f
        vx[i] -= fx; vy[i] -= fy
        vx[j] += fx; vy[j] += fy
      }
    }
    // 引力（沿边）
    for (const e of edges) {
      const dx = nodes[e.b].x - nodes[e.a].x
      const dy = nodes[e.b].y - nodes[e.a].y
      const f = attr * e.w
      vx[e.a] += dx * f; vy[e.a] += dy * f
      vx[e.b] -= dx * f; vy[e.b] -= dy * f
    }
    // 向心 + 积分
    for (let i = 0; i < n; i++) {
      vx[i] += (cx - nodes[i].x) * center
      vy[i] += (cy - nodes[i].y) * center
      nodes[i].x += vx[i] * dt
      nodes[i].y += vy[i] * dt
    }
  }

  // 归一化到画布
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const nd of nodes) {
    if (nd.x < x0) x0 = nd.x; if (nd.x > x1) x1 = nd.x
    if (nd.y < y0) y0 = nd.y; if (nd.y > y1) y1 = nd.y
  }
  const pad = 46
  const sx = (W - pad * 2) / Math.max(1, x1 - x0)
  const sy = (H - pad * 2) / Math.max(1, y1 - y0)
  const s = Math.min(sx, sy)
  for (const nd of nodes) {
    nd.x = pad + (nd.x - x0) * s
    nd.y = pad + (nd.y - y0) * s
  }
  return { nodes, edges }
}

watch(() => props.graph, () => {
  placed.value = runLayout(props.graph)
})
onMounted(() => { placed.value = runLayout(props.graph) })

// 节点尺寸：域节点随域规模(weight)放大，普通节点随度数放大
function radius(nd: PNode) {
  const r = nd.kind === 'domain' ? 8 + Math.min(10, nd.weight * 0.9) : 6 + nd.deg * 1.1
  return Math.min(20, r)
}
</script>

<template>
  <div class="kmap">
    <svg :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="知识地图">
      <defs>
        <marker id="km-arrow" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L8,4 L0,8 z" fill="#C9CBE4" />
        </marker>
      </defs>
      <!-- 边 -->
      <g class="km-edges">
        <line v-for="(e, i) in placed.edges" :key="'e' + i"
          :x1="placed.nodes[e.a].x" :y1="placed.nodes[e.a].y"
          :x2="placed.nodes[e.b].x" :y2="placed.nodes[e.b].y"
          :stroke-width="Math.min(3.2, 0.8 + e.w * 0.5)"
          marker-end="url(#km-arrow)" />
      </g>
      <!-- 节点 -->
      <g class="km-nodes">
        <g v-for="nd in placed.nodes" :key="nd.id" class="km-node"
          :transform="`translate(${nd.x}, ${nd.y})`">
          <circle :r="radius(nd)" :fill="kindColor(nd.kind)" fill-opacity="0.92" stroke="#1a1c2e" stroke-opacity="0.12" />
          <text v-if="nd.deg > 0 || nd.kind === 'topic' || nd.kind === 'domain'" class="km-txt" dy="3.5"
            :style="{ fontSize: nd.deg > 1 || nd.kind === 'domain' ? '11px' : '10px' }" :fill="kindColor(nd.kind)">{{ nd.label }}</text>
        </g>
      </g>
    </svg>
    <div class="kmap-legend">
      <span><i style="background:#1E3A5F"></i>分类</span>
      <span><i style="background:#2F5D50"></i>标签</span>
      <span><i style="background:#B23A2E"></i>词条</span>
      <span><i style="background:#8A6A3B"></i>概念</span>
      <span v-if="hasDomain"><i style="background:#C77BFF"></i>域</span>
    </div>
  </div>
</template>

<style scoped>
.kmap{position:relative;flex:1;min-height:0;display:flex;align-items:center;justify-content:center;background:
  radial-gradient(1200px 600px at 30% 20%, color-mix(in srgb,var(--brand) 6%,transparent), transparent 60%);}
.kmap svg{width:100%;height:100%}
.km-edges line{stroke:#C9CBE4;stroke-linecap:round;opacity:.85}
.km-node{cursor:pointer;transition:transform var(--dur-fast)}
.km-node:hover{filter:drop-shadow(0 2px 6px rgba(30,32,50,.28))}
.km-node circle{stroke-width:1.2;stroke:#fff}
.km-txt{text-anchor:middle;font-weight:700;pointer-events:none;paint-order:stroke;stroke:#fff;stroke-width:2.6}
.kmap-legend{position:absolute;left:14px;bottom:10px;display:flex;gap:14px;font-size:11px;color:var(--ink-2);
  background:var(--surface-3);border:1px solid var(--line);border-radius:99px;padding:5px 12px}
.kmap-legend span{display:inline-flex;align-items:center;gap:5px}
.kmap-legend i{width:9px;height:9px;border-radius:50%;display:inline-block}
</style>
