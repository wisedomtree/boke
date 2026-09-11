<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import Icon from './Icon'

const auth = useAuthStore()
const ui = useUiStore()

type Tab = 'login' | 'register'
const tab = ref<Tab>('login')
const username = ref('')
const password = ref('')
const confirm = ref('')
const error = ref('')
const busy = ref(false)

const minLen = computed(() => username.value.trim().length >= 1 && password.value.length >= 6)

watch(() => auth.gateOpen, (open) => {
  if (open) {
    error.value = ''
    busy.value = false
  }
})

function close() {
  if (busy.value) return
  auth.gateOpen = false
  ui._pendingKb = false
}

async function submit() {
  if (busy.value) return
  if (tab.value === 'register' && password.value !== confirm.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  if (tab.value === 'register' && password.value.length < 6) {
    error.value = '密码至少 6 位'
    return
  }
  busy.value = true
  error.value = ''
  try {
    if (tab.value === 'login') await auth.login(username.value.trim(), password.value)
    else await auth.register(username.value.trim(), password.value)
  } catch (e) {
    error.value = auth.fmtError(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-if="auth.gateOpen" class="auth-mask" @click.self="close">
    <div class="auth-card">
      <button class="auth-close" @click="close" title="关闭"><Icon name="close" :size="18" /></button>

      <div class="auth-head">
        <div class="auth-logo"><Icon name="kb" :size="20" /></div>
        <h3>{{ tab === 'login' ? '登录知识库' : '注册账号' }}</h3>
        <p>{{ tab === 'login' ? '登录后即可进入你的知识库' : '首个注册用户将成为作者（可写），其余为阅读者（只读）' }}</p>
      </div>

      <div class="seg">
        <button class="seg-btn" :class="{ active: tab === 'login' }" @click="tab = 'login'">登录</button>
        <button class="seg-btn" :class="{ active: tab === 'register' }" @click="tab = 'register'">注册</button>
      </div>

      <div class="fields">
        <label class="field">
          <Icon name="user" :size="16" />
          <input v-model="username" type="text" placeholder="用户名" autocomplete="username" @keyup.enter="submit" />
        </label>
        <label class="field">
          <Icon name="key" :size="16" />
          <input v-model="password" type="password" placeholder="密码（至少 6 位）" autocomplete="current-password" @keyup.enter="submit" />
        </label>
        <label v-if="tab === 'register'" class="field">
          <Icon name="key" :size="16" />
          <input v-model="confirm" type="password" placeholder="确认密码" autocomplete="new-password" @keyup.enter="submit" />
        </label>
      </div>

      <p v-if="error" class="auth-error">{{ error }}</p>

      <button class="auth-submit" :disabled="busy" @click="submit">
        <Icon v-if="busy" name="gear" :size="16" class="spin" />
        <span>{{ busy ? '请稍候…' : tab === 'login' ? '登录' : '注册并登录' }}</span>
      </button>

      <p class="auth-foot">
        {{ tab === 'login' ? '还没有账号？' : '已有账号？' }}
        <button class="link" @click="tab = tab === 'login' ? 'register' : 'login'">
          {{ tab === 'login' ? '注册' : '去登录' }}
        </button>
        · 忘记密码请联系作者重置
      </p>
    </div>
  </div>
</template>

<style scoped>
.auth-mask {
  position: fixed;
  inset: 0;
  z-index: 500;
  display: grid;
  place-items: center;
  background: rgba(10, 12, 22, 0.42);
  backdrop-filter: blur(10px);
  animation: authFade var(--dur-mid) var(--ease-out) both;
}
@keyframes authFade {
  from { opacity: 0 }
  to { opacity: 1 }
}
.auth-card {
  position: relative;
  width: min(380px, calc(100vw - 48px));
  padding: 28px 28px 22px;
  border-radius: var(--r-wid, 20px);
  background: var(--surf, #ffffff);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.28);
  border: 1px solid var(--line, rgba(0,0,0,0.08));
  animation: authUp var(--dur-mid) var(--ease-out) both;
}
@keyframes authUp {
  from { opacity: 0; transform: translateY(16px) scale(0.98) }
  to { opacity: 1; transform: translateY(0) scale(1) }
}
:root[data-theme="dark"] .auth-card { background: #1a1e2c; border-color: rgba(255,255,255,0.08) }
.auth-close {
  position: absolute;
  top: 12px; right: 12px;
  width: 30px; height: 30px;
  display: grid; place-items: center;
  border: none; border-radius: 9px;
  background: transparent; color: var(--ink-2, #8a8fa3);
  cursor: pointer;
}
.auth-close:hover { background: var(--hover, rgba(0,0,0,0.06)); color: var(--ink, #1c1e26) }
.auth-head { text-align: center; margin-bottom: 18px }
.auth-logo {
  width: 46px; height: 46px; margin: 0 auto 10px;
  display: grid; place-items: center;
  border-radius: 14px;
  color: #fff;
  background: linear-gradient(135deg, var(--brand-2, #64D2FF), var(--brand, #5E5CE6));
  box-shadow: 0 8px 20px rgba(94, 92, 230, 0.35);
}
.auth-head h3 { margin: 0; font-size: 19px; letter-spacing: 0.2px }
.auth-head p { margin: 6px 0 0; font-size: 12.5px; color: var(--ink-2, #8a8fa3); line-height: 1.5 }
.seg {
  display: grid; grid-template-columns: 1fr 1fr;
  padding: 3px; border-radius: 12px; margin-bottom: 16px;
  background: var(--chip, rgba(0,0,0,0.05));
}
.seg-btn {
  padding: 8px 0; border: none; border-radius: 9px;
  background: transparent; color: var(--ink-2, #8a8fa3);
  font-size: 13.5px; cursor: pointer; transition: all var(--dur-fast) var(--ease-out);
}
.seg-btn.active {
  background: linear-gradient(135deg, var(--brand-2, #64D2FF), var(--brand, #5E5CE6));
  color: #fff; font-weight: 600; box-shadow: 0 4px 12px rgba(94,92,230,.3);
}
.fields { display: grid; gap: 10px }
.field {
  display: flex; align-items: center; gap: 10px;
  padding: 0 13px; height: 44px;
  border-radius: 12px;
  border: 1px solid var(--line, rgba(0,0,0,0.1));
  background: var(--field, rgba(0,0,0,0.02));
  color: var(--ink-2, #8a8fa3);
  transition: border-color var(--dur-fast), box-shadow var(--dur-fast);
}
.field:focus-within {
  border-color: var(--brand, #5E5CE6);
  box-shadow: 0 0 0 3px rgba(94, 92, 230, 0.14);
}
.field input {
  flex: 1; height: 100%; border: none; background: transparent; outline: none;
  font-size: 14px; color: var(--ink, #1c1e26);
}
.field input::placeholder { color: var(--ink-3, #b2b6c5) }
.auth-error { color: #e5484d; font-size: 12.5px; margin: 8px 2px 0 }
.auth-submit {
  margin-top: 16px; width: 100%; height: 46px;
  display: flex; align-items: center; justify-content: center; gap: 8px;
  border: none; border-radius: 13px;
  background: var(--brand, #5E5CE6);
  color: #fff; font-size: 14.5px; font-weight: 600; cursor: pointer;
  box-shadow: 0 10px 24px rgba(94,92,230,.3);
  transition: transform var(--dur-fast), opacity var(--dur-fast), box-shadow var(--dur-fast);
}
.auth-submit:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 14px 30px rgba(94,92,230,.4) }
.auth-submit:disabled { opacity: .7; cursor: not-allowed }
.auth-foot { margin-top: 16px; text-align: center; font-size: 12.5px; color: var(--ink-2, #8a8fa3) }
.auth-foot .link {
  border: none; background: none; color: var(--brand, #5E5CE6);
  font-size: 12.5px; cursor: pointer; padding: 0 2px;
}
.spin { animation: spin 0.9s linear infinite }
@keyframes spin { to { transform: rotate(360deg) } }
</style>
