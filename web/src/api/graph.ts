import { http } from './client'

export interface GraphNode {
  id: string
  label: string
  kind: string        // category | tag | topic | concept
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
  rebuild: () => http.post<GraphOut>('/graph/rebuild'),
}