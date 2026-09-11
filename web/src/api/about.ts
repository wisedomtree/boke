import { http } from './client'

export interface AboutOut { title: string; content: string }

export const aboutApi = {
  get: () => http.get<AboutOut>('/about'),
  update: (content: string) => http.put<AboutOut>('/about', { content }),
}
