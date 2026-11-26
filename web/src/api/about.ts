import { http } from './client'

export interface AboutOut { title: string; content: string }

// 最近一次「关于」内容（第53轮）：切视图会反复挂载 BlogAbout，若每次都从 loading 态开始，
// 中区补间量到的是「加载中的小高度」，正文到达后再跳一次（观感是区域二次变高）。
// 这里缓存最近一次结果：重复挂载直接以终态渲染，中区一次补间到位。
// update 后同步刷新缓存，作者改完设置再回博客看到的就是新内容，不会读到旧缓存。
let cached: AboutOut | null = null

export const aboutApi = {
  async get(): Promise<AboutOut> {
    if (!cached) cached = await http.get<AboutOut>('/about')
    return cached
  },
  async update(content: string): Promise<AboutOut> {
    cached = await http.put<AboutOut>('/about', { content })
    return cached
  },
  /** 已有缓存则同步返回（供组件首帧直接用终态布局，避免「加载态 → 终态」的高度跳变） */
  peek(): AboutOut | null { return cached },
}
