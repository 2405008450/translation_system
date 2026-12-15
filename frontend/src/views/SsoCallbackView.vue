<template>
  <div class="sso-callback-page">
    <div class="sso-callback-card">
      <template v-if="!errorMessage">
        <div class="sso-spinner" aria-hidden="true" />
        <h2 class="sso-title">正在通过管理系统身份登录…</h2>
        <p class="sso-desc">正在校验一次性登录凭据，完成后将自动进入目标页面。</p>
      </template>
      <template v-else>
        <h2 class="sso-title sso-title--error">自动登录失败</h2>
        <p class="sso-desc">{{ errorMessage }}</p>
        <div class="sso-actions">
          <button type="button" class="sso-btn" @click="goLogin">前往登录页</button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'

import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const errorMessage = ref('')

function resolveSafeRedirect(raw: string | null): string {
  const value = (raw || '').trim()
  if (!value || !value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) {
    return '/projects'
  }
  if (/^\/[a-zA-Z][a-zA-Z0-9+.-]*:/.test(value)) {
    return '/projects'
  }
  return value
}

function extractParams(): { ticket: string; redirect: string } {
  const rawHash = window.location.hash.startsWith('#') ? window.location.hash.slice(1) : window.location.hash
  const hashParams = new URLSearchParams(rawHash)
  const queryTicket = typeof route.query.ticket === 'string' ? route.query.ticket : ''
  const queryRedirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''

  const ticket = (hashParams.get('ticket') || queryTicket || '').trim()
  const redirect = resolveSafeRedirect(hashParams.get('redirect') || queryRedirect || null)
  return { ticket, redirect }
}

function goLogin() {
  void router.replace({ name: 'login' })
}

onMounted(async () => {
  const { ticket, redirect } = extractParams()
  // 立即清理地址栏中的一次性 ticket，防止残留到历史记录或 Referer
  if (window.location.hash || window.location.search) {
    window.history.replaceState(null, '', window.location.pathname)
  }
  if (!ticket) {
    errorMessage.value = '缺少有效的单点登录凭据，请从管理系统重新点击进入。'
    return
  }

  try {
    await authStore.exchangeSsoTicket(ticket)
    await router.replace(redirect)
  } catch (error: unknown) {
    if (axios.isAxiosError(error)) {
      const detail = error.response?.data?.detail
      errorMessage.value = typeof detail === 'string' && detail.trim()
        ? detail
        : '登录凭据无效或已过期，请从管理系统重新进入。'
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '单点登录失败，请稍后重试。'
  }
})
</script>

<style scoped>
.sso-callback-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: #f5f7fb;
}

.sso-callback-card {
  width: min(440px, 100%);
  padding: 32px 28px;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
  text-align: center;
}

.sso-spinner {
  width: 36px;
  height: 36px;
  margin: 0 auto 16px;
  border: 3px solid #e2e8f0;
  border-top-color: #2563eb;
  border-radius: 50%;
  animation: sso-spin 0.8s linear infinite;
}

@keyframes sso-spin {
  to {
    transform: rotate(360deg);
  }
}

.sso-title {
  margin: 0 0 10px;
  font-size: 18px;
  font-weight: 600;
  color: #0f172a;
}

.sso-title--error {
  color: #dc2626;
}

.sso-desc {
  margin: 0;
  font-size: 14px;
  line-height: 1.6;
  color: #475569;
}

.sso-actions {
  margin-top: 20px;
}

.sso-btn {
  padding: 8px 20px;
  border: none;
  border-radius: 8px;
  background: #2563eb;
  color: #ffffff;
  font-size: 14px;
  cursor: pointer;
}

.sso-btn:hover {
  background: #1d4ed8;
}
</style>
