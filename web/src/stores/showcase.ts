import { defineStore } from 'pinia'
import { showcaseApi, type ShowcaseProject, type ShowcaseUpsert } from '@/api/showcase'

/** 展示页项目清单：由后端文件化清单驱动，前端只做渲染与配置。 */
export const useShowcaseStore = defineStore('showcase', {
  state: () => ({
    projects: [] as ShowcaseProject[],
    loading: false,
  }),
  getters: {
    byId: (s) => (id: string) => s.projects.find((p) => p.id === id) || undefined,
  },
  actions: {
    async load() {
      this.loading = true
      try {
        this.projects = await showcaseApi.list()
      } catch {
        this.projects = []
      } finally {
        this.loading = false
      }
    },
    async upsert(body: ShowcaseUpsert) {
      const p = await showcaseApi.upsert(body)
      const i = this.projects.findIndex((x) => x.id === p.id)
      if (i >= 0) this.projects[i] = p
      else this.projects.push(p)
      return p
    },
    async remove(id: string) {
      await showcaseApi.remove(id)
      this.projects = this.projects.filter((p) => p.id !== id)
    },
    async uploadHtml(id: string, file: File | Blob) {
      const p = await showcaseApi.uploadHtml(id, file)
      this._replace(p)
    },
    async uploadDownload(id: string, file: File | Blob) {
      const p = await showcaseApi.uploadDownload(id, file)
      this._replace(p)
    },
    async removeDownload(id: string, name: string) {
      await showcaseApi.removeDownload(id, name)
      await this.load()
    },
    _replace(p: ShowcaseProject) {
      const i = this.projects.findIndex((x) => x.id === p.id)
      if (i >= 0) this.projects[i] = p
    },
  },
})