// 面板上下文注入 + 工作区总线。
// 总线按 paneId 路由：容器把「发给某类面板」的意图落到具体槽位后再投递；
// 目标面板尚未挂载时先入短期队列，挂载注册处理器时立即补投。
import { inject, type InjectionKey } from 'vue'
import type { ContextHandler, PanelInjected, WorkbenchContext } from './types'

export const WORKBENCH_PANEL_KEY: InjectionKey<PanelInjected> = Symbol('boke-workbench-panel')

/** 面板组件内读取注入上下文；脱离工作台渲染时直接报错，避免静默取到 undefined */
export function useWorkspacePanel(): PanelInjected {
  const ctx = inject(WORKBENCH_PANEL_KEY, null)
  if (!ctx) throw new Error('useWorkspacePanel 必须在工作台面板内使用')
  return ctx
}

export interface PanelBus {
  /** 注册处理器；已有排队意图会立刻补投。返回注销函数（可重复调用） */
  register(paneId: string, handler: ContextHandler): () => void
  /** 投递意图：有处理器则同步执行并返回 true，否则入队并返回 false */
  deliver(paneId: string, ctx: WorkbenchContext): boolean
  /** 读取排队意图的副本（测试/调试用，不转移所有权） */
  pending(paneId: string): WorkbenchContext[]
  /** 清掉某槽位的处理器与队列（槽位被替换/关闭时调用） */
  dispose(paneId: string): void
  clear(): void
}

// 排队上限：面板迟迟未挂载时只保留最近几次意图，避免内存无限增长
const QUEUE_LIMIT = 3

export function createPanelBus(): PanelBus {
  const handlers = new Map<string, ContextHandler>()
  const queues = new Map<string, WorkbenchContext[]>()

  return {
    register(paneId, handler) {
      handlers.set(paneId, handler)
      const queued = queues.get(paneId)
      if (queued?.length) {
        queues.delete(paneId)
        for (const ctx of queued) handler(ctx)
      }
      return () => {
        // 只注销自己：槽位可能已经换成新处理器，不能把新处理器一起删掉
        if (handlers.get(paneId) === handler) handlers.delete(paneId)
      }
    },

    deliver(paneId, ctx) {
      const handler = handlers.get(paneId)
      if (handler) {
        handler(ctx)
        return true
      }
      const queue = queues.get(paneId) ?? []
      queue.push(ctx)
      if (queue.length > QUEUE_LIMIT) queue.splice(0, queue.length - QUEUE_LIMIT)
      queues.set(paneId, queue)
      return false
    },

    pending(paneId) {
      return queues.get(paneId)?.slice() ?? []
    },

    dispose(paneId) {
      handlers.delete(paneId)
      queues.delete(paneId)
    },

    clear() {
      handlers.clear()
      queues.clear()
    },
  }
}
