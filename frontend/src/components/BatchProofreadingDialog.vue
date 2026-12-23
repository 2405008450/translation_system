<script setup lang="ts">
import { providerLabel } from '../constants/provider'
import { Bot, Loader2 } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'
import { generateProofreadingBatch } from '../api/proofreading'
import { useToast } from '../composables/useToast'
import { getApiErrorMessage } from '../utils/apiError'
import {
  PROOFREADING_DEFAULT_OPENROUTER_MODEL,
  proofreadingOpenRouterModels,
  type ProofreadingProvider,
} from '../utils/proofreadingGeneration'
import Modal from './base/Modal.vue'
import LLMModelSelect from './LLMModelSelect.vue'
import ProofreadingTermBaseSelector from './ProofreadingTermBaseSelector.vue'

export interface BatchProofreadingFileItem {
  id: string
  filename: string
  source_language?: string | null
  target_language?: string | null
  term_base_ids?: string[]
  proofreading?: {
    batch_id: string
    batch_kind: 'xlsx_columns' | 'document_pair'
    workflow_stage: 'not_applicable' | 'import' | 'alignment' | 'proofreading'
    alignment_status: string
    batch_status: string
  } | null
}

const props = defineProps<{
  open: boolean
  files: BatchProofreadingFileItem[]
}>()

const emit = defineEmits<{
  close: []
  started: []
}>()

const toast = useToast()

const submitting = ref(false)
const submitError = ref('')

const draft = reactive<{
  provider: ProofreadingProvider
  model: string
  retryScope: 'all' | 'failed_only'
  userInstructions: string
  termBaseIds: string[]
}>({
  provider: 'openrouter',
  model: PROOFREADING_DEFAULT_OPENROUTER_MODEL,
  retryScope: 'all',
  userInstructions: '',
  termBaseIds: [],
})

const CONFIGURABLE_STATUSES = new Set(['ready', 'partial_failed', 'failed', 'canceled', 'completed'])

interface BatchSummaryItem {
  batchId: string
  filenames: string[]
  sourceLanguage: string
  targetLanguages: string[]
  batchStatus: string
  runnable: boolean
  skipReason: string
}

const groupedBatches = computed<BatchSummaryItem[]>(() => {
  const map = new Map<string, BatchSummaryItem>()
  for (const file of props.files) {
    const info = file.proofreading
    if (!info?.batch_id) continue
    const existing = map.get(info.batch_id)
    if (existing) {
      if (!existing.filenames.includes(file.filename)) existing.filenames.push(file.filename)
      if (file.target_language && !existing.targetLanguages.includes(file.target_language)) {
        existing.targetLanguages.push(file.target_language)
      }
      continue
    }
    let skipReason = ''
    if (info.batch_kind === 'document_pair' && info.workflow_stage && info.workflow_stage !== 'proofreading') {
      skipReason = '尚未完成对齐，请先确认对齐后再校对'
    } else if (['aligning', 'queued', 'running', 'canceling'].includes(info.batch_status)) {
      skipReason = '任务正在运行或排队中'
    } else if (!CONFIGURABLE_STATUSES.has(info.batch_status)) {
      skipReason = `当前状态（${info.batch_status || '未知'}）不可启动校对`
    }
    map.set(info.batch_id, {
      batchId: info.batch_id,
      filenames: [file.filename],
      sourceLanguage: file.source_language || '',
      targetLanguages: file.target_language ? [file.target_language] : [],
      batchStatus: info.batch_status,
      runnable: !skipReason,
      skipReason,
    })
  }
  return [...map.values()]
})

const runnableBatches = computed(() => groupedBatches.value.filter((item) => item.runnable))
const skippedBatches = computed(() => groupedBatches.value.filter((item) => !item.runnable))

const commonSourceLanguage = computed(() => {
  const langs = [...new Set(props.files.map((item) => item.source_language || '').filter(Boolean))]
  return langs.length === 1 ? langs[0] : ''
})

