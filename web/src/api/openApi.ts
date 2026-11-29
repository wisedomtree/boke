// 开放 API（只读，ADR-98）：作者管理访问凭据。
// 明文 Key 只在创建响应中回显一次，列表接口永不返回明文。
import { http } from './client'

export interface OpenApiKeyItem {
  id: string
  name: string
  prefix: string
  scopes: string[]
  created_at: string
  last_used_at: string
  revoked_at: string
}

export interface OpenApiKeysResp {
  enabled: boolean
  keys: OpenApiKeyItem[]
}

export interface OpenApiKeyCreated {
  key: string
  item: OpenApiKeyItem
}

export const openApi = {
  list: () => http.get<OpenApiKeysResp>('/open/keys'),
  create: (name: string, scopes: string[] = ['blog']) =>
    http.post<OpenApiKeyCreated>('/open/keys', { name, scopes }),
  revoke: (id: string) => http.del<{ item: OpenApiKeyItem }>(`/open/keys/${encodeURIComponent(id)}`),
}
