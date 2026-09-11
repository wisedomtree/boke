<script setup lang="ts">
import { computed } from 'vue'
import { useUiStore, type SettingsTab } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const auth = useAuthStore()

const navs: { k: Exclude<SettingsTab, ''>; t: string; ic: 'gear' | 'star' | 'link' | 'blog' | 'kb' | 'chat' | 'search' }[] = [
  { k: 'personal', t: '个性化', ic: 'gear' },      // 含外观 + 知识库布局
  { k: 'blog', t: '博客配置', ic: 'blog' },
  { k: 'account', t: '账号', ic: 'star' },
  { k: 'ai', t: 'AI 设置', ic: 'link' },            // Boke Agent / DeepSeek 官网 / DeepSeek Harness
  { k: 'retrieve', t: '检索与生成', ic: 'search' }, // 全流程可视化 + 检索策略 / 查询优化 / 生成
  { k: 'compile', t: '知识编译', ic: 'kb' },         // 写回权限 / Schema / 切片 / 编辑器工具
  { k: 'infra', t: '基础设施', ic: 'kb' },           // Git / 索引后端 / 重建 / 评估集
  { k: 'eval', t: '健康度看板', ic: 'search' },       // 知识库健康度 + 检索质量指标
]
// 角色过滤：读者（非作者）仅开放 个性化 / 账号；作者保持全量（知识库设置层不受影响）
const visibleNavs = computed(() =>
  auth.isAuthor ? navs : navs.filter((n) => n.k === 'personal' || n.k === 'account'))
</script>

<template>
  <div class="sn-list">
    <button v-for="n in visibleNavs" :key="n.k" class="sn-item" :class="{ active: ui.settingsTab === n.k }"
      @click="ui.setSettingsTab(n.k)">
      <Icon :name="n.ic" :size="16" />{{ n.t }}<span class="sp"></span><span class="arr">›</span>
    </button>
  </div>
</template>
