import { http } from './client'
import type { AccountIn, AccountOut, AvatarOut } from './types'

export const accountApi = {
  get: () => http.get<AccountOut>('/account'),
  save: (body: AccountIn) => http.put<AccountOut>('/account', body),
  uploadAvatar: (file: File | Blob) => http.upload<AvatarOut>('/account/avatar', file, 'file'),
}