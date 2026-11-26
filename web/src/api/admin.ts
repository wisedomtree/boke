// 数据后台：白名单业务表的通用增删改查 + 写审计（后端 routers/admin.py）。
// 表名/列名全部由后端注册表下发，前端不做任何硬编码，也不构造 SQL 片段。
import { http } from './client'

export type AdminColType = 'text' | 'int' | 'bool' | 'json'

export interface AdminColumn {
  name: string
  label: string
  type: AdminColType
  editable: boolean
  required: boolean
  /** 虚拟列：非真实数据库列，由后端特殊处理（如 users.password 初始密码） */
  virtual: boolean
}

export interface AdminTable {
  name: string
  label: string
  pk: string
  columns: AdminColumn[]
  writable: boolean
  /** 派生索引：由事实源重建生成，人工编辑会在重建后被覆盖 */
  derived: boolean
  note: string
  count: number
}

export type AdminRow = Record<string, unknown>

export interface AdminRowPage {
  table: string
  pk: string
  total: number
  limit: number
  offset: number
  rows: AdminRow[]
}

export interface AdminAuditLog {
  id: number
  ts: string
  operator: string
  username: string | null
  table_name: string
  pk: string | null
  action: 'insert' | 'update' | 'delete'
  changes: Record<string, unknown> | null
  ip: string | null
}

export const adminApi = {
  listTables: () => http.get<{ tables: AdminTable[] }>('/admin/tables'),
  listRows: (table: string, p: { limit?: number; offset?: number; q?: string } = {}) =>
    http.get<AdminRowPage>(`/admin/tables/${table}${http.qs(p)}`),
  createRow: (table: string, row: AdminRow) =>
    http.post<{ row: AdminRow }>(`/admin/tables/${table}`, { row }),
  updateRow: (table: string, pk: string, row: AdminRow) =>
    http.put<{ row: AdminRow }>(`/admin/tables/${table}/${encodeURIComponent(pk)}`, { row }),
  deleteRow: (table: string, pk: string) =>
    http.del<{ ok: boolean; file_removed?: boolean }>(`/admin/tables/${table}/${encodeURIComponent(pk)}`),
  listAudit: (p: { limit?: number; table?: string } = {}) =>
    http.get<{ logs: AdminAuditLog[] }>(`/admin/audit${http.qs(p)}`),
}
