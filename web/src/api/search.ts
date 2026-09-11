import { http } from './client'
import type { SearchResp } from './types'

export const searchApi = {
  unified: (q: string, scope: 'unified' | 'personal' | 'llmwiki' = 'unified', mode?: string) =>
    http.get<SearchResp>(`/search${http.qs({ q, scope, mode } as Record<string, unknown>)}`),
}