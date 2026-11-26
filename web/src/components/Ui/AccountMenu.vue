<script setup lang="ts">
// 账号下拉菜单（博客 / 知识库共用）：头像为触发器，菜单含 个人资料 / 个性化设置 / 退出登录。
// 统一入口后，博客侧不再是「点头像直接跳设置」，两模式行为一致，也为后续「我的评论/点赞」预留位置。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useAccountStore } from '@/stores/account'
import { useKbStore } from '@/stores/kb'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const auth = useAuthStore()
const account = useAccountStore()
const kb = useKbStore()

const open = ref(false)
const rootEl = ref<HTMLElement | null>(null)

const displayName = computed(
  () => auth.user?.display_name || auth.user?.username || account.data?.name || '萤',
)
const initial = computed(() => (displayName.value?.[0] || '萤').toUpperCase())

function close() { open.value = false }
function toggle() { open.value = !open.value }

// 个人资料：作者直达知识库「账号」设置；读者无知识库权限，在博客层开设置弹窗
function openProfile() {
  close()
  ui.setSettingsTab('account')
  if (auth.isAuthor) { ui.goMode('kb'); kb.openSettings() }
  else ui.openReaderSettings()
}
// 个性化设置：知识库层切到「个性化」tab 并展开设置；博客层开轻量下拉面板
function openPersonal() {
  close()
  ui.setSettingsTab('personal')
  if (ui.mode === 'kb') kb.openSettings()
  else ui.openBlogPanel(true)
}
// 我的评论：查看自己评论的审核状态（博客层浮层，登录用户可见）
function openMyComments() { close(); ui.openMyComments() }
function doLogout() { close(); void auth.logout() }

function onDocClick(e: MouseEvent) {
  if (!open.value) return
  if (rootEl.value && !rootEl.value.contains(e.target as Node)) close()
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') close() }

onMounted(() => {
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKey)
})
// 切模式 / 登出 / 打开博客面板时自动收起，避免菜单悬空
watch(() => ui.mode, close)
watch(() => auth.loggedIn, close)
watch(() => ui.blogPanel, (v) => { if (v) close() })
</script>

<template>
  <div ref="rootEl" class="acc-wrap">
    <button class="avatar" :class="{ 'acc-on': open }" title="账号菜单" aria-haspopup="menu" :aria-expanded="open"
      @click="toggle">
      <img v-if="account.hasAvatar" :src="account.avatarUrl" alt="avatar" />
      <span v-else class="av-in">{{ initial }}</span>
    </button>

    <Transition name="acc">
      <div v-if="open" class="acc-menu" role="menu">
        <div class="acc-head">
          <span class="acc-name">{{ displayName }}</span>
          <span class="acc-role" :class="auth.isAuthor ? 'role-author' : 'role-reader'">
            {{ auth.isAuthor ? '作者' : '阅读者' }}
          </span>
        </div>
        <button class="acc-item" role="menuitem" @click="openProfile"><Icon name="user" :size="15" />个人资料</button>
        <button class="acc-item" role="menuitem" @click="openPersonal"><Icon name="gear" :size="15" />个性化设置</button>
        <button class="acc-item" role="menuitem" @click="openMyComments"><Icon name="chat" :size="15" />我的评论</button>
        <div class="acc-sep"></div>
        <button class="acc-item acc-danger" role="menuitem" @click="doLogout"><Icon name="logout" :size="15" />退出登录</button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.acc-wrap{position:relative;display:inline-flex}
/* 菜单开启态：头像描边高亮，与顶栏其它激活态一致 */
.avatar.acc-on{box-shadow:0 0 0 2px var(--paper),0 0 0 4px color-mix(in srgb,var(--brand) 55%,transparent)}
.acc-menu{position:absolute;top:calc(100% + 8px);right:0;z-index:90;min-width:172px;padding:6px;border-radius:13px;
  background:var(--surface-4);border:1px solid var(--line);box-shadow:0 20px 48px -14px rgba(20,22,40,.4);
  display:flex;flex-direction:column;gap:2px}
.acc-head{display:flex;align-items:center;gap:8px;padding:7px 9px 9px;border-bottom:1px solid var(--line);margin-bottom:4px}
.acc-name{font-size:13px;font-weight:800;color:var(--ink);flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.acc-role{font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:99px}
.acc-role.role-author{color:#7a5b00;background:color-mix(in srgb,var(--amber,#FFB340) 26%,transparent)}
.acc-role.role-reader{color:var(--ink-3);background:rgba(30,32,50,.07)}
.acc-item{display:flex;align-items:center;gap:9px;width:100%;text-align:left;padding:8px 9px;border-radius:9px;
  font-size:12.5px;font-weight:600;color:var(--ink-2);background:transparent;border:0;cursor:pointer;transition:background var(--dur-fast),color var(--dur-fast)}
.acc-item:hover{background:rgba(30,32,50,.06);color:var(--ink)}
.acc-item svg{flex-shrink:0}
.acc-danger{color:#FF375F}
.acc-danger:hover{background:rgba(255,55,95,.1);color:#FF375F}
.acc-sep{height:1px;background:var(--line);margin:4px 2px}
/* 进出场：与全站动效 token 对齐（仅 transform/opacity） */
.acc-enter-active,.acc-leave-active{transition:opacity var(--dur-fast) ease,transform var(--dur-fast) var(--ease-out)}
.acc-enter-from,.acc-leave-to{opacity:0;transform:translateY(-6px) scale(.98)}
</style>