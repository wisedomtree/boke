<script setup lang="ts">
// 文章点赞按钮：访客与登录用户均可点赞（actor 由请求头 X-Visitor-Id 标识，后端幂等去重）。
// 采用乐观更新——先翻转本地态再请求，失败回滚，保证点击反馈零延迟。
import { onMounted, ref, watch } from 'vue'
import { interactionsApi } from '@/api/interactions'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{ postId: string }>()

const likes = ref(0)
const liked = ref(false)
const busy = ref(false)

async function load() {
  try {
    const r = await interactionsApi.interactions(props.postId)
    likes.value = r.likes
    liked.value = r.liked
  } catch { /* 离线静默：保持零值 */ }
}

async function toggle() {
  if (busy.value) return
  busy.value = true
  const prev = { likes: likes.value, liked: liked.value }
  liked.value = !liked.value
  likes.value = Math.max(0, likes.value + (liked.value ? 1 : -1))
  try {
    const r = liked.value ? await interactionsApi.like(props.postId) : await interactionsApi.unlike(props.postId)
    likes.value = r.likes
    liked.value = r.liked
  } catch {
    likes.value = prev.likes
    liked.value = prev.liked
  } finally {
    busy.value = false
  }
}

onMounted(load)
watch(() => props.postId, load)
</script>

<template>
  <button class="like-btn" :class="{ on: liked }" :disabled="busy" :aria-pressed="liked" @click="toggle">
    <Icon name="heart" :size="17" />
    <span class="lb-n">{{ likes }}</span>
  </button>
</template>

<style scoped>
.like-btn{display:inline-flex;align-items:center;gap:7px;padding:7px 15px;border-radius:99px;
  border:1px solid var(--line);background:var(--surface-3);color:var(--ink-2);cursor:pointer;
  font-size:13px;font-weight:700;transition:color var(--dur-fast),border-color var(--dur-fast),background var(--dur-fast),transform var(--dur-fast)}
.like-btn:hover:not(:disabled){color:#FF375F;border-color:rgba(255,55,95,.4);transform:translateY(-1px)}
.like-btn.on{color:#FF375F;border-color:rgba(255,55,95,.5);background:rgba(255,55,95,.09)}
.like-btn.on svg{fill:#FF375F}
.like-btn:disabled{cursor:default;opacity:.85}
.lb-n{font-variant-numeric:tabular-nums}
</style>