<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ExternalLink, Globe2, X } from 'lucide-vue-next'
import type { OfficialNameSource } from '../types/api'
import { findTermTextRanges } from '../utils/termMatching'

const props = defineProps<{ items: OfficialNameSource[], source: string, target: string }>()
const { t, locale } = useI18n()
const dialog = ref<HTMLDialogElement>()

function link(url: string | undefined, label: string) {
  if (!url) return []
  try {
    const parsed = new URL(url)
    if (parsed.protocol !== 'https:' || parsed.username || parsed.password) return []
    return [{ url: parsed.href, host: parsed.hostname, label }]
  } catch {
    return []
  }
}

function contains(text: string, name?: string) {
  return Boolean(name && findTermTextRanges(text.replace(/\s+/g, ' '), name).length)
}

const entries = computed(() => props.items.flatMap(item => {
  if (!contains(props.source, item.source_text)) return []
  const verified = item.status === 'verified'
  const links = verified
    ? [...link(item.source_url, t(item.target_url ? 'llm.names.sources.source' : 'llm.names.sources.single')),
       ...link(item.target_url, t('llm.names.sources.target'))]
    : (item.candidates ?? []).flatMap(page => link(page.url, page.title))
  if (!links.length) return []
  const used = verified && contains(props.target, item.target_text)
  const status = !verified ? t('llm.names.sources.candidate')
    : used ? t('llm.names.verified') : t('llm.names.sources.unused')
  const name = verified ? item.source_text + ' → ' + item.target_text : item.source_text
  const date = item.verified_at && new Date(item.verified_at)
  const checked = date && Number.isFinite(date.getTime()) ? date.toLocaleString(locale.value) : ''
  return [{ item, links, name, used, status, checked }]
}))

const hint = computed(() => entries.value.map(entry =>
  [entry.name, entry.status, ...new Set(entry.links.map(page => page.host))].join(' · ')
).join('\n') + '\n' + t('llm.names.sources.open'))
</script>

<template>
  <button v-if="entries.length" type="button" class="name-source"
    :class="{ pending: entries.some(e => !e.used) }" :title="hint"
    :aria-label="t('llm.names.sources.title') + ' ' + entries.length"
    aria-haspopup="dialog" @mousedown.stop @click.stop="dialog?.showModal()">
    <Globe2 :size="12" aria-hidden="true" />{{ t('llm.names.sources.badge') }} {{ entries.length }}
  </button>
  <Teleport to="body">
    <dialog v-if="entries.length" ref="dialog" class="name-details" :aria-label="t('llm.names.sources.title')"
      @keydown.stop @click.stop @mousedown.stop>
      <header>
        <Globe2 :size="17" aria-hidden="true" />
        <strong>{{ t('llm.names.sources.title') }}</strong>
        <button type="button" :aria-label="t('llm.names.sources.close')" @click="dialog?.close()"><X :size="18" /></button>
      </header>
      <section v-for="entry in entries" :key="entry.item.source_text">
        <strong dir="auto">{{ entry.name }}</strong>
        <div class="detail-line">
          <span :class="{ pending: !entry.used }">{{ entry.status }}</span>
          <span v-if="entry.item.origin">{{ t('llm.names.origin.' + entry.item.origin) }}</span>
        </div>
        <blockquote v-if="entry.item.evidence" dir="auto">{{ entry.item.evidence }}</blockquote>
        <a v-for="(page, i) in entry.links" :key="i" :href="page.url" :title="page.url"
          target="_blank" rel="noopener noreferrer">
          <ExternalLink :size="14" aria-hidden="true" />
          <span>{{ page.label || page.host }}<small v-if="page.label"> · {{ page.host }}</small></span>
        </a>
        <footer v-if="entry.checked">{{ t('llm.names.sources.checked') }} {{ entry.checked }}</footer>
      </section>
    </dialog>
  </Teleport>
</template>

<style scoped>
.name-source {
  grid-column: 1 / -1; display: inline-flex; align-items: center; gap: 3px; padding: 2px 4px;
  background: #e4f5f2; border: 1px solid #a9dad2; border-radius: 4px; color: #08675e;
  font: 600 11px/1.3 system-ui; white-space: nowrap; cursor: pointer;
}
.name-source:hover, .name-source:focus-visible { outline: 2px solid currentColor; outline-offset: 1px; }
.name-source.pending { background: #fff6e3; border-color: #eaca87; }
.name-details {
  width: min(510px, 92vw); max-height: 75vh; padding: 0; margin: auto; overflow: auto;
  color: #193347; background: white; border: 0; border-radius: 12px;
  box-shadow: 0 12px 50px #0d2f4633; font-size: 14px; line-height: 1.55; overflow-wrap: anywhere;
}
.name-details::backdrop { background: #10263955; }
header { display: flex; align-items: center; gap: 8px; position: sticky; top: 0; padding: 12px 20px; background: #f2f8fa; }
header button { margin-left: auto; display: grid; padding: 5px; background: none; border: 0; color: inherit; cursor: pointer; }
section { padding: 16px 20px; border-top: 1px solid #e0eaed; }
.detail-line { display: flex; flex-wrap: wrap; gap: 12px; color: #087168; font-size: 12px; margin: 4px 0 8px; }
.pending { color: #8a5100; }
blockquote { margin: 10px 0; border-inline-start: 3px solid #8bcac1; padding: 8px 12px; background: #f5f9fa; }
a { display: flex; align-items: center; gap: 7px; color: #1269a5; padding: 3px 0; }
a svg { flex: none; }
small, footer, .detail-line span + span { font-size: 12px; color: #586e7d; }
footer { margin-top: 8px; }
</style>
