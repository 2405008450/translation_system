<script setup lang="ts">
import { BookMarked, Loader2, Search } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { http } from '../api/http'
import { getLanguageLabel } from '../constants/languages'
import type { TermBase } from '../types/api'

const props = withDefaults(defineProps<{
  modelValue: string[]
  sourceLanguage?: string
  targetLanguages?: string[]
  disabled?: boolean
}>(), {
  sourceLanguage: '',
  targetLanguages: () => [],
  disabled: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: string[]]
}>()

const loading = ref(false)
const loadError = ref('')
const keyword = ref('')
const termBases = ref<TermBase[]>([])

const normalizedTargetLanguages = computed(() => (
  [...new Set((props.targetLanguages || []).map((lang) => lang.trim()).filter(Boolean))]
))

const matchingTermBases = computed(() => termBases.value.filter((item) => {
  if (props.sourceLanguage && item.source_language && item.source_language !== props.sourceLanguage) {
    return false
  }
  if (
    normalizedTargetLanguages.value.length > 0
    && item.target_language
    && !normalizedTargetLanguages.value.includes(item.target_language)
  ) {
    return false
  }
  return true
}))

const filteredTermBases = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  if (!query) return matchingTermBases.value
  return matchingTermBases.value.filter((item) => (
    item.name.toLowerCase().includes(query)
    || (item.description || '').toLowerCase().includes(query)
  ))
})

const selectedSet = computed(() => new Set(props.modelValue))

const selectedVisibleCount = computed(() => (
  matchingTermBases.value.filter((item) => selectedSet.value.has(item.id)).length
))

function toggleTermBase(id: string) {
  if (props.disabled) return
  const next = selectedSet.value.has(id)
    ? props.modelValue.filter((item) => item !== id)
    : [...props.modelValue, id]
  emit('update:modelValue', next)
}

function selectAllVisible() {
  if (props.disabled) return
  const merged = new Set(props.modelValue)
  filteredTermBases.value.forEach((item) => merged.add(item.id))
  emit('update:modelValue', [...merged])
}

function clearSelection() {
  if (props.disabled) return
  emit('update:modelValue', [])
}

async function fetchTermBases() {
  loading.value = true
  loadError.value = ''
  try {
    const { data } = await http.get<TermBase[]>('/term-bases')
    termBases.value = Array.isArray(data) ? data : []
  } catch {
    loadError.value = '加载术语库列表失败，请稍后重试。'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void fetchTermBases()
})
</script>

<template>
  <fieldset class="proofreading-termbase-selector" :disabled="disabled">
    <div class="proofreading-termbase-selector__head">
      <legend><BookMarked :size="14" />参考术语库（可选）</legend>
      <div class="proofreading-termbase-selector__actions">
        <span class="proofreading-termbase-selector__count">已选 {{ selectedVisibleCount }} 个</span>
        <button
          v-if="filteredTermBases.length > 0"
          class="proofreading-termbase-selector__link"
          type="button"
          :disabled="disabled"
          @click="selectAllVisible"
        >
          全选
        </button>
        <button
          v-if="modelValue.length > 0"
          class="proofreading-termbase-selector__link"
          type="button"
          :disabled="disabled"
          @click="clearSelection"
        >
          清空
        </button>
      </div>
    </div>

    <div v-if="matchingTermBases.length > 5" class="proofreading-termbase-selector__search">
      <Search :size="13" />
      <input
        v-model="keyword"
        type="search"
        placeholder="搜索术语库名称..."
        aria-label="搜索术语库"
      >
    </div>

    <div v-if="loading" class="proofreading-termbase-selector__state">
      <Loader2 class="lucide-spin" :size="14" />
      <span>正在加载术语库…</span>
    </div>
    <p v-else-if="loadError" class="proofreading-termbase-selector__error">
      {{ loadError }}
    </p>
    <div v-else-if="matchingTermBases.length === 0" class="proofreading-termbase-selector__state">
      <span>暂无匹配当前语言方向的术语库。</span>
    </div>
    <div v-else-if="filteredTermBases.length === 0" class="proofreading-termbase-selector__state">
      <span>未找到名称包含“{{ keyword }}”的术语库。</span>
    </div>
    <div v-else class="proofreading-termbase-selector__list" role="group" aria-label="术语库列表">
      <label
        v-for="item in filteredTermBases"
        :key="item.id"
        class="proofreading-termbase-selector__item"
        :class="{ 'is-selected': selectedSet.has(item.id) }"
      >
        <input
          type="checkbox"
          :checked="selectedSet.has(item.id)"
          :disabled="disabled"
          @change="toggleTermBase(item.id)"
        >
        <span class="proofreading-termbase-selector__name" :title="item.name">{{ item.name }}</span>
        <span class="proofreading-termbase-selector__meta">
          {{ getLanguageLabel(item.source_language) }} → {{ getLanguageLabel(item.target_language) }} · {{ item.entry_count }} 条
        </span>
      </label>
    </div>

    <small class="proofreading-termbase-selector__hint">
      勾选的术语库会同步绑定到当前校对任务，命中的术语将在 LLM 校对时作为必须保持的参考。
    </small>
  </fieldset>
</template>

<style scoped>
.proofreading-termbase-selector {
  border: 1px solid var(--border-subtle, #e2e8f0);
  border-radius: 10px;
  padding: 10px 12px;
  margin: 0;
  display: grid;
  gap: 8px;
  background: var(--surface-subtle, #f8fafc);
}

.proofreading-termbase-selector__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.proofreading-termbase-selector__head legend {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary, #0f172a);
  padding: 0;
}

.proofreading-termbase-selector__actions {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}

.proofreading-termbase-selector__count {
  color: var(--text-muted, #64748b);
}

.proofreading-termbase-selector__link {
  border: 0;
  background: transparent;
  padding: 0;
  font-size: 12px;
  color: var(--accent-primary, #0f766e);
  cursor: pointer;
}

.proofreading-termbase-selector__link:hover:not(:disabled) {
  text-decoration: underline;
}

.proofreading-termbase-selector__link:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.proofreading-termbase-selector__search {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle, #cbd5e1);
  background: var(--surface-base, #ffffff);
  color: var(--text-muted, #64748b);
}

.proofreading-termbase-selector__search input {
  border: 0;
  outline: 0;
  width: 100%;
  font-size: 12.5px;
  background: transparent;
  color: var(--text-primary, #0f172a);
}

.proofreading-termbase-selector__list {
  display: grid;
  gap: 6px;
  max-height: 168px;
  overflow-y: auto;
  padding-right: 2px;
}

.proofreading-termbase-selector__item {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle, #e2e8f0);
  background: var(--surface-base, #ffffff);
  cursor: pointer;
  font-size: 12.5px;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.proofreading-termbase-selector__item:hover {
  border-color: var(--accent-primary, #0f766e);
}

.proofreading-termbase-selector__item.is-selected {
  border-color: var(--accent-primary, #0f766e);
  background: rgba(15, 118, 110, 0.06);
}

.proofreading-termbase-selector__name {
  font-weight: 500;
  color: var(--text-primary, #0f172a);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.proofreading-termbase-selector__meta {
  font-size: 11.5px;
  color: var(--text-muted, #64748b);
  white-space: nowrap;
}

.proofreading-termbase-selector__state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: var(--text-muted, #64748b);
  padding: 4px 2px;
}

.proofreading-termbase-selector__error {
  margin: 0;
  font-size: 12.5px;
  color: var(--danger-text, #dc2626);
}

.proofreading-termbase-selector__hint {
  font-size: 12px;
  color: var(--text-muted, #64748b);
  line-height: 1.45;
}
</style>
