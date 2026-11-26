import { http } from './client'
import type { SearchResp } from './types'

export const searchApi = {
  // scope 支持 unified|personal|llmwiki，以及 P4 扩展的 domain:<id|名称> / tag:<名称>
  unified: (q: string, scope: string = 'unified', mode?: string) =>
    http.get<SearchResp>(`/search${http.qs({ q, scope, mode } as Record<string, unknown>)}`),
}