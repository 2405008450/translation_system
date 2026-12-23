<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { NameEvent } from '../utils/llmStream'

const props = defineProps<{ events?: NameEvent[] }>()
const { t } = useI18n()
const dialog = ref<HTMLDialogElement>()
const items = computed(() => props.events?.flatMap(event => event.items || []) || [])
const warnings = computed(() => props.events?.filter(e => ['limit', 'unavailable', 'failed'].includes(e.stage)))
const hasWarning = computed(() => warnings.value?.length || items.value.some(item => ['failed', 'rate_limited'].includes(item.status)))
const count = computed(() => items.value.filter(item => item.status === 'verified').length)
</script>

<template>
  <button v-if="events?.length" class="name-link" type="button" @click="dialog?.showModal()">
    {{ t('llm.names.report', { count, total: items.length }) }} {{ hasWarning ? '⚠' : '' }}
  </button>
  <dialog ref="dialog" :aria-label="t('llm.names.label')">
    <form method="dialog"><button type="submit" aria-label="Close">×</button></form>
    <strong>{{ t('llm.names.label') }}</strong>
    <p v-for="(warning, i) in warnings" :key="i">{{ t('llm.names.' + warning.stage) }}</p>
    <p v-if="!items.length && !warnings?.length">{{ t('llm.names.empty') }}</p>
    <article v-for="(item, i) in items" :key="i">
      <b>{{ item.source_text }}</b> {{ item.target_text ? ' → ' + item.target_text : '' }}
      <small>{{ t('llm.names.' + item.status) }}</small>
      <small v-if="item.origin"> · {{ t('llm.names.origin.' + item.origin) }}</small>
      <p v-if="item.evidence">{{ item.evidence }}</p>
      <a v-if="item.source_url?.startsWith('https://')" :href="item.source_url" target="_blank" rel="noopener noreferrer">{{ item.source_url }}</a>
      <p v-if="item.target_url?.startsWith('https://')"><a :href="item.target_url" target="_blank" rel="noopener noreferrer">{{ item.target_url }}</a></p>
    </article>
  </dialog>
</template>

<style scoped>
.name-link { background: transparent; border: 0; color: #1762ab; cursor: pointer; white-space: nowrap; text-decoration: underline; }
dialog { width: min(580px, 90vw); max-height: 72vh; margin: auto; padding: 22px; border: 0; border-radius: 12px; color: #243449; white-space: normal; font-size: 14px; overflow-wrap: anywhere; }
dialog::backdrop { background: #14233566; }
form { float: right; }
form button { cursor: pointer; font-size: 20px; border: 0; background: transparent; }
article { margin-top: 14px; border-top: 1px solid #d7dfe7; padding-top: 12px; }
small { margin-left: 8px; color: #58677b; }
p { margin: 8px 0; }
</style>