const selectedTargetLanguages = computed(() => (
  [...new Set(props.files.map((item) => item.target_language || '').filter(Boolean))]
))

const openRouterModelOptions = computed(() => proofreadingOpenRouterModels(draft.model))

function handleProviderChange() {
  draft.model = draft.provider === 'deepseek'
    ? 'deepseek-chat'
    : draft.provider === 'openrouter'
      ? PROOFREADING_DEFAULT_OPENROUTER_MODEL
      : ''
}

function providerDescription(provider: ProofreadingProvider) {
  if (provider === 'deepseek') return '固定使用 DeepSeek Chat，不自动切换其他提供方。'
  if (provider === 'openrouter') return `通过 ${providerLabel} 使用指定模型。`
  return `自动模式优先 DeepSeek Chat；请求失败时回退到 ${providerLabel}。`
}

watch(() => props.open, (isOpen) => {
  if (!isOpen) return
  submitError.value = ''
  draft.retryScope = 'all'
  const boundIds = new Set<string>()
  for (const file of props.files) {
    for (const id of file.term_base_ids || []) {
      if (id) boundIds.add(id)
    }
  }
  draft.termBaseIds = [...boundIds]
})

async function submitBatchProofreading() {
  if (submitting.value || runnableBatches.value.length === 0) return
  submitting.value = true
  submitError.value = ''
  let succeeded = 0
  const failures: string[] = []
  try {
    for (const item of runnableBatches.value) {
      try {
        await generateProofreadingBatch(item.batchId, {
          provider: draft.provider,
          model: draft.model || undefined,
          user_instructions: draft.userInstructions.trim(),
          retry_scope: draft.retryScope,
          term_base_ids: [...draft.termBaseIds],
        })
        succeeded += 1
      } catch (error) {
        failures.push(`${item.filenames[0] || item.batchId}：${getApiErrorMessage(error, '启动失败')}`)
      }
    }
    if (succeeded > 0) {
      emit('started')
    }
    if (failures.length === 0) {
      toast.success(`已启动 ${succeeded} 个校对批次的 LLM 校对任务。`)
      emit('close')
    } else if (succeeded > 0) {
      toast.warn(`已启动 ${succeeded} 个批次，${failures.length} 个批次启动失败。`)
      submitError.value = failures.join('；')
    } else {
      submitError.value = failures.join('；')
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <Modal
    :open="open"
    title="批量 LLM 校对设置"
    description="为选中的校对任务统一配置模型、参考术语库和校对提示词。"
    width="min(660px, calc(100vw - 32px))"
    :close-on-overlay="!submitting"
    :close-on-esc="!submitting"
    @close="emit('close')"
  >
    <div class="batch-proofreading-dialog">
      <div class="batch-proofreading-dialog__summary">
        <p class="batch-proofreading-dialog__summary-line">
          已选择 <strong>{{ files.length }}</strong> 个校对任务，对应
          <strong>{{ runnableBatches.length }}</strong> 个可启动校对批次
          <template v-if="skippedBatches.length">（自动跳过 {{ skippedBatches.length }} 个暂不可校对批次）</template>。
        </p>
        <ul v-if="skippedBatches.length" class="batch-proofreading-dialog__skipped">
          <li v-for="item in skippedBatches" :key="item.batchId">
            {{ item.filenames.join('、') }}：{{ item.skipReason }}
          </li>
        </ul>
      </div>

      <div class="batch-proofreading-dialog__fields">
        <label class="field">
          <span class="field__label">模型提供方</span>
          <select
            v-model="draft.provider"
            class="field__control"
            :disabled="submitting"
            @change="handleProviderChange"
          >
            <option value="auto">自动（优先 DeepSeek，失败回退）</option>
            <option value="deepseek">DeepSeek</option>
            <option value="openrouter">{{ providerLabel }}</option>
          </select>
        </label>
        <label class="field">
          <span class="field__label">校对模型</span>
          <LLMModelSelect
            v-model="draft.model"
            aria-label="校对模型"
            :disabled="submitting || draft.provider === 'auto'"
            :options="draft.provider === 'auto'
              ? [{ value: '', label: '自动选择默认模型' }]
              : draft.provider === 'deepseek'
                ? [{ value: 'deepseek-chat', label: 'DeepSeek Chat' }]
                : openRouterModelOptions"
          />
        </label>
      </div>
      <p class="batch-proofreading-dialog__hint">
        {{ providerDescription(draft.provider) }}
      </p>

      <fieldset class="batch-proofreading-dialog__scope" :disabled="submitting">
        <legend>校对范围</legend>
        <label class="batch-proofreading-dialog__scope-option">
          <input v-model="draft.retryScope" type="radio" value="all">
          <span>
            <strong>全部可校对句段</strong>
            <small>重新处理所选批次中所有尚未确认且未受保护的句段。</small>
          </span>
        </label>
        <label class="batch-proofreading-dialog__scope-option">
          <input v-model="draft.retryScope" type="radio" value="failed_only">
          <span>
            <strong>仅重试生成失败项</strong>
            <small>仅重跑上一轮生成失败的句段；没有失败项的批次会被跳过。</small>
          </span>
        </label>
      </fieldset>

      <ProofreadingTermBaseSelector
        v-model="draft.termBaseIds"
        :source-language="commonSourceLanguage"
        :target-languages="selectedTargetLanguages"
        :disabled="submitting"
      />

      <label class="field batch-proofreading-dialog__prompt">
        <span class="field__label">本批次校对提示词</span>
        <textarea
          v-model="draft.userInstructions"
          class="field__control"
          rows="4"
          maxlength="12000"
          :disabled="submitting"
          placeholder="例如：统一金融术语；保留机构英文全称；语气正式简洁；不要改写法规编号。"
        />
        <small>提示词会追加到系统和项目校对规则中；已勾选的术语库及文件已绑定的参考资源会自动参与校对。</small>
      </label>

      <p v-if="submitError" class="form-message is-error" role="alert">{{ submitError }}</p>
    </div>

    <template #footer>
      <button class="button" type="button" :disabled="submitting" @click="emit('close')">
        取消
      </button>
      <button
        class="button button--primary"
        type="button"
        data-testid="batch-proofreading-submit"
        :disabled="submitting || runnableBatches.length === 0"
        @click="void submitBatchProofreading()"
      >
        <Loader2 v-if="submitting" class="lucide-spin" :size="14" />
        <Bot v-else :size="14" />
        {{ submitting ? '正在启动' : `开始批量校对（${runnableBatches.length}）` }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.batch-proofreading-dialog {
  display: grid;
  gap: 14px;
}

.batch-proofreading-dialog__summary {
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle, #e2e8f0);
  background: var(--surface-subtle, #f8fafc);
  display: grid;
  gap: 6px;
}

.batch-proofreading-dialog__summary-line {
  margin: 0;
  font-size: 13px;
  color: var(--text-primary, #0f172a);
}

.batch-proofreading-dialog__skipped {
  margin: 0;
  padding-left: 18px;
  font-size: 12px;
  color: var(--text-muted, #64748b);
  display: grid;
  gap: 2px;
}

.batch-proofreading-dialog__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.batch-proofreading-dialog__hint {
  margin: -6px 0 0;
  font-size: 12px;
  color: var(--text-muted, #64748b);
}

.batch-proofreading-dialog__scope {
  border: 0;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 8px;
}

.batch-proofreading-dialog__scope legend {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 4px;
}

.batch-proofreading-dialog__scope-option {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 8px;
  align-items: start;
  cursor: pointer;
}

.batch-proofreading-dialog__scope-option span {
  display: grid;
  gap: 2px;
}

.batch-proofreading-dialog__scope-option small {
  font-size: 12px;
  color: var(--text-muted, #64748b);
}

.batch-proofreading-dialog__prompt small {
  font-size: 12px;
  color: var(--text-muted, #64748b);
}

@media (max-width: 600px) {
  .batch-proofreading-dialog__fields {
    grid-template-columns: 1fr;
  }
}
</style>
