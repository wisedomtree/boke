import { http } from './client'

export interface GraphNode {
  id: string
  label: string
  kind: string        // category | tag | topic | concept | domain
  weight: number
}

export interface GraphEdge {
  source: string
  target: string
  weight: number
}

export interface GraphOut {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export const graphApi = {
  get: () => http.get<GraphOut>('/graph'),
  // 域折叠视图（P5）：活跃域为节点、跨域共现为边
  domains: () => http.get<GraphOut>('/graph/domains'),
  rebuild: () => http.post<GraphOut>('/graph/rebuild'),
}