<script setup lang="ts">
import { computed } from 'vue'
import { useUiStore, type SettingsTab } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const auth = useAuthStore()

// 导航顺序：访问看板置顶；评论管理紧随账号之后；评论管理与 AI 设置之间以分割线隔开（divider）
// 第56轮：侧边栏管理从「博客配置」的子页签提级为顶级项，位置固定在「博客配置」与「账号」之间
const navs: { k: Exclude<SettingsTab, ''>; t: string; ic: 'gear' | 'star' | 'link' | 'blog' | 'kb' | 'chat' | 'search' | 'list' | 'chart'; divider?: boolean }[] = [
  { k: 'dashboard', t: '访问看板', ic: 'chart' },     // 访问数据：趋势 / 来源 / 设备 / 热门文章
  { k: 'personal', t: '个性化', ic: 'gear' },      // 仅外观（初始页 / 显示 / 图层），布局类已归入博客配置
  { k: 'blog', t: '博客配置', ic: 'blog' },          // 三栏舞台 / 首页精选 / 知识库舞台 / 展示 / 关于
  { k: 'sidebar', t: '侧边栏管理', ic: 'list' },      // 首页 / 详情 / 关于三套侧栏组件方案
  { k: 'account', t: '账号', ic: 'star' },
  { k: 'comments', t: '评论管理', ic: 'chat' },       // 统一评论工作台：审核 / 屏蔽词 / 回收站
  { k: 'ai', t: 'AI 设置', ic: 'link', divider: true }, // Boke Agent / DeepSeek 官网 / DeepSeek Harness
  { k: 'retrieve', t: '检索与生成', ic: 'search' }, // 全流程可视化 + 检索策略 / 查询优化 / 生成
  { k: 'compile', t: '知识编译', ic: 'kb' },         // 写回权限 / Schema / 切片 / 编辑器工具
  { k: 'infra', t: '基础设施', ic: 'kb' },           // Git / 索引后端 / 重建 / 评估集
  { k: 'eval', t: '健康度看板', ic: 'search' },       // 知识库健康度 + 检索质量指标
  { k: 'admin', t: '数据后台', ic: 'list' },          // 白名单业务表的通用增删改查 + 写审计
]
// 角色过滤：读者（非作者）仅开放 个性化 / 账号；作者保持全量（知识库设置层不受影响）
const visibleNavs = computed(() =>
  auth.isAuthor ? navs : navs.filter((n) => n.k === 'personal' || n.k === 'account'))
</script>

<template>
  <div class="sn-list">
    <template v-for="n in visibleNavs" :key="n.k">
      <div v-if="n.divider" class="sn-div"></div>
      <button class="sn-item" :class="{ active: ui.settingsTab === n.k }" @click="ui.setSettingsTab(n.k)">
        <Icon :name="n.ic" :size="16" />{{ n.t }}<span class="sp"></span><span class="arr">›</span>
      </button>
    </template>
  </div>
</template>
