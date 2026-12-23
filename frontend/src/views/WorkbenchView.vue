<script setup lang="ts">
import { providerLabel } from '../constants/provider'
import {
  previewMergeProofreading, startMergeProofreading, listMergeProofreadingRuns,
  cancelMergeProofreadingRun, getMergeProofreadingExportReadiness,
  startMergeProofreadingExport, downloadMergeProofreadingExport,
  type MergeProofreadingRun, type MergeProofreadingPreview,
} from '../api/mergeProofreading'
import axios from 'axios'
import {
  ArrowLeft,
  ArrowRight,
  Bold,
  Bot,
  BrushCleaning,
  Check,
  ChevronDown,
  ChevronUp,
  CircleHelp,
  Columns,
  Combine,
  Copy,
  Download,
  ExternalLink,
  Eye,
  EyeOff,
  FileCheck,
  FileText,
  Flag,
  Filter,
  History,
  Info,
  Italic,
  Languages,
  Loader2,
  Maximize2,
  MessageSquare,
  Minimize2,
  Palette,
  Pilcrow,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Search,
  Settings,
  ShieldCheck,
  Sigma,
  Split,
  Space,
  SquarePen,
  Strikethrough,
  Subscript,
  Superscript,
  TableCellsSplit,
  Tag as TagIcon,
  Tags,
  Trash2,
  Type,
  Underline,
  Undo2,
  Upload,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-vue-next'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch, type ComponentPublicInstance } from 'vue'
import { useI18n } from 'vue-i18n'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'

import OfficialNameReport from '../components/OfficialNameReport.vue'
import Modal from '../components/base/Modal.vue'
import { PROOFREADING_DEFAULT_OPENROUTER_MODEL, proofreadingOpenRouterModels } from '../utils/proofreadingGeneration'
import IssueMarkerDialog from '../components/IssueMarkerDialog.vue'
import NotesPanel from '../components/NotesPanel.vue'
import Pagination from '../components/Pagination.vue'
import PreviewPanel from '../components/PreviewPanel.vue'
import ResourceImportDialog from '../components/ResourceImportDialog.vue'
import RevisionSettingsDialog from '../components/RevisionSettingsDialog.vue'
import ExportStyleSettingsDialog, {
  type ExportStyleSettings,
  createDefaultPptxLayoutSettings,
  normalizePptxLayoutSettings,
} from '../components/ExportStyleSettingsDialog.vue'
import SegmentEditorRow from '../components/SegmentEditorRow.vue'
import SplitPreviewPanel from '../components/SplitPreviewPanel.vue'
import TMMatchPanel from '../components/TMMatchPanel.vue'
import VirtualList from '../components/VirtualList.vue'
import WorkbenchHistoryPanel from '../components/WorkbenchHistoryPanel.vue'
import WorkbenchMatchPanel from '../components/WorkbenchMatchPanel.vue'
import WorkbenchTermsPanel from '../components/WorkbenchTermsPanel.vue'
import ReferencePanel from '../components/ReferencePanel.vue'
import TranslationReviewPanel from '../components/TranslationReviewPanel.vue'
import WorkflowProgressSummary from '../components/WorkflowProgressSummary.vue'
import WorkflowProofreadingExportOptions from '../components/WorkflowProofreadingExportOptions.vue'
import ProofreadingTermBaseSelector from '../components/ProofreadingTermBaseSelector.vue'
import { http } from '../api/http'
import {
  deleteAlignmentPair,
  listAlignmentPairs,
  replaceAlignmentPairRange,
  splitAlignmentPairsByCell,
  updateAlignmentPairText,
  type AlignmentPairReplacement,
} from '../api/documentAlignment'
import { useAlignmentStructureOperations, type AlignmentFocusTarget } from '../composables/useAlignmentStructureOperations'
import { queryOnlineTerms, type OnlineTermSource } from '../api/onlineTerms'
import { getSegmentTMCandidates } from '../api/translationMemory'
import {
  completeAlignment,
  createProofreadingExportTask,
  downloadProofreadingBatchExport,
  downloadProofreadingExportTask,
  exportProofreadingBatch,
  generateProofreadingBatch,
  cancelProofreadingBatch,
  getProofreadingBatch,
  getProofreadingExportReadiness,
  getProofreadingExportTask,
  reopenAlignment,
  type ProofreadingBatch,
  type ProofreadingExportFormat,
  type ProofreadingExportReadiness,
} from '../api/proofreading'
import {
  createMergeViewQAResult,
  fetchMergeViewSegmentPosition,
  fetchMergeViewQAResult,
} from '../api/mergeViews'
import {
  applyNumberCheckItem,
  applyAllNumberCheckItems,
  fetchFileNumberCheckReport,
  fetchMergeViewNumberCheckReport,
  ignoreAllNumberCheckItems,
  recheckNumberCheckReport,
  restoreNumberCheckItem,
  setNumberCheckItemIgnored,
} from '../api/numberCheck'
import {
  applyAllStyleTagCheckItems,
  applyStyleTagCheckItem,
  createFileStyleTagCheckReport,
  createMergeViewStyleTagCheckReport,
  fetchFileStyleTagCheckReport,
  fetchMergeViewStyleTagCheckReport,
  recheckStyleTagCheckReport,
  rejectStyleTagCheckItem,
  rerunStyleTagCheckItem,
  restoreStyleTagCheckItem,
} from '../api/styleTagCheck'
import { refreshGlobalNotifications } from '../utils/notifications'
import { useConfirm } from '../composables/useConfirm'
import { usePageHeader } from '../composables/usePageHeader'
import { useRichTextEditor, type TextFormat, type CaseType } from '../composables/useRichTextEditor'
import { useToast } from '../composables/useToast'
import { useWorkbenchShortcuts } from '../composables/useWorkbenchShortcuts'
import { getTaskExportFormatLabel } from '../constants/taskFiles'
import { llmModelOptions, llmProviderOptions, llmScenarioOptions, llmScopeOptions } from '../constants/llm'
import LLMModelSelect from '../components/LLMModelSelect.vue'
import { formatLanguagePair } from '../constants/languages'
import {
  calculateOverallWorkflowProgress,
  calculateProgressPercent,
  isProgressComplete,
} from '../utils/progress'
import {
  matchesSearchKeyword as matchesSharedSearchKeyword,
  normalizeSearchText as normalizeSharedSearchText,
} from '../utils/search'
import { hasTermTextMatch } from '../utils/termMatching'
import { consumeLLMStream } from '../utils/llmStream'
import { useAuthStore } from '../stores/auth'
import { useCommentStore, type CommentWindowQuery } from '../stores/comment'
import { usePreferencesStore, type WorkbenchConfirmJumpMode } from '../stores/preferences'
import { useSegmentStore } from '../stores/segment'
import type {
  CommentAnchorDraft,
  CommentCreatePayload,
  CommentStatus,
  GuidelineTemplateSummary,
  IssueMarker,
  LLMMergeTarget,
  LLMProvider,
  LLMTranslateScope,
  LLMTranslationScenario,
  RevisionDisplaySettings,
  SaveToTMResult,
  Segment,
  SegmentNextUnconfirmedPositionResponse,
  SegmentPositionResponse,
  SegmentStatusStats,
  TMCollection,
  TermBase,
  TermEntryRecord,
  OnlineTermResult,
  QualityQASettingsResponse,
  WorkbenchQAResult,
  WorkbenchQAResultItem,
  NumberCheckReport,
  NumberCheckReportItem,
  StyleTagCheckReport,
  StyleTagCheckReportItem,
  WorkflowProgress,
} from '../types/api'
import { buildDocumentPreviewHtml } from '../utils/documentPreview'
import { downloadBlob, resolveDownloadFilename } from '../utils/download'
import { getApiErrorMessage } from '../utils/apiError'
import {
  extractExportNotice,
  getExportOptionExtensionLabel,
  groupExportOptions,
  type FileExportOption,
} from '../utils/exportOptions'

const props = defineProps<{
  id?: string
  standalone?: boolean
  /** 合并视图 id：非空时进入合并模式，在同一工作台按文件分区编辑多个文件 */
  mergeViewId?: string
}>()

type BottomToolKey = 'qa-result' | 'number-check' | 'style-tag-check' | 'translation-review' | 'history' | 'source-preview' | 'target-preview' | 'split-preview'
type BottomDrawerToolKey = Exclude<BottomToolKey, 'qa-result' | 'number-check' | 'style-tag-check' | 'translation-review'>
type SideToolKey = 'match-info' | 'terms' | 'resource-search' | 'notes' | 'reference'
type ResourceImportTab = 'tm' | 'glossary' | 'term'
type SaveToTMScope = 'translated' | 'confirmed'
type SaveToTMTargetMode = 'new' | 'existing'
type SegmentDisplayScope = 'auto_write_protected' | 'all' | 'project_sync_only' | 'exact_only' | 'fuzzy_only' | 'none_only' | 'pending_confirmation' | 'confirmed_only' | 'empty_target' | 'proofreading_changed' | 'proofreading_failed' | 'proofreading_translation_only' | 'proofreading_missing_translation'
type ProofreadingAlignmentScope = 'proofreading_translation_only' | 'proofreading_missing_translation'
type RevisionMenuKind = 'track' | 'accept' | 'reject'
type ResourceSearchMode = 'exact' | 'fuzzy'
type FileExportStatus = 'queued' | 'running' | 'completed' | 'failed'
type WorkflowTransitionDirection = 'forward' | 'back'
type WorkflowSourceStatus = 'none' | 'exact' | 'fuzzy' | 'confirmed'
type SegmentScreeningGroup = 'status' | 'match' | 'source' | 'flag' | 'workflow'
type WorkbenchSettingsTab = 'preferences' | 'shortcuts'
type SegmentSearchReturnTarget = {
  sentenceId: string | null
  displayIndex: number | null
  page: number
}
type SegmentReplacementPatch = Pick<Segment, 'sentence_id'> & Partial<Pick<
  Segment,
  | 'target_text'
  | 'target_html'
  | 'status'
  | 'source'
  | 'version'
  | 'llm_provider'
  | 'llm_model'
  | 'last_modified_by_id'
  | 'updated_at'
>>
type SegmentReplacementResponse = {
  updated_count: number
  occurrence_count: number
  segments: SegmentReplacementPatch[]
  status_stats?: SegmentStatusStats
}
interface SegmentScreeningOption {
  value: string
  label: string
  disabled?: boolean
  hint?: string
}
interface FileExportTask {
  task_id: string
  status: FileExportStatus
  progress: number
  message?: string
  error?: string | null
}
interface RevisionAuthorOption {
  id: string
  name: string
  username?: string | null
}
interface CommittedSegmentEditorContent {
  sentenceId: string
  text: string
  html: string | null
}
type SegmentEditorRowPublic = ComponentPublicInstance & {
  undoEditorChange: () => boolean
  redoEditorChange: () => boolean
  recordEditorUndoBoundary: (options?: {
    inputType?: string
    data?: string | null
    preserveNextTargetSync?: boolean
  }) => boolean
  insertOrReplaceTargetText: (text: string) => boolean
  commitEditorContent: () => CommittedSegmentEditorContent | null
  focusTargetEditorAtEnd: () => boolean
}
type WorkbenchMatchPanelPublic = ComponentPublicInstance & {
  applyMatchAtIndex: (index: number) => boolean
}
type WorkbenchShortcutItem = {
  keys: string
  label: string
}
type UpdateSegmentTargetOptions = {
  confirm?: boolean
  recordUndo?: boolean
  undoInputType?: string
}
type SaveToTMPayload = {
  collection_mode: SaveToTMTargetMode
  collection_id?: string
  collection_name?: string
  scope: SaveToTMScope
}
type ResourceSearchItem = {
  id: string
  type: 'tm' | 'term'
  library_id: string | null
  library_name: string | null
  source_text: string
  target_text: string
  source_language: string | null
  target_language: string | null
  updated_at: string | null
}
type ResourceSearchResponse = {
  items: ResourceSearchItem[]
  total: number
  tm_total: number
  term_total: number
  collection_ids: string[]
  term_base_ids: string[]
  query: string
  mode: ResourceSearchMode
}
type ProofreadingBaselineResponse = {
  is_proofreading: boolean
  proofreading_context: {
    batch_id: string
    can_generate?: boolean
    can_cancel?: boolean
    eligible_segments?: number
    skipped_protected_segments?: number
    workflow_step_id?: string
    batch_kind: 'xlsx_columns' | 'document_pair' | 'workflow_segments'
    workflow_stage?: 'not_applicable' | 'import' | 'alignment' | 'proofreading'
    alignment_status?: string
    batch_status: string
    batch_progress?: number
    sheet_name: string
    source_language?: string
    target_language: string
    provider: string
    model: string
    user_instructions: string
    actual_provider: string
    actual_model: string
    term_base_ids?: string[]
    glossary_base_ids?: string[]
    failed_segments: number
    target_revision_export_available: boolean
    pair_format?: 'xlsx' | 'document'
  } | null
  items: Array<{
    segment_id: string
    sentence_id: string
    original_target_text: string
    llm_reviewed?: boolean
    review_suggestion: string
    review_category: string
    review_confidence: string
  }>
}

type ProofreadingSuggestion = {
  text: string
  label: string
  tone: 'changed' | 'unchanged' | 'error' | 'pending'
}

const REVISION_TRACE_VISIBLE_STORAGE_KEY = 'workbench.revisionTraceEnabled'
const PROOFREADING_REVISION_VISIBLE_STORAGE_KEY = 'workbench.proofreadingRevisionVisible'
const PROOFREADING_HIDE_UNCHANGED_STORAGE_KEY = 'workbench.proofreadingHideUnchanged'
const WORKBENCH_RIBBON_COLLAPSED_STORAGE_KEY = 'workbench.ribbonCollapsed'
const SEGMENT_EDITOR_FONT_SCALE_STORAGE_KEY = 'workbench.segmentEditorFontScale'
const QA_RESULT_PAGE_SIZE = 50
const BOTTOM_DRAWER_MIN_HEIGHT = 168
const BOTTOM_DRAWER_TOP_GUTTER = 70
const BOTTOM_DRAWER_KEYBOARD_STEP = 32
const BOTTOM_DRAWER_KEYBOARD_LARGE_STEP = 80
const SEGMENT_EDITOR_FONT_SCALE_MIN = 0.8
const SEGMENT_EDITOR_FONT_SCALE_MAX = 1.6
const SEGMENT_EDITOR_FONT_SCALE_STEP = 0.1
const SEGMENT_EDITOR_FONT_SCALE_DEFAULT = 1

function getInitialRevisionTraceVisible() {
  if (typeof window === 'undefined') {
    return false
  }
  return window.localStorage.getItem(REVISION_TRACE_VISIBLE_STORAGE_KEY) === '1'
}

function getInitialProofreadingRevisionVisible() {
  if (typeof window === 'undefined') {
    return true
  }
  return window.localStorage.getItem(PROOFREADING_REVISION_VISIBLE_STORAGE_KEY) !== '0'
}

function getInitialProofreadingHideUnchanged() {
  if (typeof window === 'undefined') {
    return false
  }
  return window.localStorage.getItem(PROOFREADING_HIDE_UNCHANGED_STORAGE_KEY) === '1'
}

function clampSegmentEditorFontScale(value: number) {
  const rounded = Math.round(value * 10) / 10
  return Math.min(SEGMENT_EDITOR_FONT_SCALE_MAX, Math.max(SEGMENT_EDITOR_FONT_SCALE_MIN, rounded))
}

function getInitialSegmentEditorFontScale() {
  if (typeof window === 'undefined') {
    return SEGMENT_EDITOR_FONT_SCALE_DEFAULT
  }
  const saved = Number(window.localStorage.getItem(SEGMENT_EDITOR_FONT_SCALE_STORAGE_KEY))
  return Number.isFinite(saved)
    ? clampSegmentEditorFontScale(saved)
    : SEGMENT_EDITOR_FONT_SCALE_DEFAULT
}

function getInitialWorkbenchRibbonCollapsed() {
  if (typeof window === 'undefined') {
    return false
  }
  return window.localStorage.getItem(WORKBENCH_RIBBON_COLLAPSED_STORAGE_KEY) === '1'
}

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const commentStore = useCommentStore()
const preferencesStore = usePreferencesStore()
const segmentStore = useSegmentStore()
const toast = useToast()
const confirm = useConfirm()
const { t } = useI18n()

const virtualListRef = ref<{
  scrollToIndex: (index: number, align?: ScrollLogicalPosition) => Promise<boolean>
  focusIndex: (index: number, selector?: string, align?: ScrollLogicalPosition) => Promise<boolean>
} | null>(null)
const workbenchPageRef = ref<HTMLElement | null>(null)
const segmentEditorResultsRef = ref<HTMLElement | null>(null)
const segmentEditorRowRefs = new Map<string, SegmentEditorRowPublic>()
const matchPanelRef = ref<WorkbenchMatchPanelPublic | null>(null)
const proofreadingBaselines = ref<Record<string, string>>({})
const proofreadingReviewedIds = ref<Set<string>>(new Set())
const proofreadingReviewItems = ref<Record<string, {
  reason: string
  category: string
  confidence: string
}>>({})
// 在校对上下文接口返回前不渲染任何一种工具栏，防止通用工作台先闪现。
const workbenchModeResolved = ref(Boolean(props.mergeViewId))
const isProofreadingWorkbench = ref(false)
const proofreadingContext = ref<ProofreadingBaselineResponse['proofreading_context']>(null)
const proofreadingDiffVisible = ref(getInitialProofreadingRevisionVisible())
const proofreadingExporting = ref(false)
const proofreadingExportProgress = ref(0)
const proofreadingExportStatus = ref<ProofreadingBatch['export_status']>('idle')
const showProofreadingExportMenu = ref(false)
const workflowExportReadiness = ref<ProofreadingExportReadiness | null>(null)
const workflowExportReadinessError = ref('')
const loadingWorkflowExportReadiness = ref(false)
type ProofreadingProvider = 'auto' | 'deepseek' | 'openrouter'
type ProofreadingRetryScope = 'all' | 'failed_only' | 'unreviewed'
const showProofreadingGenerateDialog = ref(false)
const proofreadingGenerating = ref(false)
const proofreadingGenerateError = ref('')
const proofreadingGenerationDraft = reactive<{
  provider: ProofreadingProvider
  model: string
  userInstructions: string
  retryScope: ProofreadingRetryScope
  termBaseIds: string[]
}>({
  provider: 'auto',
  model: '',
  userInstructions: '',
  retryScope: 'all',
  termBaseIds: [],
})
let proofreadingGenerationPollTimer: number | null = null
const mergeProofreadingScope = ref<'merge_view' | 'current_file'>('merge_view')
const mergeProofreadingContexts = ref<Record<string, ProofreadingBaselineResponse>>({})
const mergeProofreadingRuns = ref<MergeProofreadingRun[]>([])
const mergeProofreadingPreview = ref<MergeProofreadingPreview | null>(null)
const mergeExportReadiness = ref<MergeProofreadingPreview | null>(null)
const mergeProofreadingPreviewLoading = ref(false)
let mergeProofreadingRequest = 0
let mergeContextRequest = 0
let mergeRunRequest = 0
let mergeProofreadingDisposed = false
let mergeProofreadingTimer: number | null = null
const mergeProofreadingActive = computed(() => mergeProofreadingRuns.value.find(run => run.kind === 'proofreading' && ['queued', 'running', 'canceling'].includes(run.status)))
const mergeExportActive = computed(() => mergeProofreadingRuns.value.find(run => run.kind === 'export' && ['queued', 'running', 'canceling'].includes(run.status)))
const mergeProofreadingSelectedFile = computed(() => mergeProofreadingScope.value === 'current_file' ? activeWorkbenchFileId.value || undefined : undefined)
const hasWorkflowProofreading = computed(() => proofreadingContext.value?.batch_kind === 'workflow_segments'
  || Boolean(props.mergeViewId && segmentStore.mergeViewDetail?.workflow_steps?.some(step => step.step_type === 'proofread')))
const proofreadingPhaseLabel = computed(() => isDocumentPairProofreading.value
  ? (isAlignmentWorkbench.value ? '阶段 2/3 · 对齐' : '阶段 3/3 · 校对')
  : '阶段 2/2 · 校对（无需对齐）')
const hasProofreadingBaselines = computed(() => Object.keys(proofreadingBaselines.value).length > 0)
const proofreadingChangedCount = computed(() => segmentStore.segments.filter((segment) => {
  const original = proofreadingBaselines.value[segment.id]
  return original !== undefined && (segment.target_text || '') !== original
}).length)
const proofreadingCurrentPageCount = computed(() => segmentStore.segments.filter(
  (segment) => proofreadingBaselines.value[segment.id] !== undefined,
).length)
const proofreadingUnchangedCount = computed(() => Math.max(
  0,
  proofreadingCurrentPageCount.value - proofreadingChangedCount.value,
))
const proofreadingConfirmedCount = computed(() => segmentStore.segments.filter((segment) => segment.status === 'confirmed').length)
const proofreadingModelLabel = computed(() => {
  const context = proofreadingContext.value
  if (!context) return '尚未生成'
  if (context.actual_provider || context.actual_model) {
    return `${context.actual_provider || '默认提供方'} / ${context.actual_model || '默认模型'}`
  }
  if (context.provider === 'deepseek') return `DeepSeek / ${context.model || 'deepseek-chat'}`
  if (context.provider === 'openrouter') return `${providerLabel} / ${context.model || '默认模型'}`
  return `自动：优先 DeepSeek Chat，失败回退 ${providerLabel}`
})
const proofreadingExportButtonLabel = computed(() => {
  if (proofreadingExporting.value) {
    if (proofreadingExportProgress.value > 0 && proofreadingExportProgress.value < 100) {
      return `导出 ${Math.round(proofreadingExportProgress.value)}%`
    }
    return proofreadingExportStatus.value === 'completed' ? '下载中' : '生成中'
  }
  return proofreadingContext.value?.batch_kind === 'document_pair' ? '导出译文' : '导出校对版'
})
const canStartProofreadingGeneration = computed(() => props.mergeViewId
  ? !mergeProofreadingActive.value && (mergeProofreadingScope.value === 'merge_view' || Boolean(activeWorkbenchFileId.value))
  : (
  proofreadingContext.value?.can_generate !== false
  && ['ready', 'partial_failed', 'failed', 'canceled', 'completed'].includes(proofreadingContext.value?.batch_status || '')
))
const proofreadingGenerationDisabledReason = computed(() => {
  if (proofreadingGenerating.value) return '正在启动校对，请稍候。'
  if (props.mergeViewId) {
    if (mergeProofreadingActive.value) return '当前视图已有校对任务正在运行，请等待完成或取消后重试。'
    if (!canStartProofreadingGeneration.value) return '请先选择需要校对的文件。'
    return ''
  }
  const context = proofreadingContext.value
  if (!context) return '正在加载校对信息，请稍候。'
  if (['queued', 'running', 'canceling'].includes(context.batch_status || '')) {
    return context.batch_status === 'canceling'
      ? '正在取消校对，请等待取消完成后重试。'
      : '校对任务正在排队或运行，请等待完成或取消后重试。'
  }
  if (context.can_generate === false) {
    // 使用文件整体统计，避免把当前分页或筛选结果误判为全部已确认。
    if (activeFileSegmentTotal.value > 0 && confirmedSegmentCount.value === activeFileSegmentTotal.value) {
      return '全部句段已确认，自动校对会跳过已确认内容。如需再次校对，请先取消待校对句段的确认状态；现有译文会保留。'
    }
    return '当前没有可自动校对的句段。请检查句段是否已有译文、尚未确认、未受保护，并确认你有该阶段的编辑权限。'
  }
  if (!canStartProofreadingGeneration.value) return '当前任务尚未准备好校对，请先完成前序阶段。'
  return ''
})
const proofreadingGenerationButtonLabel = computed(() => {
  if (props.mergeViewId && mergeProofreadingActive.value) return 'LLM 校对中'
  const status = proofreadingContext.value?.batch_status || ''
  if (status === 'canceled') return '重新开始校对'
  if (status === 'partial_failed' || status === 'failed') return '重试 LLM 校对'
  if (status === 'queued' || status === 'running' || status === 'canceling') return 'LLM 校对中'
  return '开始 LLM 校对'
})

const proofreadingOpenRouterModelOptions = computed(() => proofreadingOpenRouterModels(proofreadingGenerationDraft.model))

function handleProofreadingProviderChange() {
  proofreadingGenerationDraft.model = proofreadingGenerationDraft.provider === 'deepseek'
    ? 'deepseek-chat'
    : proofreadingGenerationDraft.provider === 'openrouter'
      ? PROOFREADING_DEFAULT_OPENROUTER_MODEL
      : ''
}

function proofreadingProviderDescription(provider: ProofreadingProvider) {
  if (provider === 'deepseek') return '固定使用 DeepSeek Chat，不自动切换其他提供方。'
  if (provider === 'openrouter') return `通过 ${providerLabel} 使用指定模型。`
  return `自动模式优先 DeepSeek Chat；请求失败时回退到 ${providerLabel}。`
}

function openProofreadingGenerateDialog() {
  const context = proofreadingContext.value
  if (!canStartProofreadingGeneration.value) return
  if (props.mergeViewId) {
    proofreadingGenerationDraft.retryScope = 'unreviewed'
    proofreadingGenerationDraft.provider = 'openrouter'
    proofreadingGenerationDraft.model = PROOFREADING_DEFAULT_OPENROUTER_MODEL
    proofreadingGenerationDraft.userInstructions = context?.user_instructions || ''
    proofreadingGenerationDraft.termBaseIds = [...(context?.term_base_ids || [])]
    proofreadingGenerateError.value = ''
    showProofreadingGenerateDialog.value = true
    void refreshMergeProofreadingPreview()
    return
  }
  if (!context) return
  proofreadingGenerationDraft.provider = ['auto', 'deepseek', 'openrouter'].includes(context.provider)
    ? context.provider as ProofreadingProvider
    : 'auto'
  proofreadingGenerationDraft.model = context.model
    || (proofreadingGenerationDraft.provider === 'openrouter' ? PROOFREADING_DEFAULT_OPENROUTER_MODEL : '')
  proofreadingGenerationDraft.userInstructions = context.user_instructions || ''
  proofreadingGenerationDraft.retryScope = context.failed_segments > 0 ? 'failed_only' : 'all'
  proofreadingGenerationDraft.termBaseIds = [...(context.term_base_ids || [])]
  proofreadingGenerateError.value = ''
  showProofreadingGenerateDialog.value = true
}

function mergeProofreadingStatus(status: string) {
  return ({ queued: '排队中', dispatched: '等待执行', pending: '待处理', running: '进行中', canceling: '取消中',
    completed: '已完成', partial_failed: '部分完成', failed: '失败', skipped: '已跳过', canceled: '已取消' } as Record<string, string>)[status] || status
}
function mergeProofreadingPayload() {
  return {
    file_id: mergeProofreadingSelectedFile.value,
    provider: proofreadingGenerationDraft.provider,
    model: proofreadingGenerationDraft.model || undefined,
    user_instructions: proofreadingGenerationDraft.userInstructions.trim(),
    retry_scope: proofreadingGenerationDraft.retryScope,
    term_base_ids: [...proofreadingGenerationDraft.termBaseIds],
  }
}
async function refreshMergeProofreadingPreview() {
  const request = ++mergeProofreadingRequest
  mergeProofreadingPreview.value = null
  mergeProofreadingPreviewLoading.value = true
  try {
    const result = await previewMergeProofreading(props.mergeViewId!, mergeProofreadingPayload())
    if (request === mergeProofreadingRequest) mergeProofreadingPreview.value = result
  } catch (error) {
    if (request === mergeProofreadingRequest) proofreadingGenerateError.value = getErrorMessage(error, '校对范围预览失败')
  } finally {
    if (request === mergeProofreadingRequest) mergeProofreadingPreviewLoading.value = false
  }
}
function selectActiveMergeProofreadingContext() {
  if (!props.mergeViewId) return
  proofreadingContext.value = mergeProofreadingContexts.value[activeWorkbenchFileId.value || '']?.proofreading_context || null
}
async function loadMergeProofreadingContexts() {
  if (!props.mergeViewId) return
  const request = ++mergeContextRequest
  const fileIds = [...new Set(segmentStore.segments.map(segment => segment.file_record_id).filter(Boolean))]
  if (!fileIds.length) return
  try {
    const { data } = await http.get<{ files: Array<ProofreadingBaselineResponse & { file_record_id: string }> }>(
      `/merge-views/${props.mergeViewId}/proofreading/context`, { params: { file_ids: fileIds.join(',') } },
    )
    if (request !== mergeContextRequest) return
    // 当前页按文件整体替换，避免一个文件的响应清空其他文件的修订。
    const contexts: Record<string, ProofreadingBaselineResponse> = {}
    for (const file of data.files || []) contexts[file.file_record_id] = file
    mergeProofreadingContexts.value = contexts
    const items = Object.values(contexts).flatMap(context => context.items)
    proofreadingBaselines.value = Object.fromEntries(items.map(item => [item.segment_id, item.original_target_text]))
    proofreadingReviewedIds.value = new Set(items.filter(item => item.llm_reviewed).map(item => item.segment_id))
    proofreadingReviewItems.value = Object.fromEntries(items.filter(item => item.review_suggestion || item.review_category)
      .map(item => [item.segment_id, { reason: item.review_suggestion, category: item.review_category, confidence: item.review_confidence }]))
    selectActiveMergeProofreadingContext()
  } catch (error) { pageError.value = getErrorMessage(error, '合并视图校对结果加载失败') }
}
async function submitMergeProofreading() {
  if (!props.mergeViewId || proofreadingGenerating.value || mergeProofreadingPreviewLoading.value || !mergeProofreadingPreview.value?.pending) return
  proofreadingGenerating.value = true
  proofreadingGenerateError.value = ''
  try {
    if (!await syncPendingWorkbenchEdits()) throw new Error('当前编辑尚未保存，已取消生成。')
    const run = await startMergeProofreading(props.mergeViewId, mergeProofreadingPayload())
    mergeProofreadingRuns.value = [run, ...mergeProofreadingRuns.value.filter(value => value.kind !== 'proofreading')]
    showProofreadingGenerateDialog.value = false
    toast.success('校对任务已开始，将按文件顺序处理。')
    await pollMergeProofreadingRuns()
  } catch (error) { proofreadingGenerateError.value = getErrorMessage(error, '启动校对失败') }
  finally { proofreadingGenerating.value = false }
}
async function pollMergeProofreadingRuns() {
  if (!props.mergeViewId || mergeProofreadingDisposed) return
  const request = ++mergeRunRequest
  if (mergeProofreadingTimer !== null) window.clearTimeout(mergeProofreadingTimer)
  try {
    const previous = mergeProofreadingRuns.value.map(run => run.files.map(file => file.status).join(',')).join('|')
    const runs = await listMergeProofreadingRuns(props.mergeViewId)
    if (request !== mergeRunRequest || mergeProofreadingDisposed) return
    mergeProofreadingRuns.value = runs
    const next = runs.map(run => run.files.map(file => file.status).join(',')).join('|')
    if (previous !== next && previous) {
      if (segmentStore.dirtyCount === 0) await segmentStore.refreshCurrentSegmentPage()
      await loadMergeProofreadingContexts()
    }
    if (!runs.some(run => ['queued', 'running', 'canceling'].includes(run.status))) return
  } catch { /* 网络恢复后继续读取持久化任务，不重新提交校对。 */ }
  if (request === mergeRunRequest && !mergeProofreadingDisposed) mergeProofreadingTimer = window.setTimeout(() => void pollMergeProofreadingRuns(), 2000)
}
async function cancelMergeRun(run: MergeProofreadingRun) {
  try {
    await cancelMergeProofreadingRun(props.mergeViewId!, run.id)
    await pollMergeProofreadingRuns()
  } catch (error) { pageError.value = getErrorMessage(error, '取消任务失败，请重试') }
}
async function downloadMergeProofreadingRun(run: MergeProofreadingRun) {
  try {
    const response = await downloadMergeProofreadingExport(props.mergeViewId!, run.id)
    downloadBlob(response.data, resolveDownloadFilename(response.headers['content-disposition'], '校对文件.zip'))
  } catch (error) { pageError.value = getErrorMessage(error, '下载校对文件失败') }
}
async function exportMergeProofreading(format: ProofreadingExportFormat) {
  if (!props.mergeViewId || proofreadingExportBlocked.value) return
  proofreadingExporting.value = true
  showProofreadingExportMenu.value = false
  showExportMenu.value = false
  try {
    if (!await syncPendingWorkbenchEdits()) throw new Error('当前编辑尚未保存，已取消导出。')
    const readiness = await getMergeProofreadingExportReadiness(props.mergeViewId, mergeProofreadingSelectedFile.value)
    mergeExportReadiness.value = readiness
    if (!readiness.format_file_counts[format]) throw new Error('没有支持所选格式的文件。')
    let acknowledge = false
    if (readiness.has_warnings && format !== 'proofreading_audit_xlsx') {
      acknowledge = await confirm({ title: '部分文件仍有待处理内容', message: readiness.files.map(file =>
        `${file.filename}：${file.skipped_reason || `未确认 ${file.readiness?.unconfirmed || 0} 条，缺译 ${file.readiness?.missing_translation || 0} 条，失败 ${file.readiness?.llm_failed || 0} 条`}`
      ).join('；'), confirmText: '仍然导出', cancelText: '返回检查' })
      if (!acknowledge) return
    }
    const run = await startMergeProofreadingExport(props.mergeViewId, format, acknowledge, mergeProofreadingSelectedFile.value)
    mergeProofreadingRuns.value = [run, ...mergeProofreadingRuns.value.filter(value => value.kind !== 'export')]
    toast.success('已开始打包导出，完成后可在任务列表下载。')
    await pollMergeProofreadingRuns()
  } catch (error) { pageError.value = getErrorMessage(error, '批量导出失败') }
  finally { proofreadingExporting.value = false }
}

function clearProofreadingGenerationPollTimer() {
  if (proofreadingGenerationPollTimer !== null) {
    window.clearTimeout(proofreadingGenerationPollTimer)
    proofreadingGenerationPollTimer = null
  }
}

async function pollProofreadingGeneration(batchId: string) {
  clearProofreadingGenerationPollTimer()
  try {
    const batch = await getProofreadingBatch(batchId)
    if (proofreadingContext.value?.batch_id === batchId) {
      proofreadingContext.value.batch_status = batch.status
      proofreadingContext.value.batch_progress = batch.progress
      proofreadingContext.value.failed_segments = batch.failed_segments
      proofreadingContext.value.skipped_protected_segments = batch.skipped_protected_segments || 0
    }
    if (['queued', 'running', 'canceling'].includes(batch.status)) {
      proofreadingGenerationPollTimer = window.setTimeout(() => {
        void pollProofreadingGeneration(batchId)
      }, 2000)
      return
    }
    const fileRecordId = activeWorkbenchFileId.value || props.id
    if (fileRecordId) {
      await segmentStore.refreshCurrentSegmentPage()
      await loadProofreadingBaselines(fileRecordId)
    }
    if (batch.status === 'completed') {
      toast.success('LLM 校对已完成')
    } else if (batch.status === 'partial_failed') {
      toast.warn('LLM 校对已完成，但部分句段生成失败')
    } else if (batch.status === 'failed') {
      pageError.value = batch.error_message || 'LLM 校对失败，请调整设置后重试。'
    }
  } catch {
    // 轮询失败不打断当前编辑，稍后继续刷新批次状态。
    proofreadingGenerationPollTimer = window.setTimeout(() => {
      void pollProofreadingGeneration(batchId)
    }, 3000)
  }
}

async function submitProofreadingGeneration() {
  if (props.mergeViewId) return submitMergeProofreading()
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId || proofreadingGenerating.value) return
  proofreadingGenerating.value = true
  proofreadingGenerateError.value = ''
  try {
    if (!await saveNow()) {
      throw new Error('当前编辑尚未保存，已取消生成。')
    }
    await generateProofreadingBatch(batchId, {
      provider: proofreadingGenerationDraft.provider,
      model: proofreadingGenerationDraft.model || undefined,
      user_instructions: proofreadingGenerationDraft.userInstructions.trim(),
      retry_scope: proofreadingGenerationDraft.retryScope,
      term_base_ids: [...proofreadingGenerationDraft.termBaseIds],
    })
    if (proofreadingContext.value) {
      proofreadingContext.value.batch_status = 'queued'
      proofreadingContext.value.provider = proofreadingGenerationDraft.provider
      proofreadingContext.value.model = proofreadingGenerationDraft.model
      proofreadingContext.value.user_instructions = proofreadingGenerationDraft.userInstructions.trim()
      proofreadingContext.value.term_base_ids = [...proofreadingGenerationDraft.termBaseIds]
    }
    showProofreadingGenerateDialog.value = false
    toast.success('LLM 校对任务已开始')
    void pollProofreadingGeneration(batchId)
  } catch (error) {
    proofreadingGenerateError.value = getErrorMessage(error, '启动 LLM 校对失败。')
  } finally {
    proofreadingGenerating.value = false
  }
}

async function cancelCurrentProofreading() {
  if (props.mergeViewId && mergeProofreadingActive.value) {
    await cancelMergeRun(mergeProofreadingActive.value)
    return
  }
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId) return
  try {
    const batch = await cancelProofreadingBatch(batchId)
    if (proofreadingContext.value) proofreadingContext.value.batch_status = batch.status
    void pollProofreadingGeneration(batchId)
  } catch (error) {
    toast.error(getErrorMessage(error, '取消校对失败。'))
  }
}

function proofreadingOriginalTarget(segment: Segment) {
  const context = props.mergeViewId ? mergeProofreadingContexts.value[segment.file_record_id || '']?.proofreading_context : proofreadingContext.value
  if (hasWorkflowProofreading.value && segment.workflow_step_id !== context?.workflow_step_id) return null
  return proofreadingBaselines.value[segment.id] ?? null
}

function proofreadingCategoryLabel(category: string) {
  const labels: Record<string, string> = {
    accuracy: '准确性',
    consistency: '一致性',
    format: '格式',
    fluency: '流畅性',
    grammar: '语法',
    mistranslation: '误译',
    omission: '漏译',
    style: '表达',
    terminology: '术语',
    translation: '翻译完整性',
    untranslated: '未翻译',
    generation_error: '生成失败',
  }
  const normalizedCategory = category.trim().toLowerCase()
  return labels[normalizedCategory] || category || '修改建议'
}

function proofreadingSuggestionFor(segment: Segment): ProofreadingSuggestion {
  const reviewItem = proofreadingReviewItems.value[segment.id]
  if (reviewItem?.category === 'generation_error') {
    return {
      text: reviewItem.reason || '本条校对生成失败，请重试或进行人工审查。',
      label: '生成失败',
      tone: 'error',
    }
  }
  if (reviewItem) {
    return {
      text: reviewItem.reason || '译文已由模型调整，请结合原文进行人工复核。',
      label: proofreadingCategoryLabel(reviewItem.category),
      tone: 'changed',
    }
  }

  const originalTarget = proofreadingBaselines.value[segment.id]
  const batchStatus = (props.mergeViewId ? mergeProofreadingContexts.value[segment.file_record_id || '']?.proofreading_context : proofreadingContext.value)?.batch_status || ''
  if (hasWorkflowProofreading.value && !proofreadingReviewedIds.value.has(segment.id)) {
    return { text: '此句段尚未完成 LLM 校对，可由有权操作的校对人员启动。', label: '待校对', tone: 'pending' }
  }
  if (['ready', 'queued', 'running'].includes(batchStatus)) {
    return {
      text: batchStatus === 'ready' ? '尚未开始生成校对建议。' : '正在生成校对建议。',
      label: '等待校对',
      tone: 'pending',
    }
  }
  if (originalTarget !== undefined && (segment.target_text || '') !== originalTarget) {
    return {
      text: '当前译文已发生人工调整，请结合修订差异进行复核。',
      label: '人工调整',
      tone: 'changed',
    }
  }
  return {
    text: '模型校对后未发现需要修改的内容。',
    label: '无需修改',
    tone: 'unchanged',
  }
}

function toggleProofreadingRevisionVisible() {
  proofreadingDiffVisible.value = !proofreadingDiffVisible.value
  try {
    window.localStorage.setItem(
      PROOFREADING_REVISION_VISIBLE_STORAGE_KEY,
      proofreadingDiffVisible.value ? '1' : '0',
    )
  } catch {}
}

function syncProofreadingExportState(batch: ProofreadingBatch) {
  proofreadingExportStatus.value = batch.export_status
  proofreadingExportProgress.value = Number(batch.export_progress || 0)
}

async function downloadCompletedProofreadingExport(batch: ProofreadingBatch) {
  const response = await downloadProofreadingBatchExport(batch.id)
  const fallback = `${batch.filename.replace(/\.xlsx$/i, '')}_校对版.xlsx`
  downloadBlob(
    response.data,
    resolveDownloadFilename(response.headers['content-disposition'], fallback),
  )
}

async function exportProofreadingWorkbook() {
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId || proofreadingExporting.value) return

  proofreadingExporting.value = true
  proofreadingExportProgress.value = 0
  pageError.value = ''
  try {
    if (!await saveNow()) {
      throw new Error('当前编辑尚未保存，已取消导出。')
    }
    let batch = await getProofreadingBatch(batchId)
    syncProofreadingExportState(batch)

    if (batch.export_status !== 'completed' && !['queued', 'running'].includes(batch.export_status)) {
      try {
        await exportProofreadingBatch(batch.id)
      } catch (error) {
        if (!axios.isAxiosError(error) || error.response?.status !== 409) {
          throw error
        }
      }
      batch = await getProofreadingBatch(batch.id)
      syncProofreadingExportState(batch)
    }

    for (let attempt = 0; ['queued', 'running'].includes(batch.export_status) && attempt < 240; attempt += 1) {
      await new Promise<void>((resolve) => window.setTimeout(resolve, 1500))
      batch = await getProofreadingBatch(batch.id)
      syncProofreadingExportState(batch)
    }

    if (batch.export_status === 'failed') {
      throw new Error(batch.export_error_message || '生成校对版 Excel 失败。')
    }
    if (batch.export_status !== 'completed') {
      throw new Error('生成校对版 Excel 超时，请稍后重试。')
    }

    proofreadingExportProgress.value = 100
    await downloadCompletedProofreadingExport(batch)
    toast.success('校对版 Excel 已导出')
  } catch (error) {
    pageError.value = getErrorMessage(error, '导出校对版 Excel 失败。')
  } finally {
    proofreadingExporting.value = false
  }
}

const orderedWordExportChoice = {
  format: 'proofreading_docx_ordered' as const,
  name: '上下对照 Word',
  description: '按句段顺序导出原文与译文；校对阶段在译文中包含修改建议整句批注。',
}

const workflowProofreadingExportChoices = computed(() => ([
  {
    format: 'proofreading_audit_xlsx' as const,
    name: 'Excel 校对报告',
    description: '导出当前校对阶段的原文、校对前后译文、确认状态和修改理由。',
  },
  {
    format: 'proofreading_docx_revisions' as const,
    name: 'Word 校对修订版',
    description: '导出完整译文，包含修改建议批注和可接受或拒绝的校对修订；Word 来源保留排版，其他来源按句段排版。',
  },
]).map(choice => ({
  ...choice,
  name: props.mergeViewId ? `${choice.name}（${mergeExportReadiness.value?.format_file_counts[choice.format] || 0} 个文件）` : choice.name,
  disabledReason: props.mergeViewId
    ? mergeExportReadiness.value?.format_file_counts[choice.format] ? '' : workflowExportReadinessError.value || '当前范围没有支持此格式的文件。'
    : workflowExportReadiness.value?.available_formats.includes(choice.format)
    ? ''
    : workflowExportReadiness.value?.unavailable_formats?.[choice.format]
      || workflowExportReadinessError.value
      || (loadingWorkflowExportReadiness.value ? '正在检查导出条件…' : '当前批次不支持此格式。'),
})))

async function loadWorkflowExportReadiness() {
  if (props.mergeViewId) {
    loadingWorkflowExportReadiness.value = true
    workflowExportReadinessError.value = ''
    try {
      mergeExportReadiness.value = await getMergeProofreadingExportReadiness(props.mergeViewId, mergeProofreadingSelectedFile.value)
    } catch (error) {
      mergeExportReadiness.value = null
      workflowExportReadinessError.value = getErrorMessage(error, '导出条件检查失败')
    } finally { loadingWorkflowExportReadiness.value = false }
    return
  }
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId) return
  workflowExportReadiness.value = null
  workflowExportReadinessError.value = ''
  loadingWorkflowExportReadiness.value = true
  try {
    const readiness = await getProofreadingExportReadiness(batchId)
    if (proofreadingContext.value?.batch_id === batchId) workflowExportReadiness.value = readiness
  } catch (error) {
    workflowExportReadinessError.value = getErrorMessage(error, '无法获取导出条件，请重新打开菜单。')
  } finally {
    loadingWorkflowExportReadiness.value = false
  }
}

async function toggleWorkflowProofreadingExportMenu() {
  if (proofreadingExportBlocked.value) return
  showExportMenu.value = false
  showProofreadingExportMenu.value = !showProofreadingExportMenu.value
  if (showProofreadingExportMenu.value) await loadWorkflowExportReadiness()
}

const proofreadingExportChoices = computed<Array<{
  format: ProofreadingExportFormat
  name: string
  description: string
}>>(() => hasWorkflowProofreading.value ? workflowProofreadingExportChoices.value : proofreadingContext.value?.pair_format === 'xlsx' ? [
  orderedWordExportChoice,
  {
    format: 'proofreading_audit_xlsx',
    name: proofreadingContext.value?.workflow_stage === 'proofreading' ? 'Excel 校对报告' : 'Excel 对照表',
    description: '保留原文和译文位置；校对阶段包含修改后的译文与理由。',
  },
  ...(proofreadingContext.value?.workflow_stage === 'proofreading' ? [{
    format: 'proofreading_xlsx_target' as const,
    name: '目标原格式 Excel',
    description: '以译文副本为底稿，只回写修改的文字，保留合并、公式和图片。',
  }] : []),
] : (
  proofreadingContext.value?.batch_kind === 'document_pair'
    ? proofreadingContext.value?.workflow_stage === 'proofreading'
      ? [
          ...(proofreadingContext.value?.target_revision_export_available ? [{
            format: 'proofreading_docx_target_revisions' as const,
            name: '目标原格式（含修订）',
            description: '以导入的译文 DOCX 为母版，保留排版，包含真实修订及修改建议整句批注。',
          }] : []),
          {
            format: 'proofreading_docx_layout',
            name: '源格式双语 Word',
            description: '沿用原文排版，导出原文与校对后译文，并在译文中包含修改建议整句批注。',
          },
          orderedWordExportChoice,
          {
            format: 'proofreading_audit_xlsx',
            name: '一一对照表',
            description: '原文与译文逐条对照的 Excel 表格。',
          },
        ]
      : [
          orderedWordExportChoice,
          {
            format: 'proofreading_audit_xlsx',
            name: 'Excel 对照表',
            description: '原文与原始译文逐条对照，不生成校对后译文。',
          },
        ]
    : [
        orderedWordExportChoice,
        {
          format: 'proofreading_xlsx_original',
          name: '校对版 Excel',
          description: '保留工作簿、工作表和原始行序，导出经校对修改后的译文。',
        },
      ]
))

async function exportProofreadingWithFormat(format: ProofreadingExportFormat) {
  if (props.mergeViewId) return exportMergeProofreading(format)
  const batchId = proofreadingContext.value?.batch_id
  if (proofreadingExportBlocked.value || !batchId) return
  showProofreadingExportMenu.value = false
  showExportMenu.value = false
  proofreadingExporting.value = true
  proofreadingExportProgress.value = 0
  pageError.value = ''
  try {
    if (!await saveNow()) {
      throw new Error('当前编辑尚未保存，已取消导出。')
    }
    const readiness = await getProofreadingExportReadiness(batchId)
    if (!readiness.available_formats.includes(format)) {
      throw new Error(readiness.unavailable_formats?.[format] || (format === 'proofreading_docx_target_revisions'
        ? '该批次未保存目标 DOCX 原件，无法导出目标原格式修订版。请重新导入双文档。'
        : '当前批次不支持所选导出格式。'))
    }
    let acknowledgeWarnings = false
    if (readiness.has_warnings && format !== 'proofreading_audit_xlsx') {
      acknowledgeWarnings = await confirm({
        title: isAlignmentWorkbench.value ? '对齐结果仍有待处理内容' : '校对版仍有待处理内容',
        message: [
          `总计 ${readiness.total} 条，未确认 ${readiness.unconfirmed} 条。`,
          `缺译 ${readiness.missing_translation} 条，增译 ${readiness.translation_only} 条，`,
          `其中未校对增译 ${readiness.translation_only_unreviewed} 条，LLM 失败 ${readiness.llm_failed} 条。`,
          '仍然导出时，空白译文会明确标记；有删除修订的内容接受修订后为空。',
        ].join(''),
        confirmText: '仍然导出',
        cancelText: '返回检查',
      })
      if (!acknowledgeWarnings) return
    }
    let task = await createProofreadingExportTask(batchId, format, acknowledgeWarnings)
    proofreadingExportStatus.value = task.status
    proofreadingExportProgress.value = Number(task.progress || 0)
    for (let attempt = 0; ['queued', 'running'].includes(task.status) && attempt < 240; attempt += 1) {
      await new Promise<void>((resolve) => window.setTimeout(resolve, 1500))
      task = await getProofreadingExportTask(task.task_id)
      proofreadingExportStatus.value = task.status
      proofreadingExportProgress.value = Number(task.progress || 0)
    }
    if (task.status === 'failed') throw new Error(task.error || task.message || '导出失败。')
    if (task.status !== 'completed') throw new Error('导出超时，请稍后重试。')
    const response = await downloadProofreadingExportTask(task.task_id)
    const filename = resolveDownloadFilename(
      response.headers['content-disposition'],
      task.filename || '双语校对版',
    )
    downloadBlob(response.data, filename)
    const successMessage = format === 'proofreading_docx_revisions'
      ? '已导出 Word 校对修订版'
      : format === 'proofreading_docx_target_revisions'
      ? '已导出目标原格式 Word（含修订）'
      : format === 'proofreading_docx_layout'
      ? filename.includes('顺序优先') || filename.endsWith('_上下对照.docx')
        ? '原排版校验未通过，已自动导出上下对照 Word'
        : '已导出双语 Word（保留源排版）'
      : format === 'proofreading_docx_ordered'
        ? '已导出上下对照 Word'
        : format === 'proofreading_audit_xlsx'
          ? hasWorkflowProofreading.value ? '已导出 Excel 校对报告' : '已导出原文译文对齐表'
          : '已导出校对版 Excel（保留原工作簿）'
    toast.success(successMessage)
  } catch (error) {
    pageError.value = getErrorMessage(error, '导出校对版失败。')
  } finally {
    proofreadingExporting.value = false
  }
}

async function loadProofreadingBaselines(fileRecordId: string) {
  if (props.mergeViewId) {
    clearProofreadingGenerationPollTimer()
    return loadMergeProofreadingContexts()
  }
  proofreadingBaselines.value = {}
  proofreadingReviewItems.value = {}
  isProofreadingWorkbench.value = false
  proofreadingContext.value = null
  segmentStore.setLiveSpellingEnabled(true)
  try {
    await http.post(`/file-records/${fileRecordId}/workflow/proofreading/prepare`)
    const { data } = await http.get<ProofreadingBaselineResponse>(`/file-records/${fileRecordId}/proofreading-baselines`)
    isProofreadingWorkbench.value = data.is_proofreading
    segmentStore.setLiveSpellingEnabled(!data.is_proofreading)
    proofreadingContext.value = data.proofreading_context
    proofreadingBaselines.value = Object.fromEntries(
      data.items.map((item) => [item.segment_id, item.original_target_text]),
    )
    proofreadingReviewedIds.value = new Set(data.items.filter((item) => item.llm_reviewed).map((item) => item.segment_id))
    proofreadingReviewItems.value = Object.fromEntries(
      data.items
        .filter((item) => item.review_suggestion || item.review_category)
        .map((item) => [item.segment_id, {
          reason: item.review_suggestion,
          category: item.review_category,
          confidence: item.review_confidence,
        }]),
    )
    if (data.proofreading_context && ['queued', 'running', 'canceling'].includes(data.proofreading_context.batch_status)) {
      clearProofreadingGenerationPollTimer()
      proofreadingGenerationPollTimer = window.setTimeout(() => void pollProofreadingGeneration(data.proofreading_context!.batch_id), 2000)
    }
    if (data.is_proofreading) {
      activeBottomTool.value = null
      setSegmentDisplayScope(
        getInitialProofreadingHideUnchanged() ? 'proofreading_changed' : 'all',
      )
    } else if (segmentDisplayScope.value === 'proofreading_changed') {
      setSegmentDisplayScope('all')
    }
  } catch {
    segmentStore.setLiveSpellingEnabled(true)
    if (segmentDisplayScope.value === 'proofreading_changed') {
      setSegmentDisplayScope('all')
    }
    // 请求失败时保留普通工作台，避免影响原有编辑能力。
  } finally {
    workbenchModeResolved.value = true
  }
}

// 其他窗口推进阶段时，句段增量同步也要刷新校对入口与比较基线。
watch(
  () => segmentStore.segments.map((segment) => `${segment.id}:${segment.workflow_step_id || ''}`),
  (next, previous) => {
    if (!workbenchModeResolved.value || workflowTransitionLoading.value) return
    const previousSteps = new Map(previous.map((value) => value.split(':') as [string, string]))
    if (next.some((value) => {
      const [id, step] = value.split(':')
      return id && previousSteps.has(id) && previousSteps.get(id) !== step
    })) {
      const fileId = activeWorkbenchFileId.value || props.id
      if (fileId) void loadProofreadingBaselines(fileId)
    }
  },
)

const bottomPanelRef = ref<HTMLElement | null>(null)
const bottomDrawerRef = ref<HTMLElement | null>(null)
const sidecarRef = ref<HTMLElement | null>(null)
const sidecarWidth = ref<number | null>(null)
const bottomDrawerHeight = ref<number | null>(null)
const isResizing = ref(false)
const isBottomDrawerResizing = ref(false)
const viewportHeight = ref(window.innerHeight)
let stopBottomDrawerResize: (() => void) | null = null
let segmentEditorResizeObserver: ResizeObserver | null = null
let segmentEditorScrollbarFrame: number | null = null

const sidecarWidthStyle = computed(() => {
  if (sidecarWidth.value === null) return {}
  return { width: `${sidecarWidth.value}px` }
})

const bottomDrawerMaxHeight = computed(() =>
  Math.max(BOTTOM_DRAWER_MIN_HEIGHT, viewportHeight.value - BOTTOM_DRAWER_TOP_GUTTER),
)

const bottomDrawerHeightStyle = computed(() => {
  if (bottomDrawerHeight.value === null) return {}
  const height = `${bottomDrawerHeight.value}px`
  return {
    '--workbench-bottom-panel-height': height,
    '--workbench-visible-bottom-panel-height': height,
  }
})

const bottomDrawerResizeValue = computed(() =>
  bottomDrawerHeight.value ?? resolveDefaultBottomDrawerHeight(),
)

function startResize(event: MouseEvent) {
  event.preventDefault()
  isResizing.value = true
  const startX = event.clientX
  const startWidth = sidecarRef.value?.offsetWidth || 400

  function onMouseMove(e: MouseEvent) {
    const delta = startX - e.clientX
    const newWidth = Math.max(200, Math.min(startWidth + delta, window.innerWidth * 0.75))
    sidecarWidth.value = newWidth
  }

  function onMouseUp() {
    isResizing.value = false
    document.removeEventListener('mousemove', onMouseMove)
    document.removeEventListener('mouseup', onMouseUp)
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
  }

  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
  document.addEventListener('mousemove', onMouseMove)
  document.addEventListener('mouseup', onMouseUp)
}

function resolveDefaultBottomDrawerHeight() {
  const compactTool = (
    activeBottomTool.value === 'qa-result'
    || activeBottomTool.value === 'number-check'
    || activeBottomTool.value === 'history'
  )
  const splitPreviewTool = activeBottomTool.value === 'split-preview'
  const minHeight = compactTool
    ? (props.standalone ? 180 : 170)
    : splitPreviewTool
      ? (props.standalone ? 300 : 280)
      : (props.standalone ? 260 : 240)
  const maxHeight = compactTool
    ? (props.standalone ? 340 : 320)
    : splitPreviewTool
      ? (props.standalone ? 520 : 480)
      : (props.standalone ? 460 : 420)
  const preferredRatio = compactTool ? 0.26 : splitPreviewTool ? 0.38 : 0.34
  const preferredHeight = Math.round(viewportHeight.value * preferredRatio)
  return clampBottomDrawerHeight(Math.min(Math.max(preferredHeight, minHeight), maxHeight))
}

function clampBottomDrawerHeight(height: number) {
  return Math.round(Math.min(Math.max(height, BOTTOM_DRAWER_MIN_HEIGHT), bottomDrawerMaxHeight.value))
}

function setBottomDrawerHeight(height: number) {
  bottomDrawerHeight.value = clampBottomDrawerHeight(height)
}

function startBottomDrawerResize(event: PointerEvent) {
  if (!isBottomDrawerResizable.value) {
    return
  }

  event.preventDefault()
  stopBottomDrawerResize?.()
  isBottomDrawerResizing.value = true

  const startY = event.clientY
  const startHeight = bottomDrawerRef.value?.offsetHeight ?? bottomDrawerResizeValue.value
  const previousCursor = document.body.style.cursor
  const previousUserSelect = document.body.style.userSelect

  function onPointerMove(pointerEvent: PointerEvent) {
    const deltaY = startY - pointerEvent.clientY
    setBottomDrawerHeight(startHeight + deltaY)
  }

  function stopResize() {
    isBottomDrawerResizing.value = false
    document.removeEventListener('pointermove', onPointerMove)
    document.removeEventListener('pointerup', stopResize)
    document.removeEventListener('pointercancel', stopResize)
    document.body.style.cursor = previousCursor
    document.body.style.userSelect = previousUserSelect
    stopBottomDrawerResize = null
  }

  document.body.style.cursor = 'ns-resize'
  document.body.style.userSelect = 'none'
  document.addEventListener('pointermove', onPointerMove)
  document.addEventListener('pointerup', stopResize)
  document.addEventListener('pointercancel', stopResize)
  stopBottomDrawerResize = stopResize
}

function handleBottomDrawerResizeKeydown(event: KeyboardEvent) {
  const currentHeight = bottomDrawerRef.value?.offsetHeight ?? bottomDrawerResizeValue.value
  const step = event.shiftKey ? BOTTOM_DRAWER_KEYBOARD_LARGE_STEP : BOTTOM_DRAWER_KEYBOARD_STEP
  let nextHeight: number | null = null

  if (event.key === 'ArrowUp') {
    nextHeight = currentHeight + step
  } else if (event.key === 'ArrowDown') {
    nextHeight = currentHeight - step
  } else if (event.key === 'PageUp') {
    nextHeight = currentHeight + BOTTOM_DRAWER_KEYBOARD_LARGE_STEP
  } else if (event.key === 'PageDown') {
    nextHeight = currentHeight - BOTTOM_DRAWER_KEYBOARD_LARGE_STEP
  } else if (event.key === 'Home') {
    nextHeight = BOTTOM_DRAWER_MIN_HEIGHT
  } else if (event.key === 'End') {
    nextHeight = bottomDrawerMaxHeight.value
  }

  if (nextHeight === null) {
    return
  }

  event.preventDefault()
  setBottomDrawerHeight(nextHeight)
}

const pageError = ref('')
const llmScope = ref<LLMTranslateScope>('current_segment')
const verifyOfficialNames = ref(false)
const llmTranslationScenario = ref<LLMTranslationScenario>('standard')
const llmMergeTarget = ref<LLMMergeTarget>('current_file')
const llmProvider = ref<LLMProvider>('deepseek')
const llmModel = ref('')
const itemHeight = ref(resolveItemHeight())
const segmentEditorFontScale = ref(getInitialSegmentEditorFontScale())
const activeSideTool = ref<SideToolKey | null>(null)
const activeBottomTool = ref<BottomToolKey | null>(null)
const openingBottomTool = ref<BottomDrawerToolKey | null>(null)
const referenceMatchResult = ref<import('../types/api').ReferenceMatchResult | null>(null)
const previewPanelRendering = ref(false)
const bottomDrawerPanelHeightStyle = computed(() => {
  if (!activeBottomTool.value) {
    return {}
  }
  const height = `${bottomDrawerResizeValue.value}px`
  return {
    '--workbench-bottom-panel-height': height,
    '--workbench-visible-bottom-panel-height': height,
  }
})
const showImportDialog = ref(false)
const showIssueDialog = ref(false)
const importDialogInitialTab = ref<ResourceImportTab>('tm')
const showWorkbenchSettings = ref(false)
const activeWorkbenchSettingsTab = ref<WorkbenchSettingsTab>('preferences')
const showSaveToTMDialog = ref(false)
const workbenchRibbonCollapsed = ref(getInitialWorkbenchRibbonCollapsed())
const isWorkbenchFullscreen = ref(false)
const openConfirmMenu = ref(false)
const confirmationActionLoading = ref(false)
const confirmJumpActionLoading = ref(false)
const confirmationRangeStart = ref('')
const confirmationRangeEnd = ref('')
const manualSaving = ref(false)
const openRevisionMenu = ref<RevisionMenuKind | null>(null)
const revisionTraceVisible = ref(getInitialRevisionTraceVisible())
const revisionActionLoading = ref(false)
const showRevisionSettingsDialog = ref(false)
const revisionSettingsSaving = ref(false)
const segmentSearchOpen = ref(false)
const segmentScreeningPopoverOpen = ref(false)
const sourceEditing = ref(false)
const sourceSearchInputRef = ref<HTMLInputElement | null>(null)
const targetSearchInputRef = ref<HTMLInputElement | null>(null)
const guidelinesEditorRef = ref<HTMLTextAreaElement | null>(null)
const segmentDisplayScope = ref<SegmentDisplayScope>('all')
const proofreadingHideUnchanged = computed(() => segmentDisplayScope.value === 'proofreading_changed')
const activeProofreadingAlignmentScope = ref<ProofreadingAlignmentScope | null>(null)
const proofreadingAlignmentNavigationIndex = ref(0)
const proofreadingAlignmentNavigationTotal = ref(0)
const proofreadingAlignmentNavigationLoading = ref(false)
const proofreadingAlignmentPositionLabel = computed(() => {
  const scope = activeProofreadingAlignmentScope.value
  if (!scope) return ''
  const label = scope === 'proofreading_translation_only' ? '增译' : '漏译'
  const total = proofreadingAlignmentNavigationTotal.value
  return total > 0 ? `${label} ${proofreadingAlignmentNavigationIndex.value}/${total}` : `${label} 0 条`
})
const sourceSearchQuery = ref('')
const targetSearchQuery = ref('')
const sourceExcludeQuery = ref('')
const targetExcludeQuery = ref('')
const replaceSearchText = ref('')
const searchFuzzyEnabled = ref(false)
const searchCaseSensitive = ref(false)
const advancedSearchOpen = ref(false)
const segmentScreeningDisplayRange = ref('my_tasks')
const segmentScreeningNumberInput = ref('1')
const segmentScreeningStatusFilters = ref<string[]>([])
const segmentScreeningMatchFilters = ref<string[]>([])
const segmentScreeningSourceContentFilters = ref<string[]>([])
const segmentScreeningFlagFilters = ref<string[]>([])
const segmentScreeningWorkflowStepIds = ref<string[]>([])
const searchLoadingAllSegments = ref(false)
const segmentSearchReturnTarget = ref<SegmentSearchReturnTarget | null>(null)
const retainedEmptyTargetSentenceIds = ref<Set<string>>(new Set())
const tmCollections = ref<TMCollection[]>([])
const loadingTMCollections = ref(false)
const savingToTM = ref(false)
const saveToTMScope = ref<SaveToTMScope>('translated')
const saveToTMTargetMode = ref<SaveToTMTargetMode>('new')
const saveToTMCollectionId = ref('')
const saveToTMNewCollectionName = ref('')
const termQAReport = ref<WorkbenchQAResult | null>(null)
const loadingTermQAReport = ref(false)
let termQAReportLoadRequestId = 0
let termQAReportRefreshTimers: number[] = []
const TERM_QA_REPORT_REFRESH_DELAYS_MS = [800, 3000] as const
const generatingTermQAReport = ref(false)
const downloadingTermQAReport = ref(false)
const locatingTermQAReportItemId = ref<string | null>(null)
const activeTermQAReportItemId = ref<string | null>(null)
const termQAReportTableWrapRef = ref<HTMLElement | null>(null)
const updatingTermQAIgnore = ref(false)
const applyingTermQAFixes = ref(false)
const termQAFixBusyItemId = ref<string | null>(null)
const qaReviewCandidates = ref<QASafeReviewCandidate[]>([])
const qaManualItems = ref<QASafeManualItem[]>([])
const selectedQAReviewCandidateIds = ref<Set<string>>(new Set())
const showQAReviewDialog = ref(false)
const applyingQAReviewCandidates = ref(false)
const selectedTermQAItemIds = ref<Set<string>>(new Set())
const termQAReportPage = ref(1)
type TermQAReportFilter = 'active' | 'ignored' | 'all'
const termQAReportFilter = ref<TermQAReportFilter>('active')

type NumberCheckFilter = 'all' | 'program' | 'ai' | 'source' | 'modified' | 'ignored'
const numberCheckReport = ref<NumberCheckReport | null>(null)
const loadingNumberCheck = ref(false)
const generatingNumberCheck = ref(false)
const recheckingNumberCheck = ref(false)
const numberCheckAiEnabled = ref(true)
const numberCheckFilter = ref<NumberCheckFilter>('all')
const numberCheckFileId = ref('all')
const numberCheckVisibleLimit = ref(100)
const numberCheckAiScope = ref<'program_only' | 'all'>('program_only')
const numberCheckModel = ref<string>('')
const numberCheckShowAiReason = ref(false)
const showNumberCheckSettings = ref(false)
const selectedNumberCheckItemIds = ref<Set<string>>(new Set())
const numberCheckItemBusyId = ref<string | null>(null)
const numberCheckBulkBusy = ref(false)
const locatingNumberCheckItemId = ref<string | null>(null)

type StyleTagCheckFilter = 'all' | 'open' | 'applied' | 'rejected' | 'failed'
const styleTagCheckReport = ref<StyleTagCheckReport | null>(null)
const loadingStyleTagCheck = ref(false)
const generatingStyleTagCheck = ref(false)
const recheckingStyleTagCheck = ref(false)
const styleTagCheckFilter = ref<StyleTagCheckFilter>('all')
const styleTagCheckFileId = ref('all')
const styleTagCheckVisibleLimit = ref(100)
const styleTagCheckModel = ref<string>('')
const showStyleTagCheckSettings = ref(false)
const selectedStyleTagCheckItemIds = ref<Set<string>>(new Set())
const styleTagCheckItemBusyId = ref<string | null>(null)
const styleTagCheckBulkBusy = ref(false)
const locatingStyleTagCheckItemId = ref<string | null>(null)

interface NumberCheckProgress {
  stage: 'program' | 'ai' | 'done'
  programCurrent: number
  programTotal: number
  programDone: boolean
  programIssueCount: number
  aiCurrent: number
  aiTotal: number
}
const numberCheckProgress = ref<NumberCheckProgress | null>(null)
const showQualityQAAdjustDialog = ref(false)
const qualityQASettings = ref<QualityQASettingsResponse | null>(null)
const loadingQualityQASettings = ref(false)
const savingQualityQASettings = ref(false)
const qualityQASettingsError = ref('')
const showWorkflowTransitionDialog = ref(false)
const workflowTransitionDirection = ref<WorkflowTransitionDirection>('forward')
const workflowTransitionLoading = ref(false)
const workflowTransitionPreviewLoading = ref(false)
const workflowTransitionMatchedCount = ref<number | null>(null)
const workflowTransitionScope = ref<'merge_view' | 'current_file'>('merge_view')
interface WorkflowTransitionFileResult {
  file_record_id: string
  filename: string
  matched_count: number
  updated_count: number
  skipped_reason: string | null
}
const workflowTransitionFiles = ref<WorkflowTransitionFileResult[]>([])
const workflowTransitionResult = ref<string>('')
let workflowTransitionPreviewRequest = 0
const workflowTransitionEndpoint = computed(() => {
  if (isMergeWorkbench.value && workflowTransitionScope.value === 'merge_view') {
    return `/merge-views/${props.mergeViewId}/workflow/transition`
  }
  const fileId = isMergeWorkbench.value ? activeMergeViewFile.value?.id : segmentStore.fileRecord?.id
  return fileId ? `/file-records/${fileId}/workflow/transition` : ''
})
const workflowTransitionSegmentTotal = computed(() => (
  isMergeWorkbench.value && workflowTransitionScope.value === 'current_file'
    ? activeMergeViewFile.value?.total_segments || 0
    : segmentStore.totalSegmentCount
))
const workflowTransitionForm = reactive({
  all_segments: true,
  range_start: 1,
  range_end: 1,
  from_step_id: '',
  source_status: 'all' as 'all' | 'confirmed' | 'unconfirmed',
  source_statuses: ['none', 'exact', 'fuzzy', 'confirmed'] as WorkflowSourceStatus[],
  target_step_id: '',
  target_status: 'unconfirmed' as 'confirmed' | 'unconfirmed',
})

// 富文本编辑相关
const richTextEditor = useRichTextEditor()
const showCaseMenu = ref(false)
const showClearFormatMenu = ref(false)
const showSpecialCharMenu = ref(false)
const recentSpecialChars = ref<string[]>([])
const RECENT_CHARS_STORAGE_KEY = 'workbench.recentSpecialChars'

// 初始化最近使用的特殊字符
function loadRecentSpecialChars() {
  try {
    const saved = window.localStorage.getItem(RECENT_CHARS_STORAGE_KEY)
    if (saved) {
      recentSpecialChars.value = JSON.parse(saved)
    }
  } catch {}
}
loadRecentSpecialChars()

// 特殊字符列表（按行排列）
const specialCharacters = [
  ['&', '"', '@', '\\', '·', '^', '†', '‡', '°', '※'],
  ['#', '№', '°', 'ª', '%', '‰', '‱', '+', '–', '×'],
  ['÷', '=', '±', '≤', '≥', '≠', '~', '¶', '\'', '"'],
  ['"', '§', '~', '_', '|', '¡', '©', '®', '℠', '™'],
  ['™', '¤', '£', '$', '¥', '₩', '₫', 'ı', '€', '₭'],
  ['₱', '₫', '₹', '₺', '≠', '♪', '₽', '₿', 'ß'],
]

// 创建一个响应式的格式状态副本，确保传递给子组件时保持响应性
const pendingFormatsForEditor = computed(() => ({
  bold: richTextEditor.activeFormats.bold,
  italic: richTextEditor.activeFormats.italic,
  underline: richTextEditor.activeFormats.underline,
  strikethrough: richTextEditor.activeFormats.strikethrough,
  subscript: richTextEditor.activeFormats.subscript,
  superscript: richTextEditor.activeFormats.superscript,
  _overrideActive: richTextEditor.formatOverrideActive.value,
}))

const TERM_ENTRY_PAGE_SIZE = 100
const termBases = ref<TermBase[]>([])
const termEntries = ref<TermEntryRecord[]>([])
const termEntriesTotal = ref(0)
const loadingMoreTermEntries = ref(false)
const hasMoreTermEntries = computed(() => termEntries.value.length < termEntriesTotal.value)
const selectedTermBaseId = ref('')
const loadingTermBases = ref(false)
const loadingTermEntries = ref(false)
const resourceSearchQuery = ref('')
const resourceSearchMode = ref<ResourceSearchMode>('exact')
const resourceSearchLoading = ref(false)
const resourceSearchMessage = ref('请输入关键词，搜索当前文件绑定的记忆库和术语库。')
const resourceSearchItems = ref<ResourceSearchItem[]>([])
const resourceSearchTotal = ref(0)
const resourceSearchTMTotal = ref(0)
const resourceSearchTermTotal = ref(0)
let resourceSearchRequestId = 0
const addingTerm = ref(false)
const showAddTermPanel = ref(false)
const addTermSourceText = ref('')
const addTermTargetText = ref('')
const addTermTargetBaseId = ref('')
const addTermFormError = ref('')
const termsMessage = ref(t('workbench.terms.defaultMessage'))
const onlineTermEntries = ref<OnlineTermResult[]>([])
const addedOnlineTermKeys = ref<string[]>([])
const onlineTermsLoading = ref(false)
const onlineTermsError = ref('')
const canWriteSelectedTermBase = computed(() => Boolean(
  selectedTermBaseId.value
  && (
    authStore.isBusinessManager
    || activeWorkbenchFileContext.value?.term_base_write_ids?.includes(selectedTermBaseId.value)
  ),
))

// 参考文件匹配结果

let searchLoadRequestId = 0
let suppressSegmentFilterWatch = false
let ignoreNextPaginationPageReset = false
let pendingSegmentSearchReturnPage: number | null = null

const segmentPageSizes = [100, 200, 500]

const llmModelSelectOptions = computed(() => [
  { id: '', name: t('workbench.aiModelDefault') },
  ...llmModelOptions.filter((option) => (
    llmProvider.value === 'auto' || option.provider === llmProvider.value
  )),
])

const llmMergeTargetOptions = computed(() => [
  { value: 'current_file' as const, label: '当前文件' },
  { value: 'merge_view' as const, label: '整个视图' },
])

const workbenchLLMScopeOptions = computed(() => (
  llmScopeOptions.map((option) => {
    if (!segmentStore.mergeViewId || option.value === 'current_segment') {
      return option
    }
    return {
      ...option,
      description: `${option.description} 合并视图中可选择处理当前文件或整个视图。`,
    }
  })
))

watch(llmScope, (scope) => {
  if (scope === 'current_segment') {
    llmMergeTarget.value = 'current_file'
  }
})

const confirmShortcutDescription = computed(() => (
  preferencesStore.confirmJumpMode === 'next_segment'
    ? t('workbench.shortcutItems.confirmNextSegment')
    : t('workbench.shortcutItems.confirmNextUnconfirmed')
))

const segmentEditorFontPercent = computed(() => Math.round(segmentEditorFontScale.value * 100))
const canDecreaseSegmentEditorFont = computed(() => segmentEditorFontScale.value > SEGMENT_EDITOR_FONT_SCALE_MIN)
const canIncreaseSegmentEditorFont = computed(() => segmentEditorFontScale.value < SEGMENT_EDITOR_FONT_SCALE_MAX)
const segmentEditorItemHeight = computed(() => Math.round(itemHeight.value * segmentEditorFontScale.value))
const segmentEditorFontStyle = computed(() => ({
  '--segment-editor-font-scale': String(segmentEditorFontScale.value),
  '--segment-editor-source-font-size': `${Math.round(13 * segmentEditorFontScale.value * 10) / 10}px`,
  '--segment-editor-target-font-size': `${Math.round(15 * segmentEditorFontScale.value * 10) / 10}px`,
  '--segment-editor-source-line-height': segmentEditorFontScale.value >= 1.25 ? '1.5' : '1.45',
  '--segment-editor-target-line-height': segmentEditorFontScale.value >= 1.25 ? '1.5' : '1.58',
}))

const workbenchShortcutItems = computed<WorkbenchShortcutItem[]>(() => [
  { keys: 'Ctrl / Cmd + X', label: t('workbench.shortcutItems.cut') },
  { keys: 'Ctrl / Cmd + C', label: t('workbench.shortcutItems.copy') },
  { keys: 'Ctrl / Cmd + V', label: t('workbench.shortcutItems.paste') },
  { keys: 'Ctrl / Cmd + Z', label: t('workbench.shortcutItems.undo') },
  { keys: 'Ctrl / Cmd + Y', label: t('workbench.shortcutItems.redo') },
  { keys: 'Ctrl / Cmd + S', label: t('workbench.shortcutItems.save') },
  { keys: 'Enter', label: confirmShortcutDescription.value },
  { keys: 'Ctrl / Cmd + Enter', label: t('workbench.shortcutItems.newline') },
  { keys: 'Ctrl / Cmd + ↑ / ↓', label: t('workbench.shortcutItems.move') },
  { keys: 'Tab', label: t('workbench.shortcutItems.toggleSourceTarget') },
  { keys: 'Alt + F', label: t('workbench.shortcutItems.findReplace') },
  { keys: 'Alt + ↑ / ↓', label: t('workbench.shortcutItems.searchResult') },
  { keys: 'Alt + P / Ctrl + Shift + T', label: t('workbench.shortcutItems.runAi') },
  { keys: 'Alt + G', label: t('workbench.shortcutItems.guidelines') },
  { keys: 'Alt + K', label: t('workbench.shortcutItems.resourceSearch') },
  { keys: 'Alt + T', label: t('workbench.shortcutItems.addTerm') },
  { keys: 'Alt + N', label: t('workbench.shortcutItems.addComment') },
  { keys: 'Alt + C', label: t('workbench.shortcutItems.copySource') },
  { keys: 'Alt + Delete', label: t('workbench.shortcutItems.clearTarget') },
  { keys: 'Alt + M', label: t('workbench.shortcutItems.mergeSegment') },
  { keys: 'Alt + S', label: t('workbench.shortcutItems.splitSegment') },
  { keys: 'Alt + E', label: t('workbench.shortcutItems.acceptRevision') },
  { keys: 'Alt + R', label: t('workbench.shortcutItems.rejectRevision') },
  { keys: 'Alt + Shift + T', label: t('workbench.shortcutItems.autoTagging') },
  { keys: 'Alt + Shift + S', label: t('workbench.shortcutItems.webSearch') },
  { keys: 'Alt + Shift + Z', label: t('workbench.shortcutItems.cancelConfirmation') },
  { keys: 'Alt + Shift + D', label: t('workbench.shortcutItems.addToDictionary') },
  { keys: 'Ctrl / Cmd + 1...5', label: t('workbench.shortcutItems.applyMatchResult') },
  { keys: 'Esc', label: t('workbench.shortcutItems.closePanel') },
  { keys: '?', label: t('workbench.shortcutItems.help') },
])

function openWorkbenchSettings(tab: WorkbenchSettingsTab = 'preferences') {
  activeWorkbenchSettingsTab.value = tab
  showWorkbenchSettings.value = true
}

function closeWorkbenchSettings() {
  showWorkbenchSettings.value = false
}

function toggleWorkbenchSettings(tab: WorkbenchSettingsTab = 'preferences') {
  if (showWorkbenchSettings.value && activeWorkbenchSettingsTab.value === tab) {
    closeWorkbenchSettings()
    return
  }
  openWorkbenchSettings(tab)
}

function setWorkbenchConfirmJumpMode(mode: WorkbenchConfirmJumpMode) {
  preferencesStore.setConfirmJumpMode(mode)
}

function setSegmentEditorFontScale(value: number) {
  const nextScale = clampSegmentEditorFontScale(value)
  segmentEditorFontScale.value = nextScale
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(SEGMENT_EDITOR_FONT_SCALE_STORAGE_KEY, String(nextScale))
  }
  void nextTick(() => {
    observeSegmentEditorResults()
    scheduleSegmentEditorScrollbarGutterUpdate()
  })
}

function decreaseSegmentEditorFontScale() {
  setSegmentEditorFontScale(segmentEditorFontScale.value - SEGMENT_EDITOR_FONT_SCALE_STEP)
}

function increaseSegmentEditorFontScale() {
  setSegmentEditorFontScale(segmentEditorFontScale.value + SEGMENT_EDITOR_FONT_SCALE_STEP)
}

function resetSegmentEditorFontScale() {
  setSegmentEditorFontScale(SEGMENT_EDITOR_FONT_SCALE_DEFAULT)
}

watch(llmModel, (modelId) => {
  const selectedModel = llmModelOptions.find((option) => option.id === modelId)
  if (selectedModel) {
    llmProvider.value = selectedModel.provider
  }
})

watch(llmProvider, (provider) => {
  if (!llmModel.value || provider === 'auto') {
    return
  }
  const selectedModel = llmModelOptions.find((option) => option.id === llmModel.value)
  if (selectedModel && selectedModel.provider !== provider) {
    llmModel.value = ''
  }
})

function getCommentWindowQuery(): CommentWindowQuery | null {
  if (!segmentStore.segments.length) {
    return null
  }
  return {
    page: segmentStore.currentPage,
    pageSize: segmentStore.pageSize,
    scope: segmentDisplayScope.value,
    sourceQuery: sourceSearchQuery.value,
    targetQuery: targetSearchQuery.value,
    sourceExclude: sourceExcludeQuery.value,
    targetExclude: targetExcludeQuery.value,
    searchFuzzy: searchFuzzyEnabled.value,
    caseSensitive: searchCaseSensitive.value,
    statusFilters: [...segmentScreeningStatusFilters.value, ...segmentScreeningFlagFilters.value],
    matchFilters: [...segmentScreeningMatchFilters.value],
    sourceContentFilters: [...segmentScreeningSourceContentFilters.value],
    workflowStepIds: [...segmentScreeningWorkflowStepIds.value],
  }
}

function getSegmentWindowQuery(page = segmentStore.currentPage, pageSize = segmentStore.pageSize, includeStats = true) {
  return {
    page,
    pageSize,
    scope: segmentDisplayScope.value,
    sourceQuery: sourceSearchQuery.value,
    targetQuery: targetSearchQuery.value,
    sourceExclude: sourceExcludeQuery.value,
    targetExclude: targetExcludeQuery.value,
    searchFuzzy: searchFuzzyEnabled.value,
    caseSensitive: searchCaseSensitive.value,
    statusFilters: [...segmentScreeningStatusFilters.value, ...segmentScreeningFlagFilters.value],
    matchFilters: [...segmentScreeningMatchFilters.value],
    sourceContentFilters: [...segmentScreeningSourceContentFilters.value],
    workflowStepIds: [...segmentScreeningWorkflowStepIds.value],
    includeStats,
  }
}

// 导出相关状态
const showGuidelinesPanel = ref(false)
const workbenchGuidelines = ref('')
const guidelineTemplates = ref<GuidelineTemplateSummary[]>([])
const selectedGuidelineTemplateId = ref('')
const loadingGuidelineTemplates = ref(false)
const importingGuidelineTemplate = ref(false)
const guidelineTemplateInputRef = ref<HTMLInputElement | null>(null)

const showExportMenu = ref(false)
const exportOptions = ref<FileExportOption[]>([])
const loadingExportOptions = ref(false)
const exporting = ref(false)
const exportProgress = ref(0)
const exportMessage = ref('')
let exportPollTimer: number | null = null
const groupedExportOptions = computed(() => groupExportOptions(exportOptions.value))
type WordExportMode = 'standard' | 'revision'

// 导出样式设置（DOCX 文字样式 / PPTX 版式优化）
const EXPORT_STYLE_SETTINGS_STORAGE_KEY = 'workbench.exportStyleSettings'
const showExportStyleDialog = ref(false)

function createEmptyExportStyleSettings(): ExportStyleSettings {
  return { enabled: false, defaults: {}, styles: {}, hyphenation: {}, pptx: createDefaultPptxLayoutSettings() }
}

function loadExportStyleSettings(): ExportStyleSettings {
  try {
    const raw = localStorage.getItem(EXPORT_STYLE_SETTINGS_STORAGE_KEY)
    if (!raw) {
      return createEmptyExportStyleSettings()
    }
    const parsed = JSON.parse(raw)
    return {
      enabled: Boolean(parsed?.enabled),
      defaults: parsed?.defaults && typeof parsed.defaults === 'object' ? parsed.defaults : {},
      styles: parsed?.styles && typeof parsed.styles === 'object' ? parsed.styles : {},
      hyphenation: parsed?.hyphenation && typeof parsed.hyphenation === 'object' ? parsed.hyphenation : {},
      pptx: normalizePptxLayoutSettings(parsed?.pptx),
    }
  } catch {
    return createEmptyExportStyleSettings()
  }
}

const exportStyleSettings = ref<ExportStyleSettings>(loadExportStyleSettings())

function openExportStyleSettings() {
  showExportMenu.value = false
  showExportStyleDialog.value = true
}

function saveExportStyleSettings(payload: ExportStyleSettings) {
  exportStyleSettings.value = payload
  try {
    localStorage.setItem(EXPORT_STYLE_SETTINGS_STORAGE_KEY, JSON.stringify(payload))
  } catch {
    // 忽略本地存储写入失败（如隐私模式），仅在本次会话内生效
  }
  showExportStyleDialog.value = false
  toast.success(t('workbench.exportStyleSettings.saved'))
}

// 导出格式映射（用于原格式导出按钮显示）
const exportFormatMap: Record<string, { format: string; label: string; note?: string }> = {
  '.rar': { format: 'zip', label: 'ZIP', note: 'RAR 将转换为 ZIP' },
  '.pdf': { format: 'docx', label: 'DOCX', note: 'PDF 将转换为 DOCX' },
}

const exportInfo = computed(() => {
  const filename = segmentStore.fileRecord?.filename || ''
  const ext = filename.substring(filename.lastIndexOf('.')).toLowerCase()

  if (exportFormatMap[ext]) {
    return exportFormatMap[ext]
  }

  // 默认导出原格式
  const format = ext.replace('.', '').toUpperCase() || 'DOCX'
  return { format: ext.replace('.', ''), label: format }
})

// 是否为 Office 格式（Office 格式只支持原格式导出）
const isOfficeFormat = computed(() => {
  const filename = segmentStore.fileRecord?.filename || ''
  const ext = filename.substring(filename.lastIndexOf('.')).toLowerCase()
  return ['.doc', '.docx', '.xlsx', '.pptx', '.pdf'].includes(ext)
})

const isWordFormat = computed(() => {
  const filename = segmentStore.fileRecord?.filename || ''
  const ext = filename.substring(filename.lastIndexOf('.')).toLowerCase()
  return ['.doc', '.docx'].includes(ext)
})

function isWordTargetExportOption(option: FileExportOption) {
  return option.id === 'original' && isWordFormat.value
}

function getWorkbenchExportOptionName(option: FileExportOption, mode: WordExportMode = 'standard') {
  if (!isWordTargetExportOption(option)) {
    return option.name
  }
  return mode === 'revision'
    ? t('workbench.exportModes.revisionName')
    : t('workbench.exportModes.standardName')
}

function getWorkbenchExportOptionDescription(option: FileExportOption, mode: WordExportMode = 'standard') {
  if (!isWordTargetExportOption(option)) {
    return option.description
  }
  if (mode === 'revision' && segmentStore.pendingRevisionCount === 0) {
    return t('workbench.exportModes.revisionUnavailable')
  }
  return mode === 'revision'
    ? t('workbench.exportModes.revisionDescription')
    : t('workbench.exportModes.standardDescription')
}

function resolveItemHeight() {
  const stableGrid = Boolean(props.standalone)
  if (stableGrid && window.innerWidth > 1180) {
    return 52
  }
  if (window.innerWidth <= 720) {
    return 276
  }
  if (window.innerWidth <= 1180) {
    return 168
  }
  return 124
}

function handleResize() {
  viewportHeight.value = window.innerHeight
  itemHeight.value = resolveItemHeight()
  scheduleSegmentEditorScrollbarGutterUpdate()
  if (bottomDrawerHeight.value !== null) {
    setBottomDrawerHeight(bottomDrawerHeight.value)
  }
}

function updateSegmentEditorScrollbarGutter() {
  const results = segmentEditorResultsRef.value
    ?? document.querySelector<HTMLElement>('.workbench-page .segment-editor-results')
  if (!results) return

  const scrollContainer = results.querySelector<HTMLElement>('.segment-editor-list-stage > .virtual-list')
  let gutter = 0
  if (scrollContainer) {
    const style = window.getComputedStyle(scrollContainer)
    const paddingInlineStart = Number.parseFloat(style.paddingInlineStart) || 0
    const paddingInlineEnd = Number.parseFloat(style.paddingInlineEnd) || 0
    gutter = Math.max(
      0,
      scrollContainer.offsetWidth - scrollContainer.clientWidth + paddingInlineStart + paddingInlineEnd,
    )
  }
  results.style.setProperty('--segment-editor-scrollbar-gutter', `${gutter}px`)
}

function scheduleSegmentEditorScrollbarGutterUpdate() {
  if (segmentEditorScrollbarFrame !== null) {
    window.cancelAnimationFrame(segmentEditorScrollbarFrame)
  }
  segmentEditorScrollbarFrame = window.requestAnimationFrame(() => {
    segmentEditorScrollbarFrame = null
    updateSegmentEditorScrollbarGutter()
  })
}

function observeSegmentEditorResults() {
  segmentEditorResizeObserver?.disconnect()
  const results = segmentEditorResultsRef.value
    ?? document.querySelector<HTMLElement>('.workbench-page .segment-editor-results')
  if (!results || typeof ResizeObserver === 'undefined') return

  segmentEditorResizeObserver = new ResizeObserver(scheduleSegmentEditorScrollbarGutterUpdate)
  segmentEditorResizeObserver.observe(results)

  const scrollContainer = results.querySelector<HTMLElement>('.segment-editor-list-stage > .virtual-list')
  if (scrollContainer) {
    segmentEditorResizeObserver.observe(scrollContainer)
  }
}

function getErrorMessage(error: unknown, fallback: string) {
  return getApiErrorMessage(error, fallback)
}

function normalizeTextForSaveToTM(value: string | null | undefined) {
  return (value || '').trim()
}

function isEmptyTargetForWorkbench(value: string | null | undefined) {
  return value === null || value === undefined || value === ''
}

function buildDefaultSaveToTMCollectionName() {
  const filename = segmentStore.fileRecord?.filename?.trim() || t('workbench.currentTask')
  const baseName = filename.replace(/\.[^./\\]+$/, '').trim() || filename
  return t('workbench.saveToTMDefaultCollectionName', { name: baseName })
}

function selectDefaultSaveToTMCollection() {
  const boundCollectionId = taskTMCollectionId.value
  if (boundCollectionId && tmCollections.value.some((collection) => collection.id === boundCollectionId)) {
    saveToTMCollectionId.value = boundCollectionId
    return
  }
  saveToTMCollectionId.value = orderedSaveToTMCollections.value[0]?.id || ''
}

function buildSaveToTMEntries(scope: SaveToTMScope) {
  const entries: Array<{
    source_text: string
    target_text: string
    source_language: string | null
    target_language: string | null
  }> = []

  for (const segment of segmentStore.segments) {
    const sourceText = normalizeTextForSaveToTM(segment.source_text)
    const targetText = normalizeTextForSaveToTM(segment.target_text)
    const inScope = scope === 'confirmed'
      ? segment.status === 'confirmed'
      : Boolean(targetText)

    if (!inScope || !sourceText || !targetText) {
      continue
    }

    entries.push({
      source_text: sourceText,
      target_text: targetText,
      source_language: segmentStore.fileRecord?.source_language ?? null,
      target_language: segmentStore.fileRecord?.target_language ?? null,
    })
  }

  return entries
}

async function createSaveToTMCollection(name: string) {
  const baseName = name.trim() || buildDefaultSaveToTMCollectionName()
  const sourceLanguage = segmentStore.fileRecord?.source_language
  const targetLanguage = segmentStore.fileRecord?.target_language

  for (let index = 1; index <= 30; index += 1) {
    const candidateName = index === 1 ? baseName : `${baseName} (${index})`
    try {
      const { data } = await http.post<TMCollection>('/translation-memory/collections', {
        name: candidateName,
        description: segmentStore.fileRecord?.filename
          ? `由任务「${segmentStore.fileRecord.filename}」保存生成`
          : '',
        source_language: sourceLanguage,
        target_language: targetLanguage,
      })
      return data
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 409) {
        continue
      }
      throw error
    }
  }

  throw new Error(t('workbench.errors.saveToTMCollectionCreateConflict'))
}

async function saveToTMThroughBatchFallback(payload: SaveToTMPayload): Promise<SaveToTMResult> {
  const entries = buildSaveToTMEntries(payload.scope)
  let collectionId = payload.collection_id || ''
  let collectionName = ''
  let createdCollection = false

  if (payload.collection_mode === 'new') {
    if (entries.length === 0) {
      return {
        created_count: 0,
        updated_count: 0,
        skipped_count: segmentStore.segments.length,
        total_segments: segmentStore.segments.length,
        collection_id: null,
        collection_name: null,
        created_collection: false,
      }
    }

    const collection = await createSaveToTMCollection(payload.collection_name || buildDefaultSaveToTMCollectionName())
    collectionId = collection.id
    collectionName = collection.name
    createdCollection = true
  } else {
    const collection = tmCollections.value.find((item) => item.id === collectionId)
    collectionName = collection?.name || ''
  }

  const { data } = await http.post<{ created: number; updated: number; skipped: number }>('/translation-memory/entries/batch', {
    collection_id: collectionId,
    source_language: segmentStore.fileRecord?.source_language ?? null,
    target_language: segmentStore.fileRecord?.target_language ?? null,
    entries,
  })

  const skippedByScope = Math.max(segmentStore.segments.length - entries.length, 0)
  return {
    created_count: data.created,
    updated_count: data.updated,
    skipped_count: skippedByScope + data.skipped,
    total_segments: segmentStore.segments.length,
    collection_id: collectionId,
    collection_name: collectionName,
    created_collection: createdCollection,
  }
}

const hasProjectReturnContext = computed(() => (
  route.query.from === 'project' && typeof route.query.pid === 'string'
))

const isStandaloneWorkbench = computed(() => Boolean(props.standalone))

const projectReturnId = computed(() => (
  typeof route.query.pid === 'string' ? route.query.pid : ''
))

const projectReturnParent = computed(() => (
  route.query.parent === 'tasks' ? 'tasks' : ''
))

function createWorkbenchStatusStats(): SegmentStatusStats {
  return {
    total: 0,
    project_sync: 0,
    exact: 0,
    fuzzy: 0,
    none: 0,
    confirmed: 0,
    empty_target: 0,
  }
}

const loadedSegmentStatusStats = computed<SegmentStatusStats>(() => {
  const stats = createWorkbenchStatusStats()
  stats.total = segmentStore.segments.length
  for (const segment of segmentStore.segments) {
    const matchStatus = resolveWorkbenchMatchStatus(segment)
    stats[matchStatus] += 1
    if (segment.status === 'confirmed') {
      stats.confirmed += 1
    }
    if (
      isEmptyTargetForWorkbench(segment.target_text)
      || retainedEmptyTargetSentenceIds.value.has(segment.sentence_id)
    ) {
      stats.empty_target += 1
    }
  }
  return stats
})

const statusSummaryCounters = computed(() => (
  segmentStore.loadedSegmentCount >= segmentStore.matchedSegmentCount
    ? loadedSegmentStatusStats.value
    : segmentStore.segmentStatusStats
))

const statusSummary = computed(() => {
  const counters = statusSummaryCounters.value
  const pendingConfirmationCount = Math.max(
    0,
    counters.total - counters.confirmed - counters.empty_target,
  )

  return [
    {
      key: 'project_sync',
      label: t('workbench.statusSummary.projectSync'),
      value: counters.project_sync,
      tone: 'project-sync',
      scope: 'project_sync_only' as const,
      description: '项目同步：由同一项目内相同原文句段自动同步生成的译文。',
    },
    {
      key: 'exact',
      label: t('workbench.statusSummary.exact'),
      value: counters.exact,
      tone: 'exact',
      scope: 'exact_only' as const,
      description: '精确匹配：原文与记忆库条目完全一致的句段。',
    },
    {
      key: 'fuzzy',
      label: t('workbench.statusSummary.fuzzy'),
      value: counters.fuzzy,
      tone: 'fuzzy',
      scope: 'fuzzy_only' as const,
      description: '模糊匹配：原文与记忆库条目相近，但仍需要人工确认的句段。',
    },
    {
      key: 'none',
      label: t('workbench.statusSummary.none'),
      value: counters.none,
      tone: 'none',
      scope: 'none_only' as const,
      description: '无匹配：没有从记忆库找到可用匹配的句段。',
    },
    {
      key: 'pending_confirmation',
      label: '待确认译文',
      value: pendingConfirmationCount,
      tone: 'pending-confirmation',
      scope: 'pending_confirmation' as const,
      description: '待确认译文：内容已经自动保存，但尚未经过人工确认。',
    },
    {
      key: 'confirmed',
      label: '已确认译文',
      value: counters.confirmed,
      tone: 'confirmed',
      scope: 'confirmed_only' as const,
      description: '已确认译文：表示已经人工确认的译文，后续批处理默认会跳过。',
    },
    {
      key: 'empty_target',
      label: '空译文',
      value: counters.empty_target,
      tone: 'empty',
      scope: 'empty_target' as const,
      description: '空译文：当前译文为空的句段。',
    },
  ]
})

const currentLanguagePair = computed(() => (
  formatLanguagePair(
    segmentStore.fileRecord?.source_language ?? null,
    segmentStore.fileRecord?.target_language ?? null,
  )
))

const activeMergeViewFile = computed(() => {
  const activeFileId = segmentStore.activeFileRecordId
  if (!activeFileId) {
    return null
  }
  return segmentStore.mergeViewDetail?.files.find((file) => file.id === activeFileId) ?? null
})

const activeFileStatusStats = computed(() => {
  if (!segmentStore.mergeViewId && !props.mergeViewId) {
    return segmentStore.segmentStatusStats
  }
  return activeMergeViewFile.value?.status_stats ?? {
    total: 0,
    project_sync: 0,
    exact: 0,
    fuzzy: 0,
    none: 0,
    confirmed: 0,
    empty_target: 0,
  }
})

const activeFileSegmentTotal = computed(() => (
  (segmentStore.mergeViewId || props.mergeViewId)
    ? (activeMergeViewFile.value?.total_segments ?? 0)
    : segmentStore.totalSegmentCount
))

const confirmableSegmentCount = computed(() => Math.max(
  0,
  activeFileSegmentTotal.value - activeFileStatusStats.value.confirmed,
))
const confirmedSegmentCount = computed(() => activeFileStatusStats.value.confirmed)
const mergeViewWritableFiles = computed(() => (
  (segmentStore.mergeViewDetail?.files ?? []).filter((file) => file.can_write !== false)
))
const mergeViewConfirmableSegmentCount = computed(() => Math.max(
  0,
  mergeViewWritableFiles.value.reduce(
    (sum, file) => sum + Math.max(0, file.total_segments - Number(file.status_stats?.confirmed || 0)),
    0,
  ),
))
const mergeViewConfirmedSegmentCount = computed(() => (
  mergeViewWritableFiles.value.reduce(
    (sum, file) => sum + Number(file.status_stats?.confirmed || 0),
    0,
  )
))

const activeWorkbenchFileId = computed(() => {
  if (segmentStore.mergeViewId || props.mergeViewId) {
    return segmentStore.activeFileRecordId || null
  }
  return segmentStore.fileRecord?.id || props.id || null
})

const activeWorkbenchFileContext = computed(() => {
  if (segmentStore.mergeViewId || props.mergeViewId) {
    return activeMergeViewFile.value
  }
  return segmentStore.fileRecord
})

const workbenchFooterProgressContext = computed(() => {
  const total = activeFileSegmentTotal.value
  const confirmed = activeFileStatusStats.value.confirmed
  const liveProgress = calculateProgressPercent(confirmed, total)
  const activeStepId = activeSegment.value?.workflow_step_id || null

  if (isMergeWorkbench.value) {
    const file = activeMergeViewFile.value
    if (!file) {
      return null
    }
    const workflowProgress = (file.workflow_progress || []) as WorkflowProgress[]
    const currentStep = workflowProgress.find((item) => item.id === activeStepId) ?? null
    return {
      progress: workflowProgress.length
        ? calculateOverallWorkflowProgress(workflowProgress, liveProgress)
        : liveProgress,
      status: file.status,
      workflowProgress,
      currentStepId: currentStep?.id ?? null,
      label: currentStep ? `${currentStep.name}阶段` : '当前阶段',
      completedSegments: currentStep?.completed_segments ?? confirmed,
      totalSegments: currentStep?.total_segments ?? total,
    }
  }

  const record = segmentStore.fileRecord
  if (!record) {
    return null
  }
  const workflowProgress = record.workflow_progress || []
  const currentStep = workflowProgress.find((item) => item.id === activeStepId) ?? null
  return {
    progress: workflowProgress.length
      ? calculateOverallWorkflowProgress(workflowProgress, liveProgress)
      : liveProgress,
    status: record.status,
    workflowProgress,
    currentStepId: currentStep?.id ?? null,
    label: currentStep ? `${currentStep.name}阶段` : '确认进度',
    completedSegments: currentStep?.completed_segments ?? confirmed,
    totalSegments: currentStep?.total_segments ?? total,
  }
})

const activeWorkbenchProjectId = computed(() => (
  segmentStore.fileRecord?.project_id
  || segmentStore.mergeViewDetail?.project_id
  || projectReturnId.value
  || null
))

const activeWorkbenchLanguagePair = computed(() => {
  if (activeMergeViewFile.value) {
    return formatLanguagePair(
      activeMergeViewFile.value.source_language,
      activeMergeViewFile.value.target_language,
    )
  }
  return currentLanguagePair.value
})

function formatMergeLanguagePairSummary(pair: { source_language: string | null; target_language: string | null; file_count: number }) {
  return `${formatLanguagePair(pair.source_language, pair.target_language)} ${pair.file_count} 个文件`
}

const mergeLanguagePairText = computed(() => {
  const detail = segmentStore.mergeViewDetail
  const pairs = detail?.language_pairs || []
  if (!pairs.length) {
    return '未设置语言对'
  }
  const summary = pairs.map(formatMergeLanguagePairSummary).join('；')
  return detail?.is_mixed_language_pair ? `混合语言对：${summary}` : summary
})

const activeMergeFileContextText = computed(() => {
  if (!segmentStore.mergeViewId) {
    return ''
  }
  const file = activeMergeViewFile.value
  if (!file) {
    return '请先选中一个句段以确定当前文件'
  }
  return `当前文件：${file.filename} · ${activeWorkbenchLanguagePair.value}`
})

const activeMergeFileContextTitle = computed(() => {
  if (!segmentStore.mergeViewId) {
    return ''
  }
  return `${activeMergeFileContextText.value}。合并视图中的 AI、TM 和术语资源操作都会按当前文件隔离执行。`
})

function formatWorkbenchStatusTime(value: string | null | undefined) {
  if (!value) {
    return ''
  }

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }

  return date
    .toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour12: false,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })
    .replace(/\//g, '-')
}

const activeTermQAReportItems = computed(() => termQAReport.value?.items.filter((item) => !item.ignored) ?? [])

const ignoredTermQAReportItems = computed(() => termQAReport.value?.items.filter((item) => item.ignored) ?? [])

const selectedTermQAReportItems = computed(() => (
  termQAReport.value?.items.filter((item) => selectedTermQAItemIds.value.has(item.id)) ?? []
))

const selectedActiveTermQAReportItems = computed(() => (
  selectedTermQAReportItems.value.filter((item) => !item.ignored)
))

const termQASafeProcessTargets = computed(() => (
  selectedActiveTermQAReportItems.value.length > 0
    ? selectedActiveTermQAReportItems.value
    : activeTermQAReportItems.value
))

const selectedQAReviewCandidates = computed(() => (
  qaReviewCandidates.value.filter((candidate) => (
    selectedQAReviewCandidateIds.value.has(candidate.candidate_id)
  ))
))

const selectableQAReviewCandidateCount = computed(() => (
  qaReviewCandidates.value.filter((candidate) => !candidate.apply_error).length
))

const allActiveTermQAItemsSelected = computed(() => (
  activeTermQAReportItems.value.length > 0
  && activeTermQAReportItems.value.every((item) => selectedTermQAItemIds.value.has(item.id))
))

const termQAReportPageSize = QA_RESULT_PAGE_SIZE
const filteredTermQAReportItems = computed(() => {
  const items = termQAReport.value?.items || []
  switch (termQAReportFilter.value) {
    case 'ignored':
      return items.filter((item) => item.ignored)
    case 'all':
      return items
    default:
      return items.filter((item) => !item.ignored)
  }
})
const termQAReportTotalPages = computed(() => (
  Math.max(1, Math.ceil(filteredTermQAReportItems.value.length / termQAReportPageSize))
))
const visibleTermQAReportItems = computed(() => {
  const startIndex = (termQAReportPage.value - 1) * termQAReportPageSize
  return filteredTermQAReportItems.value.slice(startIndex, startIndex + termQAReportPageSize)
})
const termQAReportPageRangeText = computed(() => {
  const total = filteredTermQAReportItems.value.length
  if (total === 0) {
    return '0 / 0'
  }
  const start = (termQAReportPage.value - 1) * termQAReportPageSize + 1
  const end = Math.min(start + termQAReportPageSize - 1, total)
  return `${start}-${end} / ${total}`
})

const termQAReportEmptyText = computed(() => {
  if (!termQAReport.value || termQAReport.value.items.length === 0) {
    return '未发现已开启规则的 QA 问题。'
  }
  if (termQAReportFilter.value === 'ignored') {
    return '暂无已忽略的 QA 问题。'
  }
  if (termQAReportFilter.value === 'all') {
    return '暂无 QA 问题。'
  }
  return '当前没有待处理的 QA 问题。'
})

const termQAReportCreatedAtText = computed(() => (
  formatWorkbenchStatusTime(termQAReport.value?.created_at)
))

const termQAReportMetaText = computed(() => {
  const report = termQAReport.value
  if (!report) {
    return ''
  }
  return [
    `共 ${report.issue_count} 条`,
    `检查 ${report.checked_segments} 句段`,
    termQAReportCreatedAtText.value,
  ].filter(Boolean).join(' · ')
})

const termQAReportSubtitle = computed(() => {
  if (isMergeWorkbench.value) {
    const detail = segmentStore.mergeViewDetail
    if (!detail) {
      return '合并视图'
    }
    return `${detail.name} · ${detail.total_files} 个文件`
  }
  return segmentStore.fileRecord?.filename || ''
})

function getTermQAFileName(item: WorkbenchQAResultItem) {
  return (
    segmentStore.mergeViewDetail?.files.find((file) => file.id === item.file_record_id)?.filename
    || item.file_name
    || '未知文件'
  )
}

function formatTermQASegmentNumber(sentenceId: string) {
  const match = sentenceId.match(/\d+$/)
  if (!match) {
    return sentenceId
  }
  return String(Number.parseInt(match[0], 10))
}

function formatCheckSegmentNumber(displayIndex: number | null | undefined, sentenceId: string) {
  return typeof displayIndex === 'number' && Number.isFinite(displayIndex) && displayIndex >= 0
    ? String(displayIndex + 1)
    : formatTermQASegmentNumber(sentenceId)
}

const qualityQARules = [
  { key: 'target_without_tag', label: '译文无标记', defaultEnabled: true },
  { key: 'target_tag_missing', label: '译文标记丢失', defaultEnabled: true },
  { key: 'unmatched_closing_tag', label: '结束标记无匹配的开始标记', defaultEnabled: true },
  { key: 'unmatched_opening_tag', label: '开始标记无匹配的结束标记', defaultEnabled: true },
  { key: 'target_placeholder_missing', label: '译文占位符标记丢失', defaultEnabled: true },
  { key: 'spelling_grammar', label: '译文有拼写或语法错误（查看支持的语种）', defaultEnabled: true },
  { key: 'term_inconsistency', label: '术语不一致', defaultEnabled: true },
  { key: 'paired_punctuation_missing', label: '成对标点符号丢失', defaultEnabled: false },
  { key: 'ending_punctuation_mismatch', label: '原文和译文的结束标点不同', defaultEnabled: false },
  { key: 'repeated_punctuation', label: '重复标点', defaultEnabled: false },
  { key: 'extra_space_after_punctuation', label: '标点符号后有多余空格', defaultEnabled: false },
  { key: 'missing_space_after_punctuation', label: '标点符号后遗漏空格', defaultEnabled: false },
  { key: 'punctuation_leading_extra_space', label: '标点符号前有多余空格', defaultEnabled: false },
  { key: 'punctuation_leading_missing_space', label: '标点符号前遗漏空格', defaultEnabled: false },
  { key: 'multiple_spaces', label: '多个空格', defaultEnabled: false },
  { key: 'segment_trailing_extra_space', label: '句段结束后有多余空格', defaultEnabled: false },
  { key: 'source_target_initial_case_mismatch', label: '原文和译文首字母大小写不一致', defaultEnabled: false },
  { key: 'target_word_multiple_upper_initials', label: '译文一个单词中有多个大写首字母', defaultEnabled: false },
  { key: 'source_target_same_word_case_mismatch', label: '原文和译文的同一单词首字母有不同的大小写', defaultEnabled: false },
  { key: 'consecutive_duplicate_words', label: '连续重复单词', defaultEnabled: false },
  { key: 'source_target_identical', label: '原文和译文相同', defaultEnabled: false },
  { key: 'target_word_count_exceeds_source', label: '译文字数超过原文字数的 50%', defaultEnabled: false },
  { key: 'target_word_count_below_source', label: '译文字数少于原文字数的 50%', defaultEnabled: false },
  { key: 'source_target_word_count_gap_too_large', label: '译文与原文字数相差过大', defaultEnabled: false },
  { key: 'number_mismatch', label: '原文和译文数字不一致', defaultEnabled: false },
  { key: 'parameter_mismatch', label: '原文与译文参数不一致', defaultEnabled: false },
  { key: 'email_mismatch', label: '原文与译文邮件信息不一致', defaultEnabled: false },
  { key: 'link_mismatch', label: '原文和译文链接信息不一致', defaultEnabled: false },
  { key: 'special_symbol_mismatch', label: '特殊符号不一致', defaultEnabled: false },
  { key: 'context_translation_mismatch', label: '翻译与上下文匹配不一致', defaultEnabled: false },
] as const

type QualityQARuleKey = typeof qualityQARules[number]['key']
type QualityQARuleDraft = Record<QualityQARuleKey, boolean>

function createQualityQARuleDraft(): QualityQARuleDraft {
  return qualityQARules.reduce((draft, rule) => {
    draft[rule.key] = rule.defaultEnabled
    return draft
  }, {} as QualityQARuleDraft)
}

const qualityQADraft = reactive({
  rules: createQualityQARuleDraft(),
  termQACaseSensitive: false,
})

const enabledQualityQARuleCount = computed(() => (
  qualityQARules.filter((rule) => qualityQADraft.rules[rule.key]).length
))
const qualityQARuleStatusText = computed(() => {
  if (enabledQualityQARuleCount.value === 0) {
    return '全部关闭'
  }
  if (enabledQualityQARuleCount.value === qualityQARules.length) {
    return `全部启用（${enabledQualityQARuleCount.value}/${qualityQARules.length}）`
  }
  return `已启用 ${enabledQualityQARuleCount.value}/${qualityQARules.length}`
})
const qualityQARuleStatusClass = computed(() => (
  enabledQualityQARuleCount.value > 0 ? 'is-ok' : 'is-warn'
))
const spellingGrammarQAEnabled = computed(() => qualityQADraft.rules.spelling_grammar)
const canOpenQualityQAAdjustDialog = computed(() => Boolean(activeWorkbenchProjectId.value))

function syncQualityQADraftFromSettings(data: QualityQASettingsResponse) {
  for (const rule of qualityQARules) {
    qualityQADraft.rules[rule.key] = getSavedQualityQARuleEnabledFrom(data, rule)
  }
  qualityQADraft.termQACaseSensitive = Boolean(
    data.settings.rules?.term_inconsistency?.case_sensitive,
  )
}

function getSavedQualityQARuleEnabledFrom(data: QualityQASettingsResponse, rule: typeof qualityQARules[number]) {
  const ruleSetting = data.settings.rules?.[rule.key]
  if (typeof ruleSetting?.enabled === 'boolean') {
    return ruleSetting.enabled
  }
  if (rule.key === 'spelling_grammar') {
    return Boolean(data.settings.spelling_grammar.enabled)
  }
  return rule.defaultEnabled
}

function buildQualityQARulesPayload() {
  return qualityQARules.reduce((payload, rule) => {
    payload[rule.key] = {
      enabled: qualityQADraft.rules[rule.key],
      ...(rule.key === 'term_inconsistency'
        ? { case_sensitive: qualityQADraft.termQACaseSensitive }
        : {}),
    }
    return payload
  }, {} as Record<QualityQARuleKey, { enabled: boolean; case_sensitive?: boolean }>)
}

function setAllQualityQARules(checked: boolean) {
  for (const rule of qualityQARules) {
    qualityQADraft.rules[rule.key] = checked
  }
}

function normalizeTermQAReportForCurrentWorkbench(report: WorkbenchQAResult | null) {
  if (!report || !isMergeWorkbench.value) {
    return report
  }
  const fileOrder = new Map(
    (segmentStore.mergeViewDetail?.files ?? []).map((file, index) => [file.id, index]),
  )
  return {
    ...report,
    items: [...report.items].sort((left, right) => {
      const leftFileOrder = fileOrder.get(left.file_record_id) ?? Number.MAX_SAFE_INTEGER
      const rightFileOrder = fileOrder.get(right.file_record_id) ?? Number.MAX_SAFE_INTEGER
      if (leftFileOrder !== rightFileOrder) return leftFileOrder - rightFileOrder
      if (left.block_index !== right.block_index) return left.block_index - right.block_index
      const leftRow = left.row_index ?? -1
      const rightRow = right.row_index ?? -1
      if (leftRow !== rightRow) return leftRow - rightRow
      const leftCell = left.cell_index ?? -1
      const rightCell = right.cell_index ?? -1
      if (leftCell !== rightCell) return leftCell - rightCell
      return left.sentence_id.localeCompare(right.sentence_id, undefined, { numeric: true })
    }),
  }
}

const lastModifiedStatusText = computed(() => {
  const modifiedAt = (
    segmentStore.lastModifiedAt
    || segmentStore.lastSyncedAt
    || segmentStore.fileRecord?.updated_at
    || null
  )
  const formatted = formatWorkbenchStatusTime(modifiedAt)
  return `最后修改：${formatted || '--'}`
})

const ribbonStatusTitle = computed(() => (
  `${lastModifiedStatusText.value} · ${segmentStore.syncMessage} · ${segmentStore.llmMessage}`
))

const workbenchRibbonCollapseLabel = computed(() => (
  workbenchRibbonCollapsed.value ? '展开' : '收起'
))

const workbenchRibbonCollapseTitle = computed(() => (
  `${workbenchRibbonCollapseLabel.value}工具栏`
))

const workbenchFullscreenLabel = computed(() => (
  isWorkbenchFullscreen.value ? '退出全屏' : '全屏'
))

const workbenchFullscreenTitle = computed(() => (
  isWorkbenchFullscreen.value ? '退出工作台全屏' : '全屏显示工作台，效果类似浏览器 F11'
))

const activeSegment = computed(() => (
  segmentStore.segments.find((segment) => segmentStore.segmentKeyOf(segment) === segmentStore.activeSentenceId) ?? null
))
/** 句段对外标识：合并模式为复合键，单文件即 sentence_id */
function segmentKeyOf(segment: { sentence_id: string; file_record_id?: string }) {
  return segmentStore.segmentKeyOf(segment as any)
}
function resolveCommentSentenceKey(sentenceId: string | null | undefined, fileRecordId?: string | null) {
  if (!sentenceId) {
    return null
  }
  if (!segmentStore.mergeViewId) {
    return sentenceId
  }
  const segment = segmentStore.segments.find((item) => (
    item.sentence_id === sentenceId
    && (!fileRecordId || item.file_record_id === fileRecordId)
  ))
  return segment ? segmentKeyOf(segment) : sentenceId
}
function buildActiveSegmentCommentDraft(): CommentAnchorDraft | null {
  const segment = activeSegment.value
  const sentenceId = segment?.sentence_id || segmentStore.activeSentenceId
  if (!sentenceId) {
    return null
  }
  const normalizedSentenceId = segment?.sentence_id
    || (segmentStore.mergeViewId && sentenceId.includes(':')
      ? sentenceId.slice(sentenceId.indexOf(':') + 1)
      : sentenceId)
  return {
    sentence_id: normalizedSentenceId,
    anchor_mode: 'sentence',
    range_start_offset: null,
    range_end_offset: null,
    anchor_text: null,
  }
}
function isSameCommentDraft(left: CommentAnchorDraft | null, right: CommentAnchorDraft) {
  return Boolean(
    left
    && left.sentence_id === right.sentence_id
    && left.anchor_mode === right.anchor_mode
    && left.range_start_offset === right.range_start_offset
    && left.range_end_offset === right.range_end_offset
    && left.anchor_text === right.anchor_text,
  )
}
/** VirtualList item-key 解析器：合并模式按复合键，单文件按 sentence_id */
function segmentItemKey(item: any) {
  return segmentStore.segmentKeyOf(item)
}
function shouldShowMergeGroupHeader(segment: Segment, index: number) {
  if (!isMergeWorkbench.value || !segment.file_record_id) {
    return false
  }
  const previous = editorSegments.value[index - 1]
  return !previous || previous.file_record_id !== segment.file_record_id
}
function getMergeGroupFile(segment: Segment) {
  const fileId = segment.file_record_id || ''
  return segmentStore.mergeViewDetail?.files.find((file) => file.id === fileId) ?? null
}

function getSegmentLanguageContext(segment: Segment) {
  return isMergeWorkbench.value ? getMergeGroupFile(segment) : segmentStore.fileRecord
}
function getMergeGroupProgressText(segment: Segment) {
  const file = getMergeGroupFile(segment)
  if (!file) {
    return ''
  }
  return `${formatLanguagePair(file.source_language, file.target_language)} · ${file.progress}% · ${file.total_segments} 句段`
}
const activeSegmentCanWrite = computed(() => Boolean(activeSegment.value?.can_write))
const workflowSteps = computed(() => (
  isMergeWorkbench.value
    ? segmentStore.mergeViewDetail?.workflow_steps || []
    : segmentStore.fileRecord?.workflow_steps || []
))
const workflowStepById = computed(() => new Map(workflowSteps.value.map((step) => [step.id, step])))
const proofreadingTMSelections = reactive(new Map<string, string[]>())
const activeTMScopeFileId = computed(() => activeSegment.value?.file_record_id || activeWorkbenchFileId.value)
const activeTMScopeFile = computed(() => activeSegment.value
  ? getSegmentLanguageContext(activeSegment.value)
  : activeWorkbenchFileContext.value)
const canSelectProofreadingTM = computed(() => {
  if (isAlignmentWorkbench.value || isProofreadingWorkbench.value || !activeTMScopeFileId.value) return false
  const stepId = activeSegment.value?.workflow_step_id
  if (!stepId) return hasWorkflowProofreading.value && !activeSegment.value
  const step = activeTMScopeFile.value?.workflow_progress?.find((item) => item.id === stepId)
    || workflowStepById.value.get(stepId)
  return step ? step.step_type === 'proofread'
    : proofreadingContext.value?.batch_kind === 'workflow_segments' && proofreadingContext.value.workflow_step_id === stepId
})
const activeTMCollectionIds = computed(() => {
  const fileId = activeTMScopeFileId.value
  return canSelectProofreadingTM.value && fileId ? proofreadingTMSelections.get(fileId) || [] : []
})

function updateProofreadingTMSelection(ids: string[]) {
  const fileId = activeTMScopeFileId.value
  if (!canSelectProofreadingTM.value || !fileId) return
  if (ids.length) proofreadingTMSelections.set(fileId, [...ids])
  else proofreadingTMSelections.delete(fileId)
}

const currentPageWorkflowReadOnlyNotice = computed(() => {
  if (
    isMergeWorkbench.value
    || segmentStore.segments.length === 0
    || segmentStore.segments.some((segment) => segment.can_write !== false)
  ) {
    return ''
  }
  const stageNames = Array.from(new Set(
    segmentStore.segments
      .map((segment) => segment.workflow_step_name?.trim())
      .filter((name): name is string => Boolean(name)),
  ))
  const stageText = stageNames.length > 0 ? `（当前阶段：${stageNames.join('、')}）` : ''
  return `当前页句段${stageText}仅可查看，尚未流转到你被分配的流程阶段；请联系项目管理员完成流程流转后再编辑。`
})
const segmentScreeningDisplayRangeOptions: SegmentScreeningOption[] = [
  { value: 'my_tasks', label: '我的任务' },
]
const segmentScreeningStatusOptions: SegmentScreeningOption[] = [
  { value: 'empty_target', label: '空译文' },
  { value: 'confirmed', label: '已确认' },
  { value: 'unconfirmed', label: '未确认' },
  { value: 'delivered', label: '已交付', disabled: true, hint: '暂无已交付字段，后续接入。' },
]
const segmentScreeningMatchOptions: SegmentScreeningOption[] = [
  { value: 'context_102', label: '102%匹配', disabled: true, hint: '暂无上下文匹配字段，先占位。' },
  { value: 'context_101', label: '101%匹配', disabled: true, hint: '暂无上下文匹配字段，先占位。' },
  { value: 'exact', label: '精确匹配' },
  { value: 'project_sync', label: '项目同步' },
  { value: 'fuzzy', label: '模糊匹配' },
  { value: 'none', label: '无匹配' },
  { value: 'machine_translation', label: '机器翻译' },
  { value: 'post_edit', label: '自动译后编辑', disabled: true, hint: '暂无自动译后编辑状态字段，先占位。' },
  { value: 'non_translatable', label: '自动填充的非译元素', disabled: true, hint: '暂无非译元素字段，先占位。' },
  { value: 'tm_replace', label: '自动替换（记忆库）', disabled: true, hint: '暂无自动替换来源字段，先占位。' },
]
const segmentScreeningSourceContentOptions: SegmentScreeningOption[] = [
  { value: 'repeat_first', label: '重复首句' },
  { value: 'internal_repeat', label: '内部重复' },
  { value: 'cross_file_repeat', label: '跨文件重复' },
  { value: 'not_repeat', label: '不重复' },
  { value: 'project_sync_disabled', label: '标记为不同步' },
]
const segmentScreeningModifyOptions: SegmentScreeningOption[] = [
  { value: 'modified', label: '已修改', disabled: true },
  { value: 'unmodified', label: '未修改', disabled: true },
]
const segmentScreeningFlagOptions: SegmentScreeningOption[] = [
  { value: 'note', label: '带备注', disabled: true },
  { value: 'qa', label: '带 QA 提醒' },
  { value: 'language_error', label: '带语言错误类型', disabled: true },
  { value: 'limited_repair', label: '带限修修订', disabled: true },
  { value: 'unadded_language_error', label: '未添加语言错误类型', disabled: true },
  { value: 'marked', label: '带标记', disabled: true },
]
const segmentScreeningWorkflowOptions = computed(() => (
  workflowSteps.value.map((step) => ({ value: step.id, label: step.name }))
))
const segmentScreeningQueryKey = computed(() => JSON.stringify({
  status: segmentScreeningStatusFilters.value,
  match: segmentScreeningMatchFilters.value,
  sourceContent: segmentScreeningSourceContentFilters.value,
  flag: segmentScreeningFlagFilters.value,
  workflow: segmentScreeningWorkflowStepIds.value,
}))
const hasSegmentScreeningFilters = computed(() => (
  segmentScreeningStatusFilters.value.length > 0
  || segmentScreeningMatchFilters.value.length > 0
  || segmentScreeningSourceContentFilters.value.length > 0
  || segmentScreeningFlagFilters.value.length > 0
  || segmentScreeningWorkflowStepIds.value.length > 0
))
const segmentScreeningActiveCount = computed(() => (
  segmentScreeningStatusFilters.value.length
  + segmentScreeningMatchFilters.value.length
  + segmentScreeningSourceContentFilters.value.length
  + segmentScreeningFlagFilters.value.length
  + segmentScreeningWorkflowStepIds.value.length
))
const workflowTargetSteps = computed(() => {
  const sourceStep = workflowStepById.value.get(workflowTransitionForm.from_step_id)
  if (!sourceStep) return []
  return workflowSteps.value.filter((step) => (
    workflowTransitionDirection.value === 'forward'
      ? step.sort_order > sourceStep.sort_order
      : step.sort_order < sourceStep.sort_order
  ))
})
const canOpenWorkflowTransition = computed(() => (
  workflowSteps.value.length > 1
  && (isMergeWorkbench.value || (Boolean(activeSegment.value?.workflow_step_id) && activeSegmentCanWrite.value))
))
function workflowSourceStepsForDirection(direction: WorkflowTransitionDirection) {
  const activeStepIds = segmentStore.mergeViewDetail?.workflow_active_step_ids
    || [...new Set(segmentStore.segments.map((segment) => segment.workflow_step_id))]
  return workflowSteps.value.filter((source) => activeStepIds.includes(source.id)
    && workflowSteps.value.some((target) => direction === 'forward'
      ? target.sort_order > source.sort_order : target.sort_order < source.sort_order))
}
const workflowSourceStatusOptions: Array<{ value: WorkflowSourceStatus; label: string }> = [
  { value: 'none', label: '未翻译' },
  { value: 'exact', label: '完全匹配' },
  { value: 'fuzzy', label: '模糊匹配' },
  { value: 'confirmed', label: '已确认' },
]
const workflowTransitionHasSourceStatus = computed(() => workflowTransitionForm.source_statuses.length > 0)

function hasWorkflowTransitionTarget(direction: WorkflowTransitionDirection) {
  if (isMergeWorkbench.value) return workflowSourceStepsForDirection(direction).length > 0
  const stepId = activeSegment.value?.workflow_step_id
  const sourceStep = stepId ? workflowStepById.value.get(stepId) : null
  if (!sourceStep || (!isMergeWorkbench.value && !activeSegmentCanWrite.value)) return false
  return workflowSteps.value.some((step) => (
    direction === 'forward'
      ? step.sort_order > sourceStep.sort_order
      : step.sort_order < sourceStep.sort_order
  ))
}

function isWorkflowSourceStatusChecked(status: WorkflowSourceStatus) {
  return workflowTransitionForm.source_statuses.includes(status)
}

function toggleWorkflowSourceStatus(status: WorkflowSourceStatus, checked: boolean) {
  if (checked) {
    if (!workflowTransitionForm.source_statuses.includes(status)) {
      workflowTransitionForm.source_statuses = [...workflowTransitionForm.source_statuses, status]
    }
    return
  }
  workflowTransitionForm.source_statuses = workflowTransitionForm.source_statuses.filter((item) => item !== status)
}

const activeSegmentHistory = computed(() => (
  segmentStore.activeSentenceId
    ? segmentStore.revisionHistory[segmentStore.activeSentenceId] || []
    : []
))

const revisionSettingsAuthors = computed<RevisionAuthorOption[]>(() => {
  const authors = new Map<string, RevisionAuthorOption>()
  const addAuthor = (user: { id?: string; username?: string | null; nickname?: string | null } | null | undefined) => {
    if (!user?.id || authors.has(user.id)) {
      return
    }
    authors.set(user.id, {
      id: user.id,
      name: user.nickname || user.username || user.id,
      username: user.username || null,
    })
  }

  addAuthor(authStore.user)
  Object.values(segmentStore.revisionHistory).forEach((entries) => {
    entries.forEach((entry) => addAuthor(entry.author))
  })
  return Array.from(authors.values())
})

const activePendingRevision = computed(() => (
  revisionTraceVisible.value && segmentStore.activeSentenceId
    ? segmentStore.getRevisionTrace(segmentStore.activeSentenceId)
    : null
))

function resolveRevisionNavigationTarget(direction: 'prev' | 'next') {
  const revisionItems = editorSegments.value
    .map((segment, index) => ({
      key: segmentKeyOf(segment),
      index,
    }))
    .filter((item) => Boolean(segmentStore.getRevisionTrace(item.key)))

  if (!revisionItems.length) {
    return null
  }

  const activeIndex = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === segmentStore.activeSentenceId)
  const anchorIndex = activeIndex === -1
    ? (direction === 'next' ? -1 : editorSegments.value.length)
    : activeIndex

  if (direction === 'next') {
    return revisionItems.find((item) => item.index > anchorIndex)?.key || null
  }
  return revisionItems.slice().reverse().find((item) => item.index < anchorIndex)?.key || null
}

const canGoPrevRevision = computed(() => Boolean(resolveRevisionNavigationTarget('prev')))
const canGoNextRevision = computed(() => Boolean(resolveRevisionNavigationTarget('next')))

const activeSegmentSourceText = computed(() => activeSegment.value?.source_text || '')

const activeTermQAItemsForSegment = computed(() => {
  const segment = activeSegment.value
  if (!segment) return []

  const fileRecordId = segment.file_record_id || activeWorkbenchFileId.value || segmentStore.fileRecord?.id || ''
  return activeTermQAReportItems.value.filter((item) => (
    item.source_kind === 'term_qa_report_item'
    && item.rule_key === 'term_inconsistency'
    && item.sentence_id === segment.sentence_id
    && (!fileRecordId || item.file_record_id === fileRecordId)
    && Boolean(item.source_term)
    && Boolean(item.expected_target_term)
  ))
})

const activeTermMatches = computed(() => {
  const segment = activeSegment.value
  return segment ? segmentStore.getTermMatches(segmentKeyOf(segment)) : []
})

// 计算当前激活段落匹配的术语（用于原文高亮）
const activeMatchedTerms = computed(() => {
  const terms: TermEntryRecord[] = []
  const seen = new Set<string>()

  for (const match of activeTermMatches.value) {
    const sourceText = match.source_text.trim()
    const targetText = match.target_text.trim()
    if (!sourceText || !targetText) continue
    const key = `${sourceText}\u0000${targetText}`.toLocaleLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    terms.push({
      id: match.term_id,
      term_base_id: match.term_base_id || '',
      source_text: sourceText,
      target_text: targetText,
      source_language: segmentStore.fileRecord?.source_language || '',
      target_language: segmentStore.fileRecord?.target_language || '',
      creator_name: null,
      created_at: '',
      updated_at: '',
    })
  }

  if (activeSegmentSourceText.value && termEntries.value.length > 0) {
    for (const entry of termEntries.value) {
      if (!hasTermTextMatch(activeSegmentSourceText.value, entry.source_text)) continue
      const key = `${entry.source_text}\u0000${entry.target_text}`.toLocaleLowerCase()
      if (seen.has(key)) continue
      seen.add(key)
      terms.push(entry)
    }
  }

  for (const item of activeTermQAItemsForSegment.value) {
    const sourceText = item.source_term.trim()
    const targetText = item.expected_target_term.trim()
    if (!sourceText || !targetText) continue
    const key = `${sourceText}\u0000${targetText}`.toLocaleLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    terms.push({
      id: item.id,
      term_base_id: '',
      source_text: sourceText,
      target_text: targetText,
      source_language: '',
      target_language: '',
      creator_name: null,
      created_at: item.created_at || '',
      updated_at: item.created_at || '',
    })
  }

  return terms
    .slice()
    .sort((left, right) => right.source_text.length - left.source_text.length)
})

function resolveLiteralSearchKeyword(value: string) {
  return value
}

function normalizeSearchText(value: string, caseSensitive = searchCaseSensitive.value) {
  return normalizeSharedSearchText(resolveLiteralSearchKeyword(value), { caseSensitive })
}

function buildSourceSearchableText(segment: Segment) {
  const displayText = segment.display_text || ''
  if (displayText && displayText !== segment.source_text) {
    return `${displayText}\n${segment.source_text}`
  }
  return displayText || segment.source_text
}

function getSegmentCopyableSourceText(segment: Segment) {
  if (segment.automatic_numbering_text) {
    return segment.source_body_text || segment.source_text || ''
  }
  return segment.display_text || segment.source_text || ''
}

function matchesSearchKeyword(value: string, keyword: string) {
  if (!keyword) {
    return true
  }
  return matchesSharedSearchKeyword(value, keyword, {
    caseSensitive: searchCaseSensitive.value,
    fuzzy: searchFuzzyEnabled.value,
    minSubsequenceLength: 1,
  })
}

const normalizedSourceSearchQuery = computed(() => normalizeSearchText(sourceSearchQuery.value))
const normalizedTargetSearchQuery = computed(() => normalizeSearchText(targetSearchQuery.value))
const normalizedSourceExcludeQuery = computed(() => normalizeSearchText(sourceExcludeQuery.value))
const normalizedTargetExcludeQuery = computed(() => normalizeSearchText(targetExcludeQuery.value))
const hasAdvancedSegmentSearch = computed(() => Boolean(
  normalizedSourceExcludeQuery.value || normalizedTargetExcludeQuery.value,
))

const hasSegmentSearch = computed(() => (
  Boolean(
    normalizedSourceSearchQuery.value
    || normalizedTargetSearchQuery.value
    || normalizedSourceExcludeQuery.value
    || normalizedTargetExcludeQuery.value
  )
))

const hasSegmentDisplayScope = computed(() => segmentDisplayScope.value !== 'all')
const hasEditorSegmentFilter = computed(() => (
  hasSegmentSearch.value
  || hasSegmentDisplayScope.value
  || hasSegmentScreeningFilters.value
))

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function buildTargetReplaceRegExp(global = false) {
  const keyword = resolveLiteralSearchKeyword(targetSearchQuery.value)
  if (!keyword) {
    return null
  }
  const flags = `${global ? 'g' : ''}${searchCaseSensitive.value ? '' : 'i'}`
  return new RegExp(escapeRegExp(keyword), flags)
}

function countTargetReplaceOccurrences(segment: Segment) {
  const regexp = buildTargetReplaceRegExp(true)
  if (!regexp) {
    return 0
  }
  return (segment.target_text || '').match(regexp)?.length || 0
}

const segmentDisplayScopeOptions = computed<Array<{ value: SegmentDisplayScope; label: string }>>(() => {
  const options: Array<{ value: SegmentDisplayScope; label: string }> = [
    { value: 'all', label: t('workbench.search.scopes.all') },
    { value: 'project_sync_only', label: t('workbench.statusSummary.projectSync') },
    { value: 'exact_only', label: t('workbench.statusSummary.exact') },
    { value: 'fuzzy_only', label: t('workbench.search.scopes.fuzzyOnly') },
    { value: 'none_only', label: t('workbench.search.scopes.noneOnly') },
    { value: 'pending_confirmation', label: '待确认译文' },
    { value: 'confirmed_only', label: '已确认译文' },
    { value: 'auto_write_protected', label: '自动修改已保护' },
    { value: 'empty_target', label: '空译文' },
    { value: 'proofreading_translation_only', label: '仅显示增译' },
    { value: 'proofreading_missing_translation', label: '仅显示漏译' },
    { value: 'proofreading_changed', label: '仅显示已修改' },
    { value: 'proofreading_failed', label: '仅显示生成失败' },
  ]
  const proofreadingScopes: SegmentDisplayScope[] = [
    'auto_write_protected',
    'all',
    'proofreading_translation_only',
    'proofreading_missing_translation',
    'proofreading_failed',
    'proofreading_changed',
    'pending_confirmation',
    'confirmed_only',
  ]
  if (isAlignmentWorkbench.value) {
    return options.filter(option => [
      'all',
      'proofreading_translation_only',
      'proofreading_missing_translation',
    ].includes(option.value))
  }
  return isProofreadingWorkbench.value
    ? options.filter((option) => proofreadingScopes.includes(option.value))
    : options.filter((option) => ![
      'proofreading_translation_only',
      'proofreading_missing_translation',
      'proofreading_changed',
      'proofreading_failed',
    ].includes(option.value))
})

function normalizeWorkbenchMatchText(value: string | null | undefined) {
  return (value || '').trim().replace(/\s+/g, ' ').replace(/[\u3002\uff01\uff1f!?.]+$/u, '')
}

function compactWorkbenchMatchCore(value: string | null | undefined) {
  return normalizeWorkbenchMatchText(value).replace(/[^\w\u4e00-\u9fff]+/gu, '')
}

function isShortWorkbenchStructuralFragment(value: string | null | undefined) {
  const core = compactWorkbenchMatchCore(value)
  return Boolean(core && core.length <= 4 && /^(?:\d+[A-Za-z]?|[A-Za-z]|[ivxlcdmIVXLCDM]{1,4})$/.test(core))
}

function resolveWorkbenchMatchStatus(segment: Segment) {
  if (segment.source === 'project_sync') {
    return 'project_sync'
  }
  const sourceText = normalizeWorkbenchMatchText(segment.source_text)
  const displayText = normalizeWorkbenchMatchText(segment.display_text)
  const matchedSourceText = normalizeWorkbenchMatchText(segment.matched_source_text)
  if (sourceText && matchedSourceText && matchedSourceText === sourceText) {
    return 'exact'
  }
  if (
    displayText
    && matchedSourceText
    && matchedSourceText === displayText
    && !isShortWorkbenchStructuralFragment(segment.source_text)
  ) {
    return 'exact'
  }
  if (Number(segment.score || 0) > 0 || matchedSourceText || segment.status === 'fuzzy') {
    return 'fuzzy'
  }
  return 'none'
}

function matchesSegmentDisplayScope(segment: Segment) {
  const matchStatus = resolveWorkbenchMatchStatus(segment)
  if (segmentDisplayScope.value === 'auto_write_protected') {
    return segment.auto_write_protection === 'protected'
  }
  if (segmentDisplayScope.value === 'project_sync_only') {
    return matchStatus === 'project_sync'
  }
  if (segmentDisplayScope.value === 'exact_only') {
    return matchStatus === 'exact'
  }
  if (segmentDisplayScope.value === 'fuzzy_only') {
    return matchStatus === 'fuzzy'
  }
  if (segmentDisplayScope.value === 'none_only') {
    return matchStatus === 'none'
  }
  if (segmentDisplayScope.value === 'confirmed_only') {
    return segment.status === 'confirmed'
  }
  if (segmentDisplayScope.value === 'pending_confirmation') {
    return segment.status !== 'confirmed' && !isEmptyTargetForWorkbench(segment.target_text)
  }
  if (segmentDisplayScope.value === 'empty_target') {
    return isEmptyTargetForWorkbench(segment.target_text)
      || retainedEmptyTargetSentenceIds.value.has(segment.sentence_id)
  }
  if (segmentDisplayScope.value === 'proofreading_changed') {
    const originalTarget = proofreadingBaselines.value[segment.id]
    return originalTarget !== undefined && (segment.target_text || '') !== originalTarget
  }
  if (segmentDisplayScope.value === 'proofreading_failed') {
    return proofreadingReviewItems.value[segment.id]?.category === 'generation_error'
  }
  return true
}

const editorSegments = computed(() => (
  ['proofreading_changed', 'proofreading_failed'].includes(segmentDisplayScope.value)
    ? segmentStore.segments.filter(matchesSegmentDisplayScope)
    : segmentStore.segments
))

const replaceableOccurrenceCount = computed(() => (
  editorSegments.value.reduce((count, segment) => count + countTargetReplaceOccurrences(segment), 0)
))

const activeEditorIndex = computed(() => {
  if (!segmentStore.activeSentenceId) {
    return -1
  }
  return editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === segmentStore.activeSentenceId)
})

const segmentOrdinalMap = computed(() => {
  const nextMap = new Map<string, number>()
  const startIndex = (segmentStore.currentPage - 1) * segmentStore.pageSize
  segmentStore.segments.forEach((segment, index) => {
    const displayIndex = typeof segment.display_index === 'number' && Number.isFinite(segment.display_index)
      ? segment.display_index
      : startIndex + index
    nextMap.set(segmentKeyOf(segment), displayIndex)
  })
  return nextMap
})

const targetPreviewRenderMode = computed<'static' | 'target'>(() => {
  if (segmentStore.previewSupported && segmentStore.previewHtml) {
    return 'target'
  }
  return 'static'
})

const sourcePreviewHtml = computed(() => (
  activeBottomTool.value === 'split-preview'
    ? buildDocumentPreviewHtml(segmentStore.segments, 'source')
    : segmentStore.previewHtml
))

const sourcePreviewSupported = computed(() => (
  activeBottomTool.value === 'split-preview'
    ? segmentStore.segments.length > 0
    : segmentStore.previewSupported
))

const targetPreviewHtml = computed(() => {
  if (targetPreviewRenderMode.value === 'target') {
    return segmentStore.previewHtml
  }
  return buildDocumentPreviewHtml(segmentStore.segments, 'target')
})

const targetPreviewSupported = computed(() => {
  if (targetPreviewRenderMode.value === 'target') {
    return Boolean(segmentStore.previewHtml)
  }
  return segmentStore.segments.length > 0
})

const exportButtonLabel = computed(() => (
  proofreadingExporting.value ? proofreadingExportButtonLabel.value
    : exporting.value ? `导出中 ${exportProgress.value}%` : t('common.actions.export')
))

const exportButtonTitle = computed(() => (
  proofreadingExporting.value ? proofreadingExportButtonLabel.value : exporting.value
    ? (exportMessage.value || `导出中 ${exportProgress.value}%`)
    : `${t('common.actions.export')} ${getTaskExportFormatLabel(segmentStore.fileRecord?.filename)}`
))

const saveToTMPreviewStats = computed(() => {
  if (segmentStore.saveToTMStats) {
    return {
      matchedCount: segmentStore.saveToTMStats.matched_count,
      validCount: segmentStore.saveToTMStats.valid_count,
      skippedCount: segmentStore.saveToTMStats.skipped_count,
    }
  }

  let matchedCount = 0
  let validCount = 0

  for (const segment of segmentStore.segments) {
    const sourceText = normalizeTextForSaveToTM(segment.source_text)
    const targetText = normalizeTextForSaveToTM(segment.target_text)
    const inScope = saveToTMScope.value === 'confirmed'
      ? segment.status === 'confirmed'
      : Boolean(targetText)

    if (!inScope) {
      continue
    }
    matchedCount += 1
    if (sourceText && targetText) {
      validCount += 1
    }
  }

  return {
    matchedCount,
    validCount,
    skippedCount: Math.max(matchedCount - validCount, 0),
  }
})

const taskTMCollectionId = computed(() => segmentStore.fileRecord?.collection_id || '')
const canOpenIssueDialog = computed(() => Boolean(activeWorkbenchProjectId.value && activeWorkbenchFileId.value))
const canOpenSaveToTMDialog = computed(() => Boolean(segmentStore.fileRecord) && !isMergeWorkbench.value)
const saveToTMButtonTitle = computed(() => (
  isMergeWorkbench.value
    ? '合并视图暂不支持保存到 TM；请切到单文件工作台，或后续按语言对分批执行。'
    : t('workbench.saveToTM')
))
const canRunTermQAReport = computed(() => {
  if (generatingTermQAReport.value) {
    return false
  }
  if (isMergeWorkbench.value) {
    return Boolean((segmentStore.mergeViewId || props.mergeViewId) && segmentStore.mergeViewDetail?.files.length)
  }
  return Boolean(segmentStore.fileRecord)
})
const termQAButtonTitle = computed(() => (
  isMergeWorkbench.value
    ? '按当前合并视图文件组合生成 QA 结果。'
    : '按项目质量设置生成 QA 结果。'
))

const boundTermBaseIds = computed(() => {
  const context = activeWorkbenchFileContext.value
  if (!context) {
    return []
  }
  return Array.from(new Set([
    ...(context.term_base_ids || []),
    ...(context.term_base_id ? [context.term_base_id] : []),
    ...(context.qa_term_base_ids || []),
  ].filter(Boolean)))
})

const boundResourceSummary = computed(() => {
  if (segmentStore.mergeViewId) {
    return activeMergeViewFile.value
      ? `${activeMergeFileContextText.value}；仅搜索该文件绑定的资源库`
      : '请选择一个句段后再搜索当前文件绑定的资源库'
  }
  const collectionCount = segmentStore.fileRecord?.collection_ids?.length || (segmentStore.fileRecord?.collection_id ? 1 : 0)
  const termBaseCount = boundTermBaseIds.value.length
  return `已绑定 ${collectionCount} 个记忆库、${termBaseCount} 个术语库`
})

const addTermTargetTermBases = computed(() => {
  const boundIds = new Set(boundTermBaseIds.value)
  const writableIds = activeWorkbenchFileContext.value?.term_base_write_ids || []
  const allowedIds = new Set(writableIds.filter((id) => boundIds.has(id)))
  return termBases.value.filter((termBase) => allowedIds.has(termBase.id))
})

const singleAddTermTargetBase = computed(() => (
  addTermTargetTermBases.value.length === 1 ? addTermTargetTermBases.value[0] : null
))

const addTermCanSubmit = computed(() => Boolean(
  addTermSourceText.value.trim()
  && addTermTargetText.value.trim()
  && addTermTargetBaseId.value
  && addTermTargetTermBases.value.some((termBase) => termBase.id === addTermTargetBaseId.value)
  && !addingTerm.value,
))

const selectedTermBaseName = computed(() => (
  termBases.value.find((termBase) => termBase.id === selectedTermBaseId.value)?.name
  || (!segmentStore.mergeViewId ? segmentStore.fileRecord?.term_base_name : null)
  || null
))

const orderedSaveToTMCollections = computed(() => {
  const selectedId = taskTMCollectionId.value
  return tmCollections.value.slice().sort((left, right) => {
    if (left.id === selectedId) return -1
    if (right.id === selectedId) return 1
    return left.name.localeCompare(right.name)
  })
})

const saveToTMCanSubmit = computed(() => {
  if (savingToTM.value) {
    return false
  }
  if (saveToTMTargetMode.value === 'new') {
    return Boolean(saveToTMNewCollectionName.value.trim())
  }
  return Boolean(saveToTMCollectionId.value)
})

const sourcePreviewLoading = computed(() =>
  activeBottomTool.value === 'source-preview'
  && (segmentStore.previewLoading || openingBottomTool.value === 'source-preview'),
)

const targetPreviewLoading = computed(() => {
  if (activeBottomTool.value !== 'target-preview' && activeBottomTool.value !== 'split-preview') {
    return false
  }
  if (openingBottomTool.value === 'target-preview' || openingBottomTool.value === 'split-preview') {
    return true
  }
  if (targetPreviewRenderMode.value === 'target') {
    return segmentStore.previewLoading
  }
  return false
})

const bottomToolButtons = computed(() => ([
  { key: 'history' as const, label: '历史记录', icon: History, tone: 'history' },
  { key: 'source-preview' as const, label: t('workbench.tools.sourcePreview'), icon: FileText, tone: 'paper' },
  { key: 'target-preview' as const, label: t('workbench.tools.targetPreview'), icon: FileCheck, tone: 'success' },
  { key: 'split-preview' as const, label: '对照预览', icon: Columns, tone: 'layout' },
]))

function isPreviewBottomTool(tool: BottomDrawerToolKey) {
  return tool === 'source-preview' || tool === 'target-preview' || tool === 'split-preview'
}

const isBottomDrawerResizable = computed(() => activeBottomTool.value !== null)

function isBottomToolLoading(tool: BottomDrawerToolKey) {
  if (tool === 'source-preview') {
    return sourcePreviewLoading.value
  }
  if (tool === 'target-preview' || tool === 'split-preview') {
    return targetPreviewLoading.value
  }
  return false
}

function isBottomToolDisabled(tool: BottomDrawerToolKey) {
  if (!isPreviewBottomTool(tool)) {
    return false
  }
  return isBottomToolLoading(tool) || Boolean(openingBottomTool.value) || segmentStore.previewLoading
}

const bottomDrawerPreviewLoading = computed(() => {
  if (activeBottomTool.value === 'source-preview') {
    return sourcePreviewLoading.value
  }
  if (activeBottomTool.value === 'target-preview' || activeBottomTool.value === 'split-preview') {
    return targetPreviewLoading.value
  }
  return false
})

const bottomDrawerPreviewBusy = computed(() => bottomDrawerPreviewLoading.value || previewPanelRendering.value)

const bottomDrawerPreviewLoadingTitle = computed(() => {
  const action = previewPanelRendering.value && !bottomDrawerPreviewLoading.value ? '渲染中...' : '加载中...'
  if (activeBottomTool.value === 'source-preview') {
    return `原文预览${action}`
  }
  if (activeBottomTool.value === 'target-preview') {
    return `译文预览${action}`
  }
  if (activeBottomTool.value === 'split-preview') {
    return `对照预览${action}`
  }
  return `预览${action}`
})

const bottomDrawerPreviewLoadingMessage = computed(() => (
  previewPanelRendering.value && !bottomDrawerPreviewLoading.value
    ? '正在排版预览内容，请稍候'
    : '正在准备预览内容，请稍候'
))

function handleBottomPreviewRenderingChange(rendering: boolean) {
  previewPanelRendering.value = rendering
}

const sideToolButtons = computed(() => {
  const items = [
    { key: 'match-info' as const, label: t('workbench.tools.matchInfo'), icon: Info, tone: 'info' },
    { key: 'terms' as const, label: t('workbench.tools.terms'), icon: Languages, tone: 'language' },
    { key: 'resource-search' as const, label: '搜索', icon: Search, tone: 'search' },
    { key: 'notes' as const, label: t('workbench.tools.notes'), icon: MessageSquare, tone: 'note' },
    { key: 'reference' as const, label: '参考文件', icon: FileText, tone: 'reference' },
  ]
  return isProofreadingWorkbench.value
    ? items.filter((item) => ['terms', 'resource-search', 'notes'].includes(item.key))
    : items
})

const isMergeWorkbench = computed(() => Boolean(segmentStore.mergeViewId || props.mergeViewId))
const workbenchHeaderTitle = computed(() => (
  isMergeWorkbench.value
    ? (segmentStore.mergeViewDetail?.name || '合并视图')
    : (segmentStore.fileRecord?.filename || t('workbench.titleFallback'))
))
const workbenchHeaderDescription = computed(() => {
  if (isMergeWorkbench.value) {
    const detail = segmentStore.mergeViewDetail
    if (!detail) {
      return '正在加载合并视图'
    }
    return `${detail.total_files} 个文件 · ${segmentStore.loadedSegmentCount}/${detail.total_segments} 个句段 · ${mergeLanguagePairText.value}`
  }
  return segmentStore.fileRecord
    ? t('workbench.overviewDescription', {
        pair: currentLanguagePair.value,
        loaded: segmentStore.loadedSegmentCount,
        total: segmentStore.totalSegmentCount,
      })
    : t('workbench.description')
})

usePageHeader(() => ({
  title: workbenchHeaderTitle.value,
  description: workbenchHeaderDescription.value,
  breadcrumbs: hasProjectReturnContext.value
    ? [
        {
          label: projectReturnParent.value ? t('shell.sections.tasks') : t('shell.sections.workspace'),
          to: projectReturnParent.value ? { name: 'tasks' } : { name: 'projects' },
        },
        {
          label: t('workbench.breadcrumbProject'),
          to: {
            name: 'project-detail',
            params: { id: projectReturnId.value },
            ...(projectReturnParent.value ? { query: { from: projectReturnParent.value } } : {}),
          },
        },
        { label: workbenchHeaderTitle.value },
      ]
    : [
        { label: t('shell.sections.tasks'), to: { name: 'tasks' } },
        { label: workbenchHeaderTitle.value },
      ],
}))

useWorkbenchShortcuts({
  save: () => { void saveNow() },
  runAI: () => { void runLLMTranslation() },
  focusPrev: () => { void focusSentenceByOffset(-1, { caretAtEnd: true }) },
  focusNext: () => { void focusSentenceByOffset(1, { caretAtEnd: true }) },
  focusPrevSearchResult: () => { void focusSearchResultByOffset(-1) },
  focusNextSearchResult: () => { void focusSearchResultByOffset(1) },
  confirmSegment: () => { void confirmAndMoveToNextUnconfirmed() },
  undo: () => { undoActiveSegmentEdit() },
  redo: () => { redoActiveSegmentEdit() },
  closePanel: () => { void closeActiveWorkbenchPanel() },
  toggleHelp: () => { toggleWorkbenchSettings('shortcuts') },
  toggleSearch: () => { void toggleSegmentSearchPanel() },
  openGuidelines: () => { void toggleGuidelinesPanel() },
  openResourceSearch: () => { void openSideTool('resource-search') },
  openAddTerm: () => { void openAddTermPanel() },
  openComment: () => { void openActiveSegmentCommentDraft() },
  copySourceToTarget: () => { copySourceToTarget() },
  clearTarget: () => { clearActiveTarget() },
  mergeSegment: () => { void handleMergeSegment() },
  splitSegment: () => { void handleSplitSegment() },
  acceptRevision: () => { void handleAcceptActiveRevision() },
  rejectRevision: () => { void handleRejectActiveRevision() },
  cancelSegmentConfirmation: () => { cancelActiveSegmentConfirmation() },
  autoTagging: () => { showRibbonPlaceholder(t('workbench.ribbon.autoTagging')) },
  webSearch: () => { showRibbonPlaceholder(t('workbench.shortcutItems.webSearch')) },
  addToDictionary: () => { showRibbonPlaceholder(t('workbench.shortcutItems.addToDictionary')) },
  applyMatchResult: (index) => { void applyMatchResultByIndex(index) },
  toggleSourceTarget: () => { void toggleActiveSourceTargetEditor() },
})

function getTermBaseStorageKey() {
  const context = activeWorkbenchFileContext.value
  return `workbench-term-base:${context?.source_language || 'na'}:${context?.target_language || 'na'}`
}

async function loadTermBases() {
  loadingTermBases.value = true
  termsMessage.value = t('workbench.terms.loadingBases')
  try {
    const context = activeWorkbenchFileContext.value
    if (!context) {
      termBases.value = []
      termEntries.value = []
      selectedTermBaseId.value = ''
      termsMessage.value = activeMergeViewFile.value
        ? t('workbench.terms.noBase')
        : '请先选中一个句段以确定当前文件上下文。'
      return
    }
    const { data } = await http.get<TermBase[]>('/term-bases')
    const filtered = data.filter((termBase) => (
      termBase.source_language === context.source_language
      && termBase.target_language === context.target_language
      && boundTermBaseIds.value.includes(termBase.id)
    ))

    termBases.value = filtered

    const savedId = window.localStorage.getItem(getTermBaseStorageKey())
    const fallbackId = termBases.value[0]?.id || ''
    selectedTermBaseId.value = termBases.value.some((termBase) => termBase.id === savedId)
      ? String(savedId)
      : fallbackId

    termsMessage.value = selectedTermBaseId.value
      ? t('workbench.terms.selected')
      : t('workbench.terms.noBase')
  } catch (error) {
    termsMessage.value = getErrorMessage(error, t('workbench.errors.termBasesLoad'))
  } finally {
    loadingTermBases.value = false
  }
}

async function loadTermEntries(append = false) {
  if (!selectedTermBaseId.value) {
    termEntries.value = []
    termEntriesTotal.value = 0
    return
  }

  if (append) {
    if (loadingMoreTermEntries.value || !hasMoreTermEntries.value) return
    loadingMoreTermEntries.value = true
  } else {
    loadingTermEntries.value = true
  }

  try {
    const { data } = await http.get<{
      items: TermEntryRecord[]
      total: number
    }>(`/term-bases/${selectedTermBaseId.value}/entries`, {
      params: {
        skip: append ? termEntries.value.length : 0,
        limit: TERM_ENTRY_PAGE_SIZE,
      },
    })
    termEntries.value = append ? [...termEntries.value, ...data.items] : data.items
    termEntriesTotal.value = Number(data.total || 0)
    window.localStorage.setItem(getTermBaseStorageKey(), selectedTermBaseId.value)
    termsMessage.value = t('workbench.terms.loadedEntries', { count: termEntries.value.length })
  } catch (error) {
    termsMessage.value = getErrorMessage(error, t('workbench.errors.termEntriesLoad'))
  } finally {
    if (append) {
      loadingMoreTermEntries.value = false
    } else {
      loadingTermEntries.value = false
    }
  }
}

function onlineTermKey(sourceText: string, targetText: string) {
  return `${sourceText}\u0000${targetText}`.toLocaleLowerCase()
}

async function handleOnlineTermQuery(request: { query: string; sources: OnlineTermSource[] }) {
  if (!selectedTermBaseId.value || !request.query.trim()) return
  onlineTermsLoading.value = true
  onlineTermsError.value = ''
  onlineTermEntries.value = []
  addedOnlineTermKeys.value = []
  try {
    const result = await queryOnlineTerms(selectedTermBaseId.value, request.query, request.sources)
    onlineTermEntries.value = result.items
  } catch (error) {
    onlineTermsError.value = getErrorMessage(error, t('workbench.errors.onlineTermsQuery'))
  } finally {
    onlineTermsLoading.value = false
  }
}

async function handleAddOnlineTerm(entry: OnlineTermResult) {
  if (!selectedTermBaseId.value || !canWriteSelectedTermBase.value || !activeWorkbenchFileId.value) return
  try {
    await http.post(`/term-bases/${selectedTermBaseId.value}/entries`, {
      source_text: entry.source_text,
      target_text: entry.target_text,
      file_record_id: activeWorkbenchFileId.value,
      metadata: {
        origin: 'online',
        source_name: entry.source_name,
        source_url: entry.source_url,
        confidence: entry.confidence,
        note: entry.note,
      },
    })
    addedOnlineTermKeys.value = [
      ...new Set([...addedOnlineTermKeys.value, onlineTermKey(entry.source_text, entry.target_text)]),
    ]
    await loadTermEntries()
    toast.success(t('workbench.terms.onlineAdded'))
  } catch (error) {
    toast.error(getErrorMessage(error, t('workbench.errors.onlineTermAdd')))
  }
}

async function handleRevokeOnlineTerm(entryId: string) {
  const entry = termEntries.value.find((item) => item.id === entryId)
  try {
    await http.delete(`/term-entries/${entryId}`)
    if (entry) {
      const key = onlineTermKey(entry.source_text, entry.target_text)
      addedOnlineTermKeys.value = addedOnlineTermKeys.value.filter((item) => item !== key)
    }
    await loadTermEntries()
    toast.success(t('workbench.terms.onlineRevoked'))
  } catch (error) {
    toast.error(getErrorMessage(error, t('workbench.errors.onlineTermRevoke')))
  }
}

function resetOnlineTermResults() {
  onlineTermEntries.value = []
  addedOnlineTermKeys.value = []
  onlineTermsError.value = ''
}

function resetResourceSearchResults(message = '请输入关键词，搜索当前文件绑定的记忆库和术语库。') {
  resourceSearchItems.value = []
  resourceSearchTotal.value = 0
  resourceSearchTMTotal.value = 0
  resourceSearchTermTotal.value = 0
  resourceSearchMessage.value = message
}

function normalizeResourceSearchKeyword(value: string) {
  return value.replace(/\s+/g, ' ').trim()
}

function escapeResourceSearchHtml(value: string) {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function getResourceSearchHighlightKeywords() {
  const keyword = normalizeResourceSearchKeyword(resourceSearchQuery.value)
  if (!keyword) {
    return []
  }
  const values = resourceSearchMode.value === 'fuzzy'
    ? keyword.split(/\s+/).filter(Boolean)
    : [keyword]
  return Array.from(new Set(values.map((item) => item.toLocaleLowerCase())))
    .sort((left, right) => right.length - left.length)
}

function renderResourceSearchResultText(value: string | null | undefined) {
  const text = value || ''
  const keywords = getResourceSearchHighlightKeywords()
  if (!text || keywords.length === 0) {
    return escapeResourceSearchHtml(text)
  }

  const regexp = new RegExp(keywords.map(escapeRegExp).join('|'), 'gi')
  let cursor = 0
  let rendered = ''
  for (const match of text.matchAll(regexp)) {
    const start = match.index ?? 0
    const matchedText = match[0]
    if (!matchedText) {
      continue
    }
    rendered += escapeResourceSearchHtml(text.slice(cursor, start))
    rendered += `<mark class="resource-search-panel__highlight">${escapeResourceSearchHtml(matchedText)}</mark>`
    cursor = start + matchedText.length
  }
  rendered += escapeResourceSearchHtml(text.slice(cursor))
  return rendered
}

async function runResourceSearch() {
  const keyword = normalizeResourceSearchKeyword(resourceSearchQuery.value)
  if (!keyword) {
    resetResourceSearchResults(
      segmentStore.mergeViewId
        ? '请输入关键词，搜索当前激活文件绑定的记忆库和术语库。'
        : undefined,
    )
    return
  }

  const fileRecordId = activeWorkbenchFileId.value
  if (!fileRecordId) {
    resetResourceSearchResults('请先选中一个句段后再搜索当前文件绑定的资源库。')
    return
  }
  const requestId = ++resourceSearchRequestId
  resourceSearchLoading.value = true
  resourceSearchMessage.value = segmentStore.mergeViewId
    ? '正在搜索当前文件绑定的资源库...'
    : '正在搜索绑定的资源库...'
  try {
    const { data } = await http.get<ResourceSearchResponse>(`/file-records/${fileRecordId}/resource-search`, {
      params: {
        q: keyword,
        mode: resourceSearchMode.value,
        limit: 80,
      },
    })
    if (requestId !== resourceSearchRequestId) {
      return
    }
    resourceSearchItems.value = data.items
    resourceSearchTotal.value = data.total
    resourceSearchTMTotal.value = data.tm_total
    resourceSearchTermTotal.value = data.term_total
    resourceSearchMessage.value = data.total
      ? `找到 ${data.total} 条结果：记忆库 ${data.tm_total} 条，术语库 ${data.term_total} 条。`
      : '未找到匹配的记忆库或术语库句段。'
  } catch (error) {
    if (requestId === resourceSearchRequestId) {
      resetResourceSearchResults(getErrorMessage(error, '资源库搜索失败。'))
    }
  } finally {
    if (requestId === resourceSearchRequestId) {
      resourceSearchLoading.value = false
    }
  }
}

function prepareResourceSearchQuery() {
  if (!normalizeResourceSearchKeyword(resourceSearchQuery.value) && activeSegmentSourceText.value.trim()) {
    resourceSearchQuery.value = activeSegmentSourceText.value.trim()
  }
}

async function loadGuidelineTemplates() {
  loadingGuidelineTemplates.value = true
  try {
    const { data } = await http.get<GuidelineTemplateSummary[]>('/guideline-templates')
    guidelineTemplates.value = data
    if (
      selectedGuidelineTemplateId.value
      && !data.some((template) => template.id === selectedGuidelineTemplateId.value)
    ) {
      selectedGuidelineTemplateId.value = ''
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.guidelineTemplatesLoad'))
  } finally {
    loadingGuidelineTemplates.value = false
  }
}

function openGuidelineTemplateImport() {
  guidelineTemplateInputRef.value?.click()
}

async function importGuidelineTemplate(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) {
    return
  }

  importingGuidelineTemplate.value = true
  pageError.value = ''
  try {
    const formData = new FormData()
    formData.append('file', file)
    const { data } = await http.post<GuidelineTemplateSummary>('/guideline-templates/import', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    await loadGuidelineTemplates()
    selectedGuidelineTemplateId.value = data.id
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.guidelineTemplateImport'))
  } finally {
    importingGuidelineTemplate.value = false
  }
}

function closeBottomDrawer() {
  openingBottomTool.value = null
  previewPanelRendering.value = false
  activeBottomTool.value = null
}

async function scrollBottomPanelIntoView() {
  await nextTick()
  await new Promise((resolve) => window.requestAnimationFrame(resolve))
  const target = bottomPanelRef.value
  if (!target) {
    return
  }

  const stickyOffset = isStandaloneWorkbench.value ? 12 : 68
  const targetRect = target.getBoundingClientRect()

  let scrollParent: HTMLElement | null = target.parentElement
  while (scrollParent && scrollParent !== document.body) {
    const style = window.getComputedStyle(scrollParent)
    if (
      /(auto|scroll)/.test(style.overflowY)
      && scrollParent.scrollHeight > scrollParent.clientHeight
    ) {
      const parentRect = scrollParent.getBoundingClientRect()
      scrollParent.scrollTo({
        top: scrollParent.scrollTop + targetRect.top - parentRect.top - stickyOffset,
        behavior: 'smooth',
      })
      return
    }
    scrollParent = scrollParent.parentElement
  }

  const scrollingElement = document.scrollingElement || document.documentElement
  scrollingElement.scrollTo({
    top: scrollingElement.scrollTop + targetRect.top - stickyOffset,
    behavior: 'smooth',
  })
}

async function openBottomTool(tool: BottomDrawerToolKey) {
  if (activeBottomTool.value === tool) {
    closeBottomDrawer()
    return
  }

  pageError.value = ''
  previewPanelRendering.value = false
  openingBottomTool.value = tool
  activeBottomTool.value = tool
  await scrollBottomPanelIntoView()

  try {
    if (tool === 'source-preview') {
      await segmentStore.ensurePreviewLoaded('source')
      return
    }

    if (tool === 'target-preview' || tool === 'split-preview') {
      await segmentStore.ensurePreviewLoaded('target')
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.sidePanel'))
  } finally {
    if (openingBottomTool.value === tool) {
      openingBottomTool.value = null
    }
  }
}

async function openActiveSegmentCommentDraft() {
  const draft = buildActiveSegmentCommentDraft()
  if (!draft) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  if (!isSameCommentDraft(commentStore.draftAnchor, draft)) {
    commentStore.setDraftAnchor(draft)
  }
  commentStore.setActiveComment(null)
  activeSideTool.value = 'notes'

  if (segmentStore.activeSentenceId) {
    await handlePreviewFocus(segmentStore.activeSentenceId)
  }

  await nextTick()
  document
    .querySelector<HTMLTextAreaElement>('.notes-panel--drawer .notes-panel__composer .notes-panel__textarea')
    ?.focus()
}

function syncActiveSegmentCommentDraft() {
  if (
    activeSideTool.value !== 'notes'
    || commentStore.draftAnchor?.anchor_mode !== 'sentence'
  ) {
    return
  }

  const draft = buildActiveSegmentCommentDraft()
  if (!draft || isSameCommentDraft(commentStore.draftAnchor, draft)) {
    return
  }

  commentStore.setDraftAnchor(draft)
  commentStore.setActiveComment(null)
}

async function ensureMatchInfoTermContext() {
  if (termBases.value.length === 0 && !loadingTermBases.value) {
    await loadTermBases()
  }
  if (!selectedTermBaseId.value && termBases.value.length > 0) {
    selectedTermBaseId.value = termBases.value[0].id
  }
  if (selectedTermBaseId.value && termEntries.value.length === 0 && !loadingTermEntries.value) {
    await loadTermEntries()
  }
  await segmentStore.refreshActiveTermMatches()
  if (!termQAReport.value && !loadingTermQAReport.value && !generatingTermQAReport.value) {
    await loadLatestTermQAReport()
  }
}

async function openSideTool(tool: SideToolKey) {
  if (tool === 'notes') {
    pageError.value = ''
    sidecarWidth.value = null
    activeSideTool.value = 'notes'
    await openActiveSegmentCommentDraft()
    return
  }

  if (activeSideTool.value === tool) {
    activeSideTool.value = null
    sidecarWidth.value = null
    showAddTermPanel.value = false
    return
  }

  pageError.value = ''
  activeSideTool.value = tool
  sidecarWidth.value = null
  if (tool !== 'terms') {
    showAddTermPanel.value = false
  }

  try {
    if (tool === 'terms' && termBases.value.length === 0 && !loadingTermBases.value) {
      await loadTermBases()
    }

    if (tool === 'resource-search') {
      prepareResourceSearchQuery()
      if (normalizeResourceSearchKeyword(resourceSearchQuery.value) && resourceSearchItems.value.length === 0) {
        await runResourceSearch()
      }
    }

    if (tool === 'match-info') {
      await ensureMatchInfoTermContext()
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.sidePanel'))
  }
}

async function handleEditorReachEnd() {
  // 分页模式下不再滚动累积全文；底部使用分页控件切换页。
}

function openImportDialog(tab: ResourceImportTab = 'tm') {
  if (isMergeWorkbench.value && !activeWorkbenchFileId.value) {
    toast.warn('请先选中一个句段，以确定资源导入的当前文件语言对。')
    return
  }
  importDialogInitialTab.value = tab
  showImportDialog.value = true
}

async function handleResourceImported(payload: { tab: ResourceImportTab }) {
  showImportDialog.value = false
  if (payload.tab === 'term') {
    await loadTermBases()
  }
}

async function closeActiveWorkbenchPanel() {
  if (segmentScreeningPopoverOpen.value) {
    segmentScreeningPopoverOpen.value = false
    return
  }
  if (segmentSearchOpen.value) {
    await closeSegmentSearchPanel()
    return
  }
  if (showGuidelinesPanel.value) {
    closeGuidelinesPanel()
    return
  }
  if (activeBottomTool.value) {
    closeBottomDrawer()
    return
  }
  activeSideTool.value = null
}

function closeGuidelinesPanel() {
  showGuidelinesPanel.value = false
}

async function focusSearchResultByOffset(offset: number) {
  if (!hasEditorSegmentFilter.value) {
    if (!segmentSearchOpen.value) {
      await toggleSegmentSearchPanel()
      return
    }
    toast.info(t('workbench.search.idle'))
    return
  }

  await focusMatchedSegment(offset)
}

function cancelActiveSegmentConfirmation() {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  if (activeSegment.value.status !== 'confirmed') {
    toast.info(t('workbench.messages.segmentNotConfirmed'))
    return
  }

  const targetContent = commitActiveSegmentEditorContent()
  if (!targetContent) {
    return
  }
  updateSegmentTarget(
    targetContent.sentenceId,
    targetContent.text,
    targetContent.html || undefined,
  )
  toast.success(t('workbench.messages.confirmationCancelled'))
}

async function applyMatchResultByIndex(index: number) {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }

  if (matchPanelRef.value?.applyMatchAtIndex(index)) {
    return
  }

  const collectionIds = activeTMCollectionIds.value
  const fileRecordId = activeTMScopeFileId.value
  const segmentId = activeSegment.value.id
  const sourceText = activeSegment.value.source_text
  if (!fileRecordId || !segmentId) {
    toast.warn(t('workbench.messages.noMatchResultAtIndex', { index: index + 1 }))
    return
  }

  const isRequestCurrent = () => activeTMScopeFileId.value === fileRecordId
    && activeSegment.value?.id === segmentId
    && activeSegment.value.source_text === sourceText
    && activeSegmentCanWrite.value
    && activeTMCollectionIds.value === collectionIds

  pageError.value = ''
  try {
    const { data } = await getSegmentTMCandidates(fileRecordId, segmentId, collectionIds)
    if (!isRequestCurrent()) return
    if (data.timed_out && !data.candidates?.[index]) {
      toast.warn('记忆库匹配超时。')
      return
    }
    const candidate = data.candidates?.[index] ?? null
    if (!candidate?.target_text) {
      toast.warn(t('workbench.messages.noMatchResultAtIndex', { index: index + 1 }))
      return
    }
    handleReplaceText(candidate.target_text)
  } catch (error) {
    if (isRequestCurrent()) pageError.value = getErrorMessage(error, t('workbench.errors.sidePanel'))
  }
}

async function toggleActiveSourceTargetEditor() {
  if (!segmentStore.activeSentenceId) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  await nextTick()
  const sentenceId = segmentStore.activeSentenceId
  const activeElement = document.activeElement
  const targetEditor = document.querySelector<HTMLElement>(
    `[data-segment-target="true"][data-sentence-id="${sentenceId}"]`,
  )
  const sourceEditor = document.querySelector<HTMLElement>(
    `.segment-row[data-sentence-id="${sentenceId}"] .segment-row__source-editor`,
  )

  if (sourceEditor && activeElement instanceof Node && sourceEditor.contains(activeElement)) {
    targetEditor?.focus({ preventScroll: true })
    return
  }

  if (targetEditor && activeElement instanceof Node && targetEditor.contains(activeElement)) {
    sourceEditor?.focus({ preventScroll: true })
    return
  }

  targetEditor?.focus({ preventScroll: true })
}

async function toggleGuidelinesPanel() {
  showGuidelinesPanel.value = !showGuidelinesPanel.value
  if (showGuidelinesPanel.value) {
    await nextTick()
    guidelinesEditorRef.value?.focus({ preventScroll: true })
  }
}

function resetSegmentSearch() {
  searchLoadRequestId += 1
  segmentSearchOpen.value = false
  advancedSearchOpen.value = false
  segmentScreeningPopoverOpen.value = false
  segmentDisplayScope.value = 'all'
  sourceSearchQuery.value = ''
  targetSearchQuery.value = ''
  sourceExcludeQuery.value = ''
  targetExcludeQuery.value = ''
  replaceSearchText.value = ''
  searchFuzzyEnabled.value = false
  searchCaseSensitive.value = false
  resetSegmentScreeningFilters()
  searchLoadingAllSegments.value = false
  segmentSearchReturnTarget.value = null
  pendingSegmentSearchReturnPage = null
  retainedEmptyTargetSentenceIds.value = new Set()
}

function buildSegmentSearchReturnTarget(): SegmentSearchReturnTarget | null {
  const sentenceId = segmentStore.activeSentenceId
  if (!sentenceId) {
    return null
  }

  const segment = editorSegments.value.find((item) => segmentKeyOf(item) === sentenceId)
  const displayIndex = typeof segment?.display_index === 'number' && Number.isFinite(segment.display_index)
    ? segment.display_index
    : (segmentOrdinalMap.value.get(sentenceId) ?? null)
  return {
    sentenceId,
    displayIndex,
    page: segmentStore.currentPage,
  }
}

function captureSegmentSearchReturnTarget() {
  if (pendingSegmentSearchReturnPage !== null) {
    captureSegmentSearchReturnPage(pendingSegmentSearchReturnPage)
    return
  }

  const target = buildSegmentSearchReturnTarget()
  if (target || !segmentSearchReturnTarget.value) {
    segmentSearchReturnTarget.value = target
  }
}

function syncSegmentSearchReturnTarget() {
  const target = buildSegmentSearchReturnTarget()
  if (target) {
    segmentSearchReturnTarget.value = target
  }
}

function captureSegmentSearchReturnPage(page = segmentStore.currentPage) {
  const safePage = Number.isFinite(page) && page > 0
    ? Math.trunc(page)
    : segmentStore.currentPage
  segmentSearchReturnTarget.value = {
    sentenceId: null,
    displayIndex: null,
    page: safePage,
  }
}

function clearSegmentSearchFilters() {
  searchLoadRequestId += 1
  segmentDisplayScope.value = 'all'
  advancedSearchOpen.value = false
  sourceSearchQuery.value = ''
  targetSearchQuery.value = ''
  sourceExcludeQuery.value = ''
  targetExcludeQuery.value = ''
  searchFuzzyEnabled.value = false
  searchCaseSensitive.value = false
  resetSegmentScreeningFilters()
  searchLoadingAllSegments.value = false
  retainedEmptyTargetSentenceIds.value = new Set()
}

function resetSegmentScreeningFilters() {
  segmentScreeningDisplayRange.value = 'my_tasks'
  segmentScreeningStatusFilters.value = []
  segmentScreeningMatchFilters.value = []
  segmentScreeningSourceContentFilters.value = []
  segmentScreeningFlagFilters.value = []
  segmentScreeningWorkflowStepIds.value = []
}

function getSegmentScreeningGroupValues(group: SegmentScreeningGroup) {
  if (group === 'status') {
    return segmentScreeningStatusFilters.value
  }
  if (group === 'match') {
    return segmentScreeningMatchFilters.value
  }
  if (group === 'source') {
    return segmentScreeningSourceContentFilters.value
  }
  if (group === 'flag') {
    return segmentScreeningFlagFilters.value
  }
  return segmentScreeningWorkflowStepIds.value
}

function setSegmentScreeningGroupValues(group: SegmentScreeningGroup, values: string[]) {
  const nextValues = Array.from(new Set(values.filter(Boolean)))
  if (group === 'status') {
    segmentScreeningStatusFilters.value = nextValues
  } else if (group === 'match') {
    segmentScreeningMatchFilters.value = nextValues
  } else if (group === 'source') {
    segmentScreeningSourceContentFilters.value = nextValues
  } else if (group === 'flag') {
    segmentScreeningFlagFilters.value = nextValues
  } else {
    segmentScreeningWorkflowStepIds.value = nextValues
  }
}

function isSegmentScreeningChecked(group: SegmentScreeningGroup, value: string) {
  return getSegmentScreeningGroupValues(group).includes(value)
}

function toggleSegmentScreeningFilter(group: SegmentScreeningGroup, value: string, checked: boolean) {
  const currentValues = getSegmentScreeningGroupValues(group)
  if (checked) {
    setSegmentScreeningGroupValues(group, [...currentValues, value])
    return
  }
  setSegmentScreeningGroupValues(group, currentValues.filter((item) => item !== value))
}

function clearSegmentScreeningFilters() {
  searchLoadRequestId += 1
  resetSegmentScreeningFilters()
  searchLoadingAllSegments.value = false
}

function toggleSegmentScreeningPopover() {
  const nextOpen = !segmentScreeningPopoverOpen.value
  segmentScreeningPopoverOpen.value = nextOpen
  if (nextOpen) {
    segmentSearchOpen.value = false
  }
}

async function goToSegmentScreeningNumber() {
  const targetNumber = Number(segmentScreeningNumberInput.value)
  if (!Number.isInteger(targetNumber) || targetNumber <= 0) {
    toast.warn('请输入有效的句段编号。')
    return
  }
  if (segmentStore.matchedSegmentCount > 0 && targetNumber > segmentStore.matchedSegmentCount) {
    toast.warn(`当前筛查范围只有 ${segmentStore.matchedSegmentCount} 个句段。`)
    return
  }
  const targetPage = Math.floor((targetNumber - 1) / segmentStore.pageSize) + 1
  const pageIndex = (targetNumber - 1) % segmentStore.pageSize
  await refreshSegmentPage(targetPage, segmentStore.pageSize)
  const index = Math.min(pageIndex, Math.max(editorSegments.value.length - 1, 0))
  if (index >= 0) {
    await focusEditorSegmentAtIndex(index)
  }
}

async function focusEditorSegmentBySentenceId(sentenceId: string) {
  const index = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === sentenceId)
  if (index < 0) {
    return false
  }
  await focusEditorSegmentAtIndex(index)
  return true
}

function getReturnTargetPage(target: SegmentSearchReturnTarget) {
  if (typeof target.displayIndex === 'number' && Number.isFinite(target.displayIndex) && target.displayIndex >= 0) {
    return Math.floor(target.displayIndex / segmentStore.pageSize) + 1
  }
  return target.page
}

async function resolveSegmentReturnTargetPage(target: SegmentSearchReturnTarget) {
  const localPage = getReturnTargetPage(target)
  if (segmentStore.mergeViewId) {
    return localPage
  }
  if (!target.sentenceId) {
    return localPage
  }
  if (typeof target.displayIndex === 'number' && Number.isFinite(target.displayIndex) && target.displayIndex >= 0) {
    return localPage
  }

  const fileRecordId = segmentStore.activeFileRecordId || segmentStore.fileRecord?.id || props.id
  if (!fileRecordId) {
    resetResourceSearchResults('请选择一个句段后再搜索资源库。')
    return
  }
  if (!fileRecordId) {
    return localPage
  }
  try {
    const { data } = await http.get<SegmentPositionResponse>(
      `/file-records/${fileRecordId}/segments/${encodeURIComponent(target.sentenceId)}/position`,
      { params: { page_size: segmentStore.pageSize } },
    )
    return data.page || localPage
  } catch (error) {
    console.warn('Failed to resolve segment return page:', error)
    return localPage
  }
}

async function restoreSegmentSearchReturnTarget() {
  const target = segmentSearchReturnTarget.value
  segmentSearchReturnTarget.value = null
  if (!hasEditorSegmentFilter.value) {
    if (target?.sentenceId) {
      await focusEditorSegmentBySentenceId(target.sentenceId)
    }
    return
  }

  const targetPage = target ? await resolveSegmentReturnTargetPage(target) : segmentStore.currentPage
  suppressSegmentFilterWatch = true
  clearSegmentSearchFilters()
  await nextTick()
  suppressSegmentFilterWatch = false
  if (segmentStore.fileRecord || segmentStore.mergeViewId) {
    await refreshSegmentPage(targetPage, segmentStore.pageSize)
  }
  if (target?.sentenceId) {
    await focusEditorSegmentBySentenceId(target.sentenceId)
  }
}

async function clearSourceSegmentSearchQuery() {
  const target = segmentSearchReturnTarget.value
  searchLoadRequestId += 1
  searchLoadingAllSegments.value = false
  suppressSegmentFilterWatch = true
  sourceSearchQuery.value = ''
  await nextTick()
  suppressSegmentFilterWatch = false

  const shouldRestoreReturnTarget = !hasEditorSegmentFilter.value
  const targetPage = shouldRestoreReturnTarget && target
    ? await resolveSegmentReturnTargetPage(target)
    : 1
  if (segmentStore.fileRecord || segmentStore.mergeViewId) {
    await refreshSegmentPage(targetPage, segmentStore.pageSize)
  }

  if (shouldRestoreReturnTarget && target?.sentenceId) {
    await focusEditorSegmentBySentenceId(target.sentenceId)
    return
  }

  await nextTick()
  sourceSearchInputRef.value?.focus({ preventScroll: true })
}

async function clearTargetSegmentSearchQuery() {
  const target = segmentSearchReturnTarget.value
  searchLoadRequestId += 1
  searchLoadingAllSegments.value = false
  suppressSegmentFilterWatch = true
  targetSearchQuery.value = ''
  await nextTick()
  suppressSegmentFilterWatch = false

  const shouldRestoreReturnTarget = !hasEditorSegmentFilter.value
  const targetPage = shouldRestoreReturnTarget && target
    ? await resolveSegmentReturnTargetPage(target)
    : 1
  if (segmentStore.fileRecord || segmentStore.mergeViewId) {
    await refreshSegmentPage(targetPage, segmentStore.pageSize)
  }

  if (shouldRestoreReturnTarget && target?.sentenceId) {
    await focusEditorSegmentBySentenceId(target.sentenceId)
    return
  }

  await nextTick()
  targetSearchInputRef.value?.focus({ preventScroll: true })
}

async function closeSegmentSearchPanel() {
  segmentSearchOpen.value = false
  await nextTick()
  await restoreSegmentSearchReturnTarget()
}

function setSegmentDisplayScope(scope: SegmentDisplayScope) {
  if (segmentDisplayScope.value !== scope) {
    retainedEmptyTargetSentenceIds.value = new Set()
  }
  segmentDisplayScope.value = scope
  if (isProofreadingWorkbench.value) {
    try {
      window.localStorage.setItem(
        PROOFREADING_HIDE_UNCHANGED_STORAGE_KEY,
        scope === 'proofreading_changed' ? '1' : '0',
      )
    } catch {}
  }
}

function toggleProofreadingHideUnchanged() {
  setSegmentDisplayScope(proofreadingHideUnchanged.value ? 'all' : 'proofreading_changed')
}

async function jumpToNextProofreadingAlignmentIssue(scope: ProofreadingAlignmentScope) {
  if (proofreadingAlignmentNavigationLoading.value || isMergeWorkbench.value) return
  const fileRecordId = segmentStore.fileRecord?.id || props.id
  if (!fileRecordId) return
  proofreadingAlignmentNavigationLoading.value = true
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) return
    const pageSize = Math.max(segmentStore.pageSize, 1)
    const afterSentenceId = activeSegment.value?.sentence_id || undefined
    const { data } = await http.get<SegmentNextUnconfirmedPositionResponse>(
      `/file-records/${fileRecordId}/segments/next-unconfirmed-position`,
      {
        params: {
          after_sentence_id: afterSentenceId,
          page_size: pageSize,
          wrap: true,
          require_unconfirmed: false,
          scope,
        },
      },
    )
    activeProofreadingAlignmentScope.value = scope
    proofreadingAlignmentNavigationTotal.value = data.matched_count || 0
    if (!data.target) {
      proofreadingAlignmentNavigationIndex.value = 0
      toast.info(scope === 'proofreading_translation_only' ? '没有增译句段。' : '没有漏译句段。')
      return
    }
    proofreadingAlignmentNavigationIndex.value = data.target.index + 1
    const globalIndex = Math.max(data.target.display_index - 1, 0)
    const target = {
      ...data.target,
      index: globalIndex,
      page: Math.floor(globalIndex / pageSize) + 1,
      page_size: pageSize,
      page_index: globalIndex % pageSize,
    }
    if (segmentDisplayScope.value !== 'all') {
      suppressSegmentFilterWatch = true
      setSegmentDisplayScope('all')
      await nextTick()
      suppressSegmentFilterWatch = false
    }
    await focusSegmentPosition(target)
  } catch (error) {
    toast.error({ message: getErrorMessage(error, '无法定位下一条异常句段。') })
  } finally {
    proofreadingAlignmentNavigationLoading.value = false
  }
}

function handleSegmentDisplayScopeChange(event: Event) {
  const value = (event.target as HTMLSelectElement).value as SegmentDisplayScope
  setSegmentDisplayScope(value)
}

function toggleSegmentSummaryScope(scope: SegmentDisplayScope) {
  setSegmentDisplayScope(segmentDisplayScope.value === scope ? 'all' : scope)
}

function retainEmptyTargetSegmentDuringEdit(sentenceId: string, previousTargetText: string | null | undefined) {
  if (segmentDisplayScope.value !== 'empty_target' || !isEmptyTargetForWorkbench(previousTargetText)) {
    return
  }

  retainedEmptyTargetSentenceIds.value = new Set([
    ...retainedEmptyTargetSentenceIds.value,
    sentenceId,
  ])
}

function updateSegmentTarget(
  sentenceId: string,
  targetText: string,
  targetHtml?: string,
  options: UpdateSegmentTargetOptions = {},
) {
  if (isAlignmentWorkbench.value) {
    if (alignmentStructureBusy.value) return
    handleSegmentTargetUpdate(sentenceId, targetText, targetHtml, options)
    return
  }
  // sentenceId 在合并模式下是复合键；按 key 查找句段
  const segment = segmentStore.segments[segmentStore.getSegmentIndex(sentenceId)]
  if (segment && !segment.can_write) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  const hasTargetContentChange = Boolean(
    segment
    && (
      (segment.target_text || '') !== targetText
      || (segment.target_html || null) !== (targetHtml || null)
    ),
  )
  if (options.recordUndo && hasTargetContentChange) {
    recordSegmentEditorUndoBoundary(
      sentenceId,
      options.undoInputType || 'programmaticEdit',
      true,
    )
  }
  retainEmptyTargetSegmentDuringEdit(sentenceId, segment?.target_text)
  segmentStore.updateTarget(sentenceId, targetText, targetHtml, { confirm: options.confirm })
}

function commitActiveSegmentEditorContent(): CommittedSegmentEditorContent | null {
  const segment = activeSegment.value
  if (!segment) {
    return null
  }

  const sentenceId = segmentKeyOf(segment)
  const committed = segmentEditorRowRefs.get(sentenceId)?.commitEditorContent()
  if (committed?.sentenceId === sentenceId) {
    return committed
  }

  return {
    sentenceId,
    text: segment.target_text || '',
    html: segment.target_html || null,
  }
}

async function syncPendingWorkbenchEdits(): Promise<boolean> {
  commitActiveSegmentEditorContent()
  await nextTick()
  return segmentStore.syncToBackend()
}

async function updateSegmentSource(sentenceId: string, sourceText: string) {
  if (isAlignmentWorkbench.value) {
    if (alignmentStructureBusy.value) return
    await handleSegmentSourceUpdate(sentenceId, sourceText)
    return
  }
  const segment = segmentStore.segments.find((item) => segmentKeyOf(item) === sentenceId)
  if (segment && !segment.can_write) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  try {
    await segmentStore.updateSource(sentenceId, sourceText)
  } catch (error) {
    console.error('Failed to update source text:', error)
  }
}

async function updateSegmentTargetLayout(sentenceId: string, targetLayoutText: string) {
  const segment = segmentStore.segments.find((item) => segmentKeyOf(item) === sentenceId)
  if (segment && !segment.can_write) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  try {
    await segmentStore.updateTargetLayoutText(sentenceId, targetLayoutText)
  } catch (error) {
    toast.error({
      title: '标签操作失败',
      message: getErrorMessage(error, '译文可能已发生变化，请重试。'),
    })
  }
}

const protectionUpdating = ref(false)
async function setAutoWriteProtection(state: 'protected' | 'released', keys: string[]) {
  const segments = segmentStore.segments.filter(item => keys.includes(segmentKeyOf(item)) && item.can_write !== false)
  if (!segments.length || protectionUpdating.value) return
  protectionUpdating.value = true
  try {
    if (!await saveNow()) return
    const byFile = new Map<string, Segment[]>()
    for (const segment of segments) {
      const fileId = segment.file_record_id || activeWorkbenchFileId.value || segmentStore.fileRecord?.id || ''
      if (!fileId) continue
      byFile.set(fileId, [...(byFile.get(fileId) || []), segment])
    }
    let conflicts = 0
    for (const [fileId, rows] of byFile) {
      for (let offset = 0; offset < rows.length; offset += 1000) {
        const { data } = await http.post<{ items: Array<{ segment_id: string; error?: string; version?: number;
          auto_write_protection?: Segment['auto_write_protection']; auto_write_protection_reason?: Segment['auto_write_protection_reason'] }> }>(
          `/files/${fileId}/segments/auto-write-protection`, {
            state, items: rows.slice(offset, offset + 1000).map(row => ({ segment_id: row.id, expected_version: row.version })),
          },
        )
        for (const result of data.items) {
          if (result.error) { conflicts += 1; continue }
          const segment = segmentStore.segments.find(row => row.id === result.segment_id)
          if (segment && result.version) {
            segment.version = result.version
            segment.auto_write_protection = result.auto_write_protection
            segment.auto_write_protection_reason = result.auto_write_protection_reason
          }
        }
      }
    }
    if (conflicts) toast.warn(`${conflicts} 条句段因权限或版本变化未更新，请刷新后重试。`)
  } catch (error) {
    toast.error({ title: '保护设置失败', message: getErrorMessage(error, '请刷新后重试。') })
  } finally { protectionUpdating.value = false }
}
function toggleAutoWriteProtection(key: string) {
  const segment = segmentStore.segments.find(item => segmentKeyOf(item) === key)
  if (segment) void setAutoWriteProtection(segment.auto_write_protection === 'protected' ? 'released' : 'protected', [key])
}
function setSelectedAutoWriteProtection(state: 'protected' | 'released') {
  void setAutoWriteProtection(state, [...selectedSentenceIds.value])
}

async function toggleProjectSegmentSync(sentenceId: string, disabled: boolean) {
  const segment = segmentStore.segments.find((item) => segmentKeyOf(item) === sentenceId)
  if (segment && !segment.can_write) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  await segmentStore.setProjectSyncDisabled(sentenceId, disabled)
}

async function toggleSegmentSearchPanel() {
  if (segmentSearchOpen.value) {
    await closeSegmentSearchPanel()
    return
  }

  captureSegmentSearchReturnTarget()
  segmentSearchOpen.value = true
  if (segmentSearchOpen.value) {
    await nextTick()
    sourceSearchInputRef.value?.focus({ preventScroll: true })
  }
}

async function ensureFilteredCorpusLoaded() {
  searchLoadRequestId += 1
  searchLoadingAllSegments.value = false
}

function getCurrentSegmentIndex() {
  if (activeEditorIndex.value === -1) {
    return 0
  }
  return activeEditorIndex.value
}

async function focusEditorSegmentAtIndex(index: number, options: { caretAtEnd?: boolean } = {}) {
  const target = editorSegments.value[index]
  if (!target) {
    return
  }

  segmentStore.setActiveSentence(segmentKeyOf(target))
  if (segmentSearchOpen.value && !hasEditorSegmentFilter.value) {
    syncSegmentSearchReturnTarget()
  }
  await nextTick()
  await virtualListRef.value?.focusIndex(index, '[data-segment-target="true"]', 'nearest')
  if (options.caretAtEnd) {
    await nextTick()
    segmentEditorRowRefs.get(segmentKeyOf(target))?.focusTargetEditorAtEnd()
  }
}

async function focusMatchedSegment(offset: number, options: { caretAtEnd?: boolean } = {}) {
  if (!hasEditorSegmentFilter.value) {
    return
  }

  await ensureFilteredCorpusLoaded()

  const matches = editorSegments.value
  const totalMatches = segmentStore.matchedSegmentCount
  if (!matches.length || totalMatches <= 0) {
    return
  }

  const pageSize = Math.max(segmentStore.pageSize, 1)
  const currentPageStartIndex = Math.max(segmentStore.currentPage - 1, 0) * pageSize
  let targetGlobalIndex = 0
  if (activeEditorIndex.value === -1) {
    targetGlobalIndex = offset >= 0 ? 0 : totalMatches - 1
  } else {
    const currentGlobalIndex = currentPageStartIndex + activeEditorIndex.value
    targetGlobalIndex = (currentGlobalIndex + offset + totalMatches) % totalMatches
  }

  const targetPage = Math.floor(targetGlobalIndex / pageSize) + 1
  const targetPageIndex = targetGlobalIndex % pageSize
  if (targetPage !== segmentStore.currentPage) {
    await refreshSegmentPage(targetPage, pageSize)
  }

  await focusEditorSegmentAtIndex(
    Math.min(targetPageIndex, Math.max(editorSegments.value.length - 1, 0)),
    options,
  )
}

async function focusSegmentByGlobalIndex(
  globalIndex: number,
  options: { caretAtEnd?: boolean } = {},
) {
  const total = segmentStore.matchedSegmentCount
  if (total <= 0) {
    return false
  }

  const pageSize = Math.max(segmentStore.pageSize, 1)
  const boundedIndex = Math.min(Math.max(globalIndex, 0), total - 1)
  const targetPage = Math.floor(boundedIndex / pageSize) + 1
  const targetPageIndex = boundedIndex % pageSize

  if (targetPage !== segmentStore.currentPage) {
    await refreshSegmentPage(targetPage, pageSize, { includeStats: false })
    if (segmentStore.currentPage !== targetPage) {
      return false
    }
  }

  const targetIndex = Math.min(targetPageIndex, Math.max(editorSegments.value.length - 1, 0))
  if (targetIndex < 0) {
    return false
  }
  await focusEditorSegmentAtIndex(targetIndex, options)
  return true
}

function replaceTargetText(targetText: string, replaceAll = false) {
  const regexp = buildTargetReplaceRegExp(replaceAll)
  if (!regexp) {
    return targetText
  }
  return targetText.replace(regexp, replaceSearchText.value)
}

async function replaceCurrentSearchMatch() {
  if (!resolveLiteralSearchKeyword(targetSearchQuery.value)) {
    toast.warn(t('workbench.search.targetRequiredForReplace'))
    return
  }

  await ensureFilteredCorpusLoaded()

  const exactActiveSegment = activeSegment.value && countTargetReplaceOccurrences(activeSegment.value) > 0
    ? activeSegment.value
    : null
  const targetSegment = exactActiveSegment
    || editorSegments.value.find((segment) => countTargetReplaceOccurrences(segment) > 0)

  if (!targetSegment) {
    toast.warn(t('workbench.search.replaceNoMatch'))
    return
  }

  updateSegmentTarget(
    segmentKeyOf(targetSegment),
    replaceTargetText(targetSegment.target_text || '', false),
    undefined,
    { recordUndo: true, undoInputType: 'replaceCurrentSearchMatch' },
  )
  const targetIndex = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === segmentKeyOf(targetSegment))
  if (targetIndex >= 0) {
    await focusEditorSegmentAtIndex(targetIndex)
  }
  toast.success(t('workbench.search.replacedOne'))
}

async function replaceAllSearchMatches() {
  if (!resolveLiteralSearchKeyword(targetSearchQuery.value)) {
    toast.warn(t('workbench.search.targetRequiredForReplace'))
    return
  }

  if (!segmentStore.fileRecord) {
    return
  }

  pageError.value = ''
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }
    const { data } = await http.post<SegmentReplacementResponse>(
      `/file-records/${segmentStore.fileRecord.id}/segments/replace`,
      {
        scope: segmentDisplayScope.value,
        source_query: sourceSearchQuery.value,
        target_query: targetSearchQuery.value,
        source_exclude: sourceExcludeQuery.value,
        target_exclude: targetExcludeQuery.value,
        replace_text: replaceSearchText.value,
        search_fuzzy: searchFuzzyEnabled.value,
        case_sensitive: searchCaseSensitive.value,
        replace_all: true,
        status_filters: [...segmentScreeningStatusFilters.value, ...segmentScreeningFlagFilters.value],
        match_filters: [...segmentScreeningMatchFilters.value],
        source_content_filters: [...segmentScreeningSourceContentFilters.value],
        workflow_step_ids: [...segmentScreeningWorkflowStepIds.value],
        visible_sentence_ids: editorSegments.value.map((segment) => segment.sentence_id),
      },
    )
    if (data.updated_count === 0) {
      toast.warn(t('workbench.search.replaceNoMatch'))
      return
    }
    // 保留替换前的检索结果集和当前位置，仅把服务端最新字段合并到当前页。
    // 用户修改检索条件或主动翻页时，现有逻辑仍会重新执行检索。
    segmentStore.applyServerSegmentPatches(data.segments || [], data.status_stats)
    toast.success(t('workbench.search.replacedAll', {
      count: data.occurrence_count,
      segments: data.updated_count,
    }))
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.save'))
  }
}

async function focusSentenceByOffset(offset: number, options: { caretAtEnd?: boolean } = {}) {
  if (hasEditorSegmentFilter.value) {
    await focusMatchedSegment(offset, options)
    return
  }

  if (!editorSegments.value.length || segmentStore.matchedSegmentCount <= 0) {
    return
  }

  const pageSize = Math.max(segmentStore.pageSize, 1)
  const currentPageStartIndex = Math.max(segmentStore.currentPage - 1, 0) * pageSize
  const targetGlobalIndex = currentPageStartIndex + getCurrentSegmentIndex() + offset
  await focusSegmentByGlobalIndex(targetGlobalIndex, options)
}

function getEditorSegmentDisplayIndex(sentenceId: string, fallbackIndex: number) {
  return segmentOrdinalMap.value.get(sentenceId) ?? fallbackIndex
}

function confirmCurrentSentence() {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return false
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return false
  }
  const targetContent = commitActiveSegmentEditorContent()
  if (!targetContent) {
    return false
  }
  updateSegmentTarget(
    targetContent.sentenceId,
    targetContent.text,
    targetContent.html || undefined,
    { confirm: true },
  )
  return true
}

function findUnconfirmedSegmentIndex(startIndex = 0, endIndex = editorSegments.value.length) {
  const start = Math.max(0, startIndex)
  const end = Math.min(Math.max(endIndex, 0), editorSegments.value.length)
  for (let index = start; index < end; index += 1) {
    if (editorSegments.value[index]?.status !== 'confirmed') {
      return index
    }
  }
  return -1
}

function buildNextUnconfirmedPositionParams(currentSegment: Segment, pageSize: number) {
  const query = getSegmentWindowQuery(segmentStore.currentPage, pageSize, false)
  return {
    after_sentence_id: currentSegment.sentence_id,
    page_size: pageSize,
    wrap: true,
    scope: query.scope,
    source_query: query.sourceQuery,
    target_query: query.targetQuery,
    source_exclude: query.sourceExclude,
    target_exclude: query.targetExclude,
    search_fuzzy: query.searchFuzzy,
    case_sensitive: query.caseSensitive,
    status_filters: query.statusFilters,
    match_filters: query.matchFilters,
    source_content_filters: query.sourceContentFilters,
    workflow_step_ids: query.workflowStepIds,
  }
}

async function focusSegmentPosition(target: SegmentPositionResponse) {
  const pageSize = Math.max(target.page_size || segmentStore.pageSize, 1)
  if (target.page !== segmentStore.currentPage || pageSize !== segmentStore.pageSize) {
    await refreshSegmentPage(target.page, pageSize, { includeStats: false })
  }
  const targetIndex = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === target.sentence_id)
  const fallbackIndex = Math.min(target.page_index, Math.max(editorSegments.value.length - 1, 0))
  const resolvedIndex = targetIndex >= 0 ? targetIndex : fallbackIndex
  if (resolvedIndex < 0) {
    return false
  }
  await focusEditorSegmentAtIndex(resolvedIndex, { caretAtEnd: true })
  return true
}

async function focusNextUnconfirmedSegmentByPosition(currentSegment: Segment) {
  if (isMergeWorkbench.value) {
    return null
  }
  const fileRecordId = segmentStore.fileRecord?.id || props.id
  if (!fileRecordId) {
    return null
  }

  const pageSize = Math.max(segmentStore.pageSize, 1)
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return false
    }
    const { data } = await http.get<SegmentNextUnconfirmedPositionResponse>(
      `/file-records/${fileRecordId}/segments/next-unconfirmed-position`,
      { params: buildNextUnconfirmedPositionParams(currentSegment, pageSize) },
    )
    if (!data.target) {
      toast.info('没有下一个未确认句段。')
      return false
    }
    return focusSegmentPosition(data.target)
  } catch (error) {
    console.warn('Failed to locate next unconfirmed segment:', error)
    return null
  }
}

async function focusNextUnconfirmedSegment(currentIndex: number, currentSegment: Segment | null) {
  if (currentSegment) {
    const positioned = await focusNextUnconfirmedSegmentByPosition(currentSegment)
    if (positioned !== null) {
      return positioned
    }
  }

  const initialPage = segmentStore.currentPage
  const pageSize = Math.max(segmentStore.pageSize, 1)
  const initialMatchedCount = segmentStore.matchedSegmentCount

  let nextIndex = findUnconfirmedSegmentIndex(currentIndex + 1)
  if (nextIndex !== -1) {
    await focusEditorSegmentAtIndex(nextIndex, { caretAtEnd: true })
    return true
  }

  if (hasEditorSegmentFilter.value) {
    await refreshSegmentPage(initialPage, pageSize, { includeStats: false })
    const refreshedStartIndex = Math.min(Math.max(currentIndex, 0), editorSegments.value.length)
    nextIndex = findUnconfirmedSegmentIndex(refreshedStartIndex)
    if (nextIndex !== -1) {
      await focusEditorSegmentAtIndex(nextIndex, { caretAtEnd: true })
      return true
    }
  }

  const total = Math.max(segmentStore.matchedSegmentCount, initialMatchedCount)
  const lastPage = Math.max(1, Math.ceil(total / pageSize))
  for (let page = initialPage + 1; page <= lastPage; page += 1) {
    const previousPage = segmentStore.currentPage
    await refreshSegmentPage(page, pageSize, { includeStats: false })
    if (segmentStore.currentPage === previousPage && page !== previousPage) {
      return false
    }
    nextIndex = findUnconfirmedSegmentIndex(0)
    if (nextIndex !== -1) {
      await focusEditorSegmentAtIndex(nextIndex, { caretAtEnd: true })
      return true
    }
  }

  if (segmentStore.currentPage !== initialPage) {
    await refreshSegmentPage(initialPage, pageSize, { includeStats: false })
  }

  nextIndex = findUnconfirmedSegmentIndex(0, currentIndex)
  if (nextIndex !== -1) {
    await focusEditorSegmentAtIndex(nextIndex, { caretAtEnd: true })
    return true
  }

  return false
}

function toggleConfirmMenu() {
  if (confirmationActionLoading.value || confirmJumpActionLoading.value || segmentStore.totalSegmentCount === 0) {
    return
  }
  openConfirmMenu.value = !openConfirmMenu.value
  openRevisionMenu.value = null
}

function closeConfirmMenu() {
  openConfirmMenu.value = false
}

function handleConfirmCurrentFromMenu() {
  closeConfirmMenu()
  confirmCurrentSentence()
}

function parseConfirmationRangeValue(value: string | number) {
  // number 输入框的 v-model 会自动转成数字，清空时则返回字符串。
  const normalized = String(value).trim()
  if (!normalized) {
    return null
  }
  const numericValue = Number(normalized)
  if (!Number.isInteger(numericValue) || numericValue < 1) {
    return Number.NaN
  }
  return numericValue
}

function resolveConfirmationRange() {
  const startValue = parseConfirmationRangeValue(confirmationRangeStart.value)
  const endValue = parseConfirmationRangeValue(confirmationRangeEnd.value)
  if (Number.isNaN(startValue) || Number.isNaN(endValue)) {
    toast.warn('请输入有效的句段编号范围。')
    return null
  }
  const start = startValue ?? endValue
  const end = endValue ?? startValue
  if (!start || !end) {
    toast.warn('请先输入要确认的句段编号范围。')
    return null
  }
  if (start > end) {
    toast.warn('句段范围起始值不能大于结束值。')
    return null
  }
  if (activeFileSegmentTotal.value > 0 && end > activeFileSegmentTotal.value) {
    toast.warn(`当前文件只有 ${activeFileSegmentTotal.value} 个句段。`)
    return null
  }
  return { start, end }
}

function formatConfirmationRange(start: number, end: number) {
  return start === end ? String(start) : `${start}~${end}`
}

async function refreshProofreadingAfterConfirmation() {
  if (props.mergeViewId) {
    await loadMergeProofreadingContexts()
  } else if (hasWorkflowProofreading.value || isProofreadingWorkbench.value) {
    const fileId = activeWorkbenchFileId.value || props.id
    if (fileId) await loadProofreadingBaselines(fileId)
  }
}

async function confirmAndMoveToNextUnconfirmed() {
  if (confirmJumpActionLoading.value) {
    return
  }
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  const currentSegment = activeSegment.value
  const currentIndex = activeEditorIndex.value
  confirmJumpActionLoading.value = true
  try {
    if (!confirmCurrentSentence()) {
      return
    }

    if (preferencesStore.confirmJumpMode === 'next_segment') {
      await focusSentenceByOffset(1, { caretAtEnd: true })
      return
    }

    if (confirmableSegmentCount.value <= 0) {
      toast.info('当前文件全部句段都已确认。')
      return
    }

    await focusNextUnconfirmedSegment(currentIndex, currentSegment)
  } finally {
    confirmJumpActionLoading.value = false
  }
}

async function handleConfirmRangeSegments() {
  if (confirmationActionLoading.value || confirmJumpActionLoading.value) return
  if (isMergeWorkbench.value && !activeMergeViewFile.value) {
    toast.warn('请先选中一个句段，以确定要确认范围的当前文件。')
    return
  }
  if (isMergeWorkbench.value && activeMergeViewFile.value?.can_write === false) {
    toast.warn('当前文件无可编辑权限。')
    return
  }
  const range = resolveConfirmationRange()
  if (!range) {
    return
  }

  pageError.value = ''
  confirmationActionLoading.value = true
  try {
    const updatedCount = await segmentStore.updateAllSegmentConfirmations('confirm', 'current_file', {
      rangeStart: range.start,
      rangeEnd: range.end,
    })
    const rangeText = formatConfirmationRange(range.start, range.end)
    toast.success(
      updatedCount > 0
        ? `已确认编号 ${rangeText} 范围内 ${updatedCount} 个句段`
        : `编号 ${rangeText} 范围内没有需要确认的句段`,
    )
    closeConfirmMenu()
  } catch (error) {
    pageError.value = getErrorMessage(error, '范围确认失败')
  } finally {
    confirmationActionLoading.value = false
  }
  await refreshProofreadingAfterConfirmation()
}

async function handleConfirmAllSegments(target: LLMMergeTarget = 'current_file') {
  if (confirmationActionLoading.value || confirmJumpActionLoading.value) return
  const isViewTarget = target === 'merge_view'
  const count = isViewTarget ? mergeViewConfirmableSegmentCount.value : confirmableSegmentCount.value
  const scopeText = isViewTarget ? '当前视图' : '当前文件'
  if (count === 0) {
    toast.info(`${scopeText}全部句段都已确认。`)
    closeConfirmMenu()
    return
  }

  pageError.value = ''
  confirmationActionLoading.value = true
  try {
    const updatedCount = await segmentStore.updateAllSegmentConfirmations('confirm', target)
    toast.success(updatedCount > 0 ? `已确认 ${updatedCount} 个句段` : '没有需要确认的句段')
    closeConfirmMenu()
  } catch (error) {
    pageError.value = getErrorMessage(error, '全部确认失败')
  } finally {
    confirmationActionLoading.value = false
  }
  await refreshProofreadingAfterConfirmation()
}

async function handleCancelAllSegmentConfirmations(target: LLMMergeTarget = 'current_file') {
  if (confirmationActionLoading.value || confirmJumpActionLoading.value) return
  const isViewTarget = target === 'merge_view'
  const count = isViewTarget ? mergeViewConfirmedSegmentCount.value : confirmedSegmentCount.value
  const scopeText = isViewTarget ? '当前视图' : '当前文件'
  if (count === 0) {
    toast.info(`${scopeText}没有已确认句段。`)
    closeConfirmMenu()
    return
  }

  closeConfirmMenu()
  const accepted = await confirm({
    title: '取消全部句段的确认状态',
    message: `确定要取消${scopeText}全部 ${count} 个已确认句段的确认状态吗？译文内容会保留，但这些句段将不再显示为已确认。`,
    confirmText: '取消全部确认',
    cancelText: t('common.actions.cancel'),
    danger: true,
  })
  if (!accepted) {
    return
  }

  pageError.value = ''
  confirmationActionLoading.value = true
  try {
    const updatedCount = await segmentStore.updateAllSegmentConfirmations('cancel', target)
    toast.success(updatedCount > 0 ? `已取消确认 ${updatedCount} 个句段` : '没有需要取消确认的句段')
    closeConfirmMenu()
  } catch (error) {
    pageError.value = getErrorMessage(error, '全部取消失败')
  } finally {
    confirmationActionLoading.value = false
  }
  await refreshProofreadingAfterConfirmation()
}

function showRibbonPlaceholder(name: string) {
  toast.info({
    title: t('workbench.ribbon.placeholderTitle'),
    message: t('workbench.ribbon.placeholderMessage', { name }),
  })
}

function buildWorkflowTransitionPayload() {
  const sourceStatuses = [...workflowTransitionForm.source_statuses]
  const hasConfirmed = sourceStatuses.includes('confirmed')
  const hasUnconfirmed = sourceStatuses.some((item) => item !== 'confirmed')
  return {
    from_step_id: workflowTransitionForm.from_step_id,
    target_step_id: workflowTransitionForm.target_step_id,
    all_segments: workflowTransitionForm.all_segments,
    range_start: Number(workflowTransitionForm.range_start || 1),
    range_end: Number(workflowTransitionForm.range_end || workflowTransitionForm.range_start || 1),
    source_status: hasConfirmed && hasUnconfirmed ? 'all' : hasConfirmed ? 'confirmed' : 'unconfirmed',
    source_statuses: sourceStatuses,
    target_status: workflowTransitionForm.target_status,
  }
}

async function refreshWorkflowTransitionPreview() {
  const requestId = ++workflowTransitionPreviewRequest
  workflowTransitionMatchedCount.value = null
  workflowTransitionFiles.value = []
  workflowTransitionResult.value = ''
  workflowTransitionPreviewLoading.value = false
  if (!showWorkflowTransitionDialog.value || !workflowTransitionEndpoint.value
    || !workflowTransitionForm.from_step_id || !workflowTransitionForm.target_step_id
    || !workflowTransitionHasSourceStatus.value) return
  workflowTransitionPreviewLoading.value = true
  try {
    const { data } = await http.post<{ matched_count: number; files?: WorkflowTransitionFileResult[] }>(
      `${workflowTransitionEndpoint.value}/preview`, buildWorkflowTransitionPayload(),
    )
    if (requestId !== workflowTransitionPreviewRequest) return
    workflowTransitionMatchedCount.value = data.matched_count
    workflowTransitionFiles.value = data.files || []
  } catch (error) {
    if (requestId !== workflowTransitionPreviewRequest) return
    toast.error(getErrorMessage(error, '流程预览失败'))
  } finally {
    if (requestId === workflowTransitionPreviewRequest) workflowTransitionPreviewLoading.value = false
  }
}

function openWorkflowTransitionDialog(direction: WorkflowTransitionDirection) {
  if (!canOpenWorkflowTransition.value || (!isMergeWorkbench.value && !activeSegment.value)) {
    toast.warn('当前句段无可流转的编辑权限')
    return
  }
  workflowTransitionDirection.value = direction
  workflowTransitionScope.value = isMergeWorkbench.value ? 'merge_view' : 'current_file'
  workflowTransitionForm.all_segments = true
  workflowTransitionForm.range_start = 1
  workflowTransitionForm.range_end = workflowTransitionSegmentTotal.value || 1
  const candidates = isMergeWorkbench.value ? workflowSourceStepsForDirection(direction) : workflowSteps.value
  workflowTransitionForm.from_step_id = candidates.find((step) => step.id === activeSegment.value?.workflow_step_id)?.id
    || candidates[direction === 'forward' ? 0 : candidates.length - 1]?.id || ''
  workflowTransitionForm.source_status = 'all'
  workflowTransitionForm.source_statuses = ['none', 'exact', 'fuzzy', 'confirmed']
  workflowTransitionForm.target_status = 'unconfirmed'
  const target = workflowTargetSteps.value[direction === 'forward' ? 0 : workflowTargetSteps.value.length - 1]
  if (!target) {
    toast.warn(direction === 'forward' ? '没有可前进的目标流程' : '没有可退回的目标流程')
    return
  }
  workflowTransitionForm.target_step_id = target?.id || ''
  workflowTransitionMatchedCount.value = null
  showWorkflowTransitionDialog.value = true
}

async function submitWorkflowTransition() {
  if (!workflowTransitionEndpoint.value || !workflowTransitionForm.target_step_id
    || workflowTransitionLoading.value || workflowTransitionPreviewLoading.value
    || !workflowTransitionHasSourceStatus.value || !workflowTransitionMatchedCount.value) return
  const endpoint = workflowTransitionEndpoint.value
  const payload = buildWorkflowTransitionPayload()
  workflowTransitionLoading.value = true
  ++workflowTransitionPreviewRequest
  try {
    if (!await syncPendingWorkbenchEdits()) {
      toast.error('待编辑内容保存失败，请保存成功后重试流程流转。')
      return
    }
    const { data } = await http.post<{ updated_count: number; files?: WorkflowTransitionFileResult[] }>(
      endpoint, payload,
    )
    // 提交成功立即清除旧预览，即使后续刷新失败也不能重复提交旧条件。
    workflowTransitionMatchedCount.value = null
    workflowTransitionFiles.value = data.files || []
    const skipped = workflowTransitionFiles.value.filter((file) => file.skipped_reason)
    workflowTransitionResult.value = `已流转 ${data.updated_count} 个句段${skipped.length ? `，跳过 ${skipped.length} 个文件` : ''}`
    toast.success(workflowTransitionResult.value)
    await segmentStore.refreshCurrentSegmentPage()
    const fileId = isMergeWorkbench.value ? activeMergeViewFile.value?.id : segmentStore.fileRecord?.id
    if (fileId) await loadProofreadingBaselines(fileId)
    if (!skipped.length) showWorkflowTransitionDialog.value = false
  } catch (error) {
    toast.error(getErrorMessage(error, '流程流转失败'))
  } finally {
    workflowTransitionLoading.value = false
  }
}

watch(workflowTransitionScope, () => {
  workflowTransitionForm.all_segments = true
  workflowTransitionForm.range_start = 1
  workflowTransitionForm.range_end = workflowTransitionSegmentTotal.value || 1
}, { flush: 'sync' })

watch(
  () => [
    showWorkflowTransitionDialog.value,
    workflowTransitionScope.value,
    workflowTransitionEndpoint.value,
    workflowTransitionForm.all_segments,
    workflowTransitionForm.range_start,
    workflowTransitionForm.range_end,
    workflowTransitionForm.from_step_id,
    workflowTransitionForm.source_statuses.join(','),
    workflowTransitionForm.target_step_id,
    workflowTransitionForm.target_status,
  ],
  () => {
    if (!workflowTransitionLoading.value) void refreshWorkflowTransitionPreview()
  },
  { flush: 'sync' },
)

watch(
  () => [workflowTransitionDirection.value, workflowTransitionForm.from_step_id],
  () => {
    if (!showWorkflowTransitionDialog.value) return
    if (!workflowTargetSteps.value.some((step) => step.id === workflowTransitionForm.target_step_id)) {
      workflowTransitionForm.target_step_id = workflowTargetSteps.value[0]?.id || ''
    }
  },
)

function setCurrentTermQAReport(report: WorkbenchQAResult | null) {
  const normalizedReport = normalizeTermQAReportForCurrentWorkbench(report)
  termQAReport.value = normalizedReport
  setTermQAReportPage(termQAReportPage.value)
  const reportItemIds = new Set(normalizedReport?.items.map((item) => item.id) ?? [])
  if (activeTermQAReportItemId.value && !reportItemIds.has(activeTermQAReportItemId.value)) {
    activeTermQAReportItemId.value = null
  }
  const validIds = new Set(normalizedReport?.items.filter((item) => !item.ignored).map((item) => item.id) ?? [])
  selectedTermQAItemIds.value = new Set(
    [...selectedTermQAItemIds.value].filter((id) => validIds.has(id)),
  )
}

function setTermQAReportPage(page: number) {
  const safePage = Number.isFinite(page) ? Math.trunc(page) : 1
  termQAReportPage.value = Math.min(Math.max(safePage, 1), termQAReportTotalPages.value)
}

function setTermQAReportPageForItem(itemId: string) {
  const itemIndex = filteredTermQAReportItems.value.findIndex((item) => item.id === itemId)
  if (itemIndex === -1) {
    return
  }
  setTermQAReportPage(Math.floor(itemIndex / termQAReportPageSize) + 1)
}

function findNextActiveTermQAReportItemAfter(itemIds: string[]) {
  const items = termQAReport.value?.items || []
  if (items.length === 0) {
    return null
  }
  const ignoredIdSet = new Set(itemIds)
  const ignoredIndexes = items
    .map((item, index) => (ignoredIdSet.has(item.id) ? index : -1))
    .filter((index) => index >= 0)
  const startIndex = ignoredIndexes.length > 0
    ? Math.max(...ignoredIndexes) + 1
    : 0

  for (let offset = 0; offset < items.length; offset += 1) {
    const index = (startIndex + offset) % items.length
    const candidate = items[index]
    if (candidate && !candidate.ignored && !ignoredIdSet.has(candidate.id)) {
      return candidate
    }
  }
  return null
}

function updateCurrentTermQAReportItemsIgnored(itemIds: string[], ignored: boolean) {
  const report = termQAReport.value
  if (!report || itemIds.length === 0) {
    return
  }

  const itemIdSet = new Set(itemIds)
  const ignoredAt = new Date().toISOString()
  let changed = false
  const items = report.items.map((item) => {
    if (!itemIdSet.has(item.id) || item.ignored === ignored) {
      return item
    }
    changed = true
    return {
      ...item,
      ignored,
      status: ignored ? 'ignored' : 'open',
      ignored_at: ignored ? (item.ignored_at || ignoredAt) : null,
      ignored_by_id: ignored ? item.ignored_by_id : null,
      ignored_by_name: ignored ? item.ignored_by_name : null,
    } satisfies WorkbenchQAResultItem
  })
  if (!changed) {
    return
  }

  const ignoredCount = items.filter((item) => item.ignored).length
  termQAReport.value = {
    ...report,
    items,
    active_issue_count: Math.max(items.length - ignoredCount, 0),
    ignored_count: ignoredCount,
  }
  const activeIds = new Set(items.filter((item) => !item.ignored).map((item) => item.id))
  selectedTermQAItemIds.value = new Set(
    [...selectedTermQAItemIds.value].filter((id) => activeIds.has(id)),
  )
  setTermQAReportPage(termQAReportPage.value)
}

watch(
  () => filteredTermQAReportItems.value.length,
  () => setTermQAReportPage(termQAReportPage.value),
)

watch(
  () => termQAReportFilter.value,
  () => setTermQAReportPage(1),
)

watch(
  () => activeWorkbenchProjectId.value,
  () => {
    qualityQASettings.value = null
    qualityQASettingsError.value = ''
    if (showQualityQAAdjustDialog.value) {
      void loadWorkbenchQualityQASettings()
    }
  },
)

function shouldKeepLoadedQAResult(report: WorkbenchQAResult) {
  return report.items.length > 0 || Boolean(report.term_report_id)
}

async function loadLatestTermQAReport(force = false) {
  if (loadingTermQAReport.value && !force) {
    return
  }
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  if (isMergeWorkbench.value && !mergeViewId) {
    return
  }
  if (!isMergeWorkbench.value && !segmentStore.fileRecord) {
    return
  }
  const requestId = ++termQAReportLoadRequestId
  loadingTermQAReport.value = true
  try {
    let data: WorkbenchQAResult
    if (isMergeWorkbench.value) {
      data = await fetchMergeViewQAResult(mergeViewId)
    } else {
      const response = await http.get<WorkbenchQAResult>(
        `/file-records/${segmentStore.fileRecord!.id}/qa-results`,
      )
      data = response.data
    }
    if (requestId === termQAReportLoadRequestId) {
      setCurrentTermQAReport(shouldKeepLoadedQAResult(data) ? data : null)
    }
  } catch (error) {
    if (requestId === termQAReportLoadRequestId) {
      console.error('Failed to load QA result:', error)
      setCurrentTermQAReport(null)
    }
  } finally {
    if (requestId === termQAReportLoadRequestId) {
      loadingTermQAReport.value = false
    }
  }
}

function clearTermQAReportRefreshTimers() {
  for (const timerId of termQAReportRefreshTimers) {
    window.clearTimeout(timerId)
  }
  termQAReportRefreshTimers = []
}

function scheduleTermQAReportRefreshAfterSync() {
  clearTermQAReportRefreshTimers()
  if (!termQAReport.value) {
    return
  }
  for (const delay of TERM_QA_REPORT_REFRESH_DELAYS_MS) {
    const timerId = window.setTimeout(() => {
      termQAReportRefreshTimers = termQAReportRefreshTimers.filter((id) => id !== timerId)
      if (termQAReport.value && !generatingTermQAReport.value) {
        void loadLatestTermQAReport(true)
      }
    }, delay)
    termQAReportRefreshTimers.push(timerId)
  }
}

watch(
  () => segmentStore.lastSyncedAt,
  (syncedAt, previousSyncedAt) => {
    if (!syncedAt || syncedAt === previousSyncedAt) {
      return
    }
    // 句段保存后的本地 QA 在响应返回后异步执行；分两次刷新以同时覆盖
    // 快速保存回显和稍后完成的问题重算，避免下方面板长期显示旧译文/旧问题。
    scheduleTermQAReportRefreshAfterSync()
  },
)

async function generateCurrentTermQAReport() {
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  if (isMergeWorkbench.value && !mergeViewId) {
    return
  }
  if (!isMergeWorkbench.value && !segmentStore.fileRecord) {
    return
  }
  if (generatingTermQAReport.value) {
    return
  }
  generatingTermQAReport.value = true
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }
    let data: WorkbenchQAResult
    if (isMergeWorkbench.value) {
      data = await createMergeViewQAResult(mergeViewId)
    } else {
      const fileRecord = segmentStore.fileRecord
      if (!fileRecord) {
        return
      }
      data = (await http.post<WorkbenchQAResult>(
        `/file-records/${fileRecord.id}/qa-results`,
      )).data
    }
    setCurrentTermQAReport(data)
    setTermQAReportPage(1)
    activeBottomTool.value = 'qa-result'
    await scrollBottomPanelIntoView()
    toast.show({
      tone: data.issue_count > 0 ? 'warn' : 'success',
      title: 'QA 结果已生成',
      message: `发现 ${data.issue_count} 条待检查问题。`,
    })
  } catch (error) {
    toast.error({
      title: 'QA 结果生成失败',
      message: getErrorMessage(error, 'QA 结果生成失败。'),
    })
  } finally {
    generatingTermQAReport.value = false
  }
}

async function openTermQAResult() {
  if (loadingTermQAReport.value || generatingTermQAReport.value) {
    return
  }
  if (activeBottomTool.value === 'qa-result') {
    closeBottomDrawer()
    return
  }
  previewPanelRendering.value = false
  activeBottomTool.value = 'qa-result'
  await scrollBottomPanelIntoView()
  if (termQAReport.value) {
    return
  }
  await generateCurrentTermQAReport()
}

async function clearSegmentFiltersForTermQANavigation() {
  if (!hasEditorSegmentFilter.value) {
    return
  }
  suppressSegmentFilterWatch = true
  resetSegmentSearch()
  await nextTick()
  suppressSegmentFilterWatch = false
}

function toggleTermQAItemSelection(itemId: string, checked: boolean) {
  const next = new Set(selectedTermQAItemIds.value)
  if (checked) {
    next.add(itemId)
  } else {
    next.delete(itemId)
  }
  selectedTermQAItemIds.value = next
}

function handleTermQAItemSelectionChange(itemId: string, event: Event) {
  toggleTermQAItemSelection(itemId, (event.target as HTMLInputElement).checked)
}

function toggleAllActiveTermQAItems(checked: boolean) {
  if (!checked) {
    selectedTermQAItemIds.value = new Set(
      [...selectedTermQAItemIds.value].filter((id) => ignoredTermQAReportItems.value.some((item) => item.id === id)),
    )
    return
  }
  selectedTermQAItemIds.value = new Set([
    ...selectedTermQAItemIds.value,
    ...activeTermQAReportItems.value.map((item) => item.id),
  ])
}

function getTermQAItemDuplicateFingerprint(item: WorkbenchQAResultItem) {
  return JSON.stringify([
    item.source_kind,
    item.rule_key,
    item.message,
    item.detail,
    item.suggestion,
    item.source_text,
    item.target_text,
  ])
}

function resolveTermQAIgnoreItemIds(itemIds: string[], ignored: boolean) {
  const requestedIds = [...new Set(itemIds)]
  const reportItems = termQAReport.value?.items || []
  if (!ignored || !preferencesStore.batchIgnoreIdenticalQA || reportItems.length === 0) {
    return requestedIds
  }

  const requestedIdSet = new Set(requestedIds)
  const duplicateFingerprints = new Set(
    reportItems
      .filter((item) => !item.ignored && requestedIdSet.has(item.id))
      .map(getTermQAItemDuplicateFingerprint),
  )
  if (duplicateFingerprints.size === 0) {
    return requestedIds
  }

  const resolvedIds = new Set(requestedIds)
  for (const item of reportItems) {
    if (!item.ignored && duplicateFingerprints.has(getTermQAItemDuplicateFingerprint(item))) {
      resolvedIds.add(item.id)
    }
  }
  return [...resolvedIds]
}

async function setTermQAReportItemsIgnored(itemIds: string[], ignored: boolean) {
  if (!termQAReport.value || updatingTermQAIgnore.value || itemIds.length === 0) {
    return
  }
  const requestedItemIds = [...new Set(itemIds)]
  const resolvedItemIds = resolveTermQAIgnoreItemIds(requestedItemIds, ignored)
  const autoIncludedCount = Math.max(resolvedItemIds.length - requestedItemIds.length, 0)
  const nextItem = ignored ? findNextActiveTermQAReportItemAfter(resolvedItemIds) : null
  updatingTermQAIgnore.value = true
  try {
    await http.patch(
      '/qa-result-items/ignore',
      {
        item_ids: resolvedItemIds,
        ignored,
      },
    )
    updateCurrentTermQAReportItemsIgnored(resolvedItemIds, ignored)
    if (nextItem) {
      setTermQAReportPageForItem(nextItem.id)
      await focusTermQAReportItem(nextItem)
    }
    if (ignored && autoIncludedCount > 0) {
      toast.success(`已忽略 ${resolvedItemIds.length} 条 QA 问题（自动包含 ${autoIncludedCount} 条相同问题）。`)
    } else {
      toast.success(`${ignored ? '已忽略' : '已恢复'} ${resolvedItemIds.length} 条 QA 问题。`)
    }
  } catch (error) {
    toast.error({
      title: ignored ? '忽略失败' : '恢复失败',
      message: getErrorMessage(error, ignored ? '忽略 QA 问题失败。' : '恢复 QA 问题失败。'),
    })
  } finally {
    updatingTermQAIgnore.value = false
  }
}

async function setSingleTermQAReportItemIgnored(item: WorkbenchQAResultItem, ignored: boolean) {
  await setTermQAReportItemsIgnored([item.id], ignored)
}

async function ignoreSelectedTermQAReportItems() {
  if (selectedActiveTermQAReportItems.value.length === 0) {
    toast.warn('请先选择未忽略的 QA 问题。')
    return
  }
  await setTermQAReportItemsIgnored(
    selectedActiveTermQAReportItems.value.map((item) => item.id),
    true,
  )
}

interface QASafeReviewCandidate {
  candidate_id: string
  item_ids: string[]
  segment_id: string
  sentence_id: string
  rule_labels: string[]
  source_text: string
  original_target_text: string
  original_target_html: string
  suggested_target_text: string
  suggested_target_html: string
  reason: string
  expected_target_hash: string
  expected_target_html_hash: string
  ai_provider: string
  ai_model: string
  review_expires_at: number
  review_token: string
  apply_error?: string
}

interface QASafeManualItem {
  item_ids: string[]
  segment_id: string
  sentence_id: string
  reason: string
  ai_suggested_target_text: string
}

interface WorkbenchQASafeProcessResponse {
  applied_count: number
  skipped_count: number
  updated_segment_count: number
  review_count: number
  review_candidates: QASafeReviewCandidate[]
  manual_count: number
  manual_items: QASafeManualItem[]
}

interface WorkbenchQAReviewedFixResponse {
  applied_count: number
  applied_candidate_ids: string[]
  skipped_count: number
  skipped: Array<{ candidate_id: string; reason: string }>
  updated_segment_count: number
}

function closeQAReviewDialog() {
  if (applyingQAReviewCandidates.value) {
    return
  }
  showQAReviewDialog.value = false
}

function setQAReviewCandidateSelected(candidateId: string, selected: boolean) {
  const next = new Set(selectedQAReviewCandidateIds.value)
  if (selected) {
    next.add(candidateId)
  } else {
    next.delete(candidateId)
  }
  selectedQAReviewCandidateIds.value = next
}

function toggleAllQAReviewCandidates(selected: boolean) {
  selectedQAReviewCandidateIds.value = selected
    ? new Set(
      qaReviewCandidates.value
        .filter((candidate) => !candidate.apply_error)
        .map((candidate) => candidate.candidate_id),
    )
    : new Set()
}

async function focusQAManualItem(item: QASafeManualItem) {
  const reportItem = termQAReport.value?.items.find((candidate) => item.item_ids.includes(candidate.id))
  if (!reportItem) {
    toast.warn('对应 QA 条目已更新，请重新生成 QA 结果。')
    return
  }
  showQAReviewDialog.value = false
  await focusTermQAReportItem(reportItem)
}

async function applyTermQAFixes(items: WorkbenchQAResultItem[], busyItemId: string | null = null) {
  if (applyingTermQAFixes.value || items.length === 0) {
    return
  }
  applyingTermQAFixes.value = true
  termQAFixBusyItemId.value = busyItemId
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }
    const { data } = await http.post<WorkbenchQASafeProcessResponse>(
      '/qa-result-items/apply-fixes',
      { item_ids: items.map((item) => item.id) },
    )
    await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize)
    await loadLatestTermQAReport(true)

    qaReviewCandidates.value = data.review_candidates || []
    qaManualItems.value = data.manual_items || []
    selectedQAReviewCandidateIds.value = new Set(
      qaReviewCandidates.value
        .filter((candidate) => candidate.suggested_target_text !== candidate.original_target_text)
        .map((candidate) => candidate.candidate_id),
    )
    showQAReviewDialog.value = qaReviewCandidates.value.length > 0 || qaManualItems.value.length > 0

    const summary = [
      `已自动修改 ${data.applied_count} 条`,
      `待审核 ${data.review_count} 个句段`,
      `需人工处理 ${data.manual_count} 个句段`,
    ].join('，')
    toast.show({
      tone: data.applied_count > 0 || data.review_count > 0 ? 'success' : 'warn',
      title: 'QA 安全处理完成',
      message: summary,
    })
  } catch (error) {
    toast.error({
      title: 'QA 处理失败',
      message: getErrorMessage(error, '无法完成 QA 安全处理。'),
    })
  } finally {
    applyingTermQAFixes.value = false
    termQAFixBusyItemId.value = null
  }
}

async function applySelectedQAReviewCandidates() {
  const candidates = selectedQAReviewCandidates.value
  if (applyingQAReviewCandidates.value || candidates.length === 0) {
    return
  }
  applyingQAReviewCandidates.value = true
  try {
    const { data } = await http.post<WorkbenchQAReviewedFixResponse>(
      '/qa-result-items/apply-reviewed-fixes',
      {
        candidates: candidates.map((candidate) => ({
          candidate_id: candidate.candidate_id,
          item_ids: candidate.item_ids,
          segment_id: candidate.segment_id,
          expected_target_hash: candidate.expected_target_hash,
          expected_target_html_hash: candidate.expected_target_html_hash,
          suggested_target_text: candidate.suggested_target_text,
          suggested_target_html: candidate.suggested_target_html,
          ai_provider: candidate.ai_provider,
          ai_model: candidate.ai_model,
          review_expires_at: candidate.review_expires_at,
          review_token: candidate.review_token,
        })),
      },
    )
    const appliedIds = new Set(data.applied_candidate_ids || [])
    const skippedById = new Map((data.skipped || []).map((item) => [item.candidate_id, item.reason]))
    qaReviewCandidates.value = qaReviewCandidates.value
      .filter((candidate) => !appliedIds.has(candidate.candidate_id))
      .map((candidate) => ({
        ...candidate,
        apply_error: skippedById.get(candidate.candidate_id),
      }))
    selectedQAReviewCandidateIds.value = new Set(
      [...selectedQAReviewCandidateIds.value].filter((id) => (
        !appliedIds.has(id) && !skippedById.has(id)
      )),
    )
    await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize)
    await loadLatestTermQAReport(true)
    if (qaReviewCandidates.value.length === 0 && qaManualItems.value.length === 0) {
      showQAReviewDialog.value = false
    }
    toast.show({
      tone: data.applied_count > 0 ? 'success' : 'warn',
      title: data.applied_count > 0 ? '审核修改已应用' : '没有应用修改',
      message: `已应用 ${data.applied_count} 个句段，跳过 ${data.skipped_count} 个。`,
    })
  } catch (error) {
    toast.error({
      title: '审核修改失败',
      message: getErrorMessage(error, '无法应用审核后的 QA 建议。'),
    })
  } finally {
    applyingQAReviewCandidates.value = false
  }
}

async function applyAllTermQAFixes() {
  await applyTermQAFixes(termQASafeProcessTargets.value)
}

async function applySingleTermQAFix(item: WorkbenchQAResultItem) {
  await applyTermQAFixes([item], item.id)
}

async function loadWorkbenchQualityQASettings() {
  const projectId = activeWorkbenchProjectId.value
  if (!projectId) {
    qualityQASettings.value = null
    return
  }
  loadingQualityQASettings.value = true
  qualityQASettingsError.value = ''
  try {
    const { data } = await http.get<QualityQASettingsResponse>(
      `/projects/${projectId}/quality-qa-settings`,
    )
    qualityQASettings.value = data
    syncQualityQADraftFromSettings(data)
  } catch (error) {
    qualityQASettingsError.value = getErrorMessage(error, '质量保证设置加载失败。')
  } finally {
    loadingQualityQASettings.value = false
  }
}

async function openQualityQAAdjustDialog() {
  if (!canOpenQualityQAAdjustDialog.value) {
    toast.warn('当前工作台缺少项目信息，无法调整质量保证设置。')
    return
  }
  showQualityQAAdjustDialog.value = true
  if (!qualityQASettings.value && !loadingQualityQASettings.value) {
    await loadWorkbenchQualityQASettings()
  }
}

function closeQualityQAAdjustDialog() {
  if (savingQualityQASettings.value) {
    return
  }
  showQualityQAAdjustDialog.value = false
}

async function saveWorkbenchQualityQASettings() {
  const projectId = activeWorkbenchProjectId.value
  if (!projectId || savingQualityQASettings.value) {
    return false
  }
  savingQualityQASettings.value = true
  qualityQASettingsError.value = ''
  try {
    const { data } = await http.patch<QualityQASettingsResponse>(
      `/projects/${projectId}/quality-qa-settings`,
      {
        rules: buildQualityQARulesPayload(),
        spelling_grammar: {
          enabled: qualityQADraft.rules.spelling_grammar,
        },
      },
    )
    qualityQASettings.value = data
    syncQualityQADraftFromSettings(data)
    toast.success('质量保证设置已保存，可重新生成 QA 结果。')
    return true
  } catch (error) {
    qualityQASettingsError.value = getErrorMessage(error, '质量保证设置保存失败。')
    return false
  } finally {
    savingQualityQASettings.value = false
  }
}

async function submitQualityQAAdjustDialog() {
  const saved = await saveWorkbenchQualityQASettings()
  if (saved) {
    showQualityQAAdjustDialog.value = false
  }
}

async function focusTermQAReportItem(item: WorkbenchQAResultItem) {
  if (locatingTermQAReportItemId.value) {
    return
  }
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  const isMergeMode = Boolean(isMergeWorkbench.value && mergeViewId)
  const fileRecord = segmentStore.fileRecord
  if (!isMergeMode && !fileRecord) {
    return
  }

  activeTermQAReportItemId.value = item.id
  locatingTermQAReportItemId.value = item.id
  let qaTableScrollTop: number | null = null
  try {
    const currentPageIndex = editorSegments.value.findIndex((segment) => (
      isMergeMode
        ? segment.file_record_id === item.file_record_id && segment.sentence_id === item.sentence_id
        : segment.sentence_id === item.sentence_id
    ))
    if (currentPageIndex >= 0) {
      await focusEditorSegmentAtIndex(currentPageIndex, { caretAtEnd: true })
      return
    }

    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }

    let data: SegmentPositionResponse
    if (isMergeMode) {
      data = await fetchMergeViewSegmentPosition(mergeViewId, item.file_record_id, item.sentence_id, {
        pageSize: segmentStore.pageSize,
      })
    } else {
      if (!fileRecord) {
        return
      }
      data = (await http.get<SegmentPositionResponse>(
        `/file-records/${fileRecord.id}/segments/${encodeURIComponent(item.sentence_id)}/position`,
        {
          params: {
            page_size: segmentStore.pageSize,
          },
        },
      )).data
    }
    await clearSegmentFiltersForTermQANavigation()
    qaTableScrollTop = termQAReportTableWrapRef.value?.scrollTop ?? null
    await refreshSegmentPage(data.page, data.page_size)
    const targetIndex = editorSegments.value.findIndex((segment) => (
      isMergeMode
        ? segment.file_record_id === item.file_record_id && segment.sentence_id === item.sentence_id
        : segment.sentence_id === item.sentence_id
    ))
    if (targetIndex === -1) {
      toast.warn('已切换到目标页，但未找到对应句段。')
      return
    }
    await focusEditorSegmentAtIndex(targetIndex, { caretAtEnd: true })
  } catch (error) {
    toast.error({
      title: '跳转 QA 句段失败',
      message: getErrorMessage(error, '无法定位报告中的句段。'),
    })
  } finally {
    locatingTermQAReportItemId.value = null
    if (qaTableScrollTop !== null) {
      await nextTick()
      if (termQAReportTableWrapRef.value) {
        termQAReportTableWrapRef.value.scrollTop = qaTableScrollTop
      }
    }
  }
}

const NUMBER_CHECK_RENDER_STEP = 100

const numberCheckFiles = computed(() => {
  const report = numberCheckReport.value
  if (!report || !isMergeWorkbench.value) {
    return []
  }
  const fileIds = report.file_ids ?? []
  const detailFiles = segmentStore.mergeViewDetail?.files ?? []
  return fileIds.map((fileId) => {
    const file = detailFiles.find((candidate) => candidate.id === fileId)
    const items = report.items.filter((item) => item.file_record_id === fileId)
    return {
      id: fileId,
      name: file?.filename || items[0]?.file_name || fileId,
      count: items.length,
    }
  })
})

const numberCheckFilteredItems = computed(() => {
  const items = (numberCheckReport.value?.items ?? []).filter((item) => (
    numberCheckFileId.value === 'all' || item.file_record_id === numberCheckFileId.value
  ))
  switch (numberCheckFilter.value) {
    case 'program':
      return items.filter((item) => item.status !== 'ignored')
    case 'ai':
      return items.filter((item) => item.ai_checked && !item.ai_is_correct && item.status !== 'ignored')
    case 'source':
      return items.filter((item) => item.ai_source_issues.length > 0 && item.status !== 'ignored')
    case 'modified':
      return items.filter((item) => item.applied)
    case 'ignored':
      return items.filter((item) => item.status === 'ignored')
    default:
      return items
  }
})

const visibleNumberCheckItems = computed(() => (
  numberCheckFilteredItems.value.slice(0, numberCheckVisibleLimit.value)
))

const numberCheckHasMore = computed(() => (
  numberCheckVisibleLimit.value < numberCheckFilteredItems.value.length
))

const numberCheckCountText = computed(() => {
  const total = numberCheckFilteredItems.value.length
  const shown = Math.min(numberCheckVisibleLimit.value, total)
  return `${shown} / ${total}`
})

interface NumberCheckPreviewPart {
  text: string
  mark: boolean
}

function numberCheckPreviewParts(item: NumberCheckReportItem): NumberCheckPreviewPart[] {
  // 预览文本与高亮区间由后端统一计算（与实际写回同一套锚点定位逻辑），
  // 前端只负责按区间切片渲染，不再自行猜测锚点位置。
  const text = item.preview_text || item.target_text || ''
  const spans = item.preview_spans || []
  if (spans.length === 0) {
    return [{ text: text || '未填写', mark: false }]
  }

  const parts: NumberCheckPreviewPart[] = []
  let cursor = 0
  for (const span of spans) {
    if (span.start > cursor) {
      parts.push({ text: text.slice(cursor, span.start), mark: false })
    }
    parts.push({ text: text.slice(span.start, span.end), mark: true })
    cursor = span.end
  }
  if (cursor < text.length) {
    parts.push({ text: text.slice(cursor), mark: false })
  }
  return parts.filter((part) => part.text.length > 0)
}

function onNumberCheckScroll(event: Event) {
  const el = event.target as HTMLElement | null
  if (!el) {
    return
  }
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 200 && numberCheckHasMore.value) {
    numberCheckVisibleLimit.value += NUMBER_CHECK_RENDER_STEP
  }
}

const numberCheckSelectableItems = computed(() => (
  numberCheckFilteredItems.value.filter((item) => item.status !== 'ignored')
))

const selectedNumberCheckItems = computed(() => (
  (numberCheckReport.value?.items ?? []).filter((item) => selectedNumberCheckItemIds.value.has(item.id))
))

const allNumberCheckItemsSelected = computed(() => (
  numberCheckSelectableItems.value.length > 0
  && numberCheckSelectableItems.value.every((item) => selectedNumberCheckItemIds.value.has(item.id))
))

const numberCheckMetaText = computed(() => {
  const report = numberCheckReport.value
  if (!report) {
    return ''
  }
  return [
    `程序 ${report.program_issue_count} 处`,
    report.ai_checked ? `AI ${report.ai_issue_count} 处` : 'AI 未复核',
    `检查 ${report.checked_segments} 句段`,
    formatWorkbenchStatusTime(report.created_at),
  ].filter(Boolean).join(' · ')
})

const canRunNumberCheck = computed(() => {
  if (generatingNumberCheck.value) {
    return false
  }
  if (isMergeWorkbench.value) {
    return Boolean(segmentStore.mergeViewId || props.mergeViewId)
  }
  return Boolean(segmentStore.fileRecord)
})

const numberCheckButtonTitle = computed(() => (
  numberCheckReport.value
    ? `数字专检：${numberCheckReport.value.active_issue_count} 处待处理`
    : '生成数字专检'
))

function getNumberCheckFileName(item: NumberCheckReportItem) {
  if (item.file_name) {
    return item.file_name
  }
  return (
    segmentStore.mergeViewDetail?.files.find((file) => file.id === item.file_record_id)?.filename
    || ''
  )
}

function numberCheckHasCorrection(item: NumberCheckReportItem) {
  if (item.applied) {
    return true
  }
  return (item.preview_spans || []).length > 0
}

function numberCheckAiReasons(item: NumberCheckReportItem): string[] {
  const errors = item.ai_errors || []
  const reasons: string[] = []
  for (const error of errors) {
    const record = error as Record<string, unknown>
    const isSourceConsistent = String(record['is_source_consistent'] ?? '').trim().toLowerCase() === 'true'
    if (isSourceConsistent) {
      continue
    }
    const reason = record['修改理由']
    if (typeof reason === 'string' && reason.trim()) {
      reasons.push(reason.trim())
    }
  }
  return reasons
}

interface NumberCheckStatusTag {
  text: string
  tone: 'ok' | 'warn' | 'muted' | 'done'
}

function numberCheckProgramTag(item: NumberCheckReportItem): NumberCheckStatusTag {
  return item.program_flagged
    ? { text: '程序·疑误', tone: 'warn' }
    : { text: '程序·通过', tone: 'ok' }
}

function numberCheckAiTag(item: NumberCheckReportItem): NumberCheckStatusTag {
  if (!item.ai_checked) {
    return { text: 'AI·未复核', tone: 'muted' }
  }
  if (item.ai_error_status) {
    return { text: 'AI·失败', tone: 'warn' }
  }
  if (!item.ai_is_correct) {
    return { text: 'AI·有误', tone: 'warn' }
  }
  if (item.is_source_consistent) {
    return { text: 'AI·原文问题', tone: 'warn' }
  }
  return { text: 'AI·正确', tone: 'ok' }
}

function numberCheckManualTag(item: NumberCheckReportItem): NumberCheckStatusTag {
  if (item.status === 'ignored') {
    return { text: '人工·已忽略', tone: 'done' }
  }
  if (item.applied) {
    return { text: '人工·已修改', tone: 'done' }
  }
  return { text: '人工·待处理', tone: 'muted' }
}

function numberCheckStatusTags(item: NumberCheckReportItem): NumberCheckStatusTag[] {
  return [
    numberCheckProgramTag(item),
    numberCheckAiTag(item),
    numberCheckManualTag(item),
  ]
}

function setCurrentNumberCheckReport(
  report: NumberCheckReport | null,
  options: { keepPage?: boolean; keepSelection?: boolean } = {},
) {
  numberCheckReport.value = report
  if (!options.keepPage) {
    numberCheckVisibleLimit.value = NUMBER_CHECK_RENDER_STEP
    numberCheckFileId.value = 'all'
  }
  if (!options.keepSelection) {
    selectedNumberCheckItemIds.value = new Set()
  }
}

function setNumberCheckFilter(filter: NumberCheckFilter) {
  numberCheckFilter.value = filter
  numberCheckVisibleLimit.value = NUMBER_CHECK_RENDER_STEP
}

function toggleNumberCheckItemSelection(itemId: string, event: Event) {
  const checked = (event.target as HTMLInputElement | null)?.checked ?? false
  const next = new Set(selectedNumberCheckItemIds.value)
  if (checked) {
    next.add(itemId)
  } else {
    next.delete(itemId)
  }
  selectedNumberCheckItemIds.value = next
}

function toggleAllNumberCheckItems(selected: boolean) {
  const next = new Set(selectedNumberCheckItemIds.value)
  for (const item of numberCheckSelectableItems.value) {
    if (selected) {
      next.add(item.id)
    } else {
      next.delete(item.id)
    }
  }
  selectedNumberCheckItemIds.value = next
}

async function loadNumberCheckReport() {
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  if (isMergeWorkbench.value ? !mergeViewId : !segmentStore.fileRecord) {
    return
  }
  loadingNumberCheck.value = true
  try {
    const report = isMergeWorkbench.value
      ? await fetchMergeViewNumberCheckReport(mergeViewId)
      : await fetchFileNumberCheckReport(segmentStore.fileRecord!.id)
    setCurrentNumberCheckReport(report)
  } catch (error) {
    // 尚无报告时忽略错误
  } finally {
    loadingNumberCheck.value = false
  }
}

async function openNumberCheck() {
  if (loadingNumberCheck.value || generatingNumberCheck.value) {
    return
  }
  if (activeBottomTool.value === 'number-check') {
    closeBottomDrawer()
    return
  }
  previewPanelRendering.value = false
  activeBottomTool.value = 'number-check'
  await scrollBottomPanelIntoView()
  if (!numberCheckReport.value) {
    await loadNumberCheckReport()
  }
}

function resolveNumberCheckGenerateOptions() {
  const model = numberCheckModel.value.trim()
  const provider = model
    ? (llmModelOptions.find((option) => option.id === model)?.provider || 'auto')
    : 'auto'
  return {
    runAi: numberCheckAiEnabled.value,
    aiScope: numberCheckAiScope.value,
    provider,
    model: model || undefined,
  }
}

const numberCheckProgressText = computed(() => {
  const progress = numberCheckProgress.value
  if (!progress) {
    return ''
  }
  if (progress.stage === 'program') {
    return `程序检查 ${progress.programCurrent}/${progress.programTotal}`
  }
  if (progress.stage === 'ai') {
    const head = progress.programDone ? '程序检查已完成 · ' : ''
    return `${head}AI 正在复核 ${progress.aiCurrent}/${progress.aiTotal}`
  }
  return '已完成'
})

const numberCheckProgressPercent = computed(() => {
  const progress = numberCheckProgress.value
  if (!progress) {
    return 0
  }
  const programPct = progress.programTotal ? progress.programCurrent / progress.programTotal : 1
  if (!numberCheckAiEnabled.value) {
    return Math.min(100, Math.round(programPct * 100))
  }
  if (!progress.programDone) {
    return Math.min(50, Math.round(programPct * 50))
  }
  const aiPct = progress.aiTotal ? progress.aiCurrent / progress.aiTotal : (progress.stage === 'done' ? 1 : 0)
  return Math.min(100, Math.round(50 + aiPct * 50))
})

async function generateNumberCheckReport() {
  if (generatingNumberCheck.value || !canRunNumberCheck.value) {
    return
  }
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  showNumberCheckSettings.value = false
  generatingNumberCheck.value = true
  numberCheckProgress.value = {
    stage: 'program',
    programCurrent: 0,
    programTotal: 0,
    programDone: false,
    programIssueCount: 0,
    aiCurrent: 0,
    aiTotal: 0,
  }
  activeBottomTool.value = 'number-check'
  await scrollBottomPanelIntoView()
  try {
    const options = resolveNumberCheckGenerateOptions()
    const params = new URLSearchParams()
    params.set('run_ai', String(options.runAi))
    params.set('ai_scope', options.aiScope)
    params.set('provider', options.provider)
    if (options.model) {
      params.set('model', options.model)
    }
    const base = isMergeWorkbench.value
      ? `/api/merge-views/${mergeViewId}/number-check-reports/stream`
      : `/api/file-records/${segmentStore.fileRecord!.id}/number-check-reports/stream`
    const token = authStore.token
    const response = await fetch(`${base}?${params.toString()}`, {
      method: 'POST',
      headers: {
        Accept: 'text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
    if (!response.ok) {
      throw new Error(`请求失败 (${response.status})`)
    }
    await consumeLLMStream(response, async (event) => {
      const data = event.data as Record<string, unknown>
      const progress = numberCheckProgress.value
      if (!progress) {
        return
      }
      if (event.event === 'program') {
        progress.stage = 'program'
        progress.programCurrent = Number(data.current || 0)
        progress.programTotal = Number(data.total || 0)
      } else if (event.event === 'program_done') {
        progress.programDone = true
        progress.programIssueCount = Number(data.program_issue_count || 0)
        if (options.runAi) {
          progress.stage = 'ai'
        }
      } else if (event.event === 'ai') {
        progress.stage = 'ai'
        progress.aiCurrent = Number(data.current || 0)
        progress.aiTotal = Number(data.total || 0)
      } else if (event.event === 'complete') {
        setCurrentNumberCheckReport(data.report as NumberCheckReport)
        progress.stage = 'done'
      } else if (event.event === 'error') {
        throw new Error(String(data.message || '数字专检失败'))
      }
    })
    toast.show({
      title: '数字专检完成',
      message: numberCheckReport.value
        ? `共 ${numberCheckReport.value.program_issue_count} 处疑似数值问题`
        : '检查完成',
    })
  } catch (error) {
    toast.error({
      title: '数字专检失败',
      message: getErrorMessage(error, '无法生成数字专检结果。'),
    })
  } finally {
    generatingNumberCheck.value = false
    numberCheckProgress.value = null
  }
}

async function runNumberCheckRecheck(itemIds: string[]) {
  if (!numberCheckReport.value || recheckingNumberCheck.value) {
    return
  }
  recheckingNumberCheck.value = true
  try {
    const report = await recheckNumberCheckReport(numberCheckReport.value.id, itemIds)
    setCurrentNumberCheckReport(report, { keepPage: true, keepSelection: true })
    toast.show({ title: 'AI 复核完成', message: `已复核 ${itemIds.length} 项` })
  } catch (error) {
    toast.error({
      title: 'AI 复核失败',
      message: getErrorMessage(error, '无法完成 AI 复核。'),
    })
  } finally {
    recheckingNumberCheck.value = false
  }
}

async function recheckSelectedNumberCheck() {
  const ids = selectedNumberCheckItems.value.map((item) => item.id)
  if (ids.length === 0) {
    return
  }
  await runNumberCheckRecheck(ids)
}

async function refreshAfterNumberCheckChange() {
  try {
    await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize)
  } catch (error) {
    // 编辑器刷新失败不影响报告操作
  }
}

async function applyNumberCheckReportItem(item: NumberCheckReportItem) {
  if (numberCheckItemBusyId.value) {
    return
  }
  numberCheckItemBusyId.value = item.id
  try {
    const report = await applyNumberCheckItem(item.id)
    setCurrentNumberCheckReport(report, { keepPage: true, keepSelection: true })
    await refreshAfterNumberCheckChange()
    toast.show({ title: '已按建议修改译文', message: '锚点替换已应用到当前译文。' })
  } catch (error) {
    toast.error({
      title: '修改失败',
      message: getErrorMessage(error, '无法应用修改建议。'),
    })
  } finally {
    numberCheckItemBusyId.value = null
  }
}

async function restoreNumberCheckReportItem(item: NumberCheckReportItem) {
  if (numberCheckItemBusyId.value) {
    return
  }
  numberCheckItemBusyId.value = item.id
  try {
    const report = await restoreNumberCheckItem(item.id)
    setCurrentNumberCheckReport(report, { keepPage: true, keepSelection: true })
    await refreshAfterNumberCheckChange()
    toast.show({ title: '已恢复原译文', message: '译文已还原到修改前的内容。' })
  } catch (error) {
    toast.error({
      title: '恢复失败',
      message: getErrorMessage(error, '无法恢复译文。'),
    })
  } finally {
    numberCheckItemBusyId.value = null
  }
}

async function ignoreNumberCheckReportItem(item: NumberCheckReportItem, ignored: boolean) {
  if (numberCheckItemBusyId.value) {
    return
  }
  numberCheckItemBusyId.value = item.id
  try {
    const report = await setNumberCheckItemIgnored(item.id, ignored)
    setCurrentNumberCheckReport(report, { keepPage: true, keepSelection: true })
  } catch (error) {
    toast.error({
      title: ignored ? '忽略失败' : '恢复失败',
      message: getErrorMessage(error, '无法更新报告项状态。'),
    })
  } finally {
    numberCheckItemBusyId.value = null
  }
}

const numberCheckApplicableCount = computed(() => (
  (numberCheckReport.value?.items ?? []).filter(
    (item) => item.can_apply && item.status !== 'ignored',
  ).length
))

async function applyAllNumberCheck() {
  if (!numberCheckReport.value || numberCheckBulkBusy.value) {
    return
  }
  const ids = selectedNumberCheckItems.value.map((item) => item.id)
  numberCheckBulkBusy.value = true
  try {
    const report = await applyAllNumberCheckItems(numberCheckReport.value.id, ids)
    setCurrentNumberCheckReport(report, { keepPage: true })
    await refreshAfterNumberCheckChange()
    toast.show({
      title: '一键修改完成',
      message: `已应用 ${report.applied_count} 处修改`,
    })
  } catch (error) {
    toast.error({
      title: '一键修改失败',
      message: getErrorMessage(error, '无法批量应用修改。'),
    })
  } finally {
    numberCheckBulkBusy.value = false
  }
}

async function focusNumberCheckReportItem(item: NumberCheckReportItem) {
  if (locatingNumberCheckItemId.value) {
    return
  }
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  const isMergeMode = Boolean(isMergeWorkbench.value && mergeViewId)
  const fileRecord = segmentStore.fileRecord
  if (!isMergeMode && !fileRecord) {
    return
  }

  locatingNumberCheckItemId.value = item.id
  try {
    const currentPageIndex = editorSegments.value.findIndex((segment) => (
      isMergeMode
        ? segment.file_record_id === item.file_record_id && segment.sentence_id === item.sentence_id
        : segment.sentence_id === item.sentence_id
    ))
    if (currentPageIndex >= 0) {
      await focusEditorSegmentAtIndex(currentPageIndex)
      return
    }

    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }

    let data: SegmentPositionResponse
    if (isMergeMode) {
      data = await fetchMergeViewSegmentPosition(mergeViewId, item.file_record_id, item.sentence_id, {
        pageSize: segmentStore.pageSize,
      })
    } else {
      if (!fileRecord) {
        return
      }
      data = (await http.get<SegmentPositionResponse>(
        `/file-records/${fileRecord.id}/segments/${encodeURIComponent(item.sentence_id)}/position`,
        { params: { page_size: segmentStore.pageSize } },
      )).data
    }
    await clearSegmentFiltersForTermQANavigation()
    await refreshSegmentPage(data.page, data.page_size)
    const targetIndex = editorSegments.value.findIndex((segment) => (
      isMergeMode
        ? segment.file_record_id === item.file_record_id && segment.sentence_id === item.sentence_id
        : segment.sentence_id === item.sentence_id
    ))
    if (targetIndex === -1) {
      toast.warn('已切换到目标页，但未找到对应句段。')
      return
    }
    await focusEditorSegmentAtIndex(targetIndex)
  } catch (error) {
    toast.error({
      title: '跳转句段失败',
      message: getErrorMessage(error, '无法定位报告中的句段。'),
    })
  } finally {
    locatingNumberCheckItemId.value = null
  }
}

const NUMBER_CHECK_RENDER_STEP_STYLE = 100

const styleTagCheckFiles = computed(() => {
  const report = styleTagCheckReport.value
  if (!report || !isMergeWorkbench.value) {
    return []
  }
  const detailFiles = styleTagCheckMergeFiles.value
  return detailFiles.map((file) => {
    const items = report.items.filter((item) => item.file_record_id === file.id)
    return {
      id: file.id,
      name: file.filename,
      count: items.length,
    }
  })
})

const styleTagCheckFilteredItems = computed(() => {
  const items = (styleTagCheckReport.value?.items ?? []).filter((item) => (
    styleTagCheckFileId.value === 'all' || item.file_record_id === styleTagCheckFileId.value
  ))
  if (styleTagCheckFilter.value === 'all') {
    return items
  }
  return items.filter((item) => item.status === styleTagCheckFilter.value)
})

const visibleStyleTagCheckItems = computed(() => (
  styleTagCheckFilteredItems.value.slice(0, styleTagCheckVisibleLimit.value)
))

const styleTagCheckHasMore = computed(() => (
  styleTagCheckVisibleLimit.value < styleTagCheckFilteredItems.value.length
))

const styleTagCheckCountText = computed(() => {
  const total = styleTagCheckFilteredItems.value.length
  const shown = Math.min(styleTagCheckVisibleLimit.value, total)
  return `${shown} / ${total}`
})

function onStyleTagCheckScroll(event: Event) {
  const el = event.target as HTMLElement | null
  if (!el) {
    return
  }
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 200 && styleTagCheckHasMore.value) {
    styleTagCheckVisibleLimit.value += NUMBER_CHECK_RENDER_STEP_STYLE
  }
}

const styleTagCheckSelectableItems = computed(() => (
  styleTagCheckFilteredItems.value.filter((item) => item.status === 'open')
))

const selectedStyleTagCheckItems = computed(() => (
  (styleTagCheckReport.value?.items ?? []).filter((item) => selectedStyleTagCheckItemIds.value.has(item.id))
))

const allStyleTagCheckItemsSelected = computed(() => (
  styleTagCheckSelectableItems.value.length > 0
  && styleTagCheckSelectableItems.value.every((item) => selectedStyleTagCheckItemIds.value.has(item.id))
))

const styleTagCheckMetaText = computed(() => {
  const report = styleTagCheckReport.value
  if (!report) {
    return ''
  }
  return [
    `候选 ${report.candidate_count} 处`,
    report.ai_checked ? `已应用 ${report.applied_count} 处` : 'AI 未标注',
    report.failed_count ? `失败 ${report.failed_count} 处` : '',
    formatWorkbenchStatusTime(report.created_at),
  ].filter(Boolean).join(' · ')
})

const styleTagCheckSupportedExtensions = new Set(['.docx', '.pptx', '.xlsx'])
const styleTagCheckMergeViewId = computed(() => segmentStore.mergeViewId || props.mergeViewId || '')
const styleTagCheckMergeFiles = computed(() => (
  segmentStore.mergeViewDetail?.files.filter((file) => {
    const filename = file.filename.toLowerCase()
    return [...styleTagCheckSupportedExtensions].some((extension) => filename.endsWith(extension))
  }) ?? []
))
const styleTagCheckUnsupportedMergeFiles = computed(() => (
  segmentStore.mergeViewDetail?.files.filter((file) => !styleTagCheckMergeFiles.value.some((supported) => supported.id === file.id)) ?? []
))
const styleTagCheckMergeFileNames = computed(() => styleTagCheckMergeFiles.value.map((file) => file.filename).join('、'))
const styleTagCheckUnsupportedMergeFileNames = computed(() => styleTagCheckUnsupportedMergeFiles.value.map((file) => file.filename).join('、'))

const canRunStyleTagCheck = computed(() => {
  if (generatingStyleTagCheck.value) {
    return false
  }
  if (isMergeWorkbench.value) {
    return Boolean(styleTagCheckMergeViewId.value && styleTagCheckMergeFiles.value.length > 0)
  }
  return Boolean(segmentStore.fileRecord)
})

const styleTagCheckButtonTitle = computed(() => {
  if (isMergeWorkbench.value && styleTagCheckMergeFiles.value.length === 0) {
    return '当前合并视图没有 DOCX 或 PPTX 文件，无法进行样式专检'
  }
  return styleTagCheckReport.value
    ? `样式标记专检：${styleTagCheckReport.value.candidate_count} 处候选`
    : '生成样式标记专检'
})

// ========== 底部 AI 能力下拉（数字专检 / 样式标记专检） ==========
const showAiCapabilityMenu = ref(false)
const aiCapabilityTriggerRef = ref<HTMLButtonElement | null>(null)
const aiCapabilityMenuRef = ref<HTMLElement | null>(null)
const aiCapabilityMenuStyle = ref<Record<string, string>>({})
type AiCapabilityKey = 'number-check' | 'style-tag-check' | 'translation-review'

const isAiCapabilityBusy = computed(() => (
  loadingNumberCheck.value
  || generatingNumberCheck.value
  || loadingStyleTagCheck.value
  || generatingStyleTagCheck.value
))

const aiCapabilityButtonTitle = computed(() => {
  if (activeBottomTool.value === 'number-check') {
    return numberCheckButtonTitle.value
  }
  if (activeBottomTool.value === 'style-tag-check') {
    return styleTagCheckButtonTitle.value
  }
  return 'AI能力：数字专检 / 样式标记专检'
})

// 翻译内容校对独立状态（供 badge 显示）
const translationReviewActiveCount = ref<number | null>(null)

const aiCapabilityBadgeCount = computed(() => {
  if (activeBottomTool.value === 'number-check' && numberCheckReport.value) {
    return numberCheckReport.value.active_issue_count
  }
  if (activeBottomTool.value === 'style-tag-check' && styleTagCheckReport.value) {
    return styleTagCheckReport.value.candidate_count
  }
  if (activeBottomTool.value === 'translation-review') {
    return translationReviewActiveCount.value
  }
  return null
})

function updateAiCapabilityMenuPosition() {
  const trigger = aiCapabilityTriggerRef.value
  if (!trigger) {
    return
  }

  const rect = trigger.getBoundingClientRect()
  const gap = 6
  const viewportPadding = 8
  const menuWidth = 190
  const menuHeight = aiCapabilityMenuRef.value?.offsetHeight ?? 0
  const maxLeft = window.innerWidth - menuWidth - viewportPadding
  const left = Math.min(Math.max(viewportPadding, rect.left), Math.max(viewportPadding, maxLeft))
  const top = Math.max(viewportPadding, rect.top - menuHeight - gap)

  aiCapabilityMenuStyle.value = {
    position: 'fixed',
    top: `${Math.round(top)}px`,
    left: `${Math.round(left)}px`,
    zIndex: '3000',
    minWidth: `${menuWidth}px`,
  }
}

function handleAiCapabilityDocumentClick(event: MouseEvent) {
  const target = event.target
  if (!(target instanceof Node)) {
    closeAiCapabilityMenu()
    return
  }
  if (aiCapabilityTriggerRef.value?.contains(target) || aiCapabilityMenuRef.value?.contains(target)) {
    return
  }
  closeAiCapabilityMenu()
}

function handleAiCapabilityDocumentKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    closeAiCapabilityMenu()
  }
}

function removeAiCapabilityMenuListeners() {
  document.removeEventListener('click', handleAiCapabilityDocumentClick)
  document.removeEventListener('keydown', handleAiCapabilityDocumentKeydown)
  window.removeEventListener('resize', closeAiCapabilityMenu)
  window.removeEventListener('scroll', closeAiCapabilityMenu, true)
}

async function toggleAiCapabilityMenu() {
  if (showAiCapabilityMenu.value) {
    closeAiCapabilityMenu()
    return
  }

  showAiCapabilityMenu.value = true
  updateAiCapabilityMenuPosition()
  document.addEventListener('click', handleAiCapabilityDocumentClick)
  document.addEventListener('keydown', handleAiCapabilityDocumentKeydown)
  window.addEventListener('resize', closeAiCapabilityMenu)
  window.addEventListener('scroll', closeAiCapabilityMenu, true)
  await nextTick()
  updateAiCapabilityMenuPosition()
}

function closeAiCapabilityMenu() {
  if (!showAiCapabilityMenu.value) {
    return
  }
  showAiCapabilityMenu.value = false
  removeAiCapabilityMenuListeners()
}

async function selectAiCapability(key: AiCapabilityKey) {
  closeAiCapabilityMenu()
  if (key === 'number-check') {
    await openNumberCheck()
  } else if (key === 'style-tag-check') {
    await openStyleTagCheck()
  } else {
    // translation-review
    if (activeBottomTool.value === 'translation-review') {
      closeBottomDrawer()
      return
    }
    previewPanelRendering.value = false
    activeBottomTool.value = 'translation-review'
    await scrollBottomPanelIntoView()
  }
}

interface StyleTagCheckStatusTag {
  text: string
  tone: 'ok' | 'warn' | 'muted' | 'done'
}

function styleTagCheckStatusTag(item: StyleTagCheckReportItem): StyleTagCheckStatusTag {
  switch (item.status) {
    case 'applied':
      return { text: '已应用', tone: 'done' }
    case 'rejected':
      return { text: '已拒绝', tone: 'muted' }
    case 'failed':
      return { text: `AI失败·${item.ai_error_status || ''}`, tone: 'warn' }
    case 'open':
      return { text: 'AI已标注·待审校', tone: 'ok' }
    default:
      return { text: '待标注', tone: 'muted' }
  }
}

function styleTagPreviewHtml(text: string, formatMap: Record<string, [string, string]>): string {
  const base = formatMap.base || ['', '']
  const out: string[] = []
  const re = /⟦\s*(\/?)\s*(\d+)\s*⟧/g
  let cursor = 0
  let currentId: string | null = null
  let match: RegExpExecArray | null

  const emit = (piece: string, id: string | null) => {
    if (!piece) return
    const [open, close] = id === null ? base : (formatMap[id] || base)
    out.push(`${open}${escapeStyleTagCheckHtml(piece)}${close}`)
  }

  while ((match = re.exec(text)) !== null) {
    emit(text.slice(cursor, match.index), currentId)
    cursor = match.index + match[0].length
    currentId = match[1] ? null : match[2]
  }
  emit(text.slice(cursor), currentId)
  return out.join('')
}

function escapeStyleTagCheckHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function styleTagCheckSourcePreviewHtml(item: StyleTagCheckReportItem): string {
  return styleTagPreviewHtml(item.source_layout_text, item.format_map)
}

function styleTagCheckSuggestedPreviewHtml(item: StyleTagCheckReportItem): string {
  const suggested = item.status === 'applied'
    ? (item.suggested_target_layout_text || '')
    : (item.suggested_target_layout_text || '')
  if (!suggested) {
    return ''
  }
  return styleTagPreviewHtml(suggested, item.format_map)
}

function setCurrentStyleTagCheckReport(
  report: StyleTagCheckReport | null,
  options: { keepPage?: boolean; keepSelection?: boolean } = {},
) {
  styleTagCheckReport.value = report
  if (!options.keepPage) {
    styleTagCheckVisibleLimit.value = NUMBER_CHECK_RENDER_STEP_STYLE
    styleTagCheckFileId.value = 'all'
  }
  if (!options.keepSelection) {
    selectedStyleTagCheckItemIds.value = new Set()
  }
}

function setStyleTagCheckFilter(filter: StyleTagCheckFilter) {
  styleTagCheckFilter.value = filter
  styleTagCheckVisibleLimit.value = NUMBER_CHECK_RENDER_STEP_STYLE
}

function toggleStyleTagCheckItemSelection(itemId: string, event: Event) {
  const checked = (event.target as HTMLInputElement | null)?.checked ?? false
  const next = new Set(selectedStyleTagCheckItemIds.value)
  if (checked) {
    next.add(itemId)
  } else {
    next.delete(itemId)
  }
  selectedStyleTagCheckItemIds.value = next
}

function toggleAllStyleTagCheckItems(selected: boolean) {
  const next = new Set(selectedStyleTagCheckItemIds.value)
  for (const item of styleTagCheckSelectableItems.value) {
    if (selected) {
      next.add(item.id)
    } else {
      next.delete(item.id)
    }
  }
  selectedStyleTagCheckItemIds.value = next
}

async function loadStyleTagCheckReport() {
  const mergeViewId = styleTagCheckMergeViewId.value
  if (isMergeWorkbench.value && !mergeViewId) {
    return
  }
  if (!isMergeWorkbench.value && !segmentStore.fileRecord) {
    return
  }
  loadingStyleTagCheck.value = true
  try {
    const report = isMergeWorkbench.value
      ? await fetchMergeViewStyleTagCheckReport(mergeViewId)
      : await fetchFileStyleTagCheckReport(segmentStore.fileRecord!.id)
    setCurrentStyleTagCheckReport(report)
  } catch (error) {
    // 尚无报告时忽略错误
  } finally {
    loadingStyleTagCheck.value = false
  }
}

async function openStyleTagCheck() {
  if (loadingStyleTagCheck.value || generatingStyleTagCheck.value) {
    return
  }
  if (activeBottomTool.value === 'style-tag-check') {
    closeBottomDrawer()
    return
  }
  previewPanelRendering.value = false
  activeBottomTool.value = 'style-tag-check'
  await scrollBottomPanelIntoView()
  if (!styleTagCheckReport.value) {
    await loadStyleTagCheckReport()
  }
}

function resolveStyleTagCheckGenerateOptions() {
  const model = styleTagCheckModel.value.trim()
  const provider = model
    ? (llmModelOptions.find((option) => option.id === model)?.provider || 'auto')
    : 'auto'
  return {
    runAi: true,
    provider,
    model: model || undefined,
  }
}

async function generateStyleTagCheckReport() {
  if (generatingStyleTagCheck.value || !canRunStyleTagCheck.value) {
    return
  }
  const mergeViewId = styleTagCheckMergeViewId.value
  if (!isMergeWorkbench.value && !segmentStore.fileRecord) {
    return
  }
  generatingStyleTagCheck.value = true
  activeBottomTool.value = 'style-tag-check'
  await scrollBottomPanelIntoView()
  try {
    const options = resolveStyleTagCheckGenerateOptions()
    const report = isMergeWorkbench.value
      ? await createMergeViewStyleTagCheckReport(mergeViewId, options)
      : await createFileStyleTagCheckReport(segmentStore.fileRecord!.id, options)
    setCurrentStyleTagCheckReport(report)
    toast.show({
      title: '样式标记专检完成',
      message: `已检查 ${report.total_segments} 个句段，发现 ${report.candidate_count} 处样式候选`,
    })
  } catch (error) {
    toast.error({
      title: '样式标记专检失败',
      message: getErrorMessage(error, '无法生成样式标记专检结果。'),
    })
  } finally {
    generatingStyleTagCheck.value = false
  }
}

async function recheckSelectedStyleTagCheck() {
  const ids = selectedStyleTagCheckItems.value.map((item) => item.id)
  if (ids.length === 0 || !styleTagCheckReport.value || recheckingStyleTagCheck.value) {
    return
  }
  recheckingStyleTagCheck.value = true
  try {
    const options = resolveStyleTagCheckGenerateOptions()
    const report = await recheckStyleTagCheckReport(styleTagCheckReport.value.id, ids, options)
    setCurrentStyleTagCheckReport(report, { keepPage: true, keepSelection: true })
    toast.show({ title: 'AI 重新标注完成', message: `已重新标注 ${ids.length} 项` })
  } catch (error) {
    toast.error({
      title: 'AI 重新标注失败',
      message: getErrorMessage(error, '无法完成 AI 重新标注。'),
    })
  } finally {
    recheckingStyleTagCheck.value = false
  }
}

async function rerunStyleTagCheckReportItem(item: StyleTagCheckReportItem) {
  if (styleTagCheckItemBusyId.value) {
    return
  }
  styleTagCheckItemBusyId.value = item.id
  try {
    const options = resolveStyleTagCheckGenerateOptions()
    const report = await rerunStyleTagCheckItem(item.id, options)
    setCurrentStyleTagCheckReport(report, { keepPage: true, keepSelection: true })
  } catch (error) {
    toast.error({
      title: '重新标注失败',
      message: getErrorMessage(error, '无法重新标注该项。'),
    })
  } finally {
    styleTagCheckItemBusyId.value = null
  }
}

async function refreshAfterStyleTagCheckChange() {
  try {
    await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize)
  } catch (error) {
    // 编辑器刷新失败不影响报告操作
  }
}

async function applyStyleTagCheckReportItem(item: StyleTagCheckReportItem) {
  if (styleTagCheckItemBusyId.value) {
    return
  }
  styleTagCheckItemBusyId.value = item.id
  try {
    const report = await applyStyleTagCheckItem(item.id)
    setCurrentStyleTagCheckReport(report, { keepPage: true, keepSelection: true })
    await refreshAfterStyleTagCheckChange()
    toast.show({ title: '已应用样式标注', message: '译文样式预览已更新，纯译文未受影响。' })
  } catch (error) {
    toast.error({
      title: '应用失败',
      message: getErrorMessage(error, '无法应用样式标注建议。'),
    })
  } finally {
    styleTagCheckItemBusyId.value = null
  }
}

async function rejectStyleTagCheckReportItem(item: StyleTagCheckReportItem) {
  if (styleTagCheckItemBusyId.value) {
    return
  }
  styleTagCheckItemBusyId.value = item.id
  try {
    const report = await rejectStyleTagCheckItem(item.id)
    setCurrentStyleTagCheckReport(report, { keepPage: true, keepSelection: true })
  } catch (error) {
    toast.error({
      title: '操作失败',
      message: getErrorMessage(error, '无法拒绝该建议。'),
    })
  } finally {
    styleTagCheckItemBusyId.value = null
  }
}

async function restoreStyleTagCheckReportItem(item: StyleTagCheckReportItem) {
  if (styleTagCheckItemBusyId.value) {
    return
  }
  styleTagCheckItemBusyId.value = item.id
  try {
    const report = await restoreStyleTagCheckItem(item.id)
    setCurrentStyleTagCheckReport(report, { keepPage: true, keepSelection: true })
    await refreshAfterStyleTagCheckChange()
    toast.show({ title: '已恢复', message: '样式标注已恢复到应用前的状态。' })
  } catch (error) {
    toast.error({
      title: '恢复失败',
      message: getErrorMessage(error, '无法恢复该项。'),
    })
  } finally {
    styleTagCheckItemBusyId.value = null
  }
}

const styleTagCheckApplicableCount = computed(() => (
  (styleTagCheckReport.value?.items ?? []).filter((item) => item.status === 'open').length
))

async function applyAllStyleTagCheck() {
  if (!styleTagCheckReport.value || styleTagCheckBulkBusy.value) {
    return
  }
  const ids = selectedStyleTagCheckItems.value.map((item) => item.id)
  styleTagCheckBulkBusy.value = true
  try {
    const report = await applyAllStyleTagCheckItems(styleTagCheckReport.value.id, ids)
    setCurrentStyleTagCheckReport(report, { keepPage: true })
    await refreshAfterStyleTagCheckChange()
    toast.show({
      title: '一键应用完成',
      message: `已应用 ${report.applied_count} 处标注`,
    })
  } catch (error) {
    toast.error({
      title: '一键应用失败',
      message: getErrorMessage(error, '无法批量应用标注。'),
    })
  } finally {
    styleTagCheckBulkBusy.value = false
  }
}

async function focusStyleTagCheckReportItem(item: StyleTagCheckReportItem) {
  if (locatingStyleTagCheckItemId.value) {
    return
  }
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  const isMergeMode = Boolean(isMergeWorkbench.value && mergeViewId)
  const fileRecord = segmentStore.fileRecord
  if (!isMergeMode && !fileRecord) {
    return
  }

  locatingStyleTagCheckItemId.value = item.id
  try {
    const currentPageIndex = editorSegments.value.findIndex((segment) => (
      isMergeMode
        ? segment.file_record_id === item.file_record_id && segment.sentence_id === item.sentence_id
        : segment.sentence_id === item.sentence_id
    ))
    if (currentPageIndex >= 0) {
      await focusEditorSegmentAtIndex(currentPageIndex)
      return
    }

    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }

    let data: SegmentPositionResponse
    if (isMergeMode) {
      data = await fetchMergeViewSegmentPosition(mergeViewId, item.file_record_id, item.sentence_id, {
        pageSize: segmentStore.pageSize,
      })
    } else {
      if (!fileRecord) {
        return
      }
      data = (await http.get<SegmentPositionResponse>(
        `/file-records/${fileRecord.id}/segments/${encodeURIComponent(item.sentence_id)}/position`,
        { params: { page_size: segmentStore.pageSize } },
      )).data
    }
    await clearSegmentFiltersForTermQANavigation()
    await refreshSegmentPage(data.page, data.page_size)
    const targetIndex = editorSegments.value.findIndex((segment) => (
      isMergeMode
        ? segment.file_record_id === item.file_record_id && segment.sentence_id === item.sentence_id
        : segment.sentence_id === item.sentence_id
    ))
    if (targetIndex === -1) {
      toast.warn('已切换到目标页，但未找到对应句段。')
      return
    }
    await focusEditorSegmentAtIndex(targetIndex)
  } catch (error) {
    toast.error({
      title: '跳转句段失败',
      message: getErrorMessage(error, '无法定位报告中的句段。'),
    })
  } finally {
    locatingStyleTagCheckItemId.value = null
  }
}

async function downloadCurrentTermQAReport() {
  if (!termQAReport.value || downloadingTermQAReport.value) {
    return
  }
  downloadingTermQAReport.value = true
  try {
    const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
    const exportUrl = isMergeWorkbench.value
      ? `/merge-views/${mergeViewId}/qa-results/export-xlsx`
      : `/file-records/${segmentStore.fileRecord?.id}/qa-results/export-xlsx`
    const response = await http.get(exportUrl, {
      responseType: 'blob',
    })
    downloadBlob(
      response.data,
      resolveDownloadFilename(
        response.headers['content-disposition'],
        `qa-result-${termQAReport.value.id}.xlsx`,
      ),
    )
  } catch (error) {
    toast.error({
      title: 'QA 结果导出失败',
      message: getErrorMessage(error, 'QA 结果导出失败。'),
    })
  } finally {
    downloadingTermQAReport.value = false
  }
}

function setSegmentEditorRowRef(sentenceId: string, instance: Element | ComponentPublicInstance | null) {
  if (instance) {
    segmentEditorRowRefs.set(sentenceId, instance as SegmentEditorRowPublic)
  } else {
    segmentEditorRowRefs.delete(sentenceId)
  }
}

function getActiveSegmentEditorRow() {
  const sentenceId = segmentStore.activeSentenceId
  return sentenceId ? segmentEditorRowRefs.get(sentenceId) || null : null
}

function recordSegmentEditorUndoBoundary(
  sentenceId: string,
  inputType: string,
  preserveNextTargetSync = false,
) {
  return segmentEditorRowRefs.get(sentenceId)?.recordEditorUndoBoundary({
    inputType,
    preserveNextTargetSync,
  }) ?? false
}

function recordActiveSegmentEditorUndoBoundary(inputType: string, preserveNextTargetSync = false) {
  const sentenceId = segmentStore.activeSentenceId
  return sentenceId
    ? recordSegmentEditorUndoBoundary(sentenceId, inputType, preserveNextTargetSync)
    : false
}

function undoActiveSegmentEdit() {
  if (isAlignmentWorkbench.value) {
    void undoAlignmentWorkbench()
    return
  }
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  const applied = getActiveSegmentEditorRow()?.undoEditorChange() ?? false
  if (!applied) {
    toast.warn('当前句段没有可撤回的编辑。')
  }
}

function redoActiveSegmentEdit() {
  if (isAlignmentWorkbench.value) {
    void redoAlignmentWorkbench()
    return
  }
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  const applied = getActiveSegmentEditorRow()?.redoEditorChange() ?? false
  if (!applied) {
    toast.warn('当前句段没有可恢复的编辑。')
  }
}

// ========== 拆分/合并句段 ==========

const selectedSentenceIds = ref<Set<string>>(new Set())
const segmentSelectionAnchorId = ref<string | null>(null)
const allPageSegmentsSelected = computed(() => editorSegments.value.length > 0
  && editorSegments.value.every(segment => selectedSentenceIds.value.has(segmentKeyOf(segment))))

function togglePageSegmentSelection() {
  if (allPageSegmentsSelected.value) {
    selectedSentenceIds.value = new Set()
    segmentSelectionAnchorId.value = null
    return
  }
  selectedSentenceIds.value = new Set(editorSegments.value.map(segmentKeyOf))
  segmentSelectionAnchorId.value = editorSegments.value[0] ? segmentKeyOf(editorSegments.value[0]) : null
}

function clearSegmentSelection() {
  selectedSentenceIds.value = new Set()
  segmentSelectionAnchorId.value = null
}

// 翻页或筛选后移除不在当前列表中的选择，避免批量操作误包含隐藏句段。
watch(() => editorSegments.value.map(segmentKeyOf), keys => {
  const visibleKeys = new Set(keys)
  if ([...selectedSentenceIds.value].some(key => !visibleKeys.has(key))) {
    selectedSentenceIds.value = new Set([...selectedSentenceIds.value].filter(key => visibleKeys.has(key)))
  }
  if (segmentSelectionAnchorId.value && !visibleKeys.has(segmentSelectionAnchorId.value)) {
    segmentSelectionAnchorId.value = null
  }
})
const lastSourceCaretOffset = ref<number | null>(null)

// 判断当前文件是否为 CAD 文件（DWG/DXF）
const isCadFile = computed(() => {
  const filename = segmentStore.fileRecord?.filename || ''
  const ext = filename.substring(filename.lastIndexOf('.')).toLowerCase()
  return ext === '.dwg' || ext === '.dxf'
})

const isDocumentPairProofreading = computed(() => (
  isProofreadingWorkbench.value && proofreadingContext.value?.batch_kind === 'document_pair'
))
const isAlignmentWorkbench = computed(() => {
  const stage = proofreadingContext.value?.workflow_stage
  if (stage === 'alignment') return true
  if (stage === 'proofreading' || stage === 'import') return false
  return route.query.mode === 'alignment' && (
    !workbenchModeResolved.value || isDocumentPairProofreading.value
  )
})
const canReopenAlignment = computed(() => (
  isDocumentPairProofreading.value
  && proofreadingContext.value?.workflow_stage === 'proofreading'
  && proofreadingContext.value?.batch_status === 'ready'
))
const reopenAlignmentDisabledReason = computed(() => {
  if (!isDocumentPairProofreading.value || proofreadingContext.value?.workflow_stage !== 'proofreading') {
    return ''
  }
  if (proofreadingContext.value?.batch_status === 'ready') return ''
  return '已开始校对生成，不能退回对齐，以免覆盖已有校对成果。'
})

const alignmentAdvancing = ref(false)
const alignmentOperations = useAlignmentStructureOperations({
  flush: flushAlignmentTextPatches,
  expectedIds: async (order, before) => {
    const local = segmentStore.segments.filter(item => typeof item.alignment_pair_order === 'number'
      && item.alignment_pair_order >= order && item.alignment_pair_order < order + before.length)
      .sort((left, right) => left.alignment_pair_order! - right.alignment_pair_order!)
    let rows = local.map(item => ({ id: item.alignment_pair_id!, ...alignmentReplacement(item) }))
    if (rows.length !== before.length) {
      const pageSize = 100
      rows = []
      for (let page = Math.floor(order / pageSize) + 1; rows.length < before.length; page++) {
        const data = await listAlignmentPairs(proofreadingContext.value!.batch_id, { page, page_size: pageSize })
        const window = data.items.filter(item => item.pair_order >= order && item.pair_order < order + before.length)
        rows.push(...window)
        if (!data.items.length || page * pageSize >= order + before.length) break
      }
    }
    if (rows.length !== before.length || rows.some((item, index) => (
      JSON.stringify(item.src_indices) !== JSON.stringify(before[index].src_indices)
      || JSON.stringify(item.tgt_indices) !== JSON.stringify(before[index].tgt_indices)
      || item.source_text !== before[index].source_text || item.target_text !== before[index].target_text
    ))) throw new Error('对齐配对已变化，请刷新后重试。')
    return rows.map(item => item.id)
  },
  replace: async (order, before, after, ids) => {
    const result = await replaceAlignmentPairRange(proofreadingContext.value!.batch_id, {
      start_order: order, delete_count: before.length, replacements: after, expected_pair_ids: ids,
      expected_texts: before.map(item => ({ source_text: item.source_text || '', target_text: item.target_text || '' })),
    })
    selectedSentenceIds.value = new Set()
    return result.items
  },
  refresh: refreshAlignmentOperation,
  success: message => toast.success({ message }),
  error: (error, fallback) => toast.error({ message: getErrorMessage(error, fallback) }),
})
const alignmentUndoStack = alignmentOperations.undoStack
const alignmentRedoStack = alignmentOperations.redoStack
const alignmentRefreshPending = alignmentOperations.pendingRefresh
const alignmentStructureBusy = computed(() => alignmentAdvancing.value || alignmentOperations.busy.value || Boolean(alignmentRefreshPending.value) || proofreadingExporting.value)
const proofreadingExportBlocked = computed(() => (
  proofreadingExporting.value || exporting.value || manualSaving.value || Boolean(mergeExportActive.value)
  || (!props.mergeViewId && !proofreadingContext.value?.batch_id)
  || (!props.mergeViewId && ['aligning', 'queued', 'running', 'canceling'].includes(proofreadingContext.value?.batch_status || ''))
  || (isAlignmentWorkbench.value && alignmentStructureBusy.value)
))
type AlignmentTextPatch = { source_text?: string; target_text?: string }
const pendingAlignmentTextPatches = new Map<string, AlignmentTextPatch>()
const alignmentTextSaveTimers = new Map<string, number>()
const alignmentTextSavePromises = new Set<Promise<void>>()
const alignmentTextRequestsByPair = new Map<string, Promise<void>>()

function alignmentSegmentByKey(sentenceId: string) {
  return segmentStore.segments.find(item => segmentKeyOf(item) === sentenceId)
}

async function persistAlignmentTextPatch(pairId: string) {
  const inFlight = alignmentTextRequestsByPair.get(pairId)
  if (inFlight) {
    await inFlight
    return persistAlignmentTextPatch(pairId)
  }
  const payload = pendingAlignmentTextPatches.get(pairId)
  if (!payload) return
  pendingAlignmentTextPatches.delete(pairId)
  const request = updateAlignmentPairText(pairId, payload).then(() => undefined)
  alignmentTextSavePromises.add(request)
  alignmentTextRequestsByPair.set(pairId, request)
  try {
    await request
  } catch (error) {
    pendingAlignmentTextPatches.set(pairId, {
      ...payload,
      ...(pendingAlignmentTextPatches.get(pairId) || {}),
    })
    throw error
  } finally {
    alignmentTextSavePromises.delete(request)
    alignmentTextRequestsByPair.delete(pairId)
  }
}

function queueAlignmentTextPatch(pairId: string, payload: AlignmentTextPatch) {
  pendingAlignmentTextPatches.set(pairId, {
    ...(pendingAlignmentTextPatches.get(pairId) || {}),
    ...payload,
  })
  const previousTimer = alignmentTextSaveTimers.get(pairId)
  if (previousTimer != null) window.clearTimeout(previousTimer)
  alignmentTextSaveTimers.set(pairId, window.setTimeout(() => {
    alignmentTextSaveTimers.delete(pairId)
    void persistAlignmentTextPatch(pairId).catch((error) => {
      toast.error({ message: getErrorMessage(error, '对齐文本保存失败，请重试。') })
    })
  }, 600))
}

async function flushAlignmentTextPatches() {
  if (isAlignmentWorkbench.value) {
    commitActiveSegmentEditorContent()
    await nextTick()
  }
  for (const timer of alignmentTextSaveTimers.values()) window.clearTimeout(timer)
  alignmentTextSaveTimers.clear()
  let succeeded = true
  while (pendingAlignmentTextPatches.size || alignmentTextSavePromises.size) {
    const pendingIds = [...pendingAlignmentTextPatches.keys()]
    const newRequests = pendingIds.map(pairId => persistAlignmentTextPatch(pairId))
    const results = await Promise.allSettled([...alignmentTextSavePromises, ...newRequests])
    if (results.some(result => result.status === 'rejected')) {
      succeeded = false
      break
    }
  }
  return succeeded
}

function handleSegmentTargetUpdate(
  sentenceId: string,
  targetText: string,
  targetHtml?: string,
  options: UpdateSegmentTargetOptions = {},
) {
  if (!isAlignmentWorkbench.value) {
    updateSegmentTarget(sentenceId, targetText, targetHtml, options)
    return
  }
  const segment = alignmentSegmentByKey(sentenceId)
  if (!segment?.alignment_pair_id) return
  segment.target_text = targetText
  segment.target_html = null
  queueAlignmentTextPatch(segment.alignment_pair_id, { target_text: targetText })
}

async function handleSegmentSourceUpdate(sentenceId: string, sourceText: string) {
  if (!isAlignmentWorkbench.value) {
    await updateSegmentSource(sentenceId, sourceText)
    return
  }
  const segment = alignmentSegmentByKey(sentenceId)
  if (!segment?.alignment_pair_id || segment.alignment_translation_only) return
  segment.source_text = sourceText
  segment.display_text = sourceText
  segment.source_body_text = sourceText
  queueAlignmentTextPatch(segment.alignment_pair_id, { source_text: sourceText })
}

async function enterProofreadingFromAlignment() {
  if (alignmentStructureBusy.value) return
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId) {
    toast.error({ message: '缺少对齐批次，无法进入校对。' })
    return
  }
  alignmentAdvancing.value = true
  try {
    const saved = await flushAlignmentTextPatches()
    if (!saved) {
      toast.error({ message: '仍有对齐文本未保存，请检查后重试。' })
      return
    }
    const batch = await completeAlignment(batchId)
    if (proofreadingContext.value) {
      proofreadingContext.value = {
        ...proofreadingContext.value,
        workflow_stage: batch.workflow_stage || 'proofreading',
        batch_status: batch.status,
      }
    }
    const query = { ...route.query }
    delete query.mode
    await router.replace({ name: 'workbench-focus', params: { id: props.id }, query })
    // 切换阶段的接口会按最新对齐结果重建受影响句段和基线；必须立即重新读取，
    // 不能继续复用对齐模式下的本地 Segment/修订缓存。
    if (props.id) await loadProofreadingBaselines(props.id)
    await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize, { includeStats: true })
    toast.success({ message: '已完成对齐，进入校对工作流。' })
  } catch (error) {
    toast.error({ message: getErrorMessage(error, '进入校对失败，请重试。') })
  } finally {
    alignmentAdvancing.value = false
  }
}

async function reopenAlignmentFromProofreading() {
  if (alignmentAdvancing.value || !canReopenAlignment.value) return
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId) return
  alignmentAdvancing.value = true
  try {
    const batch = await reopenAlignment(batchId)
    if (proofreadingContext.value) {
      proofreadingContext.value = {
        ...proofreadingContext.value,
        workflow_stage: batch.workflow_stage || 'alignment',
        batch_status: batch.status,
      }
    }
    await router.replace({
      name: 'workbench-focus',
      params: { id: props.id },
      query: { ...route.query, mode: 'alignment' },
    })
    toast.success({ message: '已退回对齐阶段，可继续调整边界。' })
  } catch (error) {
    toast.error({ message: getErrorMessage(error, '退回对齐失败。') })
  } finally {
    alignmentAdvancing.value = false
  }
}

function alignmentReplacement(segment: Segment): AlignmentPairReplacement {
  return {
    src_indices: [...(segment.alignment_src_indices || [])],
    tgt_indices: [...(segment.alignment_tgt_indices || [])],
    locked: true,
    source_text: segment.alignment_src_indices?.length ? segment.source_text : '',
    target_text: segment.target_text || '',
  }
}

function cloneAlignmentReplacements(items: AlignmentPairReplacement[]) {
  return items.map(item => ({
    ...item,
    src_indices: [...item.src_indices],
    tgt_indices: [...item.tgt_indices],
    locked: item.locked,
  }))
}

async function applyAlignmentReplacement(
  startOrder: number,
  before: AlignmentPairReplacement[],
  after: AlignmentPairReplacement[],
  label: string,
) {
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId || alignmentStructureBusy.value) return
  await alignmentOperations.run(startOrder, before, after, label)
}

async function refreshAlignmentOperation(target: AlignmentFocusTarget) {
  const batchId = proofreadingContext.value?.batch_id
  const fileId = segmentStore.fileRecord?.id
  if (!batchId || !fileId) throw new Error('缺少对齐批次或文件。')
  let pairId = target.pairId
  if (!pairId) {
    // 删除后优先定位后继，删除末行则定位前一行；批量拆分也按原顺序定位。
    const probe = await listAlignmentPairs(batchId, { page: 1, page_size: 1 })
    if (!probe.total) {
      await refreshSegmentPage(1, segmentStore.pageSize, { includeStats: true, preservePosition: true, throwOnError: true, skipEditSync: true })
      return
    }
    const order = Math.min(target.order, probe.total - 1)
    const pageSize = 100
    const data = await listAlignmentPairs(batchId, { page: Math.floor(order / pageSize) + 1, page_size: pageSize })
    pairId = data.items.find(item => item.pair_order === order)?.id
  }
  if (!pairId) throw new Error('无法定位调整后的配对，请重试刷新。')
  const sentenceId = `align-${pairId}`
  const position = (await http.get<SegmentPositionResponse>(
    `/file-records/${fileId}/segments/${encodeURIComponent(sentenceId)}/position`,
    { params: { page_size: segmentStore.pageSize } },
  )).data
  // 结果可能移出当前筛选范围，复用既有跳转逻辑切换到全部句段。
  await clearSegmentFiltersForTermQANavigation()
  await refreshSegmentPage(position.page, position.page_size, { includeStats: true, preservePosition: true, throwOnError: true, skipEditSync: true })
  const index = editorSegments.value.findIndex(item => item.alignment_pair_id === pairId)
  if (index < 0) throw new Error('调整已保存，但结果尚未加载，请重试刷新。')
  await focusEditorSegmentAtIndex(index)
}

function nextAlignmentSegment(current: Segment) {
  const order = current.alignment_pair_order
  if (typeof order !== 'number') return null
  return editorSegments.value.find(item => item.alignment_pair_order === order + 1) || null
}

async function shiftAlignmentBoundaryInWorkbench(
  side: 'source' | 'target',
  direction: 'next_into_current' | 'current_into_next',
) {
  if (alignmentStructureBusy.value) return
  const current = activeSegment.value
  if (!current || typeof current.alignment_pair_order !== 'number') return
  const next = nextAlignmentSegment(current)
  if (!next) {
    toast.warn({ message: '当前句段没有可调整的下一项。' })
    return
  }
  const before = [alignmentReplacement(current), alignmentReplacement(next)]
  const after = cloneAlignmentReplacements(before)
  const field = side === 'source' ? 'src_indices' : 'tgt_indices'
  const moved = direction === 'next_into_current' ? after[1][field].shift() : after[0][field].pop()
  if (moved == null) {
    toast.warn({ message: '所选方向没有可移动的解析单元。' })
    return
  }
  if (direction === 'next_into_current') after[0][field].push(moved)
  else after[1][field].unshift(moved)
  const textField = side === 'source' ? 'source_text' : 'target_text'
  delete after[0][textField]
  delete after[1][textField]
  await applyAlignmentReplacement(
    current.alignment_pair_order,
    before,
    after,
    `${side === 'source' ? '原文' : '译文'}${direction === 'next_into_current' ? '上移' : '下移'}`,
  )
}

async function splitAlignmentPairInWorkbench() {
  if (alignmentStructureBusy.value) return
  const current = activeSegment.value
  if (!current || typeof current.alignment_pair_order !== 'number') return
  const before = [alignmentReplacement(current)]
  const srcAt = Math.ceil(before[0].src_indices.length / 2)
  const tgtAt = Math.ceil(before[0].tgt_indices.length / 2)
  const after = [
    { src_indices: before[0].src_indices.slice(0, srcAt), tgt_indices: before[0].tgt_indices.slice(0, tgtAt), locked: true },
    { src_indices: before[0].src_indices.slice(srcAt), tgt_indices: before[0].tgt_indices.slice(tgtAt), locked: true },
  ]
  if (after.some(item => !item.src_indices.length && !item.tgt_indices.length)) {
    toast.warn({ message: '当前配对只有一个解析单元，无法继续拆分。' })
    return
  }
  await applyAlignmentReplacement(current.alignment_pair_order, before, after, '拆分')
}

async function splitAlignmentPairsByCellInWorkbench() {
  const batchId = proofreadingContext.value?.batch_id
  if (!batchId || alignmentStructureBusy.value) return
  const order = activeSegment.value?.alignment_pair_order ?? 0
  const pairIds = [...selectedSentenceIds.value]
    .map(sentenceId => alignmentSegmentByKey(sentenceId)?.alignment_pair_id)
    .filter((value): value is string => Boolean(value))
  alignmentAdvancing.value = true
  try {
    if (!await flushAlignmentTextPatches()) throw new Error('仍有对齐文本未保存，请检查后重试。')
    const result = await splitAlignmentPairsByCell(batchId, [...new Set(pairIds)])
    selectedSentenceIds.value = new Set()
    // 批量单元格修复可能跨越多个分页，旧的局部撤回命令不再对应当前 pair_order。
    alignmentUndoStack.value = []
    alignmentRedoStack.value = []
    await alignmentOperations.refreshCommitted({ order })
    if (result.changed_pairs) {
      toast.success({
        message: `已拆分 ${result.changed_pairs} 个跨单元格配对，并回收 ${result.merged_gaps} 组相邻错位。`,
      })
    } else {
      toast.info({ message: '所选范围内未发现跨单元格粘连。' })
    }
  } catch (error) {
    toast.error({ message: getErrorMessage(error, '按单元格拆分失败。') })
  } finally {
    alignmentAdvancing.value = false
  }
}

async function insertAlignmentPairInWorkbench() {
  if (alignmentStructureBusy.value) return
  const current = activeSegment.value
  if (!current || typeof current.alignment_pair_order !== 'number') return
  await applyAlignmentReplacement(
    current.alignment_pair_order + 1,
    [],
    [{ src_indices: [], tgt_indices: [], locked: true }],
    '插入空行',
  )
}

async function deleteAlignmentPairInWorkbench() {
  if (alignmentStructureBusy.value) return
  const current = activeSegment.value
  if (!current || typeof current.alignment_pair_order !== 'number') return
  const before = alignmentReplacement(current)
  const isTranslationOnly = !before.src_indices.length && before.tgt_indices.length > 0
  if (before.src_indices.length || (before.tgt_indices.length && !isTranslationOnly)) {
    toast.warn({ message: '只能删除空行或无对应原文的增译行。' })
    return
  }
  if (isTranslationOnly) {
    if ((current.target_text || '').trim()) {
      const confirmed = await confirm({
        title: '删除增译行',
        message: '该行仍有译文。删除后，其底层目标文档单元会并入相邻配对，但该段增译内容不会进入校对结果。',
        confirmText: '删除增译行',
        danger: true,
      })
      if (!confirmed) return
    }
    if (alignmentStructureBusy.value) return
    if (!current.alignment_pair_id) return
    alignmentAdvancing.value = true
    try {
      if (!await flushAlignmentTextPatches()) throw new Error('仍有对齐文本未保存，暂未删除。')
      await deleteAlignmentPair(current.alignment_pair_id)
      // 此删除会把目标解析单元吸收到相邻配对，不能用普通区间替换安全撤回。
      alignmentUndoStack.value = []
      alignmentRedoStack.value = []
      selectedSentenceIds.value = new Set()
      await alignmentOperations.refreshCommitted({ order: current.alignment_pair_order })
      toast.success({ message: '增译行已删除，后续句段顺序已自动更新。' })
    } catch (error) {
      toast.error({ message: getErrorMessage(error, '删除增译行失败。') })
    } finally {
      alignmentAdvancing.value = false
    }
    return
  }
  await applyAlignmentReplacement(current.alignment_pair_order, [before], [], '删除空行')
}

function handleSegmentTargetBlurCommit(sentenceId: string) {
  if (isAlignmentWorkbench.value) {
    void flushAlignmentTextPatches()
    return
  }
  void segmentStore.syncBlurredSegment(sentenceId)
}

async function undoAlignmentWorkbench() {
  if (!alignmentStructureBusy.value) await alignmentOperations.undo()
}

async function redoAlignmentWorkbench() {
  if (!alignmentStructureBusy.value) await alignmentOperations.redo()
}

// 切换激活句段时清除光标缓存
watch(() => segmentStore.activeSentenceId, () => {
  lastSourceCaretOffset.value = null
  syncActiveSegmentCommentDraft()
  if (segmentSearchOpen.value && !hasEditorSegmentFilter.value) {
    syncSegmentSearchReturnTarget()
  }
})

function selectSegmentRange(fromSentenceId: string, toSentenceId: string) {
  const segments = editorSegments.value
  const fromIndex = segments.findIndex((segment) => segmentKeyOf(segment) === fromSentenceId)
  const toIndex = segments.findIndex((segment) => segmentKeyOf(segment) === toSentenceId)
  if (fromIndex === -1 || toIndex === -1) {
    selectedSentenceIds.value = new Set([toSentenceId])
    return
  }
  const [start, end] = fromIndex <= toIndex ? [fromIndex, toIndex] : [toIndex, fromIndex]
  const next = new Set<string>()
  for (let index = start; index <= end; index += 1) {
    next.add(segmentKeyOf(segments[index]))
  }
  selectedSentenceIds.value = next
}

function handleSegmentClick(sentenceId: string, event: MouseEvent) {
  if (event.shiftKey) {
    const anchorId = segmentSelectionAnchorId.value || segmentStore.activeSentenceId
    if (!anchorId) {
      selectedSentenceIds.value = new Set([sentenceId])
    } else {
      selectSegmentRange(anchorId, sentenceId)
    }
    segmentSelectionAnchorId.value = anchorId || sentenceId
    segmentStore.setActiveSentence(sentenceId)
    return
  }

  const next = new Set(selectedSentenceIds.value)
  if (next.has(sentenceId)) {
    next.delete(sentenceId)
  } else {
    next.add(sentenceId)
  }
  selectedSentenceIds.value = next
  segmentSelectionAnchorId.value = sentenceId
  segmentStore.setActiveSentence(sentenceId)
}

/**
 * 监听原文编辑器中的光标变化，实时缓存偏移量（相对 display_text）
 */
function trackSourceCaretPosition() {
  if (!segmentStore.activeSentenceId) return
  const row = document.querySelector(`[data-sentence-id="${segmentStore.activeSentenceId}"]`)
  if (!row) return
  const sourceEditor = row.querySelector('.segment-row__source-editor') as HTMLElement | null
  if (!sourceEditor) return

  const selection = window.getSelection()
  if (!selection || selection.rangeCount === 0) return
  if (!sourceEditor.contains(selection.anchorNode)) return

  const range = selection.getRangeAt(0)
  const preCaretRange = range.cloneRange()
  preCaretRange.selectNodeContents(sourceEditor)
  preCaretRange.setEnd(range.startContainer, range.startOffset)
  // 可见换行标记渲染为 "¶\n"，折叠为真实换行长度
  lastSourceCaretOffset.value = preCaretRange.toString().replace(/¶\n/g, '\n').replace(/¶/g, '\n').length
}

function handleSourceCaretChange(sentenceId: string, offset: number) {
  if (sentenceId !== segmentStore.activeSentenceId) return
  lastSourceCaretOffset.value = offset
}

const canSplitSegment = computed(() => {
  if (isAlignmentWorkbench.value && alignmentStructureBusy.value) return false
  if (!activeSegment.value) return false
  const displayText = getSegmentCopyableSourceText(activeSegment.value)
  return activeSegmentCanWrite.value && displayText.length >= 2
})

const orderedSelectedMergeSegments = computed(() => {
  const selectedIds = selectedSentenceIds.value
  return editorSegments.value.filter((segment) => selectedIds.has(segmentKeyOf(segment)))
})

function isSameMergeBlock(left: Segment, right: Segment) {
  return (
    (left.file_record_id ?? null) === (right.file_record_id ?? null)
    && left.block_index === right.block_index
    && (left.row_index ?? null) === (right.row_index ?? null)
    && (left.cell_index ?? null) === (right.cell_index ?? null)
  )
}

const selectedMergeSegmentsCanWrite = computed(() => (
  orderedSelectedMergeSegments.value.length === selectedSentenceIds.value.size
  && orderedSelectedMergeSegments.value.every((segment) => Boolean(segment.can_write))
))

const selectedMergeSegmentsInSameBlock = computed(() => {
  const orderedSegments = orderedSelectedMergeSegments.value
  if (orderedSegments.length < 2) return false
  const first = orderedSegments[0]
  return orderedSegments.every((segment) => isSameMergeBlock(segment, first))
})

const selectedMergeSegmentsAreAdjacent = computed(() => {
  if (isCadFile.value) return true
  const orderedSegments = orderedSelectedMergeSegments.value
  if (orderedSegments.length < 2) return false

  if (isDocumentPairProofreading.value) {
    const pairOrders = orderedSegments.map((segment) => segment.alignment_pair_order)
    if (pairOrders.some((order) => typeof order !== 'number' || !Number.isInteger(order))) {
      return false
    }
    const firstPairOrder = pairOrders[0] as number
    return pairOrders.every((order, offset) => order === firstPairOrder + offset)
  }

  const firstIndex = editorSegments.value.findIndex(
    (segment) => segmentKeyOf(segment) === segmentKeyOf(orderedSegments[0]),
  )
  if (firstIndex < 0) return false

  return orderedSegments.every((segment, offset) => {
    const displayedSegment = editorSegments.value[firstIndex + offset]
    return Boolean(displayedSegment) && segmentKeyOf(displayedSegment) === segmentKeyOf(segment)
  })
})

const canMergeSegment = computed(() => {
  if (isAlignmentWorkbench.value && alignmentStructureBusy.value) return false
  return (
    orderedSelectedMergeSegments.value.length >= 2
    && selectedMergeSegmentsCanWrite.value
    && (isCadFile.value || isDocumentPairProofreading.value || selectedMergeSegmentsInSameBlock.value)
    && selectedMergeSegmentsAreAdjacent.value
  )
})

const mergeSegmentButtonTitle = computed(() => {
  if (orderedSelectedMergeSegments.value.length < 2) {
    return t('workbench.messages.mergeSelectAtLeast')
  }
  if (!selectedMergeSegmentsCanWrite.value) {
    return t('workbench.messages.mergeReadonly')
  }
  if (!isCadFile.value && !isDocumentPairProofreading.value && !selectedMergeSegmentsInSameBlock.value) {
    return t('workbench.messages.mergeDifferentBlock')
  }
  if (!selectedMergeSegmentsAreAdjacent.value) {
    if (isDocumentPairProofreading.value) {
      return '只能合并校对对齐序列中前后相邻的句段。请在“全部句段”中选择漏译及其紧邻的增译。'
    }
    return t('workbench.messages.mergeNonAdjacent')
  }
  return t('workbench.ribbon.mergeSegment')
})

async function handleSplitSegment() {
  if (isAlignmentWorkbench.value) {
    await splitAlignmentPairInWorkbench()
    return
  }
  if (!activeSegment.value || !canSplitSegment.value) return

  // 点击工具栏前再读一次光标，避免 selectionchange 漏记
  trackSourceCaretPosition()

  const caretOffset = lastSourceCaretOffset.value
  if (caretOffset === null || caretOffset <= 0) {
    toast.warn({ message: t('workbench.messages.splitNoCaret') })
    return
  }

  const displayText = getSegmentCopyableSourceText(activeSegment.value)
  if (caretOffset >= displayText.length) {
    toast.warn({ message: t('workbench.messages.splitNoCaret') })
    return
  }

  try {
    await segmentStore.splitSegment(segmentKeyOf(activeSegment.value), caretOffset)
    lastSourceCaretOffset.value = null
    sourceEditing.value = false
    // 刷新预览（如果预览面板已打开）
    if (activeBottomTool.value === 'source-preview' || activeBottomTool.value === 'split-preview') {
      await segmentStore.ensurePreviewLoaded('source')
    } else if (activeBottomTool.value === 'target-preview') {
      await segmentStore.ensurePreviewLoaded('target')
    }
    toast.success({ message: t('workbench.messages.splitSuccess') })
  } catch (error: any) {
    toast.error({ message: error?.response?.data?.detail || t('workbench.messages.splitFailed') })
  }
}

async function handleMergeSegment() {
  if (isAlignmentWorkbench.value && alignmentStructureBusy.value) return
  if (!canMergeSegment.value) {
    toast.warn({ message: mergeSegmentButtonTitle.value })
    return
  }

  // 按当前显示顺序排列选中的句段
  const orderedSegments = orderedSelectedMergeSegments.value

  if (orderedSegments.length < 2) {
    toast.warn({ message: t('workbench.messages.mergeSelectAtLeast') })
    return
  }

  // CAD 文件（DWG/DXF）：允许跨 block 合并，不检查相邻性
  // 其他格式：必须同一 block
  const first = orderedSegments[0]
  if (!isCadFile.value && !isDocumentPairProofreading.value) {
    const notSameBlock = orderedSegments.some((segment) => !isSameMergeBlock(segment, first))
    if (notSameBlock) {
      toast.warn({ message: t('workbench.messages.mergeDifferentBlock') })
      return
    }
  }

  try {
    if (isAlignmentWorkbench.value && typeof first.alignment_pair_order === 'number') {
      const before = orderedSegments.map(alignmentReplacement)
      const after: AlignmentPairReplacement[] = [{
        src_indices: before.flatMap(item => item.src_indices),
        tgt_indices: before.flatMap(item => item.tgt_indices),
        locked: true,
      }]
      await applyAlignmentReplacement(first.alignment_pair_order, before, after, `合并 ${before.length} 项`)
      return
    }
    const baseSentenceId = segmentKeyOf(orderedSegments[0])
    for (let i = 1; i < orderedSegments.length; i++) {
      await segmentStore.mergeSegment(baseSentenceId, segmentKeyOf(orderedSegments[i]))
    }
    selectedSentenceIds.value = new Set()
    if (isDocumentPairProofreading.value) {
      // 后端合并后会压紧全部 alignment_pair_order；重新读取当前页，确保后续连续
      // 纠偏不会继续使用已失效的旧配对序号。
      await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize, { includeStats: false })
    }
    // 刷新预览（如果预览面板已打开）
    if (activeBottomTool.value === 'source-preview' || activeBottomTool.value === 'split-preview') {
      await segmentStore.ensurePreviewLoaded('source')
    } else if (activeBottomTool.value === 'target-preview') {
      await segmentStore.ensurePreviewLoaded('target')
    }
    toast.success({ message: t('workbench.messages.mergeSuccess') })
  } catch (error: any) {
    toast.error({ message: error?.response?.data?.detail || t('workbench.messages.mergeFailed') })
  }
}

// ========== 富文本格式化功能 ==========

/**
 * 获取当前活动的编辑器元素
 */
function getActiveEditorElement(): HTMLElement | null {
  if (!segmentStore.activeSentenceId) return null
  const selector = `[data-segment-target="true"][data-sentence-id="${segmentStore.activeSentenceId}"]`
  return document.querySelector(selector)
}

function hasSelectedEditorText(editor: HTMLElement) {
  const selection = window.getSelection()
  return Boolean(
    selection
    && selection.rangeCount > 0
    && !selection.isCollapsed
    && editor.contains(selection.anchorNode),
  )
}

function markExplicitPlainFormat(editor: HTMLElement) {
  editor.dataset.explicitPlainFormat = 'true'
}

/**
 * 应用文本格式（粗体、斜体、下划线等）
 */
function applyTextFormat(format: TextFormat) {
  const editor = getActiveEditorElement()

  if (editor) {
    // 确保编辑器获得焦点
    editor.focus()

    // 如果没有选区或选区不在编辑器内，将光标放到编辑器末尾
    const selection = window.getSelection()
    if (!selection || selection.rangeCount === 0 || !editor.contains(selection.anchorNode)) {
      const range = document.createRange()
      range.selectNodeContents(editor)
      range.collapse(false)
      selection?.removeAllRanges()
      selection?.addRange(range)
    }

    // 应用格式（会同时切换 activeFormats 状态）
    if (hasSelectedEditorText(editor)) {
      recordActiveSegmentEditorUndoBoundary(`format:${format}`)
    }
    richTextEditor.applyFormat(format, editor)

    // 触发 input 事件以同步数据
    editor.dispatchEvent(new Event('input', { bubbles: true }))
  } else {
    // 没有活动编辑器时，只切换格式状态
    richTextEditor.activeFormats[format] = !richTextEditor.activeFormats[format]
    richTextEditor.formatOverrideActive.value = true
  }
}

/**
 * 清除格式
 * - 有选中文本时：清除选中文本的格式
 * - 没有选中文本时：清除整个段落的所有格式
 */
function clearSelectedFormat() {
  const editor = getActiveEditorElement()
  if (!editor) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  editor.focus()

  const selection = window.getSelection()
  const hasSelectedText = selection && !selection.isCollapsed && editor.contains(selection.anchorNode)

  if (hasSelectedText) {
    // 有选中文本：清除选中文本的格式
    recordActiveSegmentEditorUndoBoundary('format:clear-selection')
    if (richTextEditor.clearFormat(editor)) {
      markExplicitPlainFormat(editor)
      editor.dispatchEvent(new Event('input', { bubbles: true }))
      toast.success(t('workbench.ribbon.messages.formatCleared'))
    }
  } else {
    // 没有选中文本：清除整个段落的所有格式
    recordActiveSegmentEditorUndoBoundary('format:clear-all')
    richTextEditor.clearAllFormatInElement(editor)
    markExplicitPlainFormat(editor)
    editor.dispatchEvent(new Event('input', { bubbles: true }))
    toast.success(t('workbench.ribbon.messages.allFormatCleared'))
  }

  // 重置格式状态
  richTextEditor.resetActiveFormats()
  showClearFormatMenu.value = false
}

/**
 * 清除整个段落的所有格式
 */
function clearAllFormat() {
  const editor = getActiveEditorElement()
  if (!editor) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  recordActiveSegmentEditorUndoBoundary('format:clear-all')
  richTextEditor.clearAllFormatInElement(editor)
  markExplicitPlainFormat(editor)
  editor.dispatchEvent(new Event('input', { bubbles: true }))
  toast.success(t('workbench.ribbon.messages.allFormatCleared'))
  showClearFormatMenu.value = false
}

/**
 * 转换大小写
 */
function applyCase(caseType: CaseType) {
  const editor = getActiveEditorElement()
  if (!editor) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  editor.focus()

  if (!hasSelectedEditorText(editor)) {
    toast.warn(t('workbench.ribbon.messages.selectTextFirst'))
    showCaseMenu.value = false
    return
  }

  recordActiveSegmentEditorUndoBoundary(`case:${caseType}`)
  if (richTextEditor.changeCase(caseType, editor)) {
    editor.dispatchEvent(new Event('input', { bubbles: true }))
  } else {
    toast.warn(t('workbench.ribbon.messages.selectTextFirst'))
  }
  showCaseMenu.value = false
}

/**
 * 切换显示标记
 */
function toggleVisibleCharacters() {
  const enabled = richTextEditor.toggleVisibleCharacters()
  if (enabled) {
    toast.info(t('workbench.ribbon.messages.visibleCharsOn'))
  } else {
    toast.info(t('workbench.ribbon.messages.visibleCharsOff'))
  }
}

/**
 * 切换译文样式预览（非编辑态按标签渲染逐词样式，只读；编辑框始终是纯文本）
 */
function toggleFormatMarks() {
  const enabled = richTextEditor.toggleFormatMarks()
  toast.info(enabled ? '已开启原文/译文样式预览' : '已关闭原文/译文样式预览')
}

/**
 * 切换标签编辑模式：开启后可在译文样式预览区选中文字一键加/删样式标签
 * （只写 target_layout_text，不改动译文本身）。开启时会自动打开样式预览。
 */
function toggleTagEditMode() {
  const enabled = richTextEditor.toggleTagEditMode()
  toast.info(enabled ? '已开启标签编辑：可在译文中选词加/删样式标签' : '已关闭标签编辑')
}

/**
 * 关闭所有下拉菜单
 */
function closeAllMenus() {
  showCaseMenu.value = false
  showClearFormatMenu.value = false
  showSpecialCharMenu.value = false
}

function closeRibbonMenus() {
  closeAllMenus()
  showExportMenu.value = false
  showProofreadingExportMenu.value = false
  openConfirmMenu.value = false
  openRevisionMenu.value = null
}

function toggleWorkbenchRibbonCollapsed() {
  workbenchRibbonCollapsed.value = !workbenchRibbonCollapsed.value
  if (workbenchRibbonCollapsed.value) {
    closeRibbonMenus()
  }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(
      WORKBENCH_RIBBON_COLLAPSED_STORAGE_KEY,
      workbenchRibbonCollapsed.value ? '1' : '0',
    )
  }
}

function syncWorkbenchFullscreenState() {
  if (typeof document === 'undefined') {
    isWorkbenchFullscreen.value = false
    return
  }
  isWorkbenchFullscreen.value = document.fullscreenElement === workbenchPageRef.value
}

async function toggleWorkbenchFullscreen() {
  const target = workbenchPageRef.value
  if (!target) {
    return
  }

  if (!document.fullscreenEnabled) {
    toast.warn('当前浏览器不支持页面全屏，或全屏权限已被禁用。')
    return
  }

  try {
    if (document.fullscreenElement) {
      await document.exitFullscreen()
      return
    }

    await target.requestFullscreen()
    closeRibbonMenus()
  } catch (error) {
    toast.warn(getErrorMessage(error, '全屏切换失败，请检查浏览器权限。'))
  } finally {
    syncWorkbenchFullscreenState()
    await nextTick()
    handleResize()
  }
}

/**
 * 插入特殊字符到当前活动编辑器
 */
function insertSpecialChar(char: string) {
  const editor = getActiveEditorElement()
  if (!editor) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    showSpecialCharMenu.value = false
    return
  }

  editor.focus()

  // 确保光标在编辑器内
  const selection = window.getSelection()
  if (!selection || selection.rangeCount === 0 || !editor.contains(selection.anchorNode)) {
    const range = document.createRange()
    range.selectNodeContents(editor)
    range.collapse(false)
    selection?.removeAllRanges()
    selection?.addRange(range)
  }

  recordActiveSegmentEditorUndoBoundary('insertSpecialCharacter')
  document.execCommand('insertText', false, char)
  editor.dispatchEvent(new Event('input', { bubbles: true }))

  // 记录到最近使用
  const recent = recentSpecialChars.value.filter(c => c !== char)
  recent.unshift(char)
  recentSpecialChars.value = recent.slice(0, 10)
  try {
    window.localStorage.setItem(RECENT_CHARS_STORAGE_KEY, JSON.stringify(recentSpecialChars.value))
  } catch {}

  showSpecialCharMenu.value = false
}

// ========== 富文本格式化功能结束 ==========

function toggleSourceEditing() {
  if (!segmentStore.activeSentenceId) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  sourceEditing.value = !sourceEditing.value
}

function copySourceToTarget() {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  copySourceToTargetForSegment(segmentKeyOf(activeSegment.value))
}

function copySourceToTargetForSegment(sentenceId: string) {
  const segment = segmentStore.segments.find((item) => segmentKeyOf(item) === sentenceId)
  if (!segment) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }
  if (!segment.can_write) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }

  handleSegmentTargetActivate(sentenceId)
  const sourceText = getSegmentCopyableSourceText(segment)
  updateSegmentTarget(
    sentenceId,
    sourceText,
    undefined,
    { recordUndo: true, undoInputType: 'copySourceToTarget' },
  )
  toast.success(t('workbench.ribbon.messages.sourceCopied'))
}

function clearActiveTarget() {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }

  updateSegmentTarget(
    segmentKeyOf(activeSegment.value),
    '',
    undefined,
    { recordUndo: true, undoInputType: 'clearTarget' },
  )
  toast.success(t('workbench.ribbon.messages.targetCleared'))
}

async function setActiveTargetSpacePlaceholder() {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }

  const sentenceId = segmentKeyOf(activeSegment.value)
  updateSegmentTarget(
    sentenceId,
    ' ',
    undefined,
    { recordUndo: true, undoInputType: 'spacePlaceholder' },
  )
  await nextTick()
  segmentEditorRowRefs.get(sentenceId)?.focusTargetEditorAtEnd()
  toast.success(t('workbench.ribbon.messages.spacePlaceholderSet'))
}

function resolveAddTermTargetBaseId() {
  const candidates = addTermTargetTermBases.value
  if (candidates.some((termBase) => termBase.id === addTermTargetBaseId.value)) {
    return addTermTargetBaseId.value
  }
  if (candidates.some((termBase) => termBase.id === selectedTermBaseId.value)) {
    return selectedTermBaseId.value
  }
  const legacyBoundId = activeWorkbenchFileContext.value?.term_base_id || ''
  if (legacyBoundId && candidates.some((termBase) => termBase.id === legacyBoundId)) {
    return legacyBoundId
  }
  return candidates[0]?.id || ''
}

async function openAddTermPanel() {
  if (!activeSegment.value) {
    toast.warn(t('workbench.ribbon.noActiveSegment'))
    return
  }

  if (termBases.value.length === 0 && !loadingTermBases.value) {
    await loadTermBases()
  }

  if (addTermTargetTermBases.value.length === 0) {
    toast.warn('当前文件没有可写入的已启用术语库。')
    activeSideTool.value = 'terms'
    showAddTermPanel.value = false
    return
  }

  addTermSourceText.value = ''
  addTermTargetText.value = ''
  addTermTargetBaseId.value = resolveAddTermTargetBaseId()
  addTermFormError.value = ''
  activeSideTool.value = 'terms'
  showAddTermPanel.value = true
}

function closeAddTermPanel() {
  if (addingTerm.value) {
    return
  }
  showAddTermPanel.value = false
  addTermFormError.value = ''
}

async function submitAddTermForm() {
  const sourceText = normalizeTextForSaveToTM(addTermSourceText.value)
  const targetText = normalizeTextForSaveToTM(addTermTargetText.value)
  const targetBaseId = addTermTargetBaseId.value

  if (!sourceText || !targetText) {
    addTermFormError.value = '请填写原文内容和译文内容。'
    return
  }
  if (!addTermTargetTermBases.value.some((termBase) => termBase.id === targetBaseId)) {
    addTermFormError.value = '请选择当前文件可写入的已启用术语库。'
    return
  }

  addingTerm.value = true
  pageError.value = ''
  addTermFormError.value = ''
  try {
    await http.post(`/term-bases/${targetBaseId}/entries`, {
      source_text: sourceText,
      target_text: targetText,
      file_record_id: activeWorkbenchFileId.value,
    })
    selectedTermBaseId.value = targetBaseId
    await loadTermEntries()
    activeSideTool.value = 'terms'
    showAddTermPanel.value = false
    toast.success(t('workbench.ribbon.messages.termAdded'))
  } catch (error) {
    addTermFormError.value = getErrorMessage(error, t('workbench.ribbon.messages.termAddFailed'))
  } finally {
    addingTerm.value = false
  }
}

async function handleApplyPartialRevision(revisionId: string, newText: string) {
  pageError.value = ''
  revisionActionLoading.value = true
  try {
    await segmentStore.applyPartialRevision(revisionId, newText)
    toast.success('已应用修订')
  } catch (error) {
    pageError.value = getErrorMessage(error, '应用修订失败')
  } finally {
    revisionActionLoading.value = false
  }
}

function toggleRevisionMenu(kind: RevisionMenuKind) {
  openRevisionMenu.value = openRevisionMenu.value === kind ? null : kind
  openConfirmMenu.value = false
}

function toggleRevisionTracking() {
  if (segmentStore.revisionTrackingEnabled) {
    segmentStore.stopRevisionTracking()
    toast.success(t('workbench.ribbon.messages.revisionTrackingStopped'))
  } else {
    segmentStore.startRevisionTracking()
    toast.success(t('workbench.ribbon.messages.revisionTrackingStarted'))
  }
  openRevisionMenu.value = null
}

function setRevisionTraceVisible(visible: boolean) {
  revisionTraceVisible.value = visible
  try {
    window.localStorage.setItem(REVISION_TRACE_VISIBLE_STORAGE_KEY, visible ? '1' : '0')
  } catch {}
  openRevisionMenu.value = null
  toast.success(visible ? t('workbench.ribbon.messages.revisionTraceShown') : t('workbench.ribbon.messages.revisionTraceHidden'))
}

function openRevisionTraceSettings() {
  openRevisionMenu.value = null
  showRevisionSettingsDialog.value = true
}

async function handleSaveRevisionSettings(payload: RevisionDisplaySettings) {
  revisionSettingsSaving.value = true
  pageError.value = ''
  try {
    await segmentStore.saveRevisionSettings(payload)
    showRevisionSettingsDialog.value = false
    toast.success(t('workbench.ribbon.messages.revisionTraceSettingsSaved'))
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.ribbon.messages.revisionTraceSettingsSaveFailed'))
  } finally {
    revisionSettingsSaving.value = false
  }
}

async function goToPendingRevision(direction: 'prev' | 'next') {
  const target = resolveRevisionNavigationTarget(direction)
  if (!target) {
    return
  }
  await handlePreviewFocus(target)
}

async function handleAcceptActiveRevision() {
  const revision = activePendingRevision.value
  if (!revision) {
    toast.warn(t('workbench.ribbon.messages.currentRevisionRequired'))
    return
  }

  pageError.value = ''
  revisionActionLoading.value = true
  try {
    const result = await segmentStore.acceptRevision(revision.id)
    openRevisionMenu.value = null
    if (!result.review_sync_result) toast.success(t('workbench.ribbon.messages.currentRevisionAccepted'))
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.ribbon.messages.currentRevisionAcceptFailed'))
  } finally {
    revisionActionLoading.value = false
  }
}

async function handleRejectActiveRevision() {
  const revision = activePendingRevision.value
  if (!revision) {
    toast.warn(t('workbench.ribbon.messages.currentRevisionRequired'))
    return
  }

  pageError.value = ''
  revisionActionLoading.value = true
  try {
    const result = await segmentStore.rejectRevision(revision.id)
    openRevisionMenu.value = null
    if (!result.review_sync_result) toast.success(t('workbench.ribbon.messages.currentRevisionRejected'))
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.ribbon.messages.currentRevisionRejectFailed'))
  } finally {
    revisionActionLoading.value = false
  }
}

async function handleBatchAcceptRevisions() {
  const count = segmentStore.pendingRevisionCount
  if (count === 0) {
    return
  }

  const confirmed = await confirm({
    title: '确认全部接受修订',
    message: `确定要接受当前全部 ${count} 条待处理修订吗？接受后这些译文会直接应用到句段中。`,
    confirmText: '全部接受',
    cancelText: t('common.actions.cancel'),
  })

  if (!confirmed) {
    return
  }

  pageError.value = ''
  revisionActionLoading.value = true
  try {
    const updatedCount = await segmentStore.batchAcceptRevisions()
    openRevisionMenu.value = null
    toast.success(updatedCount > 0 ? `已接受 ${updatedCount} 条修订` : '没有待处理的修订')
  } catch (error) {
    pageError.value = getErrorMessage(error, '批量接受修订失败')
  } finally {
    revisionActionLoading.value = false
  }
}

async function handleBatchRejectRevisions() {
  const count = segmentStore.pendingRevisionCount
  if (count === 0) {
    return
  }

  const confirmed = await confirm({
    title: '确认全部拒绝修订',
    message: `确定要拒绝当前全部 ${count} 条待处理修订吗？拒绝后这些修订建议不会应用到句段中。`,
    confirmText: '全部拒绝',
    cancelText: t('common.actions.cancel'),
    danger: true,
  })

  if (!confirmed) {
    return
  }

  pageError.value = ''
  revisionActionLoading.value = true
  try {
    const updatedCount = await segmentStore.batchRejectRevisions()
    openRevisionMenu.value = null
    toast.success(updatedCount > 0 ? `已拒绝 ${updatedCount} 条修订` : '没有待处理的修订')
  } catch (error) {
    pageError.value = getErrorMessage(error, '批量拒绝修订失败')
  } finally {
    revisionActionLoading.value = false
  }
}

function handleApplyTMTarget(sentenceId: string, targetText: string) {
  updateSegmentTarget(
    sentenceId,
    targetText,
    undefined,
    { recordUndo: true, undoInputType: 'applyMatchTarget' },
  )
}

function getRouteQueryString(value: unknown) {
  if (Array.isArray(value)) {
    return value[0] == null ? undefined : String(value[0])
  }
  return value == null ? undefined : String(value)
}

async function replaceSegmentPageQueryIfNeeded() {
  const currentPageQuery = getRouteQueryString(route.query.page)
  const currentPageSizeQuery = getRouteQueryString(route.query.pageSize)
  if (currentPageQuery === undefined && currentPageSizeQuery === undefined) {
    return
  }

  const nextPage = String(segmentStore.currentPage)
  const nextPageSize = String(segmentStore.pageSize)
  if (currentPageQuery === nextPage && currentPageSizeQuery === nextPageSize) {
    return
  }

  await router.replace({
    query: {
      ...route.query,
      page: nextPage,
      pageSize: nextPageSize,
    },
  })
}

async function loadTask() {
  verifyOfficialNames.value = false
  llmTranslationScenario.value = 'standard'
  if (!props.id) {
    pageError.value = t('workbench.errors.taskLoad')
    return
  }
  pageError.value = ''
  workbenchModeResolved.value = false
  activeSideTool.value = null
  closeBottomDrawer()
  openRevisionMenu.value = null
  suppressSegmentFilterWatch = true
  resetSegmentSearch()
  suppressSegmentFilterWatch = false
  commentStore.stopPolling()
  termEntries.value = []
  termBases.value = []
  selectedTermBaseId.value = ''
  resourceSearchQuery.value = ''
  resetResourceSearchResults()
  setCurrentTermQAReport(null)

  try {
    const taskId = props.id
    await segmentStore.loadTask(taskId, {
      ...getSegmentWindowQuery(
        Number(route.query.page || 1),
        Number(route.query.pageSize || segmentStore.pageSize || 100),
      ),
    })
    await loadProofreadingBaselines(taskId)
    await replaceSegmentPageQueryIfNeeded()
    if (segmentStore.fileRecord?.is_edit_locked) {
      const message = segmentStore.fileRecord.active_operation_message || t('workbench.errors.editLocked')
      pageError.value = message
      toast.warn({
        title: t('workbench.errors.editLocked'),
        message,
      })
      const projectId = segmentStore.fileRecord.project_id
      if (projectId) {
        void router.replace({ name: 'project-detail', params: { id: projectId } })
      }
      return
    }
    if (segmentStore.segments[0] && !segmentStore.activeSentenceId) {
      segmentStore.setActiveSentence(segmentStore.segments[0].sentence_id)
    }
    if (segmentStore.revisionTrackingEnabled) {
      segmentStore.startRevisionTracking()
    }

    try {
      const commentQuery = getCommentWindowQuery()
      if (commentQuery) {
        await commentStore.loadComments(taskId, commentQuery)
      } else {
        commentStore.resetState()
      }
      commentStore.startPolling(taskId, getCommentWindowQuery)
    } catch (error) {
      commentStore.message = getErrorMessage(error, t('workbench.errors.commentsUnavailable'))
    }

    workbenchGuidelines.value = ''

    await loadTermBases()
    await loadLatestTermQAReport()

    // 加载参考文件匹配结果
    await loadReferenceMatchResult()

    const boundTermBaseId = segmentStore.fileRecord?.term_base_id
    if (boundTermBaseId) {
      selectedTermBaseId.value = boundTermBaseId
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.taskLoad'))
  } finally {
    // 文件接口自身失败时也必须结束模式判定，才能显示错误信息。
    workbenchModeResolved.value = true
    await nextTick()
    observeSegmentEditorResults()
    scheduleSegmentEditorScrollbarGutterUpdate()
  }
}

async function loadMergeViewTask() {
  verifyOfficialNames.value = false
  llmTranslationScenario.value = 'standard'
  if (!props.mergeViewId) {
    return
  }
  pageError.value = ''
  activeSideTool.value = null
  closeBottomDrawer()
  openRevisionMenu.value = null
  suppressSegmentFilterWatch = true
  resetSegmentSearch()
  suppressSegmentFilterWatch = false
  commentStore.stopPolling()
  termEntries.value = []
  termBases.value = []
  selectedTermBaseId.value = ''
  resourceSearchQuery.value = ''
  resetResourceSearchResults()
  setCurrentTermQAReport(null)

  try {
    await segmentStore.loadMergeView(props.mergeViewId, {
      ...getSegmentWindowQuery(
        Number(route.query.page || 1),
        Number(route.query.pageSize || segmentStore.pageSize || 100),
      ),
    })
    await replaceSegmentPageQueryIfNeeded()
    await loadMergeProofreadingContexts()
    await pollMergeProofreadingRuns()
    // 合并模式：禁用批注/项目同步轮询等单文件特性（一期）
    commentStore.resetState()
    workbenchGuidelines.value = ''
    await loadTermBases()
    await loadLatestTermQAReport()
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.taskLoad'))
  } finally {
    await nextTick()
    observeSegmentEditorResults()
    scheduleSegmentEditorScrollbarGutterUpdate()
  }
}

async function refreshSegmentPage(
  page = segmentStore.currentPage,
  size = segmentStore.pageSize,
  options: { includeStats?: boolean; preservePosition?: boolean; throwOnError?: boolean; skipEditSync?: boolean } = {},
) {
  const isMergeMode = Boolean(segmentStore.mergeViewId || props.mergeViewId)
  if (!isMergeMode && !segmentStore.fileRecord) {
    if (options.throwOnError) throw new Error('文件尚未加载。')
    return
  }

  // total_segments / status_stats 仅随句段编辑变化；纯翻页时复用缓存即可。
  // 但若本次同步保存了脏数据，则必须重新统计，因此叠加 dirtyCount 判断。
  const includeStats = options.includeStats ?? true
  const hadPendingEdits = segmentStore.dirtyCount > 0

  pageError.value = ''
  try {
    const synced = options.skipEditSync ? true : await syncPendingWorkbenchEdits()
    if (!synced) {
      const reason = segmentStore.syncMessage || t('workbench.errors.loadMore')
      pageError.value = reason
      toast.warn(reason)
      if (options.throwOnError) throw new Error(reason)
      return
    }
    const nextQuery = getSegmentWindowQuery(page, size, includeStats || hadPendingEdits)
    if (isMergeMode) {
      await segmentStore.refreshMergeViewPage(nextQuery)
      commentStore.resetState()
    } else {
      await segmentStore.loadSegmentPage({
        ...nextQuery,
      })
      if (segmentStore.revisionTrackingEnabled) {
        segmentStore.startRevisionTracking()
      }
      const commentQuery = getCommentWindowQuery()
      try {
        if (commentQuery && props.id) {
          await commentStore.loadComments(props.id, commentQuery)
          commentStore.startPolling(props.id, getCommentWindowQuery)
        } else {
          commentStore.resetState()
        }
      } catch (error) {
        commentStore.message = getErrorMessage(error, t('workbench.errors.commentsUnavailable'))
      }
    }
    await nextTick()
    if (!options.preservePosition) await virtualListRef.value?.scrollToIndex(0, 'start')
    observeSegmentEditorResults()
    scheduleSegmentEditorScrollbarGutterUpdate()
    await router.replace({
      query: {
        ...route.query,
        page: String(segmentStore.currentPage),
        pageSize: String(segmentStore.pageSize),
      },
    })
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.loadMore'))
    if (options.throwOnError) throw error
  }
}

async function handleSegmentPageChange(page: number) {
  if (ignoreNextPaginationPageReset && page === 1) {
    ignoreNextPaginationPageReset = false
    return
  }
  ignoreNextPaginationPageReset = false
  const shouldSyncReturnTarget = segmentSearchOpen.value && !hasEditorSegmentFilter.value
  if (!hasEditorSegmentFilter.value) {
    pendingSegmentSearchReturnPage = page
    captureSegmentSearchReturnPage(page)
  }
  await refreshSegmentPage(page, segmentStore.pageSize, { includeStats: false })
  if (shouldSyncReturnTarget) {
    syncSegmentSearchReturnTarget()
  }
  if (pendingSegmentSearchReturnPage === page) {
    pendingSegmentSearchReturnPage = null
  }
}

async function handleSegmentPageSizeChange(size: number) {
  ignoreNextPaginationPageReset = true
  const shouldSyncReturnTarget = segmentSearchOpen.value && !hasEditorSegmentFilter.value
  if (!hasEditorSegmentFilter.value) {
    pendingSegmentSearchReturnPage = 1
    captureSegmentSearchReturnPage(1)
  }
  try {
    await refreshSegmentPage(1, size, { includeStats: false })
    if (shouldSyncReturnTarget) {
      syncSegmentSearchReturnTarget()
    }
    if (pendingSegmentSearchReturnPage === 1) {
      pendingSegmentSearchReturnPage = null
    }
  } finally {
    ignoreNextPaginationPageReset = false
  }
}

async function runLLMTranslation() {
  pageError.value = ''
  const currentSentenceId = activeSegment.value?.sentence_id || ''
  const isMergeViewBatch = Boolean(
    segmentStore.mergeViewId
    && llmMergeTarget.value === 'merge_view'
    && llmScope.value !== 'current_segment',
  )
  if (segmentStore.mergeViewId && !isMergeViewBatch && !segmentStore.activeFileRecordId) {
    toast.warn('请先选中一个句段，以确定本次 AI 处理的当前文件。')
    return
  }
  if (llmScope.value === 'current_segment' && currentSentenceId && !activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }
  if (llmScope.value === 'current_segment' && !currentSentenceId) {
    toast.warn('请先选中一个句段。')
    return
  }
  try {
    commitActiveSegmentEditorContent()
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      const reason = segmentStore.syncMessage || t('workbench.errors.save')
      pageError.value = reason
      toast.warn(reason)
      return
    }
    await segmentStore.startLLMTranslation(llmScope.value, llmProvider.value, {
      guidelineTemplateId: selectedGuidelineTemplateId.value || undefined,
      temporaryPrompt: workbenchGuidelines.value,
      verifyOfficialNames: verifyOfficialNames.value,
      translationScenario: llmTranslationScenario.value,
      model: llmModel.value || undefined,
      sentenceId: llmScope.value === 'current_segment' ? currentSentenceId : undefined,
      mergeTarget: segmentStore.mergeViewId ? llmMergeTarget.value : undefined,
    })
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.llm'))
  }
}

async function stopLLMTranslation() {
  await segmentStore.abortLLM()
}

async function loadTMCollections() {
  loadingTMCollections.value = true
  try {
    const { data } = await http.get<TMCollection[]>('/translation-memory/collections')
    tmCollections.value = data
    selectDefaultSaveToTMCollection()
  } finally {
    loadingTMCollections.value = false
  }
}

async function openSaveToTMDialog() {
  if (isMergeWorkbench.value) {
    toast.warn('合并视图暂不支持保存到 TM；请切到单文件工作台，或后续按语言对分批执行。')
    return
  }
  if (!segmentStore.fileRecord) {
    return
  }
  pageError.value = ''
  saveToTMScope.value = 'translated'
  saveToTMTargetMode.value = 'new'
  saveToTMNewCollectionName.value = buildDefaultSaveToTMCollectionName()
  try {
    await segmentStore.loadSaveToTMStats(saveToTMScope.value)
  } catch {
    segmentStore.saveToTMStats = null
  }
  if (!tmCollections.value.length) {
    try {
      await loadTMCollections()
    } catch (error) {
      pageError.value = getErrorMessage(error, t('workbench.errors.saveToTMCollectionsLoad'))
      return
    }
  } else {
    selectDefaultSaveToTMCollection()
  }
  showSaveToTMDialog.value = true
}

async function saveToTM() {
  if (!segmentStore.fileRecord) {
    return
  }
  if (saveToTMTargetMode.value === 'new' && !saveToTMNewCollectionName.value.trim()) {
    toast.warn(t('workbench.errors.saveToTMCollectionNameRequired'))
    return
  }
  if (saveToTMTargetMode.value === 'existing' && !saveToTMCollectionId.value) {
    toast.warn(t('workbench.errors.saveToTMCollectionRequired'))
    return
  }

  pageError.value = ''
  savingToTM.value = true
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }

    const payload: SaveToTMPayload = saveToTMTargetMode.value === 'new'
      ? {
          collection_mode: 'new',
          collection_name: saveToTMNewCollectionName.value.trim(),
          scope: saveToTMScope.value,
        }
      : {
          collection_mode: 'existing',
          collection_id: saveToTMCollectionId.value,
          scope: saveToTMScope.value,
        }

    let data: SaveToTMResult
    try {
      const response = await http.post<SaveToTMResult>(`/file-records/${segmentStore.fileRecord.id}/save-to-tm`, payload)
      data = response.data
    } catch (error) {
      if (!axios.isAxiosError(error) || error.response?.status !== 405) {
        throw error
      }
      data = await saveToTMThroughBatchFallback(payload)
    }

    if (data.created_collection) {
      try {
        await loadTMCollections()
      } catch {
        // 保存已经完成，列表刷新失败时保留当前选择，避免把成功结果误报为失败。
      }
    }
    if (data.collection_id) {
      saveToTMCollectionId.value = data.collection_id
    }

    toast.success(t('workbench.messages.saveToTMResult', {
      collection: data.collection_name || saveToTMNewCollectionName.value || '',
      created: data.created_count,
      updated: data.updated_count,
      skipped: data.skipped_count,
    }))
    if (data.created_count + data.updated_count > 0) {
      refreshGlobalNotifications()
    }
    showSaveToTMDialog.value = false
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.saveToTM'))
  } finally {
    savingToTM.value = false
  }
}

function openIssueDialog() {
  if (!canOpenIssueDialog.value) {
    toast.warn(t('issueMarker.errors.missingProject'))
    return
  }
  showIssueDialog.value = true
}

function handleIssueSaved(_marker: IssueMarker) {
  showIssueDialog.value = false
  if (segmentStore.fileRecord) {
    segmentStore.fileRecord.issue_count += 1
    segmentStore.fileRecord.open_issue_count += 1
  }
  toast.success(t('issueMarker.messages.saved'))
}

async function saveNow() {
  if (manualSaving.value) {
    return false
  }
  pageError.value = ''
  manualSaving.value = true
  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return false
    }
    if (isAlignmentWorkbench.value && !await flushAlignmentTextPatches()) {
      pageError.value = '仍有对齐文本未保存，已取消当前操作。'
      return false
    }
    toast.success(t('workbench.messages.synced'))
    return true
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.save'))
    return false
  } finally {
    manualSaving.value = false
  }
}

async function exportTranslatedFile() {
  pageError.value = ''
  try {
    await segmentStore.downloadTranslatedFile()
  } catch (error) {
    const message = getErrorMessage(error, '导出失败。')
    pageError.value = message
    // 导出错误可能包含较长的处置建议（如 AI 转 SVG 超限），
    // 使用常驻 toast 弹窗，避免被顶部单行红字截断。
    toast.error({ title: '导出失败', message, duration: 0 })
  }
}

async function goBack() {
  if (hasProjectReturnContext.value) {
    await router.push({
      name: 'project-detail',
      params: { id: projectReturnId.value },
      ...(projectReturnParent.value ? { query: { from: projectReturnParent.value } } : {}),
    })
    return
  }
  await router.push({ name: 'tasks' })
}

function openFocusWorkbench() {
  if (props.mergeViewId) {
    const resolved = router.resolve({
      name: 'merge-view-focus',
      params: { viewId: props.mergeViewId },
      query: { ...route.query },
    })
    window.open(resolved.href, '_blank', 'noopener,noreferrer')
    return
  }
  if (!props.id) {
    return
  }
  const resolved = router.resolve({
    name: 'workbench-focus',
    params: { id: props.id },
    query: { ...route.query },
  })
  window.open(resolved.href, '_blank', 'noopener,noreferrer')
}

async function loadAllSegments() {
  toast.info('大文档模式已启用分页加载，请使用分页控件切换句段。')
}

async function focusTranslationReviewSentence(sentenceId: string, fileRecordId?: string) {
  const mergeViewId = segmentStore.mergeViewId || props.mergeViewId || ''
  const isMergeMode = Boolean(isMergeWorkbench.value && mergeViewId)
  const fileRecord = segmentStore.fileRecord
  if (!isMergeMode && !fileRecord) {
    return
  }
  if (isMergeMode && !fileRecordId) {
    toast.warn('无法确定问题所属文件。')
    return
  }

  const targetKey = isMergeMode
    ? segmentStore.segmentKeyOf({ sentence_id: sentenceId, file_record_id: fileRecordId } as Segment)
    : sentenceId
  const currentPageIndex = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === targetKey)
  if (currentPageIndex >= 0) {
    await focusEditorSegmentAtIndex(currentPageIndex, { caretAtEnd: true })
    return
  }

  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }

    let data: SegmentPositionResponse
    if (isMergeMode) {
      data = await fetchMergeViewSegmentPosition(mergeViewId, fileRecordId!, sentenceId, {
        pageSize: segmentStore.pageSize,
      })
    } else {
      data = (await http.get<SegmentPositionResponse>(
        `/file-records/${fileRecord!.id}/segments/${encodeURIComponent(sentenceId)}/position`,
        { params: { page_size: segmentStore.pageSize } },
      )).data
    }

    await clearSegmentFiltersForTermQANavigation()
    await refreshSegmentPage(data.page, data.page_size)
    const targetIndex = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === targetKey)
    if (targetIndex === -1) {
      toast.warn('已切换到目标页，但未找到对应句段。')
      return
    }
    await focusEditorSegmentAtIndex(targetIndex, { caretAtEnd: true })
  } catch (error) {
    toast.error({
      title: '跳转翻译校对句段失败',
      message: getErrorMessage(error, '无法定位报告中的句段。'),
    })
  }
}

async function handlePreviewFocus(sentenceId: string) {
  segmentStore.setActiveSentence(sentenceId)

  if (hasEditorSegmentFilter.value) {
    await ensureFilteredCorpusLoaded()
    const filteredIndex = editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === sentenceId)
    if (filteredIndex === -1) {
      return
    }

    await nextTick()
    await virtualListRef.value?.focusIndex(filteredIndex, '[data-segment-target="true"]', 'nearest')
    return
  }

  const index = segmentStore.mergeViewId
    ? editorSegments.value.findIndex((segment) => segmentKeyOf(segment) === sentenceId)
    : await segmentStore.ensureSentenceLoaded(sentenceId)
  if (index === -1) {
    return
  }

  await nextTick()
  await virtualListRef.value?.focusIndex(index, '[data-segment-target="true"]', 'nearest')
}

async function loadExportOptions() {
  if (!segmentStore.fileRecord) return

  loadingExportOptions.value = true
  try {
    const { data } = await http.get(`/file-records/${segmentStore.fileRecord.id}/export-options`)
    exportOptions.value = data.export_options || []
  } catch (error) {
    console.error('加载导出选项失败:', error)
    exportOptions.value = []
  } finally {
    loadingExportOptions.value = false
  }
}

async function toggleExportMenu() {
  if (exporting.value || proofreadingExporting.value) {
    return
  }
  if (showExportMenu.value) {
    showExportMenu.value = false
    return
  }

  // 加载导出选项
  showProofreadingExportMenu.value = false
  await Promise.all([loadExportOptions(), ...(hasWorkflowProofreading.value ? [loadWorkflowExportReadiness()] : [])])
  showExportMenu.value = true
}

function clearExportPollTimer() {
  if (exportPollTimer !== null) {
    window.clearTimeout(exportPollTimer)
    exportPollTimer = null
  }
}

function waitForExportPoll(ms: number) {
  clearExportPollTimer()
  return new Promise<void>((resolve) => {
    exportPollTimer = window.setTimeout(() => {
      exportPollTimer = null
      resolve()
    }, ms)
  })
}

async function waitForFileExportTask(task: FileExportTask) {
  let currentTask = task
  while (true) {
    exportProgress.value = currentTask.progress
    exportMessage.value = currentTask.message || `导出处理中：${currentTask.progress}%`

    if (currentTask.status === 'completed') {
      return currentTask
    }
    if (currentTask.status === 'failed') {
      throw new Error(currentTask.error || currentTask.message || '导出失败。')
    }

    await waitForExportPoll(1200)
    const { data } = await http.get<FileExportTask>(`/file-records/export-tasks/${currentTask.task_id}`)
    currentTask = data
  }
}

async function exportWithTypeForFile(
  exportType: string,
  fileRecordId?: string | null,
  wordExportMode: WordExportMode = 'standard',
) {
  const targetFileRecordId = fileRecordId || segmentStore.fileRecord?.id || ''
  if (!targetFileRecordId || exporting.value || proofreadingExporting.value) return

  pageError.value = ''
  exporting.value = true
  exportProgress.value = 0
  exportMessage.value = wordExportMode === 'revision'
    ? t('workbench.exportModes.revisionSubmitting')
    : t('workbench.exportModes.standardSubmitting')
  showExportMenu.value = false

  try {
    const synced = await syncPendingWorkbenchEdits()
    if (!synced) {
      return
    }

    const styleActive = exportStyleSettings.value.enabled || Boolean(exportStyleSettings.value.pptx?.enabled)
    const stylePayload = styleActive ? exportStyleSettings.value : null
    const includeRevisionMarks = (
      exportType === 'original'
      && wordExportMode === 'revision'
    )
    const exportPayload = (
      stylePayload || includeRevisionMarks
        ? {
            ...(stylePayload ? { style_settings: stylePayload } : {}),
            ...(includeRevisionMarks ? { include_revision_marks: true } : {}),
          }
        : null
    )
    const { data: task } = await http.post<FileExportTask>(
      `/file-records/${targetFileRecordId}/exports`,
      exportPayload,
      { params: { type: exportType } },
    )
    const completedTask = await waitForFileExportTask(task)
    const response = await http.get(
      `/file-records/export-tasks/${completedTask.task_id}/download`,
      { responseType: 'blob' },
    )

    // 从响应头获取文件名
    const resolvedFilename = resolveDownloadFilename(response.headers['content-disposition'], `export.${exportType}`)
    downloadBlob(response.data, resolvedFilename)
    toast.success(
      wordExportMode === 'revision'
        ? t('workbench.exportModes.revisionSuccess')
        : t('workbench.exportModes.standardSuccess'),
    )
    // 导出成功但结果被降级（如部分画板转为位图）时，用常驻提示告知使用者。
    const notice = extractExportNotice(completedTask.message)
    if (notice) {
      toast.warn({ title: '导出结果为混合内容', message: notice, duration: 0 })
    }
  } catch (error) {
    const message = axios.isAxiosError(error)
      ? String(error.response?.data?.detail || '导出失败。')
      : (error instanceof Error ? error.message : '导出失败。')
    pageError.value = message
    // 导出错误可能包含较长的处置建议（如 AI 转 SVG 超限），
    // 使用常驻 toast 弹窗，避免被顶部单行红字截断。
    toast.error({ title: '导出失败', message, duration: 0 })
  } finally {
    clearExportPollTimer()
    exporting.value = false
    exportProgress.value = 0
    exportMessage.value = ''
  }
}

async function exportWithType(exportType: string, wordExportMode: WordExportMode = 'standard') {
  if (wordExportMode === 'revision') {
    const confirmed = await confirm({
      title: t('workbench.exportModes.revisionConfirmTitle'),
      message: t('workbench.exportModes.revisionConfirmMessage'),
      confirmText: t('workbench.exportModes.revisionConfirmAction'),
    })
    if (!confirmed) {
      return
    }
  }
  await exportWithTypeForFile(exportType, segmentStore.fileRecord?.id, wordExportMode)
}

const translatingFilename = ref(false)

async function translateCurrentFilename() {
  const fileRecordId = segmentStore.fileRecord?.id
  if (!fileRecordId || translatingFilename.value) return
  translatingFilename.value = true
  try {
    const translated = await segmentStore.translateFilename(fileRecordId)
    toast.success(`文件名已翻译：${translated}`)
  } catch (error) {
    toast.error({
      title: '文件名翻译失败',
      message: getErrorMessage(error, '无法翻译文件名，请稍后重试。'),
    })
  } finally {
    translatingFilename.value = false
  }
}

// 点击外部关闭导出菜单
function handleClickOutside(event: MouseEvent) {
  const target = event.target as HTMLElement
  if (!target.closest('.export-dropdown')) {
    showExportMenu.value = false
    showProofreadingExportMenu.value = false
  }

  if (
    !target.closest('.workbench-confirm-menu')
    && !target.closest('.workbench-confirm-menu__dropdown')
    && !target.closest('.confirm-segment-menu')
    && !target.closest('.confirm-segment-menu__dropdown')
  ) {
    openConfirmMenu.value = false
  }
  if (
    !target.closest('.workbench-revision-menu')
    && !target.closest('.workbench-revision-menu__dropdown')
    && !target.closest('.workbench-revision-trigger')
  ) {
    openRevisionMenu.value = null
  }
  if (
    segmentScreeningPopoverOpen.value
    && !target.closest('.segment-screening-popover')
    && !target.closest('.segment-editor-toolbar__screening')
  ) {
    segmentScreeningPopoverOpen.value = false
  }
  // 关闭格式化相关的下拉菜单
  if (!target.closest('.case-menu') && !target.closest('.clear-format-menu') && !target.closest('.special-char-menu')) {
    closeAllMenus()
  }
}

async function handleCommentDraft(draft: CommentAnchorDraft) {
  commentStore.setDraftAnchor(draft)
  commentStore.setActiveComment(null)
  const sentenceKey = resolveCommentSentenceKey(draft.sentence_id, activeWorkbenchFileId.value)
  if (sentenceKey) {
    await handlePreviewFocus(sentenceKey)
  }
  activeSideTool.value = 'notes'
}

async function handleCommentFocus(commentId: string) {
  commentStore.setDraftAnchor(null)
  commentStore.setActiveComment(commentId)
  const comment = commentStore.comments.find((item) => item.id === commentId)
  if (comment?.sentence_id) {
    const sentenceKey = resolveCommentSentenceKey(comment.sentence_id, comment.file_record_id)
    if (sentenceKey) {
      await handlePreviewFocus(sentenceKey)
    }
  }
  activeSideTool.value = 'notes'
}

async function handleCreateComment(payload: CommentCreatePayload) {
  const fileRecordId = activeWorkbenchFileId.value || segmentStore.fileRecord?.id || props.id
  if (!fileRecordId) {
    return
  }

  pageError.value = ''
  try {
    const comment = await commentStore.createComment(fileRecordId, payload)
    if (comment.sentence_id) {
      const sentenceKey = resolveCommentSentenceKey(comment.sentence_id, comment.file_record_id || fileRecordId)
      if (sentenceKey) {
        await handlePreviewFocus(sentenceKey)
      }
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.commentSave'))
  }
}

async function handleReplyComment(commentId: string, body: string) {
  pageError.value = ''
  try {
    const comment = await commentStore.replyToComment(commentId, { body })
    if (comment.sentence_id) {
      const sentenceKey = resolveCommentSentenceKey(comment.sentence_id, comment.file_record_id)
      if (sentenceKey) {
        await handlePreviewFocus(sentenceKey)
      }
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.replySave'))
  }
}

async function handleUpdateComment(commentId: string, payload: { body?: string; status?: CommentStatus }) {
  pageError.value = ''
  try {
    const comment = await commentStore.updateComment(commentId, payload)
    if (comment.sentence_id) {
      const sentenceKey = resolveCommentSentenceKey(comment.sentence_id, comment.file_record_id)
      if (sentenceKey) {
        segmentStore.setActiveSentence(sentenceKey)
      }
    }
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.commentUpdate'))
  }
}

async function handleDeleteComment(commentId: string) {
  pageError.value = ''
  try {
    await commentStore.deleteComment(commentId)
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.commentDelete'))
  }
}

function needsInlineSpace(leftText: string, rightText: string) {
  if (!leftText || !rightText) {
    return false
  }

  return /[A-Za-z0-9)]$/.test(leftText) && /^[A-Za-z0-9(]/.test(rightText)
}

function appendToCurrentText(currentText: string, nextText: string) {
  if (!currentText) {
    return nextText
  }
  if (!nextText) {
    return currentText
  }

  const trimmedCurrent = currentText.trimEnd()
  const trimmedNext = nextText.trim()
  if (trimmedCurrent.endsWith(trimmedNext)) {
    return currentText
  }

  const separator = /\s$/.test(currentText) || /^\s/.test(nextText)
    ? ''
    : (needsInlineSpace(currentText.slice(-1), nextText.charAt(0)) ? ' ' : '')

  return `${currentText}${separator}${nextText}`
}

function handleReplaceText(text: string) {
  if (!activeSegment.value) {
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }

  const sentenceId = segmentKeyOf(activeSegment.value)
  updateSegmentTarget(
    sentenceId,
    text,
    undefined,
    { recordUndo: true, undoInputType: 'replaceTargetFromMatchPanel' },
  )
  toast.success(t('matchPanel.textInserted'))
}

function handleAppendText(text: string) {
  if (!activeSegment.value) {
    return
  }
  if (!activeSegmentCanWrite.value) {
    toast.warn('当前流程阶段无编辑权限')
    return
  }

  const activeEditor = getActiveSegmentEditorRow()
  if (activeEditor?.insertOrReplaceTargetText(text)) {
    toast.success(t('matchPanel.textInserted'))
    return
  }

  const sentenceId = segmentKeyOf(activeSegment.value)
  const nextText = appendToCurrentText(activeSegment.value.target_text || '', text)
  updateSegmentTarget(
    sentenceId,
    nextText,
    undefined,
    { recordUndo: true, undoInputType: 'appendTargetFromMatchPanel' },
  )
  toast.success(t('matchPanel.textInserted'))
}

// 加载参考文件匹配结果（工作台初始化时调用）
async function handleMatchPanelResourceEntryChanged(kind: 'tm' | 'term') {
  if (kind !== 'term') return
  await Promise.all([
    loadTermEntries(),
    segmentStore.refreshActiveTermMatches(),
  ])
}

async function loadReferenceMatchResult() {
  const fileRecordId = activeWorkbenchFileId.value
  if (!fileRecordId) return

  try {
    const res = await http.get<import('../types/api').ReferenceMatchResult | null>(
      `/reference/file-records/${fileRecordId}/match-result`
    )
    if (res.data) {
      referenceMatchResult.value = res.data
    }
  } catch {
    // 没有匹配结果或加载失败，静默处理
    referenceMatchResult.value = null
  }
}

// 参考文件匹配处理
function handleReferenceMatchesLoaded(matches: import('../types/api').ReferenceMatchResult) {
  // 保存匹配结果供 WorkbenchMatchPanel 使用
  referenceMatchResult.value = matches

  // 匹配结果加载后显示详细提示
  const messages: string[] = []

  if (matches.exact_count > 0) {
    messages.push(`精确匹配 ${matches.exact_count} 条`)
  }
  if (matches.fuzzy_count > 0) {
    messages.push(`模糊匹配 ${matches.fuzzy_count} 条`)
  }
  if (matches.term_count > 0) {
    messages.push(`术语匹配 ${matches.term_count} 条`)
  }

  if (messages.length > 0) {
    toast.info(`参考匹配完成: ${messages.join('，')}`)
  } else {
    toast.info('未找到匹配的参考内容')
  }
}

async function handleReferenceApplyExactMatches() {
  // 精确匹配应用后重新加载句段
  toast.success('精确匹配已应用，正在刷新...')
  await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize)
}

async function handleReferenceAITranslateComplete(result: { updated_count: number; error_count: number }) {
  // AI翻译完成后重新加载句段
  const message = result.error_count > 0
    ? `AI翻译完成: 成功 ${result.updated_count} 条，失败 ${result.error_count} 条`
    : `AI翻译完成: 成功翻译 ${result.updated_count} 条`
  toast.success(message)
  await refreshSegmentPage(segmentStore.currentPage, segmentStore.pageSize)
}

async function ensureMatchInfoPanelOpen() {
  pageError.value = ''
  activeSideTool.value = 'match-info'

  try {
    await ensureMatchInfoTermContext()
  } catch (error) {
    pageError.value = getErrorMessage(error, t('workbench.errors.sidePanel'))
  }
}

function handleSegmentTargetActivate(sentenceId: string) {
  selectedSentenceIds.value = new Set([sentenceId])
  segmentSelectionAnchorId.value = sentenceId
  segmentStore.setActiveSentence(sentenceId)
}

function handleSegmentSourceActivate(sentenceId: string) {
  selectedSentenceIds.value = new Set([sentenceId])
  segmentSelectionAnchorId.value = sentenceId
  segmentStore.setActiveSentence(sentenceId)
}

watch([() => props.id, () => props.mergeViewId], () => {
  proofreadingTMSelections.clear()
  if (props.mergeViewId) {
    void loadMergeViewTask()
  } else {
    void loadTask()
  }
})

watch(() => segmentStore.dirtyCount, (count, previous) => {
  if (props.mergeViewId && previous > 0 && count === 0 && mergeProofreadingRuns.value.some(run => run.kind === 'proofreading')) {
    void segmentStore.refreshCurrentSegmentPage().then(loadMergeProofreadingContexts)
  }
})
watch(() => segmentStore.segments.map(segment => segment.file_record_id).join(','), () => {
  if (props.mergeViewId) void loadMergeProofreadingContexts()
})
watch(() => [mergeProofreadingScope.value, proofreadingGenerationDraft.retryScope, activeWorkbenchFileId.value], () => {
  if (props.mergeViewId && showProofreadingGenerateDialog.value) void refreshMergeProofreadingPreview()
  if (props.mergeViewId && showProofreadingExportMenu.value) void loadWorkflowExportReadiness()
})

watch(() => segmentStore.activeFileRecordId, () => {
  if (props.mergeViewId) selectActiveMergeProofreadingContext()
  if (!segmentStore.mergeViewId) {
    return
  }
  referenceMatchResult.value = null
  resetResourceSearchResults(
    activeWorkbenchFileId.value
      ? '请输入关键词，搜索当前激活文件绑定的资源库。'
      : '请先选中一个句段后再搜索当前文件绑定的资源库。',
  )
  if (activeSideTool.value === 'terms' && !loadingTermBases.value) {
    void loadTermBases()
  }
  if (
    activeWorkbenchFileId.value
    && (activeSideTool.value === 'reference' || activeSideTool.value === 'match-info')
  ) {
    void loadReferenceMatchResult()
  }
})

watch(selectedTermBaseId, () => {
  resetOnlineTermResults()
  if (!selectedTermBaseId.value) {
    termEntries.value = []
    return
  }
  void loadTermEntries()
})

watch(activeSegmentSourceText, () => {
  resetOnlineTermResults()
})

watch(
  () => boundTermBaseIds.value.join('|'),
  () => {
    if (activeSideTool.value === 'match-info') {
      void ensureMatchInfoTermContext()
      return
    }
    void segmentStore.refreshActiveTermMatches()
    if (activeSideTool.value === 'terms' && !loadingTermBases.value) {
      void loadTermBases()
    }
  },
)

watch(resourceSearchMode, () => {
  if (activeSideTool.value === 'resource-search' && normalizeResourceSearchKeyword(resourceSearchQuery.value)) {
    void runResourceSearch()
  }
})

watch(saveToTMScope, () => {
  if (showSaveToTMDialog.value) {
    void segmentStore.loadSaveToTMStats(saveToTMScope.value)
  }
})

watch([
  segmentDisplayScope,
  sourceSearchQuery,
  targetSearchQuery,
  sourceExcludeQuery,
  targetExcludeQuery,
  searchFuzzyEnabled,
  searchCaseSensitive,
  segmentScreeningQueryKey,
], async () => {
  if (suppressSegmentFilterWatch) {
    return
  }
  searchLoadRequestId += 1
  searchLoadingAllSegments.value = false
  if (segmentStore.fileRecord || segmentStore.mergeViewId) {
    await refreshSegmentPage(1, segmentStore.pageSize)
  }
})

watch(
  () => [
    editorSegments.value.length,
    hasEditorSegmentFilter.value,
    searchLoadingAllSegments.value,
    isStandaloneWorkbench.value,
  ],
  async () => {
    await nextTick()
    observeSegmentEditorResults()
    scheduleSegmentEditorScrollbarGutterUpdate()
  },
  { flush: 'post', immediate: true },
)

/**
 * 处理选区变化，更新格式按钮状态
 * 注意：只在有选中文本时才更新状态，避免覆盖手动设置的格式状态
 */
function handleSelectionChange() {
  const selection = window.getSelection()
  // 只有当有选中文本时才根据选区更新格式状态
  if (selection && !selection.isCollapsed) {
    richTextEditor.updateActiveFormats()
  }
  // 追踪原文编辑器中的光标位置（用于拆分句段）
  trackSourceCaretPosition()
}

function handleWorkbenchFullscreenChange() {
  syncWorkbenchFullscreenState()
  handleResize()
}

function flushWorkbenchInBackground() {
  if (isAlignmentWorkbench.value) void flushAlignmentTextPatches()
  else if (segmentStore.dirtyCount) void segmentStore.syncToBackend()
}

function handleWorkbenchVisibility() {
  if (document.hidden) flushWorkbenchInBackground()
  else void segmentStore.pollSegmentChanges()
}

function warnAboutUnsavedChanges(event: BeforeUnloadEvent) {
  if (!segmentStore.dirtyCount && !segmentStore.saving && !pendingAlignmentTextPatches.size && !alignmentTextSavePromises.size) return
  event.preventDefault()
  event.returnValue = true
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
  window.addEventListener('blur', flushWorkbenchInBackground)
  window.addEventListener('beforeunload', warnAboutUnsavedChanges)
  document.addEventListener('visibilitychange', handleWorkbenchVisibility)
  document.addEventListener('click', handleClickOutside)
  document.addEventListener('selectionchange', handleSelectionChange)
  document.addEventListener('fullscreenchange', handleWorkbenchFullscreenChange)
  void nextTick(() => {
    observeSegmentEditorResults()
    scheduleSegmentEditorScrollbarGutterUpdate()
  })
  void (props.mergeViewId ? loadMergeViewTask() : loadTask())
  void loadGuidelineTemplates()
})

onBeforeUnmount(() => {
  mergeProofreadingDisposed = true
  ++mergeRunRequest
  ++mergeContextRequest
  ++mergeProofreadingRequest
  if (mergeProofreadingTimer !== null) window.clearTimeout(mergeProofreadingTimer)
  for (const timer of alignmentTextSaveTimers.values()) window.clearTimeout(timer)
  alignmentTextSaveTimers.clear()
  stopBottomDrawerResize?.()
  segmentEditorResizeObserver?.disconnect()
  clearTermQAReportRefreshTimers()
  if (segmentEditorScrollbarFrame !== null) {
    window.cancelAnimationFrame(segmentEditorScrollbarFrame)
  }
  window.removeEventListener('resize', handleResize)
  window.removeEventListener('blur', flushWorkbenchInBackground)
  window.removeEventListener('beforeunload', warnAboutUnsavedChanges)
  document.removeEventListener('visibilitychange', handleWorkbenchVisibility)
  document.removeEventListener('click', handleClickOutside)
  document.removeEventListener('selectionchange', handleSelectionChange)
  document.removeEventListener('fullscreenchange', handleWorkbenchFullscreenChange)
  removeAiCapabilityMenuListeners()
  clearExportPollTimer()
  clearProofreadingGenerationPollTimer()
  commentStore.stopPolling()
  segmentStore.stopWorkbenchRequests()
})

async function saveBeforeNavigation() {
  if (isAlignmentWorkbench.value) return flushAlignmentTextPatches()
  return syncPendingWorkbenchEdits()
}

onBeforeRouteUpdate((to, from) => {
  if (to.path !== from.path) return saveBeforeNavigation()
})
onBeforeRouteLeave(saveBeforeNavigation)
</script>

<template>
  <div
    ref="workbenchPageRef"
    class="content-stack content-stack--workbench workbench-page"
    :class="{
      'is-standalone': isStandaloneWorkbench,
      'is-stable-grid': isStandaloneWorkbench,
      'is-ribbon-collapsed': isStandaloneWorkbench && workbenchRibbonCollapsed,
      'is-fullscreen': isWorkbenchFullscreen,
      'has-proofreading-baseline': hasProofreadingBaselines,
      'has-workflow-proofreading': hasWorkflowProofreading,
      'is-proofreading-workbench': isProofreadingWorkbench,
      'is-alignment-workbench': isAlignmentWorkbench,
      'is-workbench-mode-pending': !workbenchModeResolved,
    }"
    data-testid="workbench-page"
  >
    <div v-if="!workbenchModeResolved" class="workbench-mode-loading" role="status">
      <Loader2 class="lucide-spin" :size="30" />
      <span>正在加载任务...</span>
    </div>
    <section
      v-if="isStandaloneWorkbench && isProofreadingWorkbench"
      class="toolbar-panel workbench-toolbar workbench-ribbon proofreading-workbench-toolbar"
      data-testid="proofreading-workbench-toolbar"
    >
      <div class="workbench-ribbon__tabs proofreading-workbench-toolbar__main">
        <button class="workbench-ribbon__tab is-active proofreading-workbench-toolbar__back" type="button" title="返回项目" @click="goBack">
          <ArrowLeft :size="14" />
          <span>{{ proofreadingPhaseLabel }}</span>
        </button>
        <div class="workbench-ribbon__task">
          <strong>{{ workbenchHeaderTitle }}</strong>
          <span>{{ isAlignmentWorkbench ? '原文与原始译文边界调整' : '已有译文二次校对' }} · {{ currentLanguagePair }} · {{ proofreadingContext?.sheet_name || 'Excel' }}</span>
        </div>
        <div class="workbench-ribbon__top-actions" :aria-label="isAlignmentWorkbench ? '对齐编辑操作' : '校对编辑操作'">
          <button class="workbench-ribbon__top-action" type="button" :disabled="protectionUpdating || !selectedSentenceIds.size" @click="setSelectedAutoWriteProtection('protected')">保护选中</button>
          <button class="workbench-ribbon__top-action" type="button" :disabled="protectionUpdating || !selectedSentenceIds.size" @click="setSelectedAutoWriteProtection('released')">解除选中保护</button>
          <template v-if="isAlignmentWorkbench">
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !alignmentUndoStack.length" @click="void undoAlignmentWorkbench()">
              <Undo2 :size="15" /><span>撤回</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !alignmentRedoStack.length" @click="void redoAlignmentWorkbench()">
              <Redo2 :size="15" /><span>前进</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !canMergeSegment" :title="mergeSegmentButtonTitle" @click="handleMergeSegment">
              <Combine :size="15" /><span>合并</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" @click="void splitAlignmentPairInWorkbench()">
              <Split :size="15" /><span>拆分</span>
            </button>
            <button
              class="workbench-ribbon__top-action"
              type="button"
              :disabled="alignmentStructureBusy"
              :title="selectedSentenceIds.size ? '按单元格拆分选中行' : '扫描整批并按单元格拆分'"
              @click="void splitAlignmentPairsByCellInWorkbench()"
            >
              <TableCellsSplit :size="15" /><span>按单元格拆分</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" title="下一项开头的译文移入当前项" @click="void shiftAlignmentBoundaryInWorkbench('target', 'next_into_current')">
              <ChevronUp :size="15" /><span>上移</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" title="当前项末尾的译文移入下一项" @click="void shiftAlignmentBoundaryInWorkbench('target', 'current_into_next')">
              <ChevronDown :size="15" /><span>下移</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" title="下一项开头的原文移入当前项" @click="void shiftAlignmentBoundaryInWorkbench('source', 'next_into_current')">
              <ChevronUp :size="15" /><span>原文上移</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" title="当前项末尾的原文移入下一项" @click="void shiftAlignmentBoundaryInWorkbench('source', 'current_into_next')">
              <ChevronDown :size="15" /><span>原文下移</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" @click="void insertAlignmentPairInWorkbench()">
              <Plus :size="15" /><span>插入</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" :disabled="alignmentStructureBusy || !activeSegment" @click="void deleteAlignmentPairInWorkbench()">
              <Trash2 :size="15" /><span>删除</span>
            </button>
            <button class="workbench-ribbon__top-action" type="button" @click="segmentSearchOpen = !segmentSearchOpen">
              <Search :size="15" /><span>查找</span>
            </button>
            <div class="export-dropdown">
              <button
                class="workbench-ribbon__top-action"
                data-testid="proofreading-export-alignment-button"
                type="button"
                :disabled="proofreadingExportBlocked"
                title="保存当前编辑并导出 Excel 对照表或上下对照 Word"
                @click.stop="showProofreadingExportMenu = !showProofreadingExportMenu"
              >
                <Loader2 v-if="proofreadingExporting" class="lucide-spin" :size="15" />
                <Download v-else :size="15" />
                <span>{{ proofreadingExporting ? '导出中' : '导出对照文档' }}</span>
                <ChevronDown :size="12" />
              </button>
              <div v-if="showProofreadingExportMenu" class="export-dropdown__menu">
                <div class="export-dropdown__group">
                  <div class="export-dropdown__group-title">选择导出格式</div>
                  <button v-for="choice in proofreadingExportChoices" :key="choice.format"
                    class="export-dropdown__item" type="button" :disabled="proofreadingExportBlocked"
                    @click="void exportProofreadingWithFormat(choice.format)">
                    <span class="export-dropdown__item-name">{{ choice.name }}</span>
                    <span class="export-dropdown__item-desc">{{ choice.description }}</span>
                  </button>
                </div>
              </div>
            </div>
            <button
              class="workbench-ribbon__top-action proofreading-workbench-toolbar__primary"
              data-testid="proofreading-complete-alignment-button"
              type="button"
              :disabled="alignmentStructureBusy"
              @click="void enterProofreadingFromAlignment()"
            >
              <Loader2 v-if="alignmentAdvancing" class="lucide-spin" :size="15" />
              <ArrowRight v-else :size="15" />
              <span>{{ alignmentAdvancing ? '保存中' : '完成对齐，进入校对' }}</span>
            </button>
          </template>
          <template v-else>
          <button class="workbench-ribbon__top-action" data-testid="proofreading-save-button" type="button" :disabled="manualSaving" @click="saveNow">
            <Loader2 v-if="manualSaving" class="lucide-spin" :size="15" />
            <Save v-else :size="15" />
            <span>{{ manualSaving ? '保存中' : '保存' }}</span>
          </button>
          <div class="export-dropdown">
            <button
              class="workbench-ribbon__top-action"
              data-testid="proofreading-export-button"
              type="button"
              :disabled="proofreadingExportBlocked"
              title="保存当前编辑并选择校对版导出格式"
              @click.stop="showProofreadingExportMenu = !showProofreadingExportMenu"
            >
              <Loader2 v-if="proofreadingExporting" class="lucide-spin" :size="15" />
              <Download v-else :size="15" />
              <span>{{ proofreadingExportButtonLabel }}</span>
              <ChevronDown :size="12" />
            </button>
            <div v-if="showProofreadingExportMenu" class="export-dropdown__menu">
              <div class="export-dropdown__group">
                <div class="export-dropdown__group-title">选择导出格式</div>
                <button
                  v-for="choice in proofreadingExportChoices"
                  :key="choice.format"
                  class="export-dropdown__item"
                  type="button"
                  :disabled="proofreadingExportBlocked"
                  @click="void exportProofreadingWithFormat(choice.format)"
                >
                  <span class="export-dropdown__item-name">{{ choice.name }}</span>
                  <span class="export-dropdown__item-desc">{{ choice.description }}</span>
                </button>
              </div>
            </div>
          </div>
          <button
            class="workbench-ribbon__top-action"
            data-testid="proofreading-generate-button"
            type="button"
            :disabled="!canStartProofreadingGeneration || proofreadingGenerating"
            :title="proofreadingGenerationDisabledReason || '配置提示词并调用 LLM 生成校对建议'"
            :aria-describedby="proofreadingGenerationDisabledReason ? 'proofreading-generation-disabled-reason' : undefined"
            @click="openProofreadingGenerateDialog"
          >
            <Loader2 v-if="proofreadingGenerating || ['queued', 'running', 'canceling'].includes(proofreadingContext?.batch_status || '')" class="lucide-spin" :size="15" />
            <Bot v-else :size="15" />
            <span>{{ proofreadingGenerationButtonLabel }}</span>
          </button>
          <button
            v-if="proofreadingContext?.can_cancel && ['queued', 'running', 'canceling'].includes(proofreadingContext?.batch_status || '')"
            class="workbench-ribbon__top-action" type="button" @click="void cancelCurrentProofreading()"
          >取消校对</button>
          <button
            v-if="isDocumentPairProofreading"
            class="workbench-ribbon__top-action"
            data-testid="proofreading-reopen-alignment-button"
            type="button"
            :disabled="alignmentAdvancing || !canReopenAlignment"
            :title="canReopenAlignment ? '退回对齐阶段，继续调整原文与译文边界' : reopenAlignmentDisabledReason"
            @click="void reopenAlignmentFromProofreading()"
          >
            <Loader2 v-if="alignmentAdvancing" class="lucide-spin" :size="15" />
            <Undo2 v-else :size="15" />
            <span>退回对齐</span>
          </button>
          <button class="workbench-ribbon__top-action" type="button" title="撤回当前句段的编辑" @click="undoActiveSegmentEdit">
            <Undo2 :size="15" /><span>撤回</span>
          </button>
          <button class="workbench-ribbon__top-action" type="button" title="恢复当前句段的编辑" @click="redoActiveSegmentEdit">
            <Redo2 :size="15" /><span>恢复</span>
          </button>
          <button
            v-if="isDocumentPairProofreading"
            class="workbench-ribbon__top-action"
            data-testid="proofreading-merge-segments-button"
            type="button"
            :disabled="!canMergeSegment"
            :title="mergeSegmentButtonTitle"
            @click="handleMergeSegment"
          >
            <Combine :size="15" />
            <span>合并句段</span>
          </button>
          <button
            class="workbench-ribbon__top-action"
            type="button"
            :class="{ 'is-active': proofreadingDiffVisible }"
            :aria-pressed="proofreadingDiffVisible"
            :title="proofreadingDiffVisible ? '关闭跟踪修订显示，只查看校对版' : '开启跟踪修订显示，查看删除和新增内容'"
            @click="toggleProofreadingRevisionVisible"
          >
            <Columns :size="15" /><span>显示修订</span>
          </button>
          <button class="workbench-ribbon__top-action proofreading-workbench-toolbar__primary" type="button" :disabled="!activeSegmentCanWrite" @click="confirmCurrentSentence">
            <Check :size="15" /><span>确认当前</span>
          </button>
          <button class="workbench-ribbon__top-action proofreading-workbench-toolbar__primary" type="button" :disabled="!activeSegmentCanWrite" @click="void confirmAndMoveToNextUnconfirmed()">
            <ArrowRight :size="15" /><span>确认并下一条</span>
          </button>
          </template>
          <button class="workbench-ribbon__top-action" type="button" :title="workbenchFullscreenTitle" @click="void toggleWorkbenchFullscreen()">
            <Minimize2 v-if="isWorkbenchFullscreen" :size="15" />
            <Maximize2 v-else :size="15" />
            <span>{{ workbenchFullscreenLabel }}</span>
          </button>
        </div>
      </div>

      <div
        v-if="!isAlignmentWorkbench && proofreadingExporting"
        class="proofreading-workbench-toolbar__export-progress"
        role="progressbar"
        aria-label="校对版导出进度"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuenow="Math.round(proofreadingExportProgress)"
      >
        <span :style="{ width: `${Math.max(2, proofreadingExportProgress)}%` }" />
        <strong>{{ Math.round(proofreadingExportProgress) }}%</strong>
      </div>

      <p v-if="!isAlignmentWorkbench && proofreadingGenerationDisabledReason" id="proofreading-generation-disabled-reason" class="proofreading-generation-hint" role="status">
        <Info :size="14" aria-hidden="true" /><span>{{ proofreadingGenerationDisabledReason }}</span>
      </p>
      <div v-if="!isAlignmentWorkbench" class="proofreading-workbench-toolbar__info-strip">
        <span class="proofreading-workbench-toolbar__info-item">
          <Bot :size="13" />模型：<strong>{{ proofreadingModelLabel }}</strong>
        </span>
        <span class="proofreading-workbench-toolbar__info-item">
          <History :size="13" />当前页修订：<strong>{{ proofreadingChangedCount }} 条</strong>
        </span>
        <span v-if="proofreadingContext?.user_instructions" class="proofreading-workbench-toolbar__info-item proofreading-workbench-toolbar__prompt" :title="proofreadingContext.user_instructions">
          <Info :size="13" />提示词：<strong>{{ proofreadingContext.user_instructions }}</strong>
        </span>
        <span v-if="proofreadingContext?.skipped_protected_segments" class="proofreading-workbench-toolbar__info-item">已跳过保护译文 {{ proofreadingContext.skipped_protected_segments }} 条</span>
        <span class="proofreading-workbench-toolbar__legend">蓝色下划线为新增，红色删除线为删除</span>
      </div>
      <div v-else class="proofreading-workbench-toolbar__info-strip">
        <span class="proofreading-workbench-toolbar__info-item"><Info :size="13" />选择一条后调整边界；连续多选可合并</span>
        <span class="proofreading-workbench-toolbar__legend">所有操作自动保存，不生成校对后译文</span>
      </div>
    </section>

    <section
      v-else-if="isStandaloneWorkbench"
      class="toolbar-panel workbench-toolbar workbench-ribbon"
      :class="{ 'is-collapsed': workbenchRibbonCollapsed }"
      data-testid="workbench-ribbon"
    >
      <div class="workbench-ribbon__tabs">
        <button class="workbench-ribbon__tab is-active" type="button">
          {{ t('workbench.ribbon.startTab') }}
        </button>
        <div class="workbench-ribbon__task">
          <strong>{{ workbenchHeaderTitle }}</strong>
          <span>{{ isMergeWorkbench ? workbenchHeaderDescription : currentLanguagePair }}</span>
        </div>
        <div class="workbench-ribbon__top-actions" aria-label="任务操作">
          <button class="workbench-ribbon__top-action" type="button" :disabled="protectionUpdating || !selectedSentenceIds.size" @click="setSelectedAutoWriteProtection('protected')">保护选中</button>
          <button class="workbench-ribbon__top-action" type="button" :disabled="protectionUpdating || !selectedSentenceIds.size" @click="setSelectedAutoWriteProtection('released')">解除选中保护</button>
          <button
            class="workbench-ribbon__top-action"
            data-testid="workbench-save-button"
            type="button"
            :disabled="manualSaving"
            @click="saveNow"
          >
            <Loader2 v-if="manualSaving" class="lucide-spin" :size="15" />
            <Save v-else :size="15" />
            <span>{{ manualSaving ? t('common.actions.saving') : t('workbench.saveNow') }}</span>
          </button>
          <button
            class="workbench-ribbon__top-action"
            type="button"
            :disabled="!canOpenSaveToTMDialog"
            :title="saveToTMButtonTitle"
            @click="void openSaveToTMDialog()"
          >
            <FileCheck :size="15" />
            <span>{{ t('workbench.saveToTM') }}</span>
          </button>
          <div class="export-dropdown">
            <button
              class="workbench-ribbon__top-action"
              data-testid="workbench-export-button"
              type="button"
              :disabled="(!segmentStore.canExport && !hasWorkflowProofreading) || exporting || proofreadingExporting"
              :title="exportButtonTitle"
              @click="toggleExportMenu"
            >
              <Loader2 v-if="exporting || proofreadingExporting" class="lucide-spin" :size="15" />
              <Download v-else :size="15" />
              <span>{{ exportButtonLabel }}</span>
              <ChevronDown :size="12" />
            </button>
            <div v-if="showExportMenu" class="export-dropdown__menu">
              <WorkflowProofreadingExportOptions v-if="hasWorkflowProofreading"
                :choices="workflowProofreadingExportChoices" :disabled="proofreadingExportBlocked"
                @export="void exportProofreadingWithFormat($event)" />
              <component :is="hasWorkflowProofreading ? 'details' : 'div'" class="export-dropdown__other">
              <summary v-if="hasWorkflowProofreading" class="export-dropdown__group-title">其他导出</summary>
              <div class="export-dropdown__group">
                <div class="export-dropdown__group-title">文件名翻译</div>
                <div class="export-dropdown__filename-translate">
                  <span v-if="segmentStore.fileRecord?.translated_filename" class="export-dropdown__filename-translated">
                    {{ segmentStore.fileRecord.translated_filename }}
                  </span>
                  <span v-else class="export-dropdown__filename-translated export-dropdown__filename-translated--empty">
                    尚未翻译文件名
                  </span>
                  <button
                    type="button"
                    class="export-dropdown__item export-dropdown__filename-translate-btn"
                    :disabled="translatingFilename"
                    @click="translateCurrentFilename"
                  >
                    <Loader2 v-if="translatingFilename" class="lucide-spin" :size="14" />
                    <span>{{ translatingFilename ? '翻译中' : (segmentStore.fileRecord?.translated_filename ? '重新翻译' : '翻译文件名') }}</span>
                  </button>
                </div>
              </div>
              <div v-if="loadingExportOptions" class="export-dropdown__loading">
                <Loader2 class="lucide-spin" :size="14" />
                <span>{{ t('common.loading') }}</span>
              </div>
              <template v-else>
                <div
                  v-for="group in groupedExportOptions"
                  :key="group.id"
                  class="export-dropdown__group"
                >
                  <div class="export-dropdown__group-title">{{ group.label }}</div>
                  <template v-for="option in group.options" :key="option.id">
                    <button
                      type="button"
                      class="export-dropdown__item"
                      :disabled="exporting"
                      @click="exportWithType(option.id, 'standard')"
                    >
                      <span class="export-dropdown__item-head">
                        <span class="export-dropdown__item-name">
                          {{ getWorkbenchExportOptionName(option, 'standard') }}
                        </span>
                        <span
                          v-if="getExportOptionExtensionLabel(option)"
                          class="export-dropdown__item-ext"
                        >
                          {{ getExportOptionExtensionLabel(option) }}
                        </span>
                      </span>
                      <span class="export-dropdown__item-desc">
                        {{ getWorkbenchExportOptionDescription(option, 'standard') }}
                      </span>
                    </button>
                    <button
                      v-if="isWordTargetExportOption(option)"
                      type="button"
                      class="export-dropdown__item export-dropdown__item--revision"
                      :disabled="exporting || segmentStore.pendingRevisionCount === 0"
                      @click="exportWithType(option.id, 'revision')"
                    >
                      <span class="export-dropdown__item-head">
                        <span class="export-dropdown__item-name">
                          {{ getWorkbenchExportOptionName(option, 'revision') }}
                        </span>
                        <span class="export-dropdown__item-ext export-dropdown__item-ext--warning">
                          {{ t('workbench.exportModes.experimentalBadge') }}
                        </span>
                      </span>
                      <span class="export-dropdown__item-desc">
                        {{ getWorkbenchExportOptionDescription(option, 'revision') }}
                      </span>
                    </button>
                  </template>
                </div>
              </template>
              </component>
            </div>
          </div>
        </div>
        <button
          class="workbench-ribbon__collapse"
          data-testid="workbench-ribbon-collapse"
          type="button"
          :class="{ 'is-active': workbenchRibbonCollapsed }"
          :title="workbenchRibbonCollapseTitle"
          :aria-label="workbenchRibbonCollapseTitle"
          :aria-expanded="!workbenchRibbonCollapsed"
          @click="toggleWorkbenchRibbonCollapsed"
        >
          <ChevronDown v-if="workbenchRibbonCollapsed" :size="16" />
          <ChevronUp v-else :size="16" />
          <span>{{ workbenchRibbonCollapseLabel }}</span>
        </button>
        <button
          class="workbench-ribbon__fullscreen"
          data-testid="workbench-ribbon-fullscreen"
          type="button"
          :class="{ 'is-active': isWorkbenchFullscreen }"
          :title="workbenchFullscreenTitle"
          :aria-label="workbenchFullscreenTitle"
          :aria-pressed="isWorkbenchFullscreen"
          @click="void toggleWorkbenchFullscreen()"
        >
          <Minimize2 v-if="isWorkbenchFullscreen" :size="16" />
          <Maximize2 v-else :size="16" />
          <span>{{ workbenchFullscreenLabel }}</span>
        </button>
        <button
          class="workbench-ribbon__help"
          type="button"
          :title="t('workbench.settings.title')"
          :aria-label="t('workbench.settings.title')"
          @click="openWorkbenchSettings()"
        >
          <Settings :size="16" />
        </button>
        <button
          class="workbench-ribbon__top-action export-style-trigger"
          type="button"
          :title="t('workbench.exportStyleSettings.buttonTitle')"
          @click="openExportStyleSettings"
        >
          <Settings :size="15" />
          <span>{{ t('workbench.exportStyleSettings.button') }}</span>
        </button>
      </div>

      <div v-if="!authStore.isExternalTranslator && !workbenchRibbonCollapsed" class="workbench-ribbon__ai-strip" aria-label="AI">
        <label class="ai-strip__field">
          <span>{{ t('llm.scenario.label') }}</span>
          <select v-model="llmTranslationScenario" class="field__control" :disabled="segmentStore.llmRunning" data-testid="llm-translation-scenario" :title="t('llm.scenario.mixedDescription')">
            <option v-for="option in llmScenarioOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
          </select>
        </label>
        <label :title="t('llm.names.hint')" style="display:flex;align-items:center;gap:5px;white-space:nowrap">
          <input v-model="verifyOfficialNames" type="checkbox" :disabled="segmentStore.llmRunning" />
          {{ t('llm.names.label') }}
        </label>
        <OfficialNameReport :events="segmentStore.officialNameEvents" />
        <label class="ai-strip__field">
          <span>{{ t('workbench.aiScopeShort') }}</span>
          <select v-model="llmScope" class="field__control" :title="activeMergeFileContextTitle || t('workbench.aiScope')">
            <option v-for="option in workbenchLLMScopeOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>
        <label v-if="isMergeWorkbench && llmScope !== 'current_segment'" class="ai-strip__field">
          <span>对象</span>
          <select v-model="llmMergeTarget" class="field__control" title="选择 AI 修正处理当前文件或整个合并视图">
            <option v-for="option in llmMergeTargetOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>
        <span v-if="isMergeWorkbench" class="ai-strip__context" :title="activeMergeFileContextTitle">
          {{ activeMergeFileContextText }}
        </span>
        <label class="ai-strip__field">
          <span>{{ t('workbench.aiProviderShort') }}</span>
          <select v-model="llmProvider" class="field__control">
            <option v-for="option in llmProviderOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>
        <label class="ai-strip__field ai-strip__field--model">
          <span>{{ t('workbench.aiModelShort') }}</span>
          <LLMModelSelect v-model="llmModel" :options="llmModelSelectOptions" :aria-label="t('workbench.aiModel')" size="small" />
        </label>
        <button
          v-if="!segmentStore.llmRunning"
          class="ai-strip__button ai-strip__button--primary"
          type="button"
          :title="segmentStore.llmMessage"
          @click="runLLMTranslation"
        >
          <Bot :size="15" />
          <span>{{ t('workbench.runAi') }}</span>
        </button>
        <button
          v-else
          class="ai-strip__button ai-strip__button--danger"
          type="button"
          @click="stopLLMTranslation"
        >
          <Loader2 class="lucide-spin" :size="15" />
          <span>{{ t('workbench.stopAi') }}</span>
        </button>
        <button
          class="ai-strip__button"
          type="button"
          :class="{ 'is-active': showGuidelinesPanel }"
          @click="void toggleGuidelinesPanel()"
        >
          <FileText :size="15" />
          <span>{{ t('workbench.guidelinesShort') }}</span>
        </button>
        <button class="ai-strip__button" type="button" aria-disabled="true" @click="showRibbonPlaceholder(t('workbench.ribbon.autoTagging'))">
          <Type :size="15" />
          <span>{{ t('workbench.ribbon.autoTagging') }}</span>
        </button>
      </div>

      <p v-if="!authStore.isExternalTranslator && !workbenchRibbonCollapsed && llmTranslationScenario === 'mixed'" class="llm-scenario-note" role="note">
        {{ t('llm.scenario.mixedDescription') }} {{ t('llm.scenario.mixedHint') }}
      </p>

      <div v-if="!workbenchRibbonCollapsed" class="workbench-ribbon__container container">
        <div class="tool-group tool-group--confirm workbench-confirm-menu">
          <button
            class="tool-col tool-col--big tool-button"
            data-testid="workbench-confirm-menu"
            type="button"
            :class="{ active: openConfirmMenu }"
            :disabled="confirmationActionLoading || confirmJumpActionLoading || segmentStore.totalSegmentCount === 0"
            :aria-expanded="openConfirmMenu"
            aria-haspopup="menu"
            @click.stop="toggleConfirmMenu"
          >
            <span class="tool-line line1 with-big-icon">
              <span class="icon-text-area has_dropdown">
                <Loader2 v-if="confirmationActionLoading || confirmJumpActionLoading" class="lucide-spin tool-single-icon" :size="28" />
                <Check v-else class="tool-single-icon tool-single-icon--confirm" :size="28" />
              </span>
              <span class="dropdown-link" aria-hidden="true">
                <ChevronDown :size="12" />
              </span>
            </span>
            <span class="tool-line"><span class="label">{{ t('workbench.ribbon.confirmSegment') }}</span></span>
          </button>
          <div v-if="openConfirmMenu" class="workbench-confirm-menu__dropdown" role="menu"
            @keydown.esc.stop.prevent="closeConfirmMenu">
            <p class="workbench-confirm-menu__scope" role="note">批量确认或取消确认作用于当前文件全部分页，不受列表勾选影响。</p>
            <button
              data-testid="workbench-confirm-current"
              type="button"
              role="menuitem"
              :disabled="confirmationActionLoading || !activeSegmentCanWrite"
              @click="handleConfirmCurrentFromMenu"
            >
              确认当前句段
            </button>
            <button
              data-testid="workbench-confirm-next"
              type="button"
              role="menuitem"
              :disabled="confirmationActionLoading || confirmJumpActionLoading || !activeSegmentCanWrite"
              @click="openConfirmMenu = false; void confirmAndMoveToNextUnconfirmed()"
            >
              确认并跳到下一个
            </button>
            <div class="workbench-confirm-menu__range" role="group" aria-label="按句段编号范围确认">
              <span class="workbench-confirm-menu__range-label">
                {{ isMergeWorkbench ? '当前文件范围' : '编号范围' }}
              </span>
              <div class="workbench-confirm-menu__range-fields">
                <input
                  v-model="confirmationRangeStart"
                  class="workbench-confirm-menu__range-input"
                  type="number"
                  min="1"
                  :max="activeFileSegmentTotal || undefined"
                  :disabled="confirmationActionLoading"
                  inputmode="numeric"
                  placeholder="起始"
                  aria-label="确认范围起始编号"
                  @keydown.enter.stop.prevent="void handleConfirmRangeSegments()"
                />
                <span aria-hidden="true">~</span>
                <input
                  v-model="confirmationRangeEnd"
                  class="workbench-confirm-menu__range-input"
                  type="number"
                  min="1"
                  :max="activeFileSegmentTotal || undefined"
                  :disabled="confirmationActionLoading"
                  inputmode="numeric"
                  placeholder="结束"
                  aria-label="确认范围结束编号"
                  @keydown.enter.stop.prevent="void handleConfirmRangeSegments()"
                />
              </div>
              <button
                data-testid="workbench-confirm-range"
                type="button"
                role="menuitem"
                :disabled="confirmationActionLoading || (isMergeWorkbench && (!activeMergeViewFile || activeMergeViewFile.can_write === false))"
                @click="void handleConfirmRangeSegments()"
              >
                确认范围
              </button>
            </div>
            <button
              data-testid="workbench-confirm-all"
              type="button"
              role="menuitem"
              :disabled="confirmationActionLoading || confirmableSegmentCount === 0 || (isMergeWorkbench && activeMergeViewFile?.can_write === false)"
              @click="void handleConfirmAllSegments()"
            >
              {{ isMergeWorkbench ? '当前文件全部确认' : '全部确认' }}（{{ confirmableSegmentCount }} 条待确认）
            </button>
            <button
              v-if="isMergeWorkbench"
              data-testid="workbench-confirm-merge-view-all"
              type="button"
              role="menuitem"
              :disabled="confirmationActionLoading || mergeViewConfirmableSegmentCount === 0"
              @click="void handleConfirmAllSegments('merge_view')"
            >
              确认视图全部句段
            </button>
            <button
              class="is-danger"
              data-testid="workbench-cancel-all-confirmations"
              type="button"
              role="menuitem"
              :disabled="confirmationActionLoading || confirmedSegmentCount === 0 || (isMergeWorkbench && activeMergeViewFile?.can_write === false)"
              @click="void handleCancelAllSegmentConfirmations()"
            >
              {{ isMergeWorkbench ? '取消当前文件全部确认' : '取消全部确认' }}（{{ confirmedSegmentCount }} 条）
            </button>
            <button
              v-if="isMergeWorkbench"
              class="is-danger"
              data-testid="workbench-cancel-merge-view-confirmations"
              type="button"
              role="menuitem"
              :disabled="confirmationActionLoading || mergeViewConfirmedSegmentCount === 0"
              @click="void handleCancelAllSegmentConfirmations('merge_view')"
            >
              取消视图全部确认
            </button>
          </div>
        </div>

        <div class="tool-group">
          <span class="tool-col">
            <button class="tool-line tool-button" type="button" data-testid="workbench-undo-button" :disabled="!activeSegmentCanWrite" @click="undoActiveSegmentEdit">
              <span class="icon-text-area">
                <span class="tool-item">
                  <Undo2 class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.undo') }}</span>
                </span>
              </span>
            </button>
            <button class="tool-line tool-button" type="button" data-testid="workbench-redo-button" :disabled="!activeSegmentCanWrite" @click="redoActiveSegmentEdit">
              <span class="icon-text-area">
                <span class="tool-item">
                  <Redo2 class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.redo') }}</span>
                </span>
              </span>
            </button>
          </span>
        </div>

        <div class="tool-group">
          <span class="tool-col align-left">
            <button class="tool-line tool-button" type="button" data-testid="workbench-copy-source-button" :disabled="!activeSegmentCanWrite" @click="copySourceToTarget">
              <span class="icon-text-area has_dropdown">
                <span class="tool-item">
                  <Copy class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.copySource') }}</span>
                </span>
              </span>
              <span class="dropdown-link" aria-hidden="true">
                <ChevronDown :size="11" />
              </span>
            </button>
            <button class="tool-line tool-button" type="button" data-testid="workbench-clear-target-button" :disabled="!activeSegmentCanWrite" @click="clearActiveTarget">
              <span class="icon-text-area">
                <span class="tool-item">
                  <X class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.clearTarget') }}</span>
                </span>
              </span>
            </button>
          </span>
          <span class="tool-col align-left">
            <button class="tool-line tool-button" type="button" data-testid="workbench-space-placeholder-button" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.spacePlaceholderHint')" @click="setActiveTargetSpacePlaceholder">
              <span class="icon-text-area">
                <span class="tool-item">
                  <Space class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.spacePlaceholder') }}</span>
                </span>
              </span>
            </button>
          </span>
        </div>

        <div class="tool-group custom-style">
          <div class="custom-style__grid">
            <button class="style-item tool-button" type="button" data-testid="workbench-format-bold" :class="{ 'is-active': richTextEditor.activeFormats.bold }" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.bold')" @mousedown.prevent @click="applyTextFormat('bold')">
              <span class="icon-text-area"><span class="tool-item"><Bold class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button" type="button" data-testid="workbench-format-italic" :class="{ 'is-active': richTextEditor.activeFormats.italic }" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.italic')" @mousedown.prevent @click="applyTextFormat('italic')">
              <span class="icon-text-area"><span class="tool-item"><Italic class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button" type="button" data-testid="workbench-format-underline" :class="{ 'is-active': richTextEditor.activeFormats.underline }" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.underline')" @mousedown.prevent @click="applyTextFormat('underline')">
              <span class="icon-text-area"><span class="tool-item"><Underline class="tool-label-icon" :size="15" /></span></span>
            </button>
            <div class="case-menu">
              <button class="style-item tool-button" type="button" data-testid="workbench-case-menu-button" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.caseChange')" @mousedown.prevent @click.stop="showCaseMenu = !showCaseMenu">
                <span class="icon-text-area has_dropdown"><span class="tool-item"><Type class="tool-label-icon" :size="15" /></span></span>
                <span class="dropdown-link" aria-hidden="true">
                  <ChevronDown :size="10" />
                </span>
              </button>
              <div v-if="showCaseMenu" class="case-menu__dropdown">
                <button type="button" class="case-menu__item" data-testid="workbench-case-upper" @mousedown.prevent @click="applyCase('upper')">{{ t('workbench.ribbon.caseUpper') }}</button>
                <button type="button" class="case-menu__item" data-testid="workbench-case-lower" @mousedown.prevent @click="applyCase('lower')">{{ t('workbench.ribbon.caseLower') }}</button>
                <button type="button" class="case-menu__item" data-testid="workbench-case-capitalize" @mousedown.prevent @click="applyCase('capitalize')">{{ t('workbench.ribbon.caseCapitalize') }}</button>
                <button type="button" class="case-menu__item" data-testid="workbench-case-sentence" @mousedown.prevent @click="applyCase('sentence')">{{ t('workbench.ribbon.caseSentence') }}</button>
              </div>
            </div>
            <button class="style-item tool-button" type="button" data-testid="workbench-format-strikethrough" :class="{ 'is-active': richTextEditor.activeFormats.strikethrough }" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.strike')" @mousedown.prevent @click="applyTextFormat('strikethrough')">
              <span class="icon-text-area"><span class="tool-item"><Strikethrough class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button" type="button" data-testid="workbench-format-superscript" :class="{ 'is-active': richTextEditor.activeFormats.superscript }" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.superscript')" @mousedown.prevent @click="applyTextFormat('superscript')">
              <span class="icon-text-area"><span class="tool-item"><Superscript class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button" type="button" data-testid="workbench-format-subscript" :class="{ 'is-active': richTextEditor.activeFormats.subscript }" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.subscript')" @mousedown.prevent @click="applyTextFormat('subscript')">
              <span class="icon-text-area"><span class="tool-item"><Subscript class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button visible-characters-toggle" type="button" data-testid="workbench-visible-characters" :class="{ 'is-active': richTextEditor.visibleCharactersEnabled.value }" :aria-pressed="richTextEditor.visibleCharactersEnabled.value" :disabled="!activeSegmentCanWrite" :title="t('workbench.ribbon.visibleCharacters')" @click="toggleVisibleCharacters">
              <span class="icon-text-area"><span class="tool-item"><Pilcrow class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button" type="button" :class="{ 'is-active': richTextEditor.formatMarksVisible.value }" title="显示/隐藏原文与译文样式预览" @click="toggleFormatMarks">
              <span class="icon-text-area"><span class="tool-item"><Tags class="tool-label-icon" :size="15" /></span></span>
            </button>
            <button class="style-item tool-button" type="button" :class="{ 'is-active': richTextEditor.tagEditModeEnabled.value }" :disabled="!activeSegmentCanWrite" title="选中译文样式预览中的文字，一键加/删样式标签" @click="toggleTagEditMode">
              <span class="icon-text-area"><span class="tool-item"><TagIcon class="tool-label-icon" :size="15" /></span></span>
            </button>
            <span class="style-item custom-style__placeholder" aria-hidden="true"></span>
            <span class="style-item custom-style__placeholder" aria-hidden="true"></span>
          </div>
        </div>

        <div class="tool-group">
          <div class="clear-format-menu">
            <button
              class="tool-col tool-col--big tool-button clear-format-menu__main"
              type="button"
              data-testid="workbench-clear-format-button"
              :disabled="!activeSegmentCanWrite"
              @mousedown.prevent
              @click="clearSelectedFormat"
            >
              <span class="tool-line line1 with-big-icon">
                <span class="icon-text-area">
                  <BrushCleaning class="tool-single-icon" :size="27" />
                </span>
              </span>
              <span class="tool-line"><span class="label">{{ t('workbench.ribbon.clearFormat') }}</span></span>
            </button>
            <button
              class="clear-format-menu__toggle"
              type="button"
              :disabled="!activeSegmentCanWrite"
              @click.stop="showClearFormatMenu = !showClearFormatMenu"
            >
              <ChevronDown :size="12" />
            </button>
            <div v-if="showClearFormatMenu" class="clear-format-menu__dropdown">
              <button type="button" class="clear-format-menu__item" data-testid="workbench-clear-selected-format" @mousedown.prevent @click="clearSelectedFormat">{{ t('workbench.ribbon.clearSelectedFormat') }}</button>
              <button type="button" class="clear-format-menu__item" data-testid="workbench-clear-all-format" @mousedown.prevent @click="clearAllFormat">{{ t('workbench.ribbon.clearAllFormat') }}</button>
            </div>
          </div>
        </div>

        <div class="tool-group">
          <button class="tool-col tool-col--big tool-button" type="button" :class="{ active: sourceEditing }" @click="toggleSourceEditing">
            <span class="tool-line line1 with-big-icon">
              <span class="icon-text-area">
                <SquarePen class="tool-single-icon" :size="27" />
              </span>
            </span>
            <span class="tool-line"><span class="label">{{ t('workbench.ribbon.editSource') }}</span></span>
          </button>
        </div>

        <div class="tool-group">
          <span class="tool-col align-left">
            <button
              class="tool-line tool-button"
              type="button"
              :disabled="!canMergeSegment"
              :title="mergeSegmentButtonTitle"
              @click="handleMergeSegment"
            >
              <span class="icon-text-area">
                <span class="tool-item" :class="{ disabled: !canMergeSegment }">
                  <Combine class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.mergeSegment') }}</span>
                </span>
              </span>
            </button>
            <button
              class="tool-line tool-button"
              type="button"
              :disabled="!canSplitSegment"
              :title="t('workbench.shortcutItems.splitSegment')"
              @mousedown.prevent
              @click="handleSplitSegment"
            >
              <span class="icon-text-area">
                <span class="tool-item" :class="{ disabled: !canSplitSegment }">
                  <Split class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.splitSegment') }}</span>
                </span>
              </span>
            </button>
          </span>
        </div>

        <div class="tool-group">
          <button class="tool-col tool-col--big tool-button" type="button" :class="{ active: segmentSearchOpen }" @click="void toggleSegmentSearchPanel()">
            <span class="tool-line line1 with-big-icon">
              <span class="icon-text-area">
                <Search class="tool-single-icon" :size="28" />
              </span>
            </span>
            <span class="tool-line"><span class="label">{{ t('workbench.search.title') }}</span></span>
          </button>
        </div>

        <div class="tool-group tool-group--revision">
          <div class="workbench-revision-track">
            <button
              class="tool-col tool-col--big tool-button workbench-revision-trigger"
              data-testid="workbench-revision-toggle"
              type="button"
              :class="{ active: segmentStore.revisionTrackingEnabled }"
              :aria-pressed="segmentStore.revisionTrackingEnabled"
              @click.stop="toggleRevisionTracking"
            >
              <span class="tool-line line1 with-big-icon" :class="{ active: segmentStore.revisionTrackingEnabled }">
                <span class="icon-text-area">
                  <Type class="tool-single-icon" :size="27" />
                </span>
              </span>
              <span class="tool-line" :class="{ active: segmentStore.revisionTrackingEnabled }"><span class="label">{{ t('workbench.ribbon.trackChanges') }}</span></span>
            </button>
            <button
              class="workbench-revision-track__menu workbench-revision-trigger"
              data-testid="workbench-revision-track-menu"
              type="button"
              :aria-expanded="openRevisionMenu === 'track'"
              :title="t('workbench.ribbon.revisionTraceSettings')"
              @click.stop="toggleRevisionMenu('track')"
            >
              <ChevronDown :size="12" />
            </button>
            <div
              v-if="openRevisionMenu === 'track'"
              class="workbench-revision-menu__dropdown workbench-revision-menu__dropdown--track"
              role="menu"
            >
              <button
                data-testid="workbench-revision-show-trace"
                type="button"
                :class="{ 'is-selected': revisionTraceVisible }"
                @click="setRevisionTraceVisible(true)"
              >
                <span>{{ t('workbench.ribbon.showRevisionTrace') }}</span>
                <Check v-if="revisionTraceVisible" class="workbench-revision-menu__check" :size="13" />
              </button>
              <button
                data-testid="workbench-revision-hide-trace"
                type="button"
                :class="{ 'is-selected': !revisionTraceVisible }"
                @click="setRevisionTraceVisible(false)"
              >
                <span>{{ t('workbench.ribbon.hideRevisionTrace') }}</span>
                <Check v-if="!revisionTraceVisible" class="workbench-revision-menu__check" :size="13" />
              </button>
              <button data-testid="workbench-revision-settings" type="button" @click="openRevisionTraceSettings">
                <span>{{ t('workbench.ribbon.revisionTraceSettings') }}</span>
              </button>
            </div>
          </div>
          <span class="tool-col revision-nav-col">
            <button
              class="tool-line tool-button revision-nav-button"
              data-testid="workbench-revision-prev"
              type="button"
              :disabled="revisionActionLoading || !revisionTraceVisible || !canGoPrevRevision"
              :title="t('workbench.ribbon.prevRevision')"
              :aria-label="t('workbench.ribbon.prevRevision')"
              @click="void goToPendingRevision('prev')"
            >
              <ArrowLeft :size="15" />
            </button>
            <button
              class="tool-line tool-button revision-nav-button"
              data-testid="workbench-revision-next"
              type="button"
              :disabled="revisionActionLoading || !revisionTraceVisible || !canGoNextRevision"
              :title="t('workbench.ribbon.nextRevision')"
              :aria-label="t('workbench.ribbon.nextRevision')"
              @click="void goToPendingRevision('next')"
            >
              <ArrowRight :size="15" />
            </button>
          </span>
          <span class="tool-col align-left revision-action-col">
            <button v-if="Object.keys(segmentStore.reviewSyncFailures).length" type="button"
              class="tool-line tool-button" data-testid="review-sync-retry"
              title="当前编辑已保存，点击重试未完成的修订同步"
              @click="segmentStore.retryReviewSync()">重试修订同步</button>
            <div class="workbench-revision-menu workbench-revision-menu--ribbon">
              <button
                class="tool-line tool-button"
                data-testid="workbench-revision-accept-menu"
                type="button"
                :disabled="revisionActionLoading || !revisionTraceVisible || segmentStore.pendingRevisionCount === 0"
                @click="toggleRevisionMenu('accept')"
              >
                <span class="icon-text-area has_dropdown">
                  <span class="tool-item">
                    <FileCheck class="tool-label-icon" :size="16" />
                    <span class="text">{{ t('workbench.ribbon.acceptRevisions') }}</span>
                  </span>
                </span>
                <span class="dropdown-link" aria-hidden="true">
                  <ChevronDown :size="11" />
                </span>
              </button>
              <div v-if="openRevisionMenu === 'accept'" class="workbench-revision-menu__dropdown">
                <button
                  data-testid="workbench-revision-accept-current"
                  type="button"
                  :disabled="revisionActionLoading || !activePendingRevision"
                  @click="void handleAcceptActiveRevision()"
                >
                  {{ activePendingRevision?.review_sync_group_id ? `接受关联修订（${activePendingRevision.review_sync_count || 1} 个片段）` : t('workbench.ribbon.acceptCurrentRevision') }}
                </button>
                <button
                  data-testid="workbench-revision-accept-all"
                  type="button"
                  :disabled="revisionActionLoading || !revisionTraceVisible || segmentStore.pendingRevisionCount === 0"
                  @click="void handleBatchAcceptRevisions()"
                >
                  {{ t('workbench.ribbon.acceptAllRevisions') }}
                </button>
              </div>
            </div>
            <div class="workbench-revision-menu workbench-revision-menu--ribbon">
              <button
                class="tool-line tool-button"
                data-testid="workbench-revision-reject-menu"
                type="button"
                :disabled="revisionActionLoading || !revisionTraceVisible || segmentStore.pendingRevisionCount === 0"
                @click="toggleRevisionMenu('reject')"
              >
                <span class="icon-text-area has_dropdown">
                  <span class="tool-item">
                    <X class="tool-label-icon" :size="16" />
                    <span class="text">{{ t('workbench.ribbon.rejectRevisions') }}</span>
                  </span>
                </span>
                <span class="dropdown-link" aria-hidden="true">
                  <ChevronDown :size="11" />
                </span>
              </button>
              <div v-if="openRevisionMenu === 'reject'" class="workbench-revision-menu__dropdown">
                <button
                  class="is-danger"
                  data-testid="workbench-revision-reject-current"
                  type="button"
                  :disabled="revisionActionLoading || !activePendingRevision"
                  @click="void handleRejectActiveRevision()"
                >
                  {{ activePendingRevision?.review_sync_group_id ? `拒绝关联修订（${activePendingRevision.review_sync_count || 1} 个片段）` : t('workbench.ribbon.rejectCurrentRevision') }}
                </button>
                <button
                  class="is-danger"
                  data-testid="workbench-revision-reject-all"
                  type="button"
                  :disabled="revisionActionLoading || !revisionTraceVisible || segmentStore.pendingRevisionCount === 0"
                  @click="void handleBatchRejectRevisions()"
                >
                  {{ t('workbench.ribbon.rejectAllRevisions') }}
                </button>
              </div>
            </div>
          </span>
        </div>

        <div class="tool-group">
          <button class="tool-col tool-col--big tool-button" type="button" :disabled="addingTerm" @click="void openAddTermPanel()">
            <span class="tool-line line1 with-big-icon">
              <span class="icon-text-area">
                <Loader2 v-if="addingTerm" class="lucide-spin tool-single-icon" :size="27" />
                <Languages v-else class="tool-single-icon" :size="27" />
              </span>
            </span>
            <span class="tool-line"><span class="label">{{ t('workbench.ribbon.addTerm') }}</span></span>
          </button>
        </div>

        <div class="tool-group">
          <span class="tool-col align-left">
            <div class="special-char-menu">
              <button class="tool-line tool-button" type="button" data-testid="workbench-special-character-menu" :disabled="!activeSegment" @mousedown.prevent @click.stop="showSpecialCharMenu = !showSpecialCharMenu">
                <span class="icon-text-area">
                  <span class="tool-item">
                    <Sigma class="tool-label-icon" :size="16" />
                    <span class="text">{{ t('workbench.ribbon.specialCharacters') }}</span>
                  </span>
                </span>
              </button>
              <div v-if="showSpecialCharMenu" class="special-char-menu__dropdown">
                <div class="special-char-menu__title">{{ t('workbench.ribbon.specialCharacters') }}</div>
                <div class="special-char-menu__grid">
                  <template v-for="(row, rowIdx) in specialCharacters" :key="rowIdx">
                    <button
                      v-for="(char, colIdx) in row"
                      :key="`${rowIdx}-${colIdx}`"
                      type="button"
                      class="special-char-menu__char"
                      :data-testid="`workbench-special-character-${rowIdx}-${colIdx}`"
                      :title="char"
                      @mousedown.prevent
                      @click="insertSpecialChar(char)"
                    >{{ char }}</button>
                  </template>
                </div>
                <div v-if="recentSpecialChars.length" class="special-char-menu__recent">
                  <div class="special-char-menu__recent-row">
                    <button
                      v-for="(char, idx) in recentSpecialChars"
                      :key="idx"
                      type="button"
                      class="special-char-menu__char"
                      :data-testid="`workbench-recent-special-character-${idx}`"
                      :title="char"
                      @mousedown.prevent
                      @click="insertSpecialChar(char)"
                    >{{ char }}</button>
                  </div>
                </div>
              </div>
            </div>
            <button
              class="tool-line tool-button"
              type="button"
              :disabled="!canRunTermQAReport"
              :title="termQAButtonTitle"
              @click="generateCurrentTermQAReport"
            >
              <span class="icon-text-area has_dropdown">
                <span class="tool-item">
                  <Loader2 v-if="generatingTermQAReport" class="tool-label-icon lucide-spin" :size="16" />
                  <ShieldCheck v-else class="tool-label-icon" :size="16" />
                  <span class="text">QA结果</span>
                </span>
              </span>
              <span class="dropdown-link" aria-hidden="true">
                <ChevronDown :size="11" />
              </span>
            </button>
          </span>
        </div>

        <div class="tool-group">
          <span class="tool-col align-left">
            <button
              class="tool-line tool-button"
              type="button"
              :disabled="!canOpenWorkflowTransition || !hasWorkflowTransitionTarget('forward')"
              @click="openWorkflowTransitionDialog('forward')"
            >
              <span class="icon-text-area">
                <span class="tool-item">
                  <ArrowRight class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.workflowForward') }}</span>
                </span>
              </span>
            </button>
            <button
              class="tool-line tool-button"
              type="button"
              :disabled="!canOpenWorkflowTransition || !hasWorkflowTransitionTarget('back')"
              @click="openWorkflowTransitionDialog('back')"
            >
              <span class="icon-text-area has_dropdown">
                <span class="tool-item">
                  <ArrowLeft class="tool-label-icon" :size="16" />
                  <span class="text">{{ t('workbench.ribbon.workflowBack') }}</span>
                </span>
              </span>
              <span class="dropdown-link" aria-hidden="true">
                <ChevronDown :size="11" />
              </span>
            </button>
          </span>
        </div>

        <div class="tool-group tool-group--return">
          <button class="tool-col tool-col--big tool-button" type="button" @click="goBack">
            <span class="tool-line line1 with-big-icon">
              <span class="icon-text-area">
                <ArrowLeft class="tool-single-icon" :size="27" />
              </span>
            </span>
            <span class="tool-line"><span class="label">{{ t('workbench.ribbon.return') }}</span></span>
          </button>
        </div>
      </div>

      <div v-if="!workbenchRibbonCollapsed" class="workbench-ribbon__status" role="status" :title="ribbonStatusTitle">
        <span class="workbench-ribbon__modified-time">{{ lastModifiedStatusText }}</span>
        <span aria-hidden="true">·</span>
        <span>{{ segmentStore.syncMessage }}</span>
        <span aria-hidden="true">·</span>
        <span>{{ segmentStore.llmMessage }}</span>
      </div>

      <div v-if="segmentStore.llmRunning" class="workbench-toolbar__progress">
        <div class="progress-bar">
          <div class="progress-bar__track">
            <div
              class="progress-bar__fill"
              :class="{ 'is-complete': isProgressComplete(segmentStore.llmProgressPercent) }"
              :style="{ width: `${segmentStore.llmProgressPercent}%` }"
            />
          </div>
          <span class="progress-bar__text">{{ segmentStore.llmProgressPercent }}%</span>
        </div>
        <span class="hint-text">
          {{ t('workbench.llmProcessed', {
            processed: segmentStore.llmProcessedCount,
            planned: segmentStore.llmPlannedCount,
            error: segmentStore.llmErrorCount,
          }) }}
        </span>
      </div>
    </section>

    <section v-else class="toolbar-panel workbench-toolbar">
      <div class="toolbar-panel__group workbench-toolbar__group">
        <button
          class="button workbench-action workbench-action--back workbench-toolbar__icon-btn"
          type="button"
          :title="hasProjectReturnContext ? t('workbench.backToProject') : t('workbench.backToTasks')"
          :aria-label="hasProjectReturnContext ? t('workbench.backToProject') : t('workbench.backToTasks')"
          @click="goBack"
        >
          <ArrowLeft :size="16" />
        </button>

        <label class="field field--compact workbench-toolbar__field">
          <span class="field__label">{{ t('llm.scenario.label') }}</span>
          <select v-model="llmTranslationScenario" class="field__control" :disabled="segmentStore.llmRunning" data-testid="llm-translation-scenario" :title="t('llm.scenario.mixedDescription')">
            <option v-for="option in llmScenarioOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
          </select>
          <span v-if="llmTranslationScenario === 'mixed'" class="field__note" role="note">{{ t('llm.scenario.mixedHint') }}</span>
        </label>
        <label :title="t('llm.names.hint')" style="display:flex;align-items:center;gap:5px;white-space:nowrap">
          <input v-model="verifyOfficialNames" type="checkbox" :disabled="segmentStore.llmRunning" />
          {{ t('llm.names.label') }}
        </label>
        <OfficialNameReport :events="segmentStore.officialNameEvents" />

        <label class="field field--compact workbench-toolbar__field">
          <span class="field__label">{{ t('workbench.aiScopeShort') }}</span>
          <select v-model="llmScope" class="field__control" :title="activeMergeFileContextTitle || t('workbench.aiScope')">
            <option v-for="option in workbenchLLMScopeOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>

        <label class="field field--compact workbench-toolbar__field">
          <span class="field__label">{{ t('workbench.aiProviderShort') }}</span>
          <select v-model="llmProvider" class="field__control" :title="t('workbench.aiProvider')">
            <option v-for="option in llmProviderOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>

        <label class="field field--compact workbench-toolbar__field workbench-toolbar__field--model">
          <span class="field__label">{{ t('workbench.aiModelShort') }}</span>
          <LLMModelSelect v-model="llmModel" :options="llmModelSelectOptions" :aria-label="t('workbench.aiModel')" size="small" />
        </label>

        <button
          class="button workbench-action"
          type="button"
          :class="{ 'is-active': showGuidelinesPanel }"
          :title="t('workbench.guidelinesToggle')"
          @click="void toggleGuidelinesPanel()"
        >
          <FileText :size="14" />
          {{ t('workbench.guidelinesShort') }}
        </button>

        <div class="workbench-toolbar__actions">
          <button
            class="button workbench-action workbench-action--save"
            data-testid="workbench-save-button"
            type="button"
            :disabled="manualSaving"
            @click="saveNow"
          >
            <Loader2 v-if="manualSaving" class="lucide-spin" :size="14" />
            <Save v-else :size="14" />
            {{ manualSaving ? t('common.actions.saving') : t('workbench.saveNow') }}
          </button>

          <div class="export-dropdown export-dropdown--toolbar">
            <button
              class="button workbench-action workbench-action--export"
              data-testid="workbench-export-button-toolbar"
              type="button"
              :disabled="(!segmentStore.canExport && !hasWorkflowProofreading) || exporting || proofreadingExporting"
              :title="exportButtonTitle"
              @click="toggleExportMenu"
            >
              <Loader2 v-if="exporting || proofreadingExporting" class="lucide-spin" :size="14" />
              <Download v-else :size="14" />
              {{ exportButtonLabel }}
              <ChevronDown :size="12" />
            </button>
            <button
              class="button workbench-action export-dropdown__settings"
              type="button"
              :title="t('workbench.exportStyleSettings.buttonTitle')"
              @click="openExportStyleSettings"
            >
              <Settings :size="14" />
              {{ t('workbench.exportStyleSettings.button') }}
            </button>
            <div v-if="showExportMenu" class="export-dropdown__menu">
              <WorkflowProofreadingExportOptions v-if="hasWorkflowProofreading"
                :choices="workflowProofreadingExportChoices" :disabled="proofreadingExportBlocked"
                @export="void exportProofreadingWithFormat($event)" />
              <component :is="hasWorkflowProofreading ? 'details' : 'div'" class="export-dropdown__other">
              <summary v-if="hasWorkflowProofreading" class="export-dropdown__group-title">其他导出</summary>
              <div class="export-dropdown__group">
                <div class="export-dropdown__group-title">文件名翻译</div>
                <div class="export-dropdown__filename-translate">
                  <span v-if="segmentStore.fileRecord?.translated_filename" class="export-dropdown__filename-translated">
                    {{ segmentStore.fileRecord.translated_filename }}
                  </span>
                  <span v-else class="export-dropdown__filename-translated export-dropdown__filename-translated--empty">
                    尚未翻译文件名
                  </span>
                  <button
                    type="button"
                    class="export-dropdown__item export-dropdown__filename-translate-btn"
                    :disabled="translatingFilename"
                    @click="translateCurrentFilename"
                  >
                    <Loader2 v-if="translatingFilename" class="lucide-spin" :size="14" />
                    <span>{{ translatingFilename ? '翻译中' : (segmentStore.fileRecord?.translated_filename ? '重新翻译' : '翻译文件名') }}</span>
                  </button>
                </div>
              </div>
              <div v-if="loadingExportOptions" class="export-dropdown__loading">
                <Loader2 class="lucide-spin" :size="14" />
                <span>{{ t('common.loading') }}</span>
              </div>
              <template v-else>
                <div
                  v-for="group in groupedExportOptions"
                  :key="group.id"
                  class="export-dropdown__group"
                >
                  <div class="export-dropdown__group-title">{{ group.label }}</div>
                  <template v-for="option in group.options" :key="option.id">
                    <button
                      type="button"
                      class="export-dropdown__item"
                      :disabled="exporting"
                      @click="exportWithType(option.id, 'standard')"
                    >
                      <span class="export-dropdown__item-head">
                        <span class="export-dropdown__item-name">
                          {{ getWorkbenchExportOptionName(option, 'standard') }}
                        </span>
                        <span
                          v-if="getExportOptionExtensionLabel(option)"
                          class="export-dropdown__item-ext"
                        >
                          {{ getExportOptionExtensionLabel(option) }}
                        </span>
                      </span>
                      <span class="export-dropdown__item-desc">
                        {{ getWorkbenchExportOptionDescription(option, 'standard') }}
                      </span>
                    </button>
                    <button
                      v-if="isWordTargetExportOption(option)"
                      type="button"
                      class="export-dropdown__item export-dropdown__item--revision"
                      :disabled="exporting || segmentStore.pendingRevisionCount === 0"
                      @click="exportWithType(option.id, 'revision')"
                    >
                      <span class="export-dropdown__item-head">
                        <span class="export-dropdown__item-name">
                          {{ getWorkbenchExportOptionName(option, 'revision') }}
                        </span>
                        <span class="export-dropdown__item-ext export-dropdown__item-ext--warning">
                          {{ t('workbench.exportModes.experimentalBadge') }}
                        </span>
                      </span>
                      <span class="export-dropdown__item-desc">
                        {{ getWorkbenchExportOptionDescription(option, 'revision') }}
                      </span>
                    </button>
                  </template>
                </div>
              </template>
              </component>
            </div>
          </div>

          <button
            class="button workbench-action"
            type="button"
            :disabled="!canOpenSaveToTMDialog"
            :title="saveToTMButtonTitle"
            @click="void openSaveToTMDialog()"
          >
            <FileCheck :size="14" />
            {{ t('workbench.saveToTM') }}
          </button>

          <button
            class="button workbench-action workbench-action--issue"
            type="button"
            :disabled="!canOpenIssueDialog"
            :title="canOpenIssueDialog ? t('issueMarker.actions.open') : t('issueMarker.errors.missingProject')"
            @click="openIssueDialog"
          >
            <Flag :size="14" />
            {{ t('issueMarker.actions.open') }}
          </button>

          <button
            v-if="!segmentStore.llmRunning"
            class="button workbench-action workbench-action--ai"
            type="button"
            :title="segmentStore.llmMessage"
            @click="runLLMTranslation"
          >
            <Bot :size="14" />
            {{ t('workbench.runAi') }}
          </button>
          <button
            v-else
            class="button workbench-action workbench-action--stop"
            type="button"
            @click="stopLLMTranslation"
          >
            <Loader2 class="lucide-spin" :size="14" />
            {{ t('workbench.stopAi') }}
          </button>

          <button
            class="button workbench-action workbench-action--settings workbench-toolbar__icon-btn"
            type="button"
            :title="t('workbench.settings.title')"
            :aria-label="t('workbench.settings.title')"
            @click="openWorkbenchSettings()"
          >
            <Settings :size="16" />
          </button>
        </div>
      </div>

      <div class="workbench-toolbar__status" role="status" :title="segmentStore.llmMessage">
        <span class="workbench-toolbar__status-sync">{{ segmentStore.syncMessage }}</span>
        <span class="workbench-toolbar__status-sep" aria-hidden="true">·</span>
        <span class="workbench-toolbar__status-llm">{{ segmentStore.llmMessage }}</span>
      </div>

      <div v-if="segmentStore.llmRunning" class="workbench-toolbar__progress">
        <div class="progress-bar">
          <div class="progress-bar__track">
            <div
              class="progress-bar__fill"
              :class="{ 'is-complete': isProgressComplete(segmentStore.llmProgressPercent) }"
              :style="{ width: `${segmentStore.llmProgressPercent}%` }"
            />
          </div>
          <span class="progress-bar__text">{{ segmentStore.llmProgressPercent }}%</span>
        </div>
        <span class="hint-text">
          {{ t('workbench.llmProcessed', {
            processed: segmentStore.llmProcessedCount,
            planned: segmentStore.llmPlannedCount,
            error: segmentStore.llmErrorCount,
          }) }}
        </span>
      </div>
    </section>

    <Modal
      :open="showGuidelinesPanel"
      width="min(760px, calc(100vw - 32px))"
      @close="closeGuidelinesPanel"
    >
      <div class="workbench-guidelines-panel">
        <div class="workbench-guidelines-panel__head">
          <span class="workbench-guidelines-panel__title">{{ t('workbench.guidelinesTitle') }}</span>
          <div class="workbench-guidelines-panel__actions">
            <button
              class="button button--small"
              type="button"
              :disabled="importingGuidelineTemplate || loadingGuidelineTemplates"
              @click="openGuidelineTemplateImport"
            >
              <Upload :size="13" />
              {{ importingGuidelineTemplate ? t('common.actions.saving') : t('workbench.guidelineImport') }}
            </button>
            <button
              class="button button--small workbench-guidelines-panel__close"
              type="button"
              title="收起细则"
              aria-label="收起细则"
              @click="closeGuidelinesPanel"
            >
              <X :size="13" />
            </button>
          </div>
        </div>
        <input
          ref="guidelineTemplateInputRef"
          class="workbench-guidelines-panel__file"
          type="file"
          accept=".md,.markdown,.txt"
          @change="importGuidelineTemplate"
        >
        <label class="field">
          <span class="field__label">{{ t('workbench.guidelineTemplate') }}</span>
          <select
            v-model="selectedGuidelineTemplateId"
            class="field__control"
            :disabled="loadingGuidelineTemplates"
          >
            <option value="">{{ t('workbench.guidelineTemplateNone') }}</option>
            <option v-for="template in guidelineTemplates" :key="template.id" :value="template.id">
              {{ template.name }}
            </option>
          </select>
        </label>
        <textarea
          ref="guidelinesEditorRef"
          v-model="workbenchGuidelines"
          class="field__control workbench-guidelines-panel__editor"
          rows="4"
          :placeholder="t('workbench.guidelinesPlaceholder')"
        />
        <p class="hint-text">{{ t('workbench.guidelinesHint') }}</p>
      </div>
    </Modal>

    <section v-if="false" class="panel panel--header workbench-overview">
      <div class="workbench-overview__line">
        <button
          v-for="item in statusSummary"
          :key="item.key"
          class="workbench-stat"
          :class="[`workbench-stat--${item.tone}`, { 'is-active': segmentDisplayScope === item.scope }]"
          type="button"
          :aria-pressed="segmentDisplayScope === item.scope"
          :title="item.description"
          @click="toggleSegmentSummaryScope(item.scope)"
        >
          <span>{{ item.label }}</span>
          <strong>{{ item.value }}</strong>
        </button>

        <p class="workbench-overview__tip">
          Tips：译文会自动保存；人工确认后的译文，后续批处理默认会跳过。
        </p>

        <div class="workbench-load-all">
          <span class="hint-text">
            {{ segmentStore.loadingMoreSegments ? t('workbench.loadingMore') : (segmentStore.hasMoreSegments ? t('workbench.loadMoreHint') : t('workbench.loadedAll')) }}
          </span>
          <button
            v-if="segmentStore.hasMoreSegments"
            class="button workbench-action workbench-action--load"
            type="button"
            :disabled="segmentStore.loadingAllSegments"
            @click="loadAllSegments"
          >
            {{ segmentStore.loadingAllSegments ? t('table.loading') : t('workbench.loadAll', { total: segmentStore.totalSegmentCount }) }}
          </button>
        </div>
      </div>
    </section>

    <p v-if="pageError" class="form-message is-error">{{ pageError }}</p>

    <section v-if="segmentStore.loading" class="panel">
      <div class="empty-state">
        <Loader2 class="lucide-spin" :size="32" />
        {{ t('workbench.loadingTask') }}
      </div>
    </section>

    <section v-else class="workbench-layout" :class="{ 'has-active-tool': activeSideTool }">
      <section
        class="panel panel--stretch panel--editor"
        :class="{ 'has-search-open': segmentSearchOpen }"
        :style="segmentEditorFontStyle"
      >
        <div v-if="hasWorkflowProofreading" class="workflow-proofreading-actions" data-testid="workflow-proofreading-actions">
          <span class="workflow-proofreading-actions__summary"><span class="workflow-proofreading-actions__stage"><FileCheck :size="14" />校对阶段</span><span v-if="props.mergeViewId">{{ mergeProofreadingScope === 'merge_view' ? `整个视图 · ${segmentStore.mergeViewDetail?.total_files || 0} 个文件` : `当前文件 · ${activeMergeViewFile?.filename || '未选择'}` }}</span><span v-else>当前可处理 <strong>{{ proofreadingContext?.eligible_segments || 0 }}</strong> 个句段<span v-if="['queued', 'running', 'canceling'].includes(proofreadingContext?.batch_status || '')"> · {{ proofreadingContext?.batch_progress || 0 }}%</span></span></span>
          <div class="workflow-proofreading-actions__buttons">
            <select v-if="props.mergeViewId" v-model="mergeProofreadingScope" class="field__control" aria-label="校对操作范围" :disabled="proofreadingGenerating || proofreadingExporting">
              <option value="merge_view">整个视图</option>
              <option value="current_file" :disabled="!activeWorkbenchFileId">当前文件</option>
            </select>
            <button class="button workflow-proofreading-actions__button workflow-proofreading-actions__button--primary" type="button" :disabled="!canStartProofreadingGeneration || proofreadingGenerating"
              :title="proofreadingGenerationDisabledReason || '配置提示词并调用 LLM 生成校对建议'"
              :aria-describedby="proofreadingGenerationDisabledReason ? 'workflow-proofreading-generation-disabled-reason' : undefined"
              @click="openProofreadingGenerateDialog">
              <Bot :size="14" />{{ proofreadingGenerationButtonLabel }}
            </button>
            <button v-if="props.mergeViewId ? mergeProofreadingActive?.can_cancel : proofreadingContext?.can_cancel && ['queued', 'running', 'canceling'].includes(proofreadingContext?.batch_status || '')" class="button workflow-proofreading-actions__button" type="button" @click="void cancelCurrentProofreading()"><X :size="14" />取消校对</button>
            <div class="export-dropdown">
              <button class="button workflow-proofreading-actions__button" type="button" data-testid="workflow-proofreading-export-button"
                :class="{ 'is-active': showProofreadingExportMenu }" :aria-expanded="showProofreadingExportMenu"
                :disabled="proofreadingExportBlocked" @click.stop="void toggleWorkflowProofreadingExportMenu()">
                <Loader2 v-if="proofreadingExporting" class="lucide-spin" :size="14" />
                <Download v-else :size="14" />{{ proofreadingExporting ? proofreadingExportButtonLabel : '导出校对文件' }}<ChevronDown class="workflow-proofreading-actions__chevron" :size="12" />
              </button>
              <div v-if="showProofreadingExportMenu" class="export-dropdown__menu">
                <WorkflowProofreadingExportOptions :choices="workflowProofreadingExportChoices" :disabled="proofreadingExportBlocked"
                  @export="void exportProofreadingWithFormat($event)" />
                <ul v-if="props.mergeViewId && mergeExportReadiness" class="merge-export-readiness">
                  <li v-for="file in mergeExportReadiness.files" :key="file.file_record_id">{{ file.filename }}：{{ file.skipped_reason || Object.values(file.unavailable_formats || {}).join('；') || '可导出' }}</li>
                </ul>
              </div>
            </div>
            <button class="button workflow-proofreading-actions__button" :class="{ 'is-active': proofreadingDiffVisible }" type="button" :aria-pressed="proofreadingDiffVisible" @click="toggleProofreadingRevisionVisible"><Eye :size="14" />显示修订</button>
          </div>
        </div>
        <p v-if="hasWorkflowProofreading && proofreadingGenerationDisabledReason" id="workflow-proofreading-generation-disabled-reason" class="proofreading-generation-hint" role="status">
          <Info :size="14" aria-hidden="true" /><span>{{ proofreadingGenerationDisabledReason }}</span>
        </p>
        <details v-if="props.mergeViewId && mergeProofreadingRuns.length" class="merge-proofreading-tasks" open data-testid="merge-proofreading-tasks">
          <summary>校对与导出任务</summary>
          <section v-for="run in mergeProofreadingRuns.slice(0, 5)" :key="run.id">
            <strong>{{ run.kind === 'export' ? '打包导出' : 'LLM 校对' }} · {{ run.progress }}% · {{ mergeProofreadingStatus(run.status) }}</strong>
            <button v-if="run.can_cancel" class="button" @click="cancelMergeRun(run)">取消任务</button>
            <button v-if="run.download_available" class="button" @click="downloadMergeProofreadingRun(run)">下载校对文件 ZIP</button>
            <ul><li v-for="file in run.files" :key="file.file_record_id">{{ file.filename }}：{{ file.progress }}% · {{ file.message || mergeProofreadingStatus(file.status) }}</li></ul>
          </section>
        </details>
        <div v-if="hasWorkflowProofreading && proofreadingExporting" class="workflow-proofreading-actions"
          role="progressbar" aria-label="校对文件导出进度" aria-valuemin="0" aria-valuemax="100"
          :aria-valuenow="Math.round(proofreadingExportProgress)">
          {{ proofreadingExportButtonLabel }} · {{ Math.round(proofreadingExportProgress) }}%
        </div>
        <div class="panel-header panel-header--compact segment-editor-toolbar">
          <div class="segment-editor-toolbar__title">
            <div class="section-title section-title--tight">{{ isAlignmentWorkbench ? '对齐条目' : isProofreadingWorkbench ? '校对条目' : t('workbench.editorTitle') }}</div>
            <span class="hint-text">
              当前句段 {{ segmentStore.currentPageStart }}-{{ segmentStore.currentPageEnd }} / {{ segmentStore.matchedSegmentCount }}，总句段 {{ segmentStore.totalSegmentCount }}
            </span>
          </div>
          <div v-if="isProofreadingWorkbench && !isAlignmentWorkbench" class="segment-editor-toolbar__overview proofreading-editor-overview">
            <span><strong>{{ proofreadingChangedCount }}</strong> 本页已修订</span>
            <span><strong>{{ proofreadingUnchangedCount }}</strong> 本页未修改</span>
            <span><strong>{{ proofreadingConfirmedCount }}</strong> 本页已确认</span>
            <span class="segment-editor-toolbar__tip">蓝色条目表示校对版与原译文存在差异；展开“修订差异”可查看具体增删。</span>
          </div>
          <div v-else-if="!isAlignmentWorkbench" class="segment-editor-toolbar__overview">
            <button
              v-for="item in statusSummary"
              :key="item.key"
              class="workbench-stat workbench-stat--compact"
              :class="[`workbench-stat--${item.tone}`, { 'is-active': segmentDisplayScope === item.scope }]"
              type="button"
              :aria-pressed="segmentDisplayScope === item.scope"
              :title="item.description"
              @click="toggleSegmentSummaryScope(item.scope)"
            >
              <span>{{ item.label }}</span>
              <strong>{{ item.value }}</strong>
            </button>
            <span class="segment-editor-toolbar__tip" title="译文会自动保存；人工确认后的译文，后续批处理默认会跳过。">
              Tips：译文自动保存，确认后批处理默认跳过。
            </span>
            <span class="segment-editor-toolbar__loaded">
              {{ t('workbench.pageModeHint') }}
            </span>
          </div>
          <div class="segment-editor-toolbar__actions">
            <button class="button button--ghost" type="button" data-testid="workbench-select-page"
              :disabled="!editorSegments.length || segmentStore.loadingMoreSegments"
              :aria-pressed="allPageSegmentsSelected"
              title="选择当前页筛选后显示的全部句段，不包含其他分页"
              @click="togglePageSegmentSelection">
              {{ allPageSegmentsSelected ? '取消本页全选' : '全选本页' }}
            </button>
            <span v-if="selectedSentenceIds.size" class="hint-text" role="status">已选 {{ selectedSentenceIds.size }} 条</span>
            <button v-if="selectedSentenceIds.size" class="button button--ghost" type="button"
              data-testid="workbench-clear-selection" @click="clearSegmentSelection">清空选择</button>
            <button v-if="isAlignmentWorkbench && alignmentRefreshPending" class="button button--ghost" type="button"
              data-testid="alignment-retry-refresh" title="操作已保存，列表尚未刷新；点击只重新读取结果。"
              :disabled="alignmentOperations.busy.value || alignmentAdvancing" @click="void alignmentOperations.retryRefresh()">
              已保存 · 重试刷新
            </button>
            <div class="segment-editor-toolbar__font-zoom" role="group" aria-label="句段编辑字体缩放">
              <button
                class="segment-editor-toolbar__font-button"
                type="button"
                title="缩小句段字体"
                aria-label="缩小句段字体"
                :disabled="!canDecreaseSegmentEditorFont"
                @click="decreaseSegmentEditorFontScale"
              >
                <ZoomOut :size="14" />
              </button>
              <span class="segment-editor-toolbar__font-value" aria-live="polite">
                {{ segmentEditorFontPercent }}%
              </span>
              <button
                class="segment-editor-toolbar__font-button"
                type="button"
                title="放大句段字体"
                aria-label="放大句段字体"
                :disabled="!canIncreaseSegmentEditorFont"
                @click="increaseSegmentEditorFontScale"
              >
                <ZoomIn :size="14" />
              </button>
              <button
                class="segment-editor-toolbar__font-button"
                type="button"
                title="恢复默认字体大小"
                aria-label="恢复默认字体大小"
                :disabled="segmentEditorFontScale === SEGMENT_EDITOR_FONT_SCALE_DEFAULT"
                @click="resetSegmentEditorFontScale"
              >
                <RotateCcw :size="13" />
              </button>
            </div>
            <label class="segment-editor-toolbar__filter">
              <span class="segment-editor-toolbar__filter-label">{{ t('workbench.search.scopeLabel') }}</span>
              <select
                class="field__control segment-editor-toolbar__filter-select"
                :value="segmentDisplayScope"
                @change="handleSegmentDisplayScopeChange"
              >
                <option
                  v-for="option in segmentDisplayScopeOptions"
                  :key="option.value"
                  :value="option.value"
                >
                  {{ option.label }}
                </option>
              </select>
            </label>
            <div
              v-if="isDocumentPairProofreading"
              class="proofreading-alignment-navigation"
              role="group"
              aria-label="增译和漏译句段跳转"
            >
              <button
                class="proofreading-alignment-navigation__scope is-translation-only"
                :class="{ 'is-active': activeProofreadingAlignmentScope === 'proofreading_translation_only' }"
                type="button"
                :disabled="proofreadingAlignmentNavigationLoading"
                data-testid="proofreading-jump-translation-only"
                title="跳转到下一条增译；首次点击会筛选增译"
                @click="void jumpToNextProofreadingAlignmentIssue('proofreading_translation_only')"
              ><ChevronDown :size="13" />下一个增译</button>
              <button
                class="proofreading-alignment-navigation__scope is-missing"
                :class="{ 'is-active': activeProofreadingAlignmentScope === 'proofreading_missing_translation' }"
                type="button"
                :disabled="proofreadingAlignmentNavigationLoading"
                data-testid="proofreading-jump-missing-translation"
                title="跳转到下一条漏译；首次点击会筛选漏译"
                @click="void jumpToNextProofreadingAlignmentIssue('proofreading_missing_translation')"
              ><ChevronDown :size="13" />下一个漏译</button>
              <template v-if="activeProofreadingAlignmentScope">
                <span class="proofreading-alignment-navigation__position" aria-live="polite">
                  {{ proofreadingAlignmentPositionLabel }}
                </span>
              </template>
            </div>
            <button
              v-if="isProofreadingWorkbench && !isAlignmentWorkbench"
              class="button proofreading-hide-unchanged"
              :class="{ 'is-active': proofreadingHideUnchanged }"
              type="button"
              :title="proofreadingHideUnchanged ? '恢复显示未修改的校对条目' : '隐藏校对版与原译文相同的条目'"
              :aria-pressed="proofreadingHideUnchanged"
              @click="toggleProofreadingHideUnchanged"
            >
              <Eye v-if="proofreadingHideUnchanged" :size="15" />
              <EyeOff v-else :size="15" />
              {{ proofreadingHideUnchanged ? '显示未修改' : '隐藏未修改' }}
            </button>
            <button
              v-if="!isProofreadingWorkbench"
              class="button segment-editor-toolbar__screening"
              :class="{ 'is-active': segmentScreeningPopoverOpen || hasSegmentScreeningFilters }"
              type="button"
              title="句段筛查"
              aria-label="句段筛查"
              :aria-pressed="segmentScreeningPopoverOpen"
              @click.stop="toggleSegmentScreeningPopover"
            >
              <Filter :size="16" />
              <span v-if="segmentScreeningActiveCount > 0" class="segment-editor-toolbar__screening-count">
                {{ segmentScreeningActiveCount }}
              </span>
            </button>
          </div>
        </div>

        <Transition name="segment-screening-popover">
          <section
            v-if="segmentScreeningPopoverOpen"
            class="segment-screening-panel segment-screening-popover"
            @keydown.esc.stop="segmentScreeningPopoverOpen = false"
          >
            <div class="segment-screening-panel__header">
              <div class="segment-screening-panel__title">
                <span class="section-title section-title--tight">句段筛查</span>
                <span v-if="segmentScreeningActiveCount > 0" class="segment-screening-panel__count">
                  {{ segmentScreeningActiveCount }}
                </span>
              </div>
              <div class="segment-screening-panel__header-actions">
                <button
                  class="segment-screening-panel__clear"
                  type="button"
                  :disabled="!hasSegmentScreeningFilters"
                  @click="clearSegmentScreeningFilters"
                >
                  清空
                </button>
                <button
                  class="segment-screening-panel__close"
                  type="button"
                  title="关闭"
                  aria-label="关闭句段筛查"
                  @click="segmentScreeningPopoverOpen = false"
                >
                  <X :size="14" />
                </button>
              </div>
            </div>

            <div class="segment-screening-panel__range">
              <label class="segment-screening-panel__field">
                <span>显示范围：</span>
                <select v-model="segmentScreeningDisplayRange" class="field__control">
                  <option
                    v-for="option in segmentScreeningDisplayRangeOptions"
                    :key="option.value"
                    :value="option.value"
                  >
                    {{ option.label }}
                  </option>
                </select>
              </label>

              <form class="segment-screening-panel__goto" @submit.prevent="void goToSegmentScreeningNumber()">
                <label class="segment-screening-panel__field">
                  <span>句段编号：</span>
                  <input
                    v-model="segmentScreeningNumberInput"
                    class="field__control"
                    type="number"
                    min="1"
                    inputmode="numeric"
                  />
                </label>
                <button class="button" type="submit" :disabled="segmentStore.loadingMoreSegments">
                  前往
                </button>
              </form>
            </div>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段状态：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningStatusOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                  :title="option.hint || ''"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('status', option.value)"
                    @change="toggleSegmentScreeningFilter('status', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段流程：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningWorkflowOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                >
                  <input
                    type="checkbox"
                    :checked="isSegmentScreeningChecked('workflow', option.value)"
                    @change="toggleSegmentScreeningFilter('workflow', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
                <label v-if="segmentScreeningWorkflowOptions.length === 0" class="segment-screening-panel__check is-disabled">
                  <input type="checkbox" disabled />
                  <span>暂无流程阶段</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段匹配类型：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningMatchOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                  :title="option.hint || ''"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('match', option.value)"
                    @change="toggleSegmentScreeningFilter('match', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段修改状态：</span>
                <CircleHelp :size="12" />
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningModifyOptions"
                  :key="option.value"
                  class="segment-screening-panel__check is-disabled"
                >
                  <input type="checkbox" disabled />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>原文内容：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningSourceContentOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                  :title="option.hint || ''"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('source', option.value)"
                    @change="toggleSegmentScreeningFilter('source', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段标识：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningFlagOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('flag', option.value)"
                    @change="toggleSegmentScreeningFilter('flag', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>
          </section>
        </Transition>

        <Transition name="workbench-panel-pop">
          <div
            v-if="segmentSearchOpen"
            id="workbench-segment-search"
            class="workbench-search-panel"
            @keydown.esc.stop="void closeSegmentSearchPanel()"
          >
            <div class="workbench-search-panel__form workbench-search-panel__form--compact">
              <div class="workbench-search-panel__line">
                <label class="workbench-search-panel__field">
                  <span>{{ t('workbench.search.sourceShortLabel') }}</span>
                  <span class="workbench-search-panel__input-wrap">
                    <input
                      ref="sourceSearchInputRef"
                      v-model="sourceSearchQuery"
                      class="field__control"
                      :class="{ 'has-clear-action': sourceSearchQuery }"
                      type="text"
                      :placeholder="t('workbench.search.sourcePlaceholder')"
                      @keydown.enter.prevent="void focusMatchedSegment(1)"
                    />
                    <button
                      v-if="sourceSearchQuery"
                      class="workbench-search-panel__input-clear"
                      type="button"
                      :title="t('workbench.search.clear')"
                      :aria-label="t('workbench.search.clear')"
                      @mousedown.prevent
                      @click="void clearSourceSegmentSearchQuery()"
                    >
                      <X :size="12" />
                    </button>
                  </span>
                </label>

                <label class="workbench-search-panel__field">
                  <span>{{ t('workbench.search.targetShortLabel') }}</span>
                  <span class="workbench-search-panel__input-wrap">
                    <input
                      ref="targetSearchInputRef"
                      v-model="targetSearchQuery"
                      class="field__control"
                      :class="{ 'has-clear-action': targetSearchQuery }"
                      type="text"
                      :placeholder="t('workbench.search.targetPlaceholder')"
                      @keydown.enter.prevent="void focusMatchedSegment(1)"
                    />
                    <button
                      v-if="targetSearchQuery"
                      class="workbench-search-panel__input-clear"
                      type="button"
                      :title="t('workbench.search.clear')"
                      :aria-label="t('workbench.search.clear')"
                      @mousedown.prevent
                      @click="void clearTargetSegmentSearchQuery()"
                    >
                      <X :size="12" />
                    </button>
                  </span>
                </label>

                <label class="workbench-search-panel__toggle" :title="t('workbench.search.fuzzyHint')">
                  <input v-model="searchFuzzyEnabled" type="checkbox">
                  <span>{{ t('workbench.search.fuzzy') }}</span>
                </label>
                <label class="workbench-search-panel__toggle" :title="t('workbench.search.caseSensitiveHint')">
                  <input v-model="searchCaseSensitive" type="checkbox">
                  <span>{{ t('workbench.search.caseSensitive') }}</span>
                </label>

                <button
                  class="button workbench-search-panel__advanced-toggle"
                  :class="{ 'is-active': advancedSearchOpen, 'has-value': hasAdvancedSegmentSearch }"
                  type="button"
                  :aria-pressed="advancedSearchOpen"
                  @click="advancedSearchOpen = !advancedSearchOpen"
                >
                  <Filter :size="12" />
                  <span>{{ t('workbench.search.advanced') }}</span>
                  <span v-if="hasAdvancedSegmentSearch" class="workbench-search-panel__advanced-dot" />
                </button>

                <div class="workbench-search-panel__actions">
                  <button
                    class="button workbench-action workbench-action--search workbench-search-panel__nav"
                    type="button"
                    :disabled="searchLoadingAllSegments || editorSegments.length === 0"
                    :title="t('workbench.search.prev')"
                    :aria-label="t('workbench.search.prev')"
                    @click="void focusMatchedSegment(-1)"
                  >
                    <ChevronUp :size="14" />
                  </button>
                  <button
                    class="button workbench-action workbench-action--search workbench-search-panel__nav"
                    type="button"
                    :disabled="searchLoadingAllSegments || editorSegments.length === 0"
                    :title="t('workbench.search.next')"
                    :aria-label="t('workbench.search.next')"
                    @click="void focusMatchedSegment(1)"
                  >
                    <ChevronDown :size="14" />
                  </button>
                </div>
              </div>

              <div class="workbench-search-panel__line workbench-search-panel__line--replace">
                <label class="workbench-search-panel__field workbench-search-panel__field--replace">
                  <span>{{ t('workbench.search.replaceLabel') }}</span>
                  <span class="workbench-search-panel__input-wrap">
                    <input
                      v-model="replaceSearchText"
                      class="field__control"
                      :class="{ 'has-clear-action': replaceSearchText }"
                      type="text"
                      :placeholder="t('workbench.search.replacePlaceholder')"
                      @keydown.enter.prevent="void replaceCurrentSearchMatch()"
                    />
                    <button
                      v-if="replaceSearchText"
                      class="workbench-search-panel__input-clear"
                      type="button"
                      :title="t('workbench.search.clear')"
                      :aria-label="t('workbench.search.clear')"
                      @mousedown.prevent
                      @click="replaceSearchText = ''"
                    >
                      <X :size="12" />
                    </button>
                  </span>
                </label>

                <button
                  class="button workbench-search-panel__replace-button"
                  type="button"
                  :disabled="!resolveLiteralSearchKeyword(targetSearchQuery)"
                  @click="void replaceCurrentSearchMatch()"
                >
                  {{ t('workbench.search.replace') }}
                </button>
                <button
                  class="button workbench-search-panel__replace-button"
                  type="button"
                  :disabled="!resolveLiteralSearchKeyword(targetSearchQuery)"
                  @click="void replaceAllSearchMatches()"
                >
                  {{ t('workbench.search.replaceAll', { count: segmentStore.matchedSegmentCount }) }}
                </button>
                <button
                  class="button workbench-action workbench-action--search workbench-search-panel__close"
                  type="button"
                  :title="t('workbench.search.collapse')"
                  :aria-label="t('workbench.search.collapse')"
                  @click="void closeSegmentSearchPanel()"
                >
                  <ChevronUp :size="14" />
                  <span>{{ t('workbench.search.collapseShort') }}</span>
                </button>
              </div>

              <div v-if="advancedSearchOpen" class="workbench-search-panel__line workbench-search-panel__line--advanced">
                <label class="workbench-search-panel__field">
                  <span>{{ t('workbench.search.sourceExcludeLabel') }}</span>
                  <span class="workbench-search-panel__input-wrap">
                    <input
                      v-model="sourceExcludeQuery"
                      class="field__control"
                      :class="{ 'has-clear-action': sourceExcludeQuery }"
                      type="text"
                      :placeholder="t('workbench.search.excludePlaceholder')"
                      @keydown.enter.prevent="void focusMatchedSegment(1)"
                    />
                    <button
                      v-if="sourceExcludeQuery"
                      class="workbench-search-panel__input-clear"
                      type="button"
                      :title="t('workbench.search.clear')"
                      :aria-label="t('workbench.search.clear')"
                      @mousedown.prevent
                      @click="sourceExcludeQuery = ''"
                    >
                      <X :size="12" />
                    </button>
                  </span>
                </label>

                <label class="workbench-search-panel__field">
                  <span>{{ t('workbench.search.targetExcludeLabel') }}</span>
                  <span class="workbench-search-panel__input-wrap">
                    <input
                      v-model="targetExcludeQuery"
                      class="field__control"
                      :class="{ 'has-clear-action': targetExcludeQuery }"
                      type="text"
                      :placeholder="t('workbench.search.excludePlaceholder')"
                      @keydown.enter.prevent="void focusMatchedSegment(1)"
                    />
                    <button
                      v-if="targetExcludeQuery"
                      class="workbench-search-panel__input-clear"
                      type="button"
                      :title="t('workbench.search.clear')"
                      :aria-label="t('workbench.search.clear')"
                      @mousedown.prevent
                      @click="targetExcludeQuery = ''"
                    >
                      <X :size="12" />
                    </button>
                  </span>
                </label>
              </div>
            </div>

            <div v-if="hasEditorSegmentFilter || searchLoadingAllSegments" class="workbench-search-panel__meta">
              <span v-if="hasEditorSegmentFilter" class="hint-text">
                {{
                  t('workbench.search.resultSummary', {
                    count: segmentStore.matchedSegmentCount,
                    total: segmentStore.totalSegmentCount,
                  })
                }}
              </span>
              <span v-if="searchLoadingAllSegments" class="hint-text">
                {{ t('workbench.search.loadingAll') }}
              </span>
            </div>
          </div>
        </Transition>

          <div
            class="segment-editor-shell"
            :class="{ 'has-bottom-drawer': activeBottomTool }"
            :style="bottomDrawerPanelHeightStyle"
          >
          <div
            ref="segmentEditorResultsRef"
            class="segment-editor-results"
            :class="{ 'has-workflow-readonly-notice': currentPageWorkflowReadOnlyNotice }"
          >
            <div class="segment-table-head" aria-hidden="true">
              <span>句段</span>
              <span>原文</span>
              <span v-if="hasProofreadingBaselines && !isAlignmentWorkbench">原译文</span>
              <span>{{ isAlignmentWorkbench ? '原始译文' : hasProofreadingBaselines ? '校对版' : '译文' }}</span>
              <span v-if="isProofreadingWorkbench && !isAlignmentWorkbench">修改建议</span>
              <template v-else-if="!isAlignmentWorkbench">
                <span>状态</span>
                <span>阶段</span>
              </template>
            </div>

            <div
              v-if="currentPageWorkflowReadOnlyNotice"
              class="workbench-workflow-readonly-notice"
              role="status"
            >
              <Info :size="16" />
              <span>{{ currentPageWorkflowReadOnlyNotice }}</span>
            </div>

            <div class="segment-editor-list-stage">
              <div
                v-if="segmentStore.loadingMoreSegments"
                class="segment-editor-list-loading"
                aria-live="polite"
              >
                <Loader2 class="lucide-spin" :size="28" />
                <span>{{ t('table.loading') }}</span>
              </div>

              <div
                v-if="hasEditorSegmentFilter && !searchLoadingAllSegments && editorSegments.length === 0"
                class="empty-state workbench-search-empty"
              >
                <Search :size="28" />
                {{ t('workbench.search.noMatch') }}
              </div>

              <VirtualList
                v-else
                ref="virtualListRef"
                :items="editorSegments"
                :item-height="segmentEditorItemHeight"
                :item-key="segmentItemKey"
                :adaptive="!isStandaloneWorkbench"
                :virtualized="!isStandaloneWorkbench"
                :overscan="isStandaloneWorkbench ? 8 : 4"
                :active-descendant="segmentStore.activeSentenceId ? `segment-${segmentStore.activeSentenceId}` : null"
                @reach-end="handleEditorReachEnd"
              >
                <template #default="{ item, index }">
                  <div class="merge-segment-group" :style="segmentEditorFontStyle">
                    <div v-if="shouldShowMergeGroupHeader(item, index)" class="merge-segment-group__header">
                      <div>
                        <strong>{{ item.filename || getMergeGroupFile(item)?.filename || t('workbench.currentTask') }}</strong>
                        <span>{{ getMergeGroupProgressText(item) }}</span>
                      </div>
                      <button
                        class="button merge-segment-group__export"
                        type="button"
                        :disabled="exporting"
                        @click="exportWithTypeForFile('original', item.file_record_id)"
                      >
                        <Download :size="13" />
                        <span>{{ t('common.actions.export') }}</span>
                      </button>
                    </div>
                    <SegmentEditorRow
                      :ref="(instance) => setSegmentEditorRowRef(segmentKeyOf(item), instance)"
                      :segment="item"
                      :segment-key="segmentKeyOf(item)"
                      :index="getEditorSegmentDisplayIndex(segmentKeyOf(item), index)"
                      :active="segmentStore.activeSentenceId === segmentKeyOf(item)"
                      :disabled="!item.can_write || (isAlignmentWorkbench && alignmentStructureBusy)"
                      :source-editing="sourceEditing || (isAlignmentWorkbench && !item.alignment_translation_only)"
                      :selected="selectedSentenceIds.has(segmentKeyOf(item))"
                      :pending-revision="revisionTraceVisible ? segmentStore.getRevisionTrace(segmentKeyOf(item)) : null"
                      :revision-settings="segmentStore.revisionSettings"
                      :revision-busy="revisionActionLoading"
                      :matched-terms="segmentStore.activeSentenceId === segmentKeyOf(item) ? activeMatchedTerms : []"
                      :qa-issues="isProofreadingWorkbench ? [] : segmentStore.getInlineSpellingIssues(item)"
                      :source-search-query="sourceSearchQuery"
                      :target-search-query="targetSearchQuery"
                      :search-case-sensitive="searchCaseSensitive"
                      :show-visible-chars="richTextEditor.visibleCharactersEnabled.value"
                      :show-format-marks="richTextEditor.formatMarksVisible.value"
                      :tag-edit-mode="richTextEditor.tagEditModeEnabled.value"
                      :pending-formats="pendingFormatsForEditor"
                      :source-language="getSegmentLanguageContext(item)?.source_language || null"
                      :target-language="getSegmentLanguageContext(item)?.target_language || null"
                      :original-target-text="isAlignmentWorkbench ? null : proofreadingOriginalTarget(item)"
                      :show-proofreading-baseline-column="hasProofreadingBaselines && !isAlignmentWorkbench"
                      :preserve-workflow-columns="hasWorkflowProofreading"
                      :alignment-mode="isAlignmentWorkbench"
                      :show-proofreading-diff="proofreadingDiffVisible"
                      :proofreading-suggestion="!isAlignmentWorkbench && (isProofreadingWorkbench || (hasWorkflowProofreading && proofreadingOriginalTarget(item) !== null)) ? proofreadingSuggestionFor(item) : null"
                      @focus="segmentStore.setActiveSentence"
                      @blur-commit="handleSegmentTargetBlurCommit"
                      @activate-target="handleSegmentTargetActivate"
                      @activate-source="handleSegmentSourceActivate"
                      @source-caret-change="handleSourceCaretChange"
                      @copy-source-to-target="copySourceToTargetForSegment"
                      @update="handleSegmentTargetUpdate"
                      @update-source="handleSegmentSourceUpdate"
                      @update-target-layout="updateSegmentTargetLayout"
                      @toggle-project-sync="toggleProjectSegmentSync"
                      @toggle-auto-write-protection="toggleAutoWriteProtection"
                      @apply-partial-revision="handleApplyPartialRevision"
                      @ctrl-click="handleSegmentClick"
                      @toggle-selection="handleSegmentClick"
                    />
                  </div>
                </template>
              </VirtualList>
            </div>
          </div>

          <div class="segment-editor-footer">
          <div class="segment-editor-footer__main">
            <div
              v-if="workbenchFooterProgressContext"
              class="segment-editor-footer__progress"
            >
              <span class="segment-editor-footer__progress-label">{{ workbenchFooterProgressContext.label }}</span>
              <WorkflowProgressSummary
                compact
                :progress="workbenchFooterProgressContext.progress"
                :status="workbenchFooterProgressContext.status"
                :workflow-progress="workbenchFooterProgressContext.workflowProgress"
                display-mode="current-stage"
                :current-step-id="workbenchFooterProgressContext.currentStepId"
                :completed-segments="workbenchFooterProgressContext.completedSegments"
                :total-segments="workbenchFooterProgressContext.totalSegments"
                :label="workbenchFooterProgressContext.label"
                :detail-title="t('common.progress.workflowDetail')"
              />
            </div>
            <Pagination
              :total="segmentStore.matchedSegmentCount"
              :page="segmentStore.currentPage"
              :page-size="segmentStore.pageSize"
              :page-sizes="segmentPageSizes"
              :loading="segmentStore.loadingMoreSegments"
              @update:page="handleSegmentPageChange"
              @update:page-size="handleSegmentPageSizeChange"
            />
          </div>

          <div
            v-if="!isProofreadingWorkbench"
            ref="bottomPanelRef"
            class="segment-editor-bottom-tools"
            :class="{ 'is-docked': activeBottomTool }"
            aria-label="工作台底部工具栏"
          >
            <button
              class="segment-editor-bottom-tool segment-editor-bottom-tool--qa"
              :class="{ 'is-active': activeBottomTool === 'qa-result' }"
              type="button"
              :title="isMergeWorkbench ? termQAButtonTitle : (termQAReport ? `QA结果：${termQAReport.active_issue_count} 条待处理` : '生成 QA 结果')"
              :aria-pressed="activeBottomTool === 'qa-result'"
              :disabled="loadingTermQAReport || generatingTermQAReport"
              @click="void openTermQAResult()"
            >
              <Loader2 v-if="loadingTermQAReport || generatingTermQAReport" class="lucide-spin" :size="14" />
              <ShieldCheck v-else :size="14" />
              <span>QA结果</span>
              <span
                v-if="termQAReport"
                class="segment-editor-bottom-tool__badge"
                :class="{ 'is-clean': termQAReport.active_issue_count === 0 }"
              >
                {{ termQAReport.active_issue_count }}
              </span>
            </button>
            <div class="segment-editor-bottom-tool-dropdown">
              <button
                ref="aiCapabilityTriggerRef"
                class="segment-editor-bottom-tool segment-editor-bottom-tool--qa segment-editor-bottom-tool--ai-capability"
                :class="{ 'is-active': activeBottomTool === 'number-check' || activeBottomTool === 'style-tag-check' }"
                type="button"
                :title="aiCapabilityButtonTitle"
                :aria-expanded="showAiCapabilityMenu"
                aria-haspopup="menu"
                :disabled="isAiCapabilityBusy"
                @click.stop="void toggleAiCapabilityMenu()"
              >
                <Loader2 v-if="isAiCapabilityBusy" class="lucide-spin" :size="14" />
                <Bot v-else :size="14" />
                <span>AI能力</span>
                <ChevronUp v-if="showAiCapabilityMenu" :size="12" />
                <ChevronDown v-else :size="12" />
                <span
                  v-if="aiCapabilityBadgeCount !== null"
                  class="segment-editor-bottom-tool__badge"
                  :class="{ 'is-clean': aiCapabilityBadgeCount === 0 }"
                >
                  {{ aiCapabilityBadgeCount }}
                </span>
              </button>
              <Teleport :to="isWorkbenchFullscreen && workbenchPageRef ? workbenchPageRef : 'body'">
                <div
                  v-if="showAiCapabilityMenu"
                  ref="aiCapabilityMenuRef"
                  class="segment-editor-bottom-tool-dropdown__menu"
                  :style="aiCapabilityMenuStyle"
                  role="menu"
                  aria-label="AI能力"
                  @click.stop
                >
                  <button
                    type="button"
                    role="menuitem"
                    class="segment-editor-bottom-tool-dropdown__item"
                    :class="{ 'is-active': activeBottomTool === 'number-check' }"
                    :disabled="loadingNumberCheck || generatingNumberCheck"
                    @click="void selectAiCapability('number-check')"
                  >
                    <Loader2 v-if="loadingNumberCheck || generatingNumberCheck" class="lucide-spin" :size="14" />
                    <Sigma v-else :size="14" />
                    <span>数字专检</span>
                    <span
                      v-if="numberCheckReport"
                      class="segment-editor-bottom-tool-dropdown__badge"
                      :class="{ 'is-clean': numberCheckReport.active_issue_count === 0 }"
                    >
                      {{ numberCheckReport.active_issue_count }}
                    </span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    class="segment-editor-bottom-tool-dropdown__item"
                    :class="{ 'is-active': activeBottomTool === 'style-tag-check' }"
                    :disabled="loadingStyleTagCheck || generatingStyleTagCheck"
                    @click="void selectAiCapability('style-tag-check')"
                  >
                    <Loader2 v-if="loadingStyleTagCheck || generatingStyleTagCheck" class="lucide-spin" :size="14" />
                    <Palette v-else :size="14" />
                    <span>样式标记专检</span>
                    <span
                      v-if="styleTagCheckReport"
                      class="segment-editor-bottom-tool-dropdown__badge"
                      :class="{ 'is-clean': styleTagCheckReport.candidate_count === 0 }"
                    >
                      {{ styleTagCheckReport.candidate_count }}
                    </span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    class="segment-editor-bottom-tool-dropdown__item"
                    :class="{ 'is-active': activeBottomTool === 'translation-review' }"
                    @click="void selectAiCapability('translation-review')"
                  >
                    <ShieldCheck :size="14" />
                    <span>翻译内容校对</span>
                    <span
                      v-if="translationReviewActiveCount !== null"
                      class="segment-editor-bottom-tool-dropdown__badge"
                      :class="{ 'is-clean': translationReviewActiveCount === 0 }"
                    >
                      {{ translationReviewActiveCount }}
                    </span>
                  </button>
                </div>
              </Teleport>
            </div>
            <button
              v-for="tool in bottomToolButtons"
              :key="tool.key"
              class="segment-editor-bottom-tool"
              :class="[
                `segment-editor-bottom-tool--${tool.tone}`,
                {
                  'is-active': activeBottomTool === tool.key,
                  'is-loading': isBottomToolLoading(tool.key),
                },
              ]"
              type="button"
              :title="isBottomToolLoading(tool.key) ? t('common.loading') : tool.label"
              :aria-pressed="activeBottomTool === tool.key"
              :aria-busy="isBottomToolLoading(tool.key)"
              :disabled="isBottomToolDisabled(tool.key)"
              @click="void openBottomTool(tool.key)"
            >
              <Loader2 v-if="isBottomToolLoading(tool.key)" class="lucide-spin" :size="14" />
              <component :is="tool.icon" v-else :size="14" />
              <span>{{ isBottomToolLoading(tool.key) ? t('common.loading') : tool.label }}</span>
            </button>
          </div>

          </div>

          <Transition name="workbench-bottom-drawer">
            <section
              v-if="activeBottomTool"
              ref="bottomDrawerRef"
              class="workbench-bottom-drawer"
              :class="[
                `workbench-bottom-drawer--${activeBottomTool}`,
                {
                  'is-wide': activeBottomTool === 'split-preview' || activeBottomTool === 'qa-result' || activeBottomTool === 'number-check' || activeBottomTool === 'style-tag-check' || activeBottomTool === 'translation-review',
                  'is-loading': bottomDrawerPreviewBusy,
                  'is-resizable': isBottomDrawerResizable,
                  'is-resizing': isBottomDrawerResizing,
                },
              ]"
              :style="isBottomDrawerResizable ? bottomDrawerHeightStyle : undefined"
              :aria-busy="bottomDrawerPreviewBusy"
              @keydown.esc.stop="closeBottomDrawer"
            >
              <div
                v-if="isBottomDrawerResizable"
                class="workbench-bottom-drawer__resize-handle"
                role="separator"
                tabindex="0"
                title="拖动调整窗口高度"
                aria-label="拖动调整窗口高度"
                aria-orientation="horizontal"
                :aria-valuemin="BOTTOM_DRAWER_MIN_HEIGHT"
                :aria-valuemax="bottomDrawerMaxHeight"
                :aria-valuenow="bottomDrawerResizeValue"
                @pointerdown="startBottomDrawerResize"
                @keydown="handleBottomDrawerResizeKeydown"
              />

              <button
                v-if="activeBottomTool === 'history' || activeBottomTool === 'qa-result' || activeBottomTool === 'number-check' || activeBottomTool === 'style-tag-check' || activeBottomTool === 'translation-review'"
                class="workbench-bottom-drawer__close"
                type="button"
                title="关闭"
                aria-label="关闭"
                @click="closeBottomDrawer"
              >
                <X :size="14" />
              </button>

              <div
                v-if="bottomDrawerPreviewBusy"
                class="workbench-bottom-drawer__loading"
                role="status"
                aria-live="polite"
              >
                <div class="workbench-bottom-drawer__loading-body">
                  <Loader2 class="lucide-spin" :size="30" />
                  <div>
                    <strong>{{ bottomDrawerPreviewLoadingTitle }}</strong>
                    <span>{{ bottomDrawerPreviewLoadingMessage }}</span>
                  </div>
                </div>
              </div>

              <SplitPreviewPanel
                v-if="activeBottomTool === 'split-preview'"
                key="bottom-split-preview"
                class="workbench-bottom-drawer__preview workbench-bottom-drawer__preview--split"
                :source-html="sourcePreviewHtml"
                :target-html="targetPreviewHtml"
                :source-supported="sourcePreviewSupported"
                :target-supported="targetPreviewSupported"
                :source-loading="sourcePreviewLoading"
                :target-loading="targetPreviewLoading"
                :active-sentence-id="segmentStore.activeSentenceId"
                :target-render-mode="targetPreviewRenderMode"
                :target-segments="targetPreviewRenderMode === 'target' ? segmentStore.segments : []"
                :target-updated-sentence-id="segmentStore.lastPreviewUpdatedSentenceId"
                :target-updated-sentence-text="segmentStore.lastPreviewUpdatedText"
                :target-update-token="segmentStore.previewUpdateToken"
                :comments="commentStore.comments"
                :active-comment-id="commentStore.activeCommentId"
                :source-language="activeWorkbenchFileContext?.source_language || null"
                :target-language="activeWorkbenchFileContext?.target_language || null"
                @close="closeBottomDrawer"
                @focus-sentence="handlePreviewFocus"
                @focus-comment="handleCommentFocus"
                @request-comment="handleCommentDraft"
                @rendering-change="handleBottomPreviewRenderingChange"
              />

              <PreviewPanel
                v-else-if="activeBottomTool === 'source-preview' || activeBottomTool === 'target-preview'"
                key="bottom-single-preview"
                class="preview-panel--drawer workbench-bottom-drawer__preview"
                :title="activeBottomTool === 'source-preview' ? t('workbench.tools.sourcePreview') : t('workbench.tools.targetPreview')"
                :html="activeBottomTool === 'source-preview' ? segmentStore.previewHtml : targetPreviewHtml"
                :supported="activeBottomTool === 'source-preview' ? segmentStore.previewSupported : targetPreviewSupported"
                :loading="activeBottomTool === 'source-preview' ? sourcePreviewLoading : targetPreviewLoading"
                :active-sentence-id="segmentStore.activeSentenceId"
                :comments="commentStore.comments"
                :active-comment-id="commentStore.activeCommentId"
                :enable-comment-selection="true"
                :language="activeBottomTool === 'source-preview'
                  ? (activeWorkbenchFileContext?.source_language || null)
                  : (activeWorkbenchFileContext?.target_language || null)"
                :render-mode="activeBottomTool === 'target-preview' ? targetPreviewRenderMode : 'static'"
                :segments="activeBottomTool === 'target-preview' && targetPreviewRenderMode === 'target' ? segmentStore.segments : []"
                :updated-sentence-id="activeBottomTool === 'target-preview' ? segmentStore.lastPreviewUpdatedSentenceId : null"
                :updated-sentence-text="activeBottomTool === 'target-preview' ? segmentStore.lastPreviewUpdatedText : ''"
                :update-token="activeBottomTool === 'target-preview' ? segmentStore.previewUpdateToken : 0"
                @focus-sentence="handlePreviewFocus"
                @focus-comment="handleCommentFocus"
                @request-comment="handleCommentDraft"
                @close="closeBottomDrawer"
                @rendering-change="handleBottomPreviewRenderingChange"
              />

              <WorkbenchHistoryPanel
                v-else-if="activeBottomTool === 'history'"
                key="bottom-history"
                class="workbench-bottom-drawer__history"
                :active-sentence-id="segmentStore.activeSentenceId"
                :comments="commentStore.comments"
                :history="activeSegmentHistory"
              />

              <div v-else-if="activeBottomTool === 'qa-result'" class="workbench-bottom-drawer__qa">
                <div class="workbench-bottom-drawer__header workbench-bottom-drawer__header--qa">
                  <div class="workbench-bottom-drawer__header-lead">
                    <div class="section-title section-title--tight">QA 结果</div>
                    <p class="panel-subtitle">{{ termQAReportSubtitle }}</p>
                  </div>

                  <div v-if="termQAReport" class="term-qa-dialog__summary">
                    <span class="term-qa-stat">
                      <em class="term-qa-stat__value">{{ termQAReport.active_issue_count }}</em>
                      <span class="term-qa-stat__label">待处理</span>
                    </span>
                    <span class="term-qa-stat is-muted">
                      <em class="term-qa-stat__value">{{ termQAReport.ignored_count }}</em>
                      <span class="term-qa-stat__label">已忽略</span>
                    </span>
                    <span class="term-qa-dialog__meta">
                      {{ termQAReportMetaText }}
                    </span>
                  </div>

                  <div class="term-qa-dialog__actions">
                    <label
                      v-if="termQAReport && termQAReport.items.length > 0"
                      class="term-qa-dialog__toggle term-qa-dialog__batch-ignore-toggle"
                      :class="{ 'is-disabled': updatingTermQAIgnore }"
                      title="开启后，忽略时会同时处理当前 QA 结果中跨分页、跨文件的完全相同问题"
                    >
                      <input
                        type="checkbox"
                        :checked="preferencesStore.batchIgnoreIdenticalQA"
                        :disabled="updatingTermQAIgnore"
                        aria-label="相同问题批量忽略"
                        @change="preferencesStore.setBatchIgnoreIdenticalQA(($event.target as HTMLInputElement).checked)"
                      >
                      <span>相同问题批量忽略</span>
                    </label>
                    <select
                      v-if="termQAReport && termQAReport.items.length > 0"
                      v-model="termQAReportFilter"
                      class="term-qa-dialog__filter-select"
                      title="切换 QA 问题显示范围"
                    >
                      <option value="active">待处理</option>
                      <option value="ignored">已忽略</option>
                      <option value="all">全部</option>
                    </select>
                    <button
                      v-if="termQAReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="termQAReportFilter === 'ignored' || activeTermQAReportItems.length === 0 || updatingTermQAIgnore || applyingTermQAFixes"
                      title="全选未忽略"
                      @click="toggleAllActiveTermQAItems(!allActiveTermQAItemsSelected)"
                    >
                      {{ allActiveTermQAItemsSelected ? '取消' : '全选' }}
                    </button>
                    <button
                      v-if="termQAReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="termQASafeProcessTargets.length === 0 || applyingTermQAFixes"
                      :title="selectedTermQAReportItems.length ? '安全处理所选 QA 问题' : '安全处理全部待处理 QA 问题'"
                      @click="void applyAllTermQAFixes()"
                    >
                      <Loader2 v-if="applyingTermQAFixes && !termQAFixBusyItemId" class="lucide-spin" :size="14" />
                      一键处理{{ selectedTermQAReportItems.length ? ` ${termQASafeProcessTargets.length}` : '' }}
                    </button>
                    <button
                      v-if="termQAReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="termQAReportFilter === 'ignored' || selectedActiveTermQAReportItems.length === 0 || updatingTermQAIgnore"
                      title="忽略选中的 QA 问题"
                      @click="void ignoreSelectedTermQAReportItems()"
                    >
                      <Loader2 v-if="updatingTermQAIgnore" class="lucide-spin" :size="14" />
                      忽略{{ selectedActiveTermQAReportItems.length ? ` ${selectedActiveTermQAReportItems.length}` : '' }}
                    </button>
                    <button
                      v-if="termQAReport"
                      class="button term-qa-dialog__action-button"
                      type="button"
                      :disabled="downloadingTermQAReport"
                      title="导出 XLSX"
                      @click="downloadCurrentTermQAReport"
                    >
                      <Loader2 v-if="downloadingTermQAReport" class="lucide-spin" :size="14" />
                      <Download v-else :size="14" />
                      导出
                    </button>
                    <button
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="loadingQualityQASettings || savingQualityQASettings || !canOpenQualityQAAdjustDialog"
                      title="调整质量保证规则"
                      @click="void openQualityQAAdjustDialog()"
                    >
                      <Loader2 v-if="loadingQualityQASettings || savingQualityQASettings" class="lucide-spin" :size="14" />
                      <Settings v-else :size="14" />
                      调整
                    </button>
                    <button
                      v-if="termQAReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="!canRunTermQAReport"
                      :title="termQAButtonTitle"
                      @click="void generateCurrentTermQAReport()"
                    >
                      <Loader2 v-if="generatingTermQAReport" class="lucide-spin" :size="14" />
                      重新生成
                    </button>
                  </div>
                </div>

                <div v-if="termQAReport?.warnings.length" class="term-qa-dialog__warnings">
                  <p v-for="warning in termQAReport.warnings" :key="warning" class="hint-text">
                    {{ warning }}
                  </p>
                </div>

                <div v-if="loadingTermQAReport || (generatingTermQAReport && !termQAReport)" class="empty-state">
                  <Loader2 class="lucide-spin" :size="28" />
                  {{ generatingTermQAReport ? '正在生成 QA 结果' : '正在加载 QA 结果' }}
                </div>

                <template v-else-if="termQAReport">
                  <div v-if="filteredTermQAReportItems.length === 0" class="empty-state">
                    {{ termQAReportEmptyText }}
                  </div>
                  <div v-else ref="termQAReportTableWrapRef" class="term-qa-dialog__table-wrap">
                    <table class="term-qa-dialog__table">
                      <thead>
                        <tr>
                          <th class="term-qa-dialog__col-select">
                            <input
                              type="checkbox"
                              :checked="allActiveTermQAItemsSelected"
                              :disabled="termQAReportFilter === 'ignored' || activeTermQAReportItems.length === 0 || updatingTermQAIgnore || applyingTermQAFixes"
                              aria-label="全选未忽略 QA 问题"
                              title="全选未忽略"
                              @change="toggleAllActiveTermQAItems(!allActiveTermQAItemsSelected)"
                            >
                          </th>
                          <th class="term-qa-dialog__col-segment">句段</th>
                          <th v-if="isMergeWorkbench" class="term-qa-dialog__col-file">文件</th>
                          <th class="term-qa-dialog__col-type">类型</th>
                          <th>问题 / 建议</th>
                          <th class="term-qa-dialog__col-target">当前 / 修正后译文</th>
                          <th class="term-qa-dialog__col-action">操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr
                          v-for="item in visibleTermQAReportItems"
                          :key="item.id"
                          class="term-qa-dialog__row"
                          :class="{
                            'is-locating': locatingTermQAReportItemId === item.id,
                            'is-current': activeTermQAReportItemId === item.id,
                            'is-ignored': item.ignored,
                          }"
                          tabindex="0"
                          :aria-current="activeTermQAReportItemId === item.id ? 'true' : undefined"
                          :aria-label="`跳转到句段 ${formatTermQASegmentNumber(item.sentence_id)}`"
                          @click="void focusTermQAReportItem(item)"
                          @keydown.enter.prevent="void focusTermQAReportItem(item)"
                          @keydown.space.prevent="void focusTermQAReportItem(item)"
                        >
                          <td>
                            <input
                              type="checkbox"
                              :checked="selectedTermQAItemIds.has(item.id)"
                              :disabled="item.ignored || applyingTermQAFixes"
                              aria-label="选择 QA 问题"
                              @click.stop
                              @change.stop="handleTermQAItemSelectionChange(item.id, $event)"
                            >
                          </td>
                          <td>
                            <span class="term-qa-dialog__segment" :title="item.sentence_id">
                              <Loader2
                                v-if="locatingTermQAReportItemId === item.id"
                                class="lucide-spin"
                                :size="13"
                              />
                              {{ formatTermQASegmentNumber(item.sentence_id) }}
                            </span>
                          </td>
                          <td
                            v-if="isMergeWorkbench"
                            class="term-qa-dialog__cell-text"
                            :title="getTermQAFileName(item)"
                          >{{ getTermQAFileName(item) }}</td>
                          <td class="term-qa-dialog__cell-text" :title="item.rule_label">{{ item.rule_label }}</td>
                          <td class="term-qa-dialog__issue-cell">
                            <span class="term-qa-dialog__issue-title" :title="item.detail || item.message">
                              {{ item.message }}
                            </span>
                            <span
                              v-if="item.suggestion"
                              class="term-qa-dialog__issue-suggestion"
                              :title="item.suggestion"
                            >
                              建议：{{ item.suggestion }}
                            </span>
                          </td>
                          <td
                            class="term-qa-dialog__cell-text"
                            :class="{ 'is-empty': !item.target_text }"
                            :title="item.can_auto_fix ? `修正后：${item.fixed_target_text}` : (item.target_text || '未填写')"
                          >
                            <div>{{ item.target_text || '未填写' }}</div>
                            <div v-if="item.can_auto_fix" class="term-qa-dialog__issue-suggestion">
                              修正后：{{ item.fixed_target_text }}
                            </div>
                          </td>
                          <td>
                            <div class="term-qa-dialog__inline-actions">
                              <button
                                v-if="!item.ignored"
                                class="button button--ghost term-qa-dialog__inline-action"
                                type="button"
                                :title="item.can_auto_fix ? '直接应用安全修改建议' : '生成 AI 修改建议并审核'"
                                :disabled="applyingTermQAFixes"
                                @click.stop="void applySingleTermQAFix(item)"
                              >
                                <Loader2 v-if="termQAFixBusyItemId === item.id" class="lucide-spin" :size="14" />
                                {{ item.can_auto_fix ? '修改' : 'AI 辅助' }}
                              </button>
                              <button
                                class="button button--ghost term-qa-dialog__inline-action"
                                type="button"
                                :title="item.ignored ? '恢复该 QA 问题' : '忽略该 QA 问题'"
                                :disabled="updatingTermQAIgnore || applyingTermQAFixes"
                                @click.stop="void setSingleTermQAReportItemIgnored(item, !item.ignored)"
                              >
                                {{ item.ignored ? '恢复' : '忽略' }}
                              </button>
                            </div>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                    <div v-if="filteredTermQAReportItems.length > termQAReportPageSize" class="term-qa-dialog__pager">
                      <span class="term-qa-dialog__pager-range">{{ termQAReportPageRangeText }}</span>
                      <div class="term-qa-dialog__pager-actions">
                        <button
                          class="button button--ghost term-qa-dialog__pager-button"
                          type="button"
                          aria-label="上一页"
                          title="上一页"
                          :disabled="termQAReportPage <= 1"
                          @click="setTermQAReportPage(termQAReportPage - 1)"
                        >
                          <ArrowLeft :size="13" />
                        </button>
                        <span class="term-qa-dialog__pager-page">
                          {{ termQAReportPage }} / {{ termQAReportTotalPages }}
                        </span>
                        <button
                          class="button button--ghost term-qa-dialog__pager-button"
                          type="button"
                          aria-label="下一页"
                          title="下一页"
                          :disabled="termQAReportPage >= termQAReportTotalPages"
                          @click="setTermQAReportPage(termQAReportPage + 1)"
                        >
                          <ArrowRight :size="13" />
                        </button>
                      </div>
                    </div>
                  </div>
                </template>

                <div v-else class="empty-state">
                  暂无 QA 结果
                  <button
                    class="button"
                    type="button"
                    :disabled="!canRunTermQAReport"
                    :title="termQAButtonTitle"
                    @click="void generateCurrentTermQAReport()"
                  >
                    <Loader2 v-if="generatingTermQAReport" class="lucide-spin" :size="14" />
                    生成 QA 结果
                  </button>
                </div>
              </div>

              <div v-else-if="activeBottomTool === 'number-check'" class="workbench-bottom-drawer__qa">
                <div class="workbench-bottom-drawer__header workbench-bottom-drawer__header--qa">
                  <div class="workbench-bottom-drawer__header-lead">
                    <div class="section-title section-title--tight">数字专检</div>
                    <p class="panel-subtitle">程序检查数值一致性，AI 复核可疑结果，按锚点替换修改译文。</p>
                  </div>

                  <div v-if="numberCheckReport" class="term-qa-dialog__summary">
                    <span class="term-qa-stat">
                      <em class="term-qa-stat__value">{{ numberCheckReport.active_issue_count }}</em>
                      <span class="term-qa-stat__label">待处理</span>
                    </span>
                    <span class="term-qa-stat is-muted">
                      <em class="term-qa-stat__value">{{ numberCheckReport.ignored_count }}</em>
                      <span class="term-qa-stat__label">已忽略</span>
                    </span>
                    <span class="term-qa-dialog__meta">{{ numberCheckMetaText }}</span>
                  </div>

                  <div class="term-qa-dialog__actions">
                    <div class="number-check__settings">
                      <button
                        class="button button--ghost term-qa-dialog__action-button"
                        type="button"
                        title="数字专检设置"
                        @click="showNumberCheckSettings = true"
                      >
                        <Settings :size="14" />
                        设置
                      </button>
                    </div>
                    <select
                      v-if="numberCheckReport"
                      class="term-qa-dialog__filter-select"
                      :value="numberCheckFilter"
                      title="筛选报告项"
                      @change="setNumberCheckFilter(($event.target as HTMLSelectElement).value as NumberCheckFilter)"
                    >
                      <option value="all">全部</option>
                      <option value="program">程序疑误</option>
                      <option value="ai">AI 判误</option>
                      <option value="source">原文问题</option>
                      <option value="modified">已修改</option>
                      <option value="ignored">已忽略</option>
                    </select>
                    <select
                      v-if="numberCheckReport && isMergeWorkbench && numberCheckFiles.length > 1"
                      v-model="numberCheckFileId"
                      class="term-qa-dialog__filter-select"
                      title="按文件筛选"
                    >
                      <option value="all">全部文件</option>
                      <option v-for="file in numberCheckFiles" :key="file.id" :value="file.id">
                        {{ file.name }}{{ file.count > 0 ? ` (${file.count})` : '' }}
                      </option>
                    </select>
                    <label class="term-qa-dialog__toggle" title="生成时默认对程序筛选结果进行 AI 复核">
                      <input type="checkbox" v-model="numberCheckAiEnabled">
                      AI 复核
                    </label>
                    <button
                      v-if="numberCheckReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="numberCheckApplicableCount === 0 || numberCheckBulkBusy"
                      :title="selectedNumberCheckItems.length ? '对所选项按建议一键修改' : '对全部可修改项按建议一键修改'"
                      @click="void applyAllNumberCheck()"
                    >
                      <Loader2 v-if="numberCheckBulkBusy" class="lucide-spin" :size="14" />
                      一键修改{{ selectedNumberCheckItems.length ? ` ${selectedNumberCheckItems.length}` : '' }}
                    </button>
                    <button
                      v-if="numberCheckReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="selectedNumberCheckItems.length === 0 || recheckingNumberCheck"
                      title="对所选项运行 AI 复核"
                      @click="void recheckSelectedNumberCheck()"
                    >
                      <Loader2 v-if="recheckingNumberCheck" class="lucide-spin" :size="14" />
                      复核选中{{ selectedNumberCheckItems.length ? ` ${selectedNumberCheckItems.length}` : '' }}
                    </button>
                    <button
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="!canRunNumberCheck"
                      :title="numberCheckButtonTitle"
                      @click="void generateNumberCheckReport()"
                    >
                      <Loader2 v-if="generatingNumberCheck" class="lucide-spin" :size="14" />
                      {{ numberCheckReport ? '重新检查' : '开始检查' }}
                    </button>
                  </div>
                </div>

                <div v-if="generatingNumberCheck && numberCheckProgress" class="number-check__progress">
                  <div class="number-check__progress-head">
                    <span class="number-check__progress-text">{{ numberCheckProgressText }}</span>
                    <span class="number-check__progress-pct">{{ numberCheckProgressPercent }}%</span>
                  </div>
                  <div class="number-check__progress-track">
                    <div
                      class="number-check__progress-fill"
                      :style="{ width: numberCheckProgressPercent + '%' }"
                    ></div>
                  </div>
                </div>

                <div v-if="loadingNumberCheck && !generatingNumberCheck" class="empty-state">
                  <Loader2 class="lucide-spin" :size="28" />
                  正在加载数字专检结果
                </div>

                <template v-else-if="numberCheckReport">
                  <div v-if="numberCheckFilteredItems.length === 0" class="empty-state">
                    未发现数值问题。
                  </div>
                  <div v-else class="term-qa-dialog__table-wrap" @scroll="onNumberCheckScroll">
                    <table class="term-qa-dialog__table number-check__table">
                      <thead>
                        <tr>
                          <th class="term-qa-dialog__col-select">
                            <input
                              type="checkbox"
                              :checked="allNumberCheckItemsSelected"
                              :disabled="numberCheckSelectableItems.length === 0"
                              aria-label="全选"
                              @change="toggleAllNumberCheckItems(!allNumberCheckItemsSelected)"
                            >
                          </th>
                          <th class="term-qa-dialog__col-segment">序号</th>
                          <th v-if="isMergeWorkbench" class="term-qa-dialog__col-file">文件</th>
                          <th class="number-check__col-reason">程序检查（错误原因）</th>
                          <th class="number-check__col-target">修正后译文</th>
                          <th class="number-check__col-status">状态</th>
                          <th class="number-check__col-action">操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr
                          v-for="item in visibleNumberCheckItems"
                          :key="item.id"
                          class="term-qa-dialog__row"
                          :class="{
                            'is-locating': locatingNumberCheckItemId === item.id,
                            'is-ignored': item.ignored,
                          }"
                          tabindex="0"
                          @click="void focusNumberCheckReportItem(item)"
                          @keydown.enter.prevent="void focusNumberCheckReportItem(item)"
                          @keydown.space.prevent="void focusNumberCheckReportItem(item)"
                        >
                          <td>
                            <input
                              type="checkbox"
                              :checked="selectedNumberCheckItemIds.has(item.id)"
                              :disabled="item.ignored"
                              aria-label="选择报告项"
                              @click.stop
                              @change.stop="toggleNumberCheckItemSelection(item.id, $event)"
                            >
                          </td>
                          <td>
                            <span class="term-qa-dialog__segment" :title="item.sentence_id">
                              <Loader2
                                v-if="locatingNumberCheckItemId === item.id"
                                class="lucide-spin"
                                :size="13"
                              />
                              {{ formatCheckSegmentNumber(item.display_index, item.sentence_id) }}
                            </span>
                          </td>
                          <td
                            v-if="isMergeWorkbench"
                            class="number-check__cell"
                            :title="getNumberCheckFileName(item)"
                          >{{ getNumberCheckFileName(item) }}</td>
                          <td class="number-check__cell">
                            <div class="number-check__reason">{{ item.error_reason }}</div>
                            <div class="number-check__nums">
                              原文 [{{ item.source_numbers.join(', ') }}] · 译文 [{{ item.target_numbers.join(', ') }}]
                            </div>
                          </td>
                          <td class="number-check__cell">
                            <div class="number-check__fix">
                              <template v-if="numberCheckHasCorrection(item)">
                                <template v-for="(part, partIndex) in numberCheckPreviewParts(item)" :key="partIndex">
                                  <mark v-if="part.mark" class="number-check__diff">{{ part.text }}</mark>
                                  <span v-else>{{ part.text }}</span>
                                </template>
                              </template>
                              <span v-else class="number-check__no-fix">—</span>
                            </div>
                            <div
                              v-if="numberCheckShowAiReason && numberCheckHasCorrection(item) && numberCheckAiReasons(item).length > 0"
                              class="number-check__ai-reason"
                            >
                              <div v-for="(reason, reasonIndex) in numberCheckAiReasons(item)" :key="reasonIndex">
                                AI 修改理由{{ numberCheckAiReasons(item).length > 1 ? `（${reasonIndex + 1}）` : '' }}：{{ reason }}
                              </div>
                            </div>
                          </td>
                          <td class="number-check__cell">
                            <div class="number-check__status">
                              <span
                                v-for="(tag, tagIndex) in numberCheckStatusTags(item)"
                                :key="tagIndex"
                                class="number-check__status-tag"
                                :class="`number-check__status-tag--${tag.tone}`"
                              >{{ tag.text }}</span>
                            </div>
                          </td>
                          <td>
                            <div class="term-qa-dialog__inline-actions number-check__actions">
                              <button
                                v-if="!item.applied"
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                title="按锚点替换应用 AI 建议"
                                :disabled="!item.can_apply || numberCheckItemBusyId === item.id"
                                @click.stop="void applyNumberCheckReportItem(item)"
                              >
                                <Loader2 v-if="numberCheckItemBusyId === item.id" class="lucide-spin" :size="14" />
                                修改
                              </button>
                              <button
                                v-else
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                title="恢复修改前的译文"
                                :disabled="numberCheckItemBusyId === item.id"
                                @click.stop="void restoreNumberCheckReportItem(item)"
                              >
                                <Loader2 v-if="numberCheckItemBusyId === item.id" class="lucide-spin" :size="14" />
                                恢复
                              </button>
                              <button
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                :title="item.ignored ? '取消忽略' : '忽略该项'"
                                :disabled="numberCheckItemBusyId === item.id"
                                @click.stop="void ignoreNumberCheckReportItem(item, !item.ignored)"
                              >
                                {{ item.ignored ? '取消忽略' : '忽略' }}
                              </button>
                            </div>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                    <div v-if="numberCheckFilteredItems.length > 0" class="number-check__count">
                      已显示 {{ numberCheckCountText }}
                      <span v-if="numberCheckHasMore" class="number-check__count-hint">（向下滚动加载更多）</span>
                    </div>
                  </div>
                </template>

                <div v-else-if="!generatingNumberCheck" class="empty-state">
                  暂无数字专检结果
                  <button
                    class="button"
                    type="button"
                    :disabled="!canRunNumberCheck"
                    :title="numberCheckButtonTitle"
                    @click="void generateNumberCheckReport()"
                  >
                    <Loader2 v-if="generatingNumberCheck" class="lucide-spin" :size="14" />
                    开始检查
                  </button>
                </div>
              </div>

              <div v-else-if="activeBottomTool === 'style-tag-check'" class="workbench-bottom-drawer__qa">
                <div class="workbench-bottom-drawer__header workbench-bottom-drawer__header--qa">
                  <div class="workbench-bottom-drawer__header-lead">
                    <div class="section-title section-title--tight">样式标记专检</div>
                    <p class="panel-subtitle">根据原文样式为多样式句段的译文补全样式，不改动译文本身。</p>
                    <template v-if="isMergeWorkbench">
                      <p v-if="styleTagCheckMergeFileNames" class="panel-subtitle">
                        支持检查：{{ styleTagCheckMergeFileNames }}
                      </p>
                      <p v-if="styleTagCheckUnsupportedMergeFileNames" class="panel-subtitle">
                        不支持样式专检：{{ styleTagCheckUnsupportedMergeFileNames }}
                      </p>
                    </template>
                  </div>

                  <div v-if="styleTagCheckReport" class="term-qa-dialog__summary">
                    <span class="term-qa-stat">
                      <em class="term-qa-stat__value">{{ styleTagCheckApplicableCount }}</em>
                      <span class="term-qa-stat__label">待审校</span>
                    </span>
                    <span class="term-qa-stat is-muted">
                      <em class="term-qa-stat__value">{{ styleTagCheckReport.applied_count }}</em>
                      <span class="term-qa-stat__label">已应用</span>
                    </span>
                    <span class="term-qa-dialog__meta">{{ styleTagCheckMetaText }}</span>
                  </div>

                  <div class="term-qa-dialog__actions">
                    <div class="number-check__settings">
                      <button
                        class="button button--ghost term-qa-dialog__action-button"
                        type="button"
                        title="样式标记专检设置"
                        @click="showStyleTagCheckSettings = true"
                      >
                        <Settings :size="14" />
                        设置
                      </button>
                    </div>
                    <select
                      v-if="styleTagCheckReport && isMergeWorkbench && styleTagCheckFiles.length > 1"
                      v-model="styleTagCheckFileId"
                      class="term-qa-dialog__filter-select"
                      title="按文件筛选"
                    >
                      <option value="all">全部文件</option>
                      <option v-for="file in styleTagCheckFiles" :key="file.id" :value="file.id">
                        {{ file.name }}{{ file.count > 0 ? ` (${file.count})` : '' }}
                      </option>
                    </select>
                    <button
                      v-if="styleTagCheckReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="styleTagCheckApplicableCount === 0 || styleTagCheckBulkBusy"
                      :title="selectedStyleTagCheckItems.length ? '对所选项一键应用标注' : '对全部待审校项一键应用标注'"
                      @click="void applyAllStyleTagCheck()"
                    >
                      <Loader2 v-if="styleTagCheckBulkBusy" class="lucide-spin" :size="14" />
                      一键应用{{ selectedStyleTagCheckItems.length ? ` ${selectedStyleTagCheckItems.length}` : '' }}
                    </button>
                    <button
                      v-if="styleTagCheckReport"
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="selectedStyleTagCheckItems.length === 0 || recheckingStyleTagCheck"
                      title="对所选项重新运行 AI 标注"
                      @click="void recheckSelectedStyleTagCheck()"
                    >
                      <Loader2 v-if="recheckingStyleTagCheck" class="lucide-spin" :size="14" />
                      重新标注选中{{ selectedStyleTagCheckItems.length ? ` ${selectedStyleTagCheckItems.length}` : '' }}
                    </button>
                    <button
                      class="button button--ghost term-qa-dialog__action-button"
                      type="button"
                      :disabled="!canRunStyleTagCheck"
                      :title="styleTagCheckButtonTitle"
                      @click="void generateStyleTagCheckReport()"
                    >
                      <Loader2 v-if="generatingStyleTagCheck" class="lucide-spin" :size="14" />
                      {{ styleTagCheckReport ? '重新检查' : '开始检查' }}
                    </button>
                  </div>
                </div>

                <div v-if="loadingStyleTagCheck && !generatingStyleTagCheck" class="empty-state">
                  <Loader2 class="lucide-spin" :size="28" />
                  正在加载样式标记专检结果
                </div>

                <template v-else-if="styleTagCheckReport">
                  <div v-if="styleTagCheckFilteredItems.length === 0" class="empty-state">
                    未发现需要标注的多样式候选句段。
                  </div>
                  <div v-else class="term-qa-dialog__table-wrap" @scroll="onStyleTagCheckScroll">
                    <table class="term-qa-dialog__table number-check__table">
                      <thead>
                        <tr>
                          <th class="term-qa-dialog__col-select">
                            <input
                              type="checkbox"
                              :checked="allStyleTagCheckItemsSelected"
                              :disabled="styleTagCheckSelectableItems.length === 0"
                              aria-label="全选"
                              @change="toggleAllStyleTagCheckItems(!allStyleTagCheckItemsSelected)"
                            >
                          </th>
                          <th class="term-qa-dialog__col-segment">序号</th>
                          <th v-if="isMergeWorkbench" class="term-qa-dialog__col-file">文件</th>
                          <th class="number-check__col-reason">原文（含样式）</th>
                          <th class="number-check__col-target">AI 标注建议</th>
                          <th class="number-check__col-status">状态</th>
                          <th class="number-check__col-action">操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr
                          v-for="item in visibleStyleTagCheckItems"
                          :key="item.id"
                          class="term-qa-dialog__row"
                          :class="{
                            'is-locating': locatingStyleTagCheckItemId === item.id,
                            'is-ignored': item.status === 'rejected',
                          }"
                          tabindex="0"
                          @click="void focusStyleTagCheckReportItem(item)"
                          @keydown.enter.prevent="void focusStyleTagCheckReportItem(item)"
                          @keydown.space.prevent="void focusStyleTagCheckReportItem(item)"
                        >
                          <td>
                            <input
                              type="checkbox"
                              :checked="selectedStyleTagCheckItemIds.has(item.id)"
                              :disabled="item.status !== 'open'"
                              aria-label="选择报告项"
                              @click.stop
                              @change.stop="toggleStyleTagCheckItemSelection(item.id, $event)"
                            >
                          </td>
                          <td>
                            <span class="term-qa-dialog__segment" :title="item.sentence_id">
                              <Loader2
                                v-if="locatingStyleTagCheckItemId === item.id"
                                class="lucide-spin"
                                :size="13"
                              />
                              {{ formatCheckSegmentNumber(item.display_index, item.sentence_id) }}
                            </span>
                          </td>
                          <td
                            v-if="isMergeWorkbench"
                            class="number-check__cell"
                            :title="item.file_name"
                          >{{ item.file_name }}</td>
                          <td class="number-check__cell">
                            <div class="number-check__reason" v-html="styleTagCheckSourcePreviewHtml(item)"></div>
                          </td>
                          <td class="number-check__cell">
                            <div v-if="item.suggested_target_layout_text" class="number-check__fix" v-html="styleTagCheckSuggestedPreviewHtml(item)"></div>
                            <span v-else class="number-check__no-fix">{{ item.target_text }}</span>
                          </td>
                          <td class="number-check__cell">
                            <div class="number-check__status">
                              <span
                                class="number-check__status-tag"
                                :class="`number-check__status-tag--${styleTagCheckStatusTag(item).tone}`"
                              >{{ styleTagCheckStatusTag(item).text }}</span>
                            </div>
                          </td>
                          <td>
                            <div class="term-qa-dialog__inline-actions number-check__actions">
                              <button
                                v-if="item.status === 'open'"
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                title="应用该标注建议"
                                :disabled="styleTagCheckItemBusyId === item.id"
                                @click.stop="void applyStyleTagCheckReportItem(item)"
                              >
                                <Loader2 v-if="styleTagCheckItemBusyId === item.id" class="lucide-spin" :size="14" />
                                应用
                              </button>
                              <button
                                v-else-if="item.status === 'applied'"
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                title="恢复应用前的样式预览"
                                :disabled="styleTagCheckItemBusyId === item.id"
                                @click.stop="void restoreStyleTagCheckReportItem(item)"
                              >
                                <Loader2 v-if="styleTagCheckItemBusyId === item.id" class="lucide-spin" :size="14" />
                                恢复
                              </button>
                              <button
                                v-if="item.status === 'open'"
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                title="拒绝该标注建议"
                                :disabled="styleTagCheckItemBusyId === item.id"
                                @click.stop="void rejectStyleTagCheckReportItem(item)"
                              >
                                拒绝
                              </button>
                              <button
                                v-if="item.status === 'failed' || item.status === 'rejected'"
                                class="button button--ghost term-qa-dialog__inline-action number-check__action"
                                type="button"
                                title="重新运行 AI 标注"
                                :disabled="styleTagCheckItemBusyId === item.id"
                                @click.stop="void rerunStyleTagCheckReportItem(item)"
                              >
                                <Loader2 v-if="styleTagCheckItemBusyId === item.id" class="lucide-spin" :size="14" />
                                重新标注
                              </button>
                            </div>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                    <div v-if="styleTagCheckFilteredItems.length > 0" class="number-check__count">
                      已显示 {{ styleTagCheckCountText }}
                      <span v-if="styleTagCheckHasMore" class="number-check__count-hint">（向下滚动加载更多）</span>
                    </div>
                  </div>
                </template>

                <div v-else-if="!generatingStyleTagCheck" class="empty-state">
                  暂无样式标记专检结果
                  <button
                    class="button"
                    type="button"
                    :disabled="!canRunStyleTagCheck"
                    :title="styleTagCheckButtonTitle"
                    @click="void generateStyleTagCheckReport()"
                  >
                    <Loader2 v-if="generatingStyleTagCheck" class="lucide-spin" :size="14" />
                    开始检查
                  </button>
                </div>
              </div>

              <TranslationReviewPanel
                v-else-if="activeBottomTool === 'translation-review'"
                key="translation-review"
                :file-record-id="isMergeWorkbench ? null : (segmentStore.fileRecord?.id ?? null)"
                :merge-view-id="isMergeWorkbench ? (segmentStore.mergeViewId ?? props.mergeViewId ?? null) : null"
                :is-merge-workbench="isMergeWorkbench"
                :merge-view-files="isMergeWorkbench ? (segmentStore.mergeViewDetail?.files ?? []) : []"
                :project-id="activeWorkbenchProjectId"
                :on-focus-sentence="(sid: string, fid?: string) => {
                  void focusTranslationReviewSentence(sid, fid)
                }"
                :on-active-count-change="(n: number | null) => { translationReviewActiveCount = n }"
                class="workbench-bottom-drawer__qa"
              />
            </section>
          </Transition>

        </div>
      </section>

      <div
        v-if="activeSideTool"
        class="workbench-resizer"
        @mousedown="startResize"
      >
        <div class="workbench-resizer__handle" />
      </div>

      <div
        v-if="activeSideTool"
        ref="sidecarRef"
        class="workbench-sidecar is-preview-open"
        :style="sidecarWidthStyle"
      >
        <div class="workbench-sidecar__panel">
        <Transition name="preview-drawer" mode="out-in">
          <section
            v-if="false"
            key="segment-screening"
            class="segment-screening-panel"
          >
            <div class="segment-screening-panel__header">
              <div class="segment-screening-panel__title">
                <span class="section-title section-title--tight">句段筛查</span>
                <span v-if="segmentScreeningActiveCount > 0" class="segment-screening-panel__count">
                  {{ segmentScreeningActiveCount }}
                </span>
              </div>
              <button
                class="segment-screening-panel__clear"
                type="button"
                :disabled="!hasSegmentScreeningFilters"
                @click="clearSegmentScreeningFilters"
              >
                清空
              </button>
            </div>

            <div class="segment-screening-panel__range">
              <label class="segment-screening-panel__field">
                <span>显示范围：</span>
                <select v-model="segmentScreeningDisplayRange" class="field__control">
                  <option
                    v-for="option in segmentScreeningDisplayRangeOptions"
                    :key="option.value"
                    :value="option.value"
                  >
                    {{ option.label }}
                  </option>
                </select>
              </label>

              <form class="segment-screening-panel__goto" @submit.prevent="void goToSegmentScreeningNumber()">
                <label class="segment-screening-panel__field">
                  <span>句段编号：</span>
                  <input
                    v-model="segmentScreeningNumberInput"
                    class="field__control"
                    type="number"
                    min="1"
                    inputmode="numeric"
                  />
                </label>
                <button class="button" type="submit" :disabled="segmentStore.loadingMoreSegments">
                  前往
                </button>
              </form>
            </div>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段状态：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningStatusOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                  :title="option.hint || ''"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('status', option.value)"
                    @change="toggleSegmentScreeningFilter('status', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段流程：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningWorkflowOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                >
                  <input
                    type="checkbox"
                    :checked="isSegmentScreeningChecked('workflow', option.value)"
                    @change="toggleSegmentScreeningFilter('workflow', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
                <label v-if="segmentScreeningWorkflowOptions.length === 0" class="segment-screening-panel__check is-disabled">
                  <input type="checkbox" disabled />
                  <span>暂无流程阶段</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段匹配类型：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningMatchOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                  :title="option.hint || ''"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('match', option.value)"
                    @change="toggleSegmentScreeningFilter('match', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段修改状态：</span>
                <CircleHelp :size="12" />
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningModifyOptions"
                  :key="option.value"
                  class="segment-screening-panel__check is-disabled"
                >
                  <input type="checkbox" disabled />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>原文内容：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningSourceContentOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                  :title="option.hint || ''"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('source', option.value)"
                    @change="toggleSegmentScreeningFilter('source', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>

            <section class="segment-screening-panel__group">
              <button class="segment-screening-panel__group-title" type="button">
                <span>句段标识：</span>
                <ChevronUp :size="13" />
              </button>
              <div class="segment-screening-panel__checks">
                <label
                  v-for="option in segmentScreeningFlagOptions"
                  :key="option.value"
                  class="segment-screening-panel__check"
                  :class="{ 'is-disabled': option.disabled }"
                >
                  <input
                    type="checkbox"
                    :disabled="option.disabled"
                    :checked="isSegmentScreeningChecked('flag', option.value)"
                    @change="toggleSegmentScreeningFilter('flag', option.value, ($event.target as HTMLInputElement).checked)"
                  />
                  <span>{{ option.label }}</span>
                </label>
              </div>
            </section>
          </section>
          <WorkbenchMatchPanel
            v-else-if="activeSideTool === 'match-info'"
            ref="matchPanelRef"
            key="match-info"
            :segment="activeSegment"
            :collection-id="segmentStore.fileRecord?.collection_id || null"
            :collection-name="segmentStore.fileRecord?.collection_name || null"
            :term-base-id="selectedTermBaseId || segmentStore.fileRecord?.term_base_id || null"
            :term-base-name="selectedTermBaseName"
            :term-entries="termEntries"
            :term-matches="activeTermMatches"
            :qa-term-items="activeTermQAItemsForSegment"
            :active-source-text="activeSegmentSourceText"
            :file-record-id="activeTMScopeFileId"
            :tm-scope-enabled="canSelectProofreadingTM"
            :tm-source-language="activeTMScopeFile?.source_language || null"
            :tm-target-language="activeTMScopeFile?.target_language || null"
            :tm-collection-ids="activeTMCollectionIds"
            :reference-match-result="referenceMatchResult"
            @update:tm-collection-ids="updateProofreadingTMSelection"
            @replace-text="handleReplaceText"
            @append-text="handleAppendText"
            @resource-entry-changed="handleMatchPanelResourceEntryChanged"
          />
          <section
            v-else-if="activeSideTool === 'terms' && showAddTermPanel"
            key="add-term"
            class="panel workbench-tool-panel add-term-side-panel"
          >
            <div class="panel-header panel-header--compact add-term-side-panel__header">
              <div>
                <div class="section-title section-title--tight">添加术语</div>
              </div>
              <button
                class="button button--icon"
                type="button"
                :disabled="addingTerm"
                title="收起"
                aria-label="收起添加术语表单"
                @click="closeAddTermPanel"
              >
                <X :size="14" />
              </button>
            </div>

            <form class="add-term-panel" @submit.prevent="void submitAddTermForm()">
              <label class="field">
                <span class="field__label">原文</span>
                <textarea
                  v-model="addTermSourceText"
                  class="field__control add-term-panel__textarea"
                  rows="3"
                  :disabled="addingTerm"
                  placeholder="输入原文术语"
                />
              </label>

              <label class="field">
                <span class="field__label">译文</span>
                <textarea
                  v-model="addTermTargetText"
                  class="field__control add-term-panel__textarea"
                  rows="3"
                  :disabled="addingTerm"
                  placeholder="输入对应译文"
                />
              </label>

              <div v-if="singleAddTermTargetBase" class="add-term-panel__base">
                <span>写入</span>
                <strong>{{ singleAddTermTargetBase.name }}</strong>
              </div>
              <label v-else class="field">
                <span class="field__label">术语库</span>
                <select
                  v-model="addTermTargetBaseId"
                  class="field__control"
                  :disabled="addingTerm || loadingTermBases"
                >
                  <option value="">请选择术语库</option>
                  <option v-for="termBase in addTermTargetTermBases" :key="termBase.id" :value="termBase.id">
                    {{ termBase.name }}（{{ termBase.entry_count }} 条）
                  </option>
                </select>
              </label>

              <p v-if="addTermFormError" class="form-message is-error">{{ addTermFormError }}</p>

              <div class="add-term-panel__actions">
                <button class="button button--ghost" type="button" :disabled="addingTerm" @click="closeAddTermPanel">
                  取消
                </button>
                <button class="button" type="submit" :disabled="!addTermCanSubmit">
                  <Loader2 v-if="addingTerm" class="lucide-spin" :size="14" />
                  <span>{{ addingTerm ? t('common.actions.saving') : '添加' }}</span>
                </button>
              </div>
            </form>
          </section>
          <WorkbenchTermsPanel
            v-else-if="activeSideTool === 'terms'"
            key="terms"
            :term-bases="termBases"
            v-model:selected-term-base-id="selectedTermBaseId"
            :entries="termEntries"
            :active-source-text="activeSegmentSourceText"
            :loading-bases="loadingTermBases"
            :loading-entries="loadingTermEntries"
            :local-total="termEntriesTotal"
            :loading-more-local="loadingMoreTermEntries"
            :has-more-local="hasMoreTermEntries"
            :message="termsMessage"
            :online-entries="onlineTermEntries"
            :added-online-term-keys="addedOnlineTermKeys"
            :online-loading="onlineTermsLoading"
            :online-error="onlineTermsError"
            :can-write-selected-term-base="canWriteSelectedTermBase"
            @query-online="handleOnlineTermQuery"
            @add-online-term="handleAddOnlineTerm"
            @revoke-online-term="handleRevokeOnlineTerm"
            @load-more-local="() => void loadTermEntries(true)"
          />
          <section
            v-else-if="activeSideTool === 'resource-search'"
            key="resource-search"
            class="resource-search-panel"
          >
            <div class="resource-search-panel__header">
              <div>
                <div class="section-title section-title--tight">资源库搜索</div>
                <p class="panel-subtitle">{{ boundResourceSummary }}</p>
              </div>
            </div>

            <form class="resource-search-panel__bar" @submit.prevent="void runResourceSearch()">
              <select v-model="resourceSearchMode" class="resource-search-panel__select" aria-label="搜索模式">
                <option value="exact">精确匹配</option>
                <option value="fuzzy">模糊匹配</option>
              </select>
              <input
                v-model="resourceSearchQuery"
                class="resource-search-panel__input"
                type="search"
                placeholder="输入原文或译文关键词"
              />
              <button
                class="button resource-search-panel__button"
                type="submit"
                :disabled="resourceSearchLoading"
                title="搜索"
                aria-label="搜索"
              >
                <Loader2 v-if="resourceSearchLoading" class="lucide-spin" :size="16" />
                <Search v-else :size="16" />
              </button>
            </form>

            <div class="resource-search-panel__message">{{ resourceSearchMessage }}</div>

            <div v-if="resourceSearchItems.length" class="resource-search-panel__table-wrap">
              <table class="resource-search-panel__table">
                <thead>
                  <tr>
                    <th>类型</th>
                    <th>原文</th>
                    <th>译文</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in resourceSearchItems" :key="`${item.type}-${item.id}`">
                    <td data-label="类型">
                      <span
                        class="resource-search-panel__badge"
                        :class="`is-${item.type}`"
                        :title="item.library_name || ''"
                      >
                        {{ item.type === 'tm' ? 'TM' : 'TB' }}
                      </span>
                      <span v-if="item.library_name" class="resource-search-panel__library-name">
                        {{ item.library_name }}
                      </span>
                    </td>
                    <td
                      class="resource-search-panel__text"
                      data-label="原文"
                      :title="item.source_text"
                      v-html="renderResourceSearchResultText(item.source_text)"
                    ></td>
                    <td
                      class="resource-search-panel__text"
                      data-label="译文"
                      :title="item.target_text"
                      v-html="renderResourceSearchResultText(item.target_text)"
                    ></td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-else-if="!resourceSearchLoading" class="empty-state resource-search-panel__empty">
              暂无搜索结果
            </div>
          </section>
          <NotesPanel
            v-else-if="activeSideTool === 'notes'"
            key="notes"
            class="notes-panel--drawer"
            :comments="commentStore.comments"
            :loading="commentStore.loading"
            :saving="commentStore.saving"
            :polling="commentStore.polling"
            :active-comment-id="commentStore.activeCommentId"
            :draft-anchor="commentStore.draftAnchor"
            :current-user-id="authStore.user?.id || null"
            :message="commentStore.message"
            @close="activeSideTool = null"
            @select-comment="handleCommentFocus"
            @create-comment="handleCreateComment"
            @update-comment="handleUpdateComment"
            @delete-comment="handleDeleteComment"
            @reply-comment="handleReplyComment"
            @cancel-draft="commentStore.setDraftAnchor(null)"
          />
          <ReferencePanel
            v-else-if="activeSideTool === 'reference' && activeWorkbenchFileId"
            key="reference"
            :file-record-id="activeWorkbenchFileId"
            @matches-loaded="handleReferenceMatchesLoaded"
            @apply-exact-matches="handleReferenceApplyExactMatches"
            @ai-translate-complete="handleReferenceAITranslateComplete"
          />
          <section
            v-else-if="activeSideTool === 'reference'"
            key="reference-context-required"
            class="empty-state"
          >
            请选择一个句段以确定当前文件上下文。
          </section>
        </Transition>
        </div>
      </div>

      <aside class="segment-editor-side-tools" aria-label="工作台工具">
        <button
          v-if="!isStandaloneWorkbench"
          class="button segment-editor-side-tool segment-editor-side-tool--focus"
          data-testid="workbench-open-focus"
          type="button"
          :title="t('workbench.openFocus')"
          :aria-label="t('workbench.openFocus')"
          @click="openFocusWorkbench"
        >
          <ExternalLink :size="16" />
          <span>{{ t('workbench.openFocus') }}</span>
        </button>
        <button
          v-for="tool in sideToolButtons"
          :key="tool.key"
          class="button segment-editor-side-tool"
          :class="[
            `segment-editor-side-tool--${tool.tone}`,
            { 'is-active': activeSideTool === tool.key },
          ]"
          type="button"
          :title="tool.label"
          :aria-label="tool.label"
          :aria-pressed="activeSideTool === tool.key"
          @click="void openSideTool(tool.key)"
        >
          <component :is="tool.icon" :size="15" />
          <span>{{ tool.label }}</span>
        </button>
      </aside>
    </section>

    <ResourceImportDialog
      :open="showImportDialog"
      :initial-tab="importDialogInitialTab"
      :context-label="t('workbench.importContext', { name: activeWorkbenchFileContext?.filename || t('workbench.currentTask') })"
      :source-language="activeWorkbenchFileContext?.source_language || null"
      :target-language="activeWorkbenchFileContext?.target_language || null"
      :default-tm-collection-id="activeWorkbenchFileContext?.collection_id || ''"
      :default-term-base-id="activeWorkbenchFileContext?.term_base_id || ''"
      @close="showImportDialog = false"
      @imported="handleResourceImported"
    />

    <IssueMarkerDialog
      :open="showIssueDialog"
      :project-id="activeWorkbenchProjectId"
      :file-record-id="activeWorkbenchFileId"
      :context-label="activeWorkbenchFileContext?.filename || t('workbench.currentTask')"
      @close="showIssueDialog = false"
      @saved="handleIssueSaved"
    />

    <RevisionSettingsDialog
      :open="showRevisionSettingsDialog"
      :settings="segmentStore.revisionSettings"
      :authors="revisionSettingsAuthors"
      :saving="revisionSettingsSaving"
      @close="showRevisionSettingsDialog = false"
      @save="handleSaveRevisionSettings"
    />

    <ExportStyleSettingsDialog
      :open="showExportStyleDialog"
      :model-value="exportStyleSettings"
      @close="showExportStyleDialog = false"
      @save="saveExportStyleSettings"
    />

    <Modal
      :open="showProofreadingGenerateDialog"
      title="LLM 校对设置"
      description="调整本次校对使用的模型和临时提示词。"
      width="min(640px, calc(100vw - 32px))"
      :close-on-overlay="!proofreadingGenerating"
      :close-on-esc="!proofreadingGenerating"
      @close="showProofreadingGenerateDialog = false"
    >
      <div class="proofreading-generate-dialog">
        <p class="hint-text">受保护译文跳过自动校对，仍可能作为只读上下文。需要修改时请先解除保护；人工编辑不受影响。</p>
        <div class="proofreading-generate-dialog__fields">
          <label class="field">
            <span class="field__label">模型提供方</span>
            <select
              v-model="proofreadingGenerationDraft.provider"
              class="field__control"
              :disabled="proofreadingGenerating"
              @change="handleProofreadingProviderChange"
            >
              <option value="auto">自动（优先 DeepSeek，失败回退）</option>
              <option value="deepseek">DeepSeek</option>
              <option value="openrouter">{{ providerLabel }}</option>
            </select>
          </label>
          <label class="field">
            <span class="field__label">校对模型</span>
            <LLMModelSelect
              v-model="proofreadingGenerationDraft.model"
              aria-label="校对模型"
              :disabled="proofreadingGenerating || proofreadingGenerationDraft.provider === 'auto'"
              :options="proofreadingGenerationDraft.provider === 'auto'
                ? [{ value: '', label: '自动选择默认模型' }]
                : proofreadingGenerationDraft.provider === 'deepseek'
                  ? [{ value: 'deepseek-chat', label: 'DeepSeek Chat' }]
                  : proofreadingOpenRouterModelOptions"
            />
          </label>
        </div>
        <p class="proofreading-generate-dialog__hint">
          {{ proofreadingProviderDescription(proofreadingGenerationDraft.provider) }}
        </p>
        <fieldset class="proofreading-generate-dialog__scope" :disabled="proofreadingGenerating">
          <legend>校对范围</legend>
          <label v-if="props.mergeViewId" class="proofreading-generate-dialog__scope-option">
            <input v-model="proofreadingGenerationDraft.retryScope" type="radio" value="unreviewed">
            <span><strong>补齐尚未校对的内容</strong><small>跳过内容未变的成功句段，保护译文和已确认句段保持不变。</small></span>
          </label>
          <label class="proofreading-generate-dialog__scope-option">
            <input v-model="proofreadingGenerationDraft.retryScope" type="radio" value="all">
            <span>
              <strong>全部可校对句段</strong>
              <small>重新处理当前批次中所有尚未确认的句段；已人工修改但未确认的句段也会被重新校对，确认后可避免被覆盖。</small>
            </span>
          </label>
          <label
            class="proofreading-generate-dialog__scope-option"
            :class="{ 'is-disabled': !props.mergeViewId && !proofreadingContext?.failed_segments }"
          >
            <input
              v-model="proofreadingGenerationDraft.retryScope"
              type="radio"
              value="failed_only"
              :disabled="!props.mergeViewId && !proofreadingContext?.failed_segments"
            >
            <span>
              <strong>仅重试生成失败项</strong>
              <small v-if="proofreadingContext?.failed_segments">
                仅提交最新一轮失败的 {{ proofreadingContext.failed_segments }} 个句段，已成功内容不会重复调用。
              </small>
              <small v-else>当前没有可重试的生成失败项。</small>
            </span>
          </label>
        </fieldset>
        <ProofreadingTermBaseSelector
          v-model="proofreadingGenerationDraft.termBaseIds"
          :source-language="proofreadingContext?.source_language || segmentStore.fileRecord?.source_language || ''"
          :target-languages="(proofreadingContext?.target_language || segmentStore.fileRecord?.target_language)
            ? [proofreadingContext?.target_language || segmentStore.fileRecord?.target_language || '']
            : []"
          :disabled="proofreadingGenerating"
        />
        <label class="field proofreading-generate-dialog__prompt">
          <span class="field__label">本批次校对提示词</span>
          <textarea
            v-model="proofreadingGenerationDraft.userInstructions"
            class="field__control"
            rows="6"
            maxlength="12000"
            :disabled="proofreadingGenerating"
            placeholder="例如：统一金融术语；保留机构英文全称；语气正式简洁；不要改写法规编号。"
          />
          <small>提示词会追加到系统和项目校对规则中；已勾选的术语库及文件已绑定的参考资源会自动参与校对。</small>
        </label>
        <div v-if="props.mergeViewId" data-testid="merge-proofreading-preview">
          <p>{{ mergeProofreadingScope === 'merge_view' ? '整个视图（包含全部分页）' : '当前文件' }} · {{ mergeProofreadingPreviewLoading ? '正在检查…' : `待校对 ${mergeProofreadingPreview?.pending || 0} 条` }}</p>
          <ul><li v-for="file in mergeProofreadingPreview?.files || []" :key="file.file_record_id">
            {{ file.filename }}：{{ file.skipped_reason || `待校对 ${file.pending} 条` }} · 已完成 {{ file.reviewed }} 条 · 保护 {{ file.protected }} 条
            <span v-if="file.legacy_unverified">（历史记录无法确认，将重新校对 {{ file.legacy_unverified }} 条）</span>
          </li></ul>
        </div>
        <p v-if="proofreadingGenerateError" class="form-message is-error">{{ proofreadingGenerateError }}</p>
      </div>

      <template #footer>
        <button class="button" type="button" :disabled="proofreadingGenerating" @click="showProofreadingGenerateDialog = false">
          取消
        </button>
        <button class="button button--primary" type="button" :disabled="proofreadingGenerating || (Boolean(props.mergeViewId) && (mergeProofreadingPreviewLoading || !mergeProofreadingPreview?.pending))" @click="void submitProofreadingGeneration()">
          <Loader2 v-if="proofreadingGenerating" class="lucide-spin" :size="14" />
          <Bot v-else :size="14" />
          {{ proofreadingGenerating ? '正在启动' : '开始 LLM 校对' }}

        </button>
      </template>
    </Modal>

    <Modal
      :open="showQAReviewDialog"
      title="QA 安全处理结果"
      description="确定性问题已自动修改；AI 建议只有在你审核并确认后才会写入译文。"
      width="min(960px, calc(100vw - 32px))"
      :close-on-overlay="!applyingQAReviewCandidates"
      :close-on-esc="!applyingQAReviewCandidates"
      @close="closeQAReviewDialog"
    >
      <div class="qa-safe-review">
        <section v-if="qaReviewCandidates.length" class="qa-safe-review__section">
          <div class="qa-safe-review__section-header">
            <div>
              <strong>待审核建议 {{ qaReviewCandidates.length }}</strong>
              <p class="hint-text">按句段合并显示，接受后会保留修订记录并重新执行本地 QA。</p>
            </div>
            <button
              class="button button--ghost"
              type="button"
              :disabled="applyingQAReviewCandidates"
              @click="toggleAllQAReviewCandidates(selectedQAReviewCandidates.length !== selectableQAReviewCandidateCount)"
            >
              {{ selectedQAReviewCandidates.length === selectableQAReviewCandidateCount ? '取消全选' : '全选' }}
            </button>
          </div>

          <article
            v-for="candidate in qaReviewCandidates"
            :key="candidate.candidate_id"
            class="qa-safe-review__candidate"
          >
            <label class="qa-safe-review__candidate-select">
              <input
                type="checkbox"
                :checked="selectedQAReviewCandidateIds.has(candidate.candidate_id)"
                :disabled="applyingQAReviewCandidates || Boolean(candidate.apply_error)"
                @change="setQAReviewCandidateSelected(candidate.candidate_id, ($event.target as HTMLInputElement).checked)"
              >
              <span>句段 {{ formatTermQASegmentNumber(candidate.sentence_id) }}</span>
              <span class="qa-safe-review__rules">{{ candidate.rule_labels.join('、') }}</span>
            </label>
            <div class="qa-safe-review__source">
              <span>原文</span>
              <p>{{ candidate.source_text }}</p>
            </div>
            <div class="qa-safe-review__diff">
              <div>
                <span>当前译文</span>
                <p>{{ candidate.original_target_text || '未填写' }}</p>
              </div>
              <div class="is-suggested">
                <span>AI 建议</span>
                <p>{{ candidate.suggested_target_text }}</p>
              </div>
            </div>
            <div
              v-if="candidate.suggested_target_html && candidate.suggested_target_html !== candidate.original_target_html"
              class="qa-safe-review__html-diff"
            >
              <span>格式标签变更（请重点审核）</span>
              <code>{{ candidate.original_target_html || candidate.original_target_text }}</code>
              <code class="is-suggested">{{ candidate.suggested_target_html }}</code>
            </div>
            <p class="qa-safe-review__reason">{{ candidate.reason }}</p>
            <p v-if="candidate.apply_error" class="qa-safe-review__apply-error">
              未应用：{{ candidate.apply_error }}。请重新运行一键处理。
            </p>
          </article>
        </section>

        <section v-if="qaManualItems.length" class="qa-safe-review__section">
          <div class="qa-safe-review__section-header">
            <div>
              <strong>需要人工处理 {{ qaManualItems.length }}</strong>
              <p class="hint-text">AI 无法生成可安全写入的方案，或建议无法保留当前富文本格式。</p>
            </div>
          </div>
          <div class="qa-safe-review__manual-list">
            <article v-for="item in qaManualItems" :key="`${item.segment_id}:${item.item_ids.join(',')}`" class="qa-safe-review__manual-item">
              <div>
                <strong>句段 {{ formatTermQASegmentNumber(item.sentence_id) }}</strong>
                <p>{{ item.reason }}</p>
                <p v-if="item.ai_suggested_target_text" class="qa-safe-review__manual-suggestion">
                  AI 参考建议：{{ item.ai_suggested_target_text }}
                </p>
              </div>
              <button class="button button--ghost" type="button" @click="void focusQAManualItem(item)">
                前往修改
              </button>
            </article>
          </div>
        </section>

        <div v-if="!qaReviewCandidates.length && !qaManualItems.length" class="empty-state">
          没有需要审核或人工处理的 QA 问题。
        </div>
      </div>

      <template #footer>
        <button class="button" type="button" :disabled="applyingQAReviewCandidates" @click="closeQAReviewDialog">
          稍后处理
        </button>
        <button
          class="button button--primary"
          type="button"
          :disabled="selectedQAReviewCandidates.length === 0 || applyingQAReviewCandidates"
          @click="void applySelectedQAReviewCandidates()"
        >
          <Loader2 v-if="applyingQAReviewCandidates" class="lucide-spin" :size="14" />
          <Check v-else :size="14" />
          应用选中建议 {{ selectedQAReviewCandidates.length }}
        </button>
      </template>
    </Modal>

    <Modal
      :open="showQualityQAAdjustDialog"
      title="质量保证调整"
      width="min(560px, calc(100vw - 32px))"
      :close-on-overlay="!savingQualityQASettings"
      :close-on-esc="!savingQualityQASettings"
      @close="closeQualityQAAdjustDialog"
    >
      <div class="quality-qa-adjust-dialog">
        <div v-if="loadingQualityQASettings" class="empty-state quality-qa-adjust-dialog__loading">
          <Loader2 class="lucide-spin" :size="24" />
          正在加载质量保证设置
        </div>
        <template v-else>
          <div class="quality-qa-adjust-dialog__summary">
            <span>规则</span>
            <strong :class="qualityQARuleStatusClass">{{ qualityQARuleStatusText }}</strong>
          </div>

          <div class="quality-qa-adjust-dialog__quick-actions">
            <button class="button" type="button" :disabled="savingQualityQASettings" @click="setAllQualityQARules(true)">
              全部启用
            </button>
            <button class="button" type="button" :disabled="savingQualityQASettings" @click="setAllQualityQARules(false)">
              全部关闭
            </button>
          </div>

          <div class="quality-qa-adjust-dialog__options">
            <div
              v-for="rule in qualityQARules"
              :key="rule.key"
              class="quality-qa-adjust-dialog__option"
            >
              <label class="quality-qa-adjust-dialog__option-main">
                <input
                  v-model="qualityQADraft.rules[rule.key]"
                  type="checkbox"
                  :disabled="savingQualityQASettings"
                >
                <span class="quality-qa-adjust-dialog__option-label">{{ rule.label }}</span>
              </label>
              <button
                v-if="rule.key === 'term_inconsistency'"
                class="quality-qa-adjust-dialog__case-switch"
                :class="{ 'is-active': qualityQADraft.termQACaseSensitive }"
                type="button"
                role="switch"
                :aria-checked="qualityQADraft.termQACaseSensitive"
                :aria-label="qualityQADraft.termQACaseSensitive ? '术语不一致检查区分大小写' : '术语不一致检查不区分大小写'"
                :disabled="savingQualityQASettings || !qualityQADraft.rules.term_inconsistency"
                @click="qualityQADraft.termQACaseSensitive = !qualityQADraft.termQACaseSensitive"
              >
                <span class="quality-qa-adjust-dialog__case-switch-track" aria-hidden="true">
                  <span class="quality-qa-adjust-dialog__case-switch-thumb"></span>
                </span>
                <span>{{ qualityQADraft.termQACaseSensitive ? '区分大小写' : '不区分大小写' }}</span>
              </button>
            </div>
          </div>

          <p v-if="qualityQASettingsError" class="form-message is-error">{{ qualityQASettingsError }}</p>
          <p v-else-if="spellingGrammarQAEnabled && !qualityQASettings?.languagetool_configured" class="form-message is-error">
            已启用拼写/语法检查，但后端尚未配置 LanguageTool。
          </p>
        </template>
      </div>

      <template #footer>
        <button class="button" type="button" :disabled="savingQualityQASettings" @click="closeQualityQAAdjustDialog">
          {{ t('common.actions.cancel') }}
        </button>
        <button
          class="button button--primary"
          type="button"
          :disabled="savingQualityQASettings || loadingQualityQASettings"
          @click="void submitQualityQAAdjustDialog()"
        >
          <Loader2 v-if="savingQualityQASettings" class="lucide-spin" :size="14" />
          <Check v-else :size="14" />
          {{ savingQualityQASettings ? t('common.actions.saving') : t('common.actions.save') }}
        </button>
      </template>
    </Modal>

    <Modal
      :open="showNumberCheckSettings"
      title="数字专检设置"
      width="min(420px, calc(100vw - 32px))"
      @close="showNumberCheckSettings = false"
    >
      <div class="number-check__settings-dialog">
        <div class="number-check__settings-group">
          <div class="number-check__settings-label">AI 检查范围</div>
          <label class="number-check__settings-option">
            <input type="radio" value="program_only" v-model="numberCheckAiScope">
            只检查程序判错的（推荐，速度快）
          </label>
          <label class="number-check__settings-option">
            <input type="radio" value="all" v-model="numberCheckAiScope">
            全部检查（含程序未判错句段，较慢、消耗更多）
          </label>
        </div>
        <div class="number-check__settings-group">
          <div class="number-check__settings-label">AI 模型</div>
          <LLMModelSelect v-model="numberCheckModel" aria-label="AI 模型"
            :options="[{ id: '', name: '使用配置默认模型' }, ...llmModelOptions]" />
        </div>
        <div class="number-check__settings-group">
          <div class="number-check__settings-label">显示选项</div>
          <label class="number-check__settings-option">
            <input type="checkbox" v-model="numberCheckShowAiReason">
            显示 AI 修改理由
          </label>
        </div>
        <p class="hint-text">设置在下次“开始检查 / 重新检查”时生效。</p>
      </div>

      <template #footer>
        <button class="button button--primary" type="button" @click="showNumberCheckSettings = false">
          完成
        </button>
      </template>
    </Modal>

    <Modal
      :open="showStyleTagCheckSettings"
      title="样式标记专检设置"
      width="min(420px, calc(100vw - 32px))"
      @close="showStyleTagCheckSettings = false"
    >
      <div class="number-check__settings-dialog">
        <div class="number-check__settings-group">
          <div class="number-check__settings-label">AI 模型</div>
          <LLMModelSelect v-model="styleTagCheckModel" aria-label="AI 模型"
            :options="[{ id: '', name: '使用配置默认模型' }, ...llmModelOptions]" />
        </div>
        <p class="hint-text">设置在下次“开始检查 / 重新标注选中”时生效。批量标注时模型需要连续输出多个 ⟦n⟧ 标签，若某模型经常出现标签格式错误（校验失败率高），可换用其他模型试试。</p>
      </div>

      <template #footer>
        <button class="button button--primary" type="button" @click="showStyleTagCheckSettings = false">
          完成
        </button>
      </template>
    </Modal>

    <Modal
      :open="showWorkflowTransitionDialog"
      :title="workflowTransitionDirection === 'forward' ? '前进句段' : '退回句段'"
      width="min(720px, calc(100vw - 32px))"
      :close-on-overlay="!workflowTransitionLoading"
      :close-on-esc="!workflowTransitionLoading"
      @close="showWorkflowTransitionDialog = false"
    >
      <div class="workflow-transition-dialog">
        <fieldset class="workflow-transition-grid" :disabled="workflowTransitionLoading" >
          <label v-if="isMergeWorkbench" class="field">
            <span class="field__label">操作范围</span>
            <select v-model="workflowTransitionScope" class="field__control" aria-label="操作范围">
              <option value="merge_view">整个视图</option>
              <option value="current_file" :disabled="!activeMergeViewFile">当前文件</option>
            </select>
          </label>
          <label class="field">
            <span class="field__label">句段范围</span>
            <input v-model.number="workflowTransitionForm.range_start" class="field__control" type="number" min="1" :disabled="workflowTransitionForm.all_segments" />
          </label>
          <label class="field">
            <span class="field__label">&nbsp;</span>
            <input v-model.number="workflowTransitionForm.range_end" class="field__control" type="number" min="1" :disabled="workflowTransitionForm.all_segments" />
          </label>
          <label class="workflow-transition-check">
            <input v-model="workflowTransitionForm.all_segments" type="checkbox" />
            <span>全部句段</span>
          </label>

          <label class="field">
            <span class="field__label">当前流程</span>
            <select v-model="workflowTransitionForm.from_step_id" class="field__control">
              <option v-for="step in workflowSteps" :key="step.id" :value="step.id">{{ step.name }}</option>
            </select>
          </label>
          <label class="field">
            <span class="field__label">当前状态</span>
            <div class="workflow-source-statuses">
              <label
                v-for="option in workflowSourceStatusOptions"
                :key="option.value"
                class="workflow-source-status"
              >
                <input
                  type="checkbox"
                  :checked="isWorkflowSourceStatusChecked(option.value)"
                  @change="toggleWorkflowSourceStatus(option.value, ($event.target as HTMLInputElement).checked)"
                />
                <span>{{ option.label }}</span>
              </label>
            </div>
          </label>

          <label class="field">
            <span class="field__label">目标流程</span>
            <select v-model="workflowTransitionForm.target_step_id" class="field__control">
              <option v-for="step in workflowTargetSteps" :key="step.id" :value="step.id">{{ step.name }}</option>
            </select>
          </label>
          <label class="field">
            <span class="field__label">目标状态</span>
            <select v-model="workflowTransitionForm.target_status" class="field__control" aria-label="目标状态">
              <option value="unconfirmed">未确认</option>
              <option value="confirmed">已确认</option>
            </select>
          </label>
        </fieldset>
        <p v-if="isMergeWorkbench" class="workflow-transition-count">
          {{ workflowTransitionScope === 'merge_view' ? '编号范围按整个视图的全局编号计算，覆盖所有分页。' : `编号范围按当前文件计算：${activeMergeViewFile?.filename || '未选择文件'}` }}
        </p>
        <p class="workflow-transition-count" role="status">
          {{ workflowTransitionResult || (workflowTransitionPreviewLoading ? '正在查询命中句段...' : workflowTransitionMatchedCount === null ? '暂无有效预览，请检查流转条件。' : `已查询出 ${workflowTransitionMatchedCount} 个句段`) }}
        </p>
        <ul v-if="workflowTransitionFiles.length" class="workflow-transition-count" aria-label="逐文件流转结果">
          <li v-for="file in workflowTransitionFiles" :key="file.file_record_id">
            {{ file.filename }}：{{ file.skipped_reason ? `跳过，${file.skipped_reason}` : workflowTransitionResult ? `已流转 ${file.updated_count} 个句段` : `命中 ${file.matched_count} 个句段` }}
          </li>
        </ul>
      </div>

      <template #footer>
        <button class="button" type="button" :disabled="workflowTransitionLoading" @click="showWorkflowTransitionDialog = false">
          {{ t('common.actions.cancel') }}
        </button>
        <button
          class="button button--primary"
          type="button"
          :disabled="workflowTransitionLoading || workflowTransitionPreviewLoading || !workflowTransitionForm.target_step_id || !workflowTransitionHasSourceStatus || (workflowTransitionMatchedCount ?? 0) === 0"
          @click="void submitWorkflowTransition()"
        >
          <Loader2 v-if="workflowTransitionLoading" class="lucide-spin" :size="14" />
          <ArrowRight v-else-if="workflowTransitionDirection === 'forward'" :size="14" />
          <ArrowLeft v-else :size="14" />
          {{ workflowTransitionDirection === 'forward' ? '前进句段' : '退回句段' }}
        </button>
      </template>
    </Modal>

    <Modal
      :open="showSaveToTMDialog"
      :title="t('workbench.saveToTMTitle')"
      :description="t('workbench.saveToTMDescription')"
      width="620px"
      @close="showSaveToTMDialog = false"
    >
      <div class="save-to-tm-dialog">
        <fieldset class="save-to-tm-dialog__scope">
          <legend>{{ t('workbench.saveToTMTargetModeLabel') }}</legend>
          <label class="save-to-tm-dialog__scope-item">
            <input v-model="saveToTMTargetMode" type="radio" value="new">
            <span>{{ t('workbench.saveToTMTargetModes.new') }}</span>
          </label>
          <label class="save-to-tm-dialog__scope-item">
            <input v-model="saveToTMTargetMode" type="radio" value="existing" :disabled="loadingTMCollections || tmCollections.length === 0">
            <span>{{ t('workbench.saveToTMTargetModes.existing') }}</span>
          </label>
        </fieldset>

        <label v-if="saveToTMTargetMode === 'new'" class="field">
          <span class="field__label">{{ t('workbench.saveToTMNewCollectionName') }}</span>
          <input
            v-model="saveToTMNewCollectionName"
            class="field__control"
            type="text"
            :placeholder="buildDefaultSaveToTMCollectionName()"
          >
        </label>

        <label v-else class="field">
          <span class="field__label">{{ t('workbench.saveToTMCollection') }}</span>
          <select
            v-model="saveToTMCollectionId"
            class="field__control"
            :disabled="loadingTMCollections"
          >
            <option value="">{{ t('workbench.saveToTMCollectionPlaceholder') }}</option>
            <option v-for="collection in orderedSaveToTMCollections" :key="collection.id" :value="collection.id">
              {{ collection.name }}{{ collection.id === taskTMCollectionId ? t('workbench.saveToTMTaskCollectionSuffix') : '' }}
            </option>
          </select>
        </label>

        <fieldset class="save-to-tm-dialog__scope">
          <legend>{{ t('workbench.saveToTMScopeLabel') }}</legend>
          <label class="save-to-tm-dialog__scope-item">
            <input v-model="saveToTMScope" type="radio" value="translated">
            <span>{{ t('workbench.saveToTMScope.translated') }}</span>
          </label>
          <label class="save-to-tm-dialog__scope-item">
            <input v-model="saveToTMScope" type="radio" value="confirmed">
            <span>{{ t('workbench.saveToTMScope.confirmed') }}</span>
          </label>
        </fieldset>

        <div class="save-to-tm-dialog__stats">
          <span>{{ t('workbench.saveToTMPreviewMatched', { count: saveToTMPreviewStats.matchedCount }) }}</span>
          <span>{{ t('workbench.saveToTMPreviewValid', { count: saveToTMPreviewStats.validCount }) }}</span>
          <span>{{ t('workbench.saveToTMPreviewSkipped', { count: saveToTMPreviewStats.skippedCount }) }}</span>
        </div>

        <div class="save-to-tm-dialog__actions">
          <button class="button button--ghost" type="button" @click="showSaveToTMDialog = false">
            {{ t('common.actions.cancel') }}
          </button>
          <button class="button" type="button" :disabled="!saveToTMCanSubmit" @click="void saveToTM()">
            <Loader2 v-if="savingToTM" class="lucide-spin" :size="14" />
            <span>{{ savingToTM ? t('common.actions.saving') : t('workbench.saveToTMSubmit') }}</span>
          </button>
        </div>
      </div>
    </Modal>

    <Modal
      :open="showWorkbenchSettings"
      :title="t('workbench.settings.title')"
      width="min(560px, calc(100vw - 32px))"
      @close="closeWorkbenchSettings"
    >
      <div class="workbench-settings-dialog">
        <div class="workbench-settings-tabs" role="tablist" :aria-label="t('workbench.settings.tabsLabel')">
          <button
            class="workbench-settings-tabs__item"
            :class="{ 'is-active': activeWorkbenchSettingsTab === 'preferences' }"
            type="button"
            role="tab"
            :aria-selected="activeWorkbenchSettingsTab === 'preferences'"
            @click="activeWorkbenchSettingsTab = 'preferences'"
          >
            {{ t('workbench.settings.preferencesTab') }}
          </button>
          <button
            class="workbench-settings-tabs__item"
            :class="{ 'is-active': activeWorkbenchSettingsTab === 'shortcuts' }"
            type="button"
            role="tab"
            :aria-selected="activeWorkbenchSettingsTab === 'shortcuts'"
            @click="activeWorkbenchSettingsTab = 'shortcuts'"
          >
            {{ t('workbench.settings.shortcutsTab') }}
          </button>
        </div>

        <div v-if="activeWorkbenchSettingsTab === 'preferences'" class="workbench-settings-panel" role="tabpanel">
          <section class="workbench-settings-section">
            <h4 class="workbench-settings-section__title">{{ t('workbench.settings.interface') }}</h4>
            <div class="workbench-settings-row">
              <span>{{ t('workbench.settings.language') }}</span>
              <div class="workbench-settings-segmented" role="group" :aria-label="t('workbench.settings.language')">
                <button
                  type="button"
                  :class="{ 'is-active': preferencesStore.locale === 'zh-CN' }"
                  @click="preferencesStore.setLocale('zh-CN')"
                >
                  {{ t('language.uiChinese') }}
                </button>
                <button
                  type="button"
                  :class="{ 'is-active': preferencesStore.locale === 'en-US' }"
                  @click="preferencesStore.setLocale('en-US')"
                >
                  {{ t('language.uiEnglish') }}
                </button>
              </div>
            </div>
            <div class="workbench-settings-row">
              <span>{{ t('workbench.settings.theme') }}</span>
              <div class="workbench-settings-segmented" role="group" :aria-label="t('workbench.settings.theme')">
                <button
                  type="button"
                  :class="{ 'is-active': preferencesStore.theme === 'light' }"
                  @click="preferencesStore.setTheme('light')"
                >
                  {{ t('workbench.settings.themeLight') }}
                </button>
                <button
                  type="button"
                  :class="{ 'is-active': preferencesStore.theme === 'dark' }"
                  @click="preferencesStore.setTheme('dark')"
                >
                  {{ t('workbench.settings.themeDark') }}
                </button>
              </div>
            </div>
          </section>

          <section class="workbench-settings-section">
            <h4 class="workbench-settings-section__title">{{ t('workbench.settings.autoFill') }}</h4>
            <label class="workbench-settings-choice">
              <input
                type="checkbox"
                :checked="preferencesStore.autoFillExactMatches"
                @change="preferencesStore.setAutoFillExactMatches(($event.target as HTMLInputElement).checked)"
              >
              <span>{{ t('workbench.settings.autoFillExact') }}</span>
            </label>
            <label class="workbench-settings-choice">
              <input
                type="checkbox"
                :checked="preferencesStore.autoFillFuzzyMatches"
                @change="preferencesStore.setAutoFillFuzzyMatches(($event.target as HTMLInputElement).checked)"
              >
              <span>{{ t('workbench.settings.autoFillFuzzy') }}</span>
            </label>
          </section>

          <section class="workbench-settings-section">
            <h4 class="workbench-settings-section__title">{{ t('workbench.settings.confirmGroup') }}</h4>
            <label class="workbench-settings-choice">
              <input
                type="radio"
                name="workbench-confirm-jump"
                :checked="preferencesStore.confirmJumpMode === 'next_segment'"
                @change="setWorkbenchConfirmJumpMode('next_segment')"
              >
              <span>{{ t('workbench.settings.confirmNextSegment') }}</span>
            </label>
            <label class="workbench-settings-choice">
              <input
                type="radio"
                name="workbench-confirm-jump"
                :checked="preferencesStore.confirmJumpMode === 'next_unconfirmed'"
                @change="setWorkbenchConfirmJumpMode('next_unconfirmed')"
              >
              <span>{{ t('workbench.settings.confirmNextUnconfirmed') }}</span>
            </label>
          </section>
        </div>

        <div v-else class="shortcut-list shortcut-list--settings" role="tabpanel">
          <div
            v-for="item in workbenchShortcutItems"
            :key="item.keys"
            class="shortcut-item"
          >
            <strong>{{ item.keys }}</strong>
            <span>{{ item.label }}</span>
          </div>
        </div>
      </div>
    </Modal>
  </div>
</template>

<style scoped>
.proofreading-generation-hint {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0;
  padding: 10px 14px;
  border-bottom: 1px solid var(--line-soft);
  background: var(--brand-050);
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.proofreading-generation-hint > .lucide {
  flex-shrink: 0;
  margin-top: 3px;
}

.workflow-proofreading-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 16px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--line-soft);
  background: var(--surface-1);
  color: var(--text-secondary);
  font-size: 12px;
}

.workflow-proofreading-actions__summary,
.workflow-proofreading-actions__buttons,
.workflow-proofreading-actions__stage {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.workflow-proofreading-actions__summary {
  flex: 1 1 auto;
  gap: 12px;
}

.workflow-proofreading-actions__stage {
  gap: 5px;
  padding: 3px 8px;
  border: 1px solid var(--line-soft);
  border-radius: 6px;
  background: var(--brand-050);
  color: var(--brand-700);
  font-weight: 600;
  white-space: nowrap;
}

.workflow-proofreading-actions__summary strong {
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}

.workflow-proofreading-actions__buttons {
  margin-left: auto;
}

.workflow-proofreading-actions .workflow-proofreading-actions__button {
  min-height: 32px;
  padding: 6px 10px;
  gap: 6px;
  border-color: var(--line-strong);
  border-radius: 6px;
  background: var(--surface-0);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  line-height: 18px;
  white-space: nowrap;
  box-shadow: none;
  transform: none;
}

.workflow-proofreading-actions__button:not(:disabled):hover,
.workflow-proofreading-actions__button.is-active {
  border-color: var(--brand-500);
  background: var(--brand-050);
  color: var(--brand-700);
}

.workflow-proofreading-actions .workflow-proofreading-actions__button--primary {
  border-color: var(--brand-700);
  background: var(--brand-700);
  color: #fff;
}

.workflow-proofreading-actions .workflow-proofreading-actions__button--primary:not(:disabled):hover {
  border-color: var(--brand-650);
  background: var(--brand-650);
  color: #fff;
}

.workflow-proofreading-actions__button:focus-visible {
  outline: 2px solid var(--brand-500);
  outline-offset: 2px;
}

.workflow-proofreading-actions__button .lucide {
  width: 14px;
  height: 14px;
  transform: none;
}

.workflow-proofreading-actions .button:not(:disabled):hover .lucide {
  transform: none;
}

.workflow-proofreading-actions__button .workflow-proofreading-actions__chevron {
  width: 12px;
  height: 12px;
}

.workflow-proofreading-actions__button[aria-expanded='true'] .workflow-proofreading-actions__chevron {
  rotate: 180deg;
}

@media (max-width: 640px) {
  .workflow-proofreading-actions__buttons {
    width: 100%;
    margin-left: 0;
  }
}

.workbench-page.is-workbench-mode-pending > :not(.workbench-mode-loading) {
  display: none !important;
}
.workbench-mode-loading {
  display: grid;
  min-height: min(520px, 70vh);
  place-items: center;
  align-content: center;
  gap: 12px;
  color: var(--ink-500, #64748b);
}
.workbench-toolbar,
.workbench-toolbar__progress,
.workbench-load-all,
.workbench-search-panel {
  display: grid;
  gap: 6px;
}

.workbench-page {
  --workbench-editor-stage-height: clamp(420px, calc(100vh - 410px), 660px);
  --workbench-bottom-panel-height: clamp(220px, 30vh, 340px);
  --workbench-visible-bottom-panel-height: min(var(--workbench-bottom-panel-height), calc(100dvh - 70px));
  --workbench-side-tools-width: 48px;
  --workbench-toolbar-left: calc(var(--sidebar-width) + 24px);
  --workbench-drawer-left: calc(var(--sidebar-width) + 16px);
  --workbench-fixed-max: calc(100vw - var(--sidebar-width) - 48px);
  padding-bottom: 20px;
  overflow-x: hidden;
  overflow-x: clip;
  overflow-y: hidden;
}

.workbench-page.is-standalone {
  --workbench-editor-stage-height: clamp(500px, calc(100vh - 252px), 900px);
  --workbench-bottom-panel-height: clamp(220px, 30vh, 360px);
  --workbench-visible-bottom-panel-height: min(var(--workbench-bottom-panel-height), calc(100dvh - 70px));
  --workbench-toolbar-left: 16px;
  --workbench-drawer-left: 16px;
  --workbench-fixed-max: calc(100vw - 32px);
  --workbench-side-panel-top: 160px;
  height: 100dvh;
  min-height: 0;
  padding: 0 10px 8px;
  border-radius: 0;
  box-shadow: none;
}

.workbench-page.is-standalone.is-ribbon-collapsed {
  --workbench-side-panel-top: 54px;
}

.workbench-page.is-fullscreen {
  width: 100vw;
  height: 100vh;
  padding: 0 10px 8px;
  overflow: auto;
  background: #f3f6f8;
}

.workbench-page.is-standalone {
  grid-template-rows: auto minmax(0, 1fr);
}

.workbench-page.is-standalone .workbench-layout,
.workbench-page.is-standalone .panel--editor,
.workbench-page.is-standalone .segment-editor-shell,
.workbench-page.is-standalone .segment-editor-results {
  min-height: 0;
}

.workbench-page.is-standalone .panel--editor {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.workbench-page.is-standalone .segment-editor-shell {
  flex: 1 1 auto;
  grid-template-rows: minmax(0, 1fr) auto;
}

.workbench-page.is-standalone .segment-editor-results {
  grid-template-rows: auto minmax(0, 1fr);
}

.workbench-page.is-standalone .segment-editor-results.has-workflow-readonly-notice {
  grid-template-rows: auto auto minmax(0, 1fr);
}

.workbench-page.is-standalone .segment-editor-list-stage {
  height: auto;
  min-height: 0;
}

.workbench-page.is-stable-grid {
  gap: 8px;
  background: #f3f6f8;
}

.proofreading-workbench-toolbar {
  position: sticky;
  top: 0;
  z-index: 1200;
  display: flex;
  min-height: 0;
  flex-direction: column;
  overflow: visible;
  border: 0;
  border-radius: 0;
  background: #f7f9fb;
  box-shadow: 0 4px 10px rgba(17, 49, 42, 0.08);
}

.workbench-page.is-proofreading-workbench:not(.is-alignment-workbench) .proofreading-workbench-toolbar {
  background: #eef7f4;
  box-shadow: inset 4px 0 0 var(--brand-700, #0d7a68), 0 4px 10px rgba(17, 49, 42, 0.08);
}

.workbench-page.is-alignment-workbench .proofreading-workbench-toolbar {
  background: #fbf6ee;
  box-shadow: inset 4px 0 0 #d97706, 0 4px 10px rgba(120, 53, 15, 0.08);
}

.workbench-page.is-alignment-workbench .proofreading-workbench-toolbar__back svg {
  color: #b45309;
}

.workbench-page.is-alignment-workbench .proofreading-workbench-toolbar__primary {
  border-color: #d97706 !important;
  background: #d97706 !important;
  color: #fff !important;
}

.workbench-page.is-alignment-workbench .proofreading-workbench-toolbar__primary:hover:not(:disabled),
.workbench-page.is-alignment-workbench .proofreading-workbench-toolbar__primary:focus-visible {
  background: #b45309 !important;
}

.workbench-page.is-alignment-workbench .proofreading-workbench-toolbar__info-item svg {
  color: #d97706;
}

.workbench-page.is-alignment-workbench .workbench-ribbon__top-action svg {
  color: #d97706;
}

.proofreading-workbench-toolbar__main {
  min-height: 38px;
}

.proofreading-workbench-toolbar__export-progress {
  position: relative;
  height: 4px;
  overflow: visible;
  background: #dfe9e6;
}

.proofreading-workbench-toolbar__export-progress > span {
  display: block;
  height: 100%;
  border-radius: 0 999px 999px 0;
  background: var(--brand-700, #0d7a68);
  transition: width 0.2s ease;
}

.proofreading-workbench-toolbar__export-progress > strong {
  position: absolute;
  top: 5px;
  right: 8px;
  z-index: 1;
  color: #52635e;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}

.proofreading-workbench-toolbar__back {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}

.proofreading-workbench-toolbar__back svg {
  color: var(--brand-700, #0d7a68);
}

.proofreading-workbench-toolbar .workbench-ribbon__task strong {
  max-width: min(420px, 30vw);
}

.proofreading-workbench-toolbar .workbench-ribbon__top-action.is-active {
  border-color: #a9cec5;
  background: #eef8f5;
  color: var(--brand-800, #095f52);
}

.proofreading-workbench-toolbar__primary {
  border-color: var(--brand-700, #0d7a68) !important;
  background: var(--brand-700, #0d7a68) !important;
  color: #fff !important;
}

.proofreading-workbench-toolbar__primary svg {
  color: #fff !important;
}

.proofreading-workbench-toolbar__primary:hover:not(:disabled),
.proofreading-workbench-toolbar__primary:focus-visible {
  background: var(--brand-800, #095f52) !important;
}

.proofreading-workbench-toolbar__info-strip {
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 28px;
  padding: 4px 10px;
  border-bottom: 1px solid #d8e0e5;
  background: #fff;
  color: #52616a;
  font-size: 11px;
}

.proofreading-workbench-toolbar__info-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  white-space: nowrap;
}

.proofreading-workbench-toolbar__info-item svg {
  flex: 0 0 auto;
  color: #6ba99a;
}

.proofreading-workbench-toolbar__info-item strong {
  color: #24413b;
  font-weight: 650;
}

.proofreading-workbench-toolbar__prompt {
  flex: 1 1 auto;
  overflow: hidden;
}

.proofreading-workbench-toolbar__prompt strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.proofreading-workbench-toolbar__legend {
  flex: 0 0 auto;
  margin-left: auto;
  color: #6b7d85;
  white-space: nowrap;
}

.proofreading-generate-dialog {
  display: grid;
  gap: 14px;
}

.proofreading-generate-dialog__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.proofreading-generate-dialog__hint,
.proofreading-generate-dialog__prompt small {
  margin: 0;
  color: #65767d;
  font-size: 12px;
  line-height: 1.6;
}

.proofreading-generate-dialog__scope {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
}

.proofreading-generate-dialog__scope legend {
  padding: 0 4px;
  font-size: 13px;
  font-weight: 600;
}

.proofreading-generate-dialog__scope-option {
  display: flex;
  gap: 9px;
  align-items: flex-start;
  padding: 9px 10px;
  border-radius: 6px;
  cursor: pointer;
}

.proofreading-generate-dialog__scope-option:hover {
  background: var(--color-surface-hover);
}

.proofreading-generate-dialog__scope-option.is-disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.proofreading-generate-dialog__scope-option span {
  display: grid;
  gap: 3px;
}

.proofreading-generate-dialog__scope-option small {
  color: var(--color-text-muted);
  line-height: 1.45;
}

.proofreading-generate-dialog__prompt {
  display: grid;
  gap: 7px;
}

.proofreading-generate-dialog__prompt textarea {
  min-height: 140px;
  resize: vertical;
  line-height: 1.6;
}

@media (max-width: 640px) {
  .proofreading-generate-dialog__fields {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 1280px) {
  .proofreading-workbench-toolbar .workbench-ribbon__task span,
  .proofreading-workbench-toolbar__legend {
    display: none;
  }
  .proofreading-workbench-toolbar__info-strip {
    gap: 8px;
  }
}

.workbench-page.is-stable-grid .workbench-ribbon {
  box-shadow: 0 1px 0 #cfd8df;
}

.workbench-page.is-standalone .toolbar-panel.workbench-toolbar.workbench-ribbon {
  min-height: 0;
  padding: 0;
  gap: 0;
}

.workbench-page.is-stable-grid .workbench-layout {
  gap: 8px;
  align-items: stretch;
}

.workbench-page.is-stable-grid .workbench-layout.has-active-tool {
  grid-template-columns: minmax(0, 1fr) auto auto var(--workbench-side-tools-width);
}

.workbench-page.is-stable-grid .panel--editor {
  border-radius: 0;
  border-color: #d4dde5;
}

.workbench-page.is-stable-grid .segment-editor-results {
  --segment-editor-grid-template: 64px minmax(320px, 1fr) minmax(360px, 1fr) 78px 64px;
  --virtual-list-inline-end-gap: 0;
}

.workbench-page.is-alignment-workbench .segment-editor-results {
  --segment-editor-grid-template: 64px minmax(360px, 1fr) minmax(360px, 1fr);
}

.workbench-page.is-stable-grid .segment-table-head {
  min-height: 32px;
  margin-top: 0;
  border-color: #cfd8df;
  border-radius: 0;
  background: #edf2f5;
  color: #223843;
  font-size: 13.5px;
}

.workbench-page.is-stable-grid .segment-editor-list-stage {
  border-right: 1px solid #cfd8df;
  border-bottom: 1px solid #cfd8df;
  border-left: 1px solid #cfd8df;
  background: #ffffff;
}

.workbench-page.is-stable-grid .segment-editor-list-stage > .virtual-list {
  background: #ffffff;
}

.workbench-page.is-stable-grid .workbench-sidecar,
.workbench-page.is-stable-grid .workbench-resizer__handle,
.workbench-page.is-stable-grid .segment-editor-side-tool,
.workbench-page.is-stable-grid .workbench-rail__button,
.workbench-page.is-stable-grid .workbench-rail__button svg,
.workbench-page.is-stable-grid .workbench-panel-pop-enter-active,
.workbench-page.is-stable-grid .workbench-panel-pop-leave-active {
  transition: none;
}

.workbench-page.is-stable-grid .workbench-rail__button:hover,
.workbench-page.is-stable-grid .workbench-rail__button.is-active {
  transform: none;
}

.workbench-page.is-stable-grid .workbench-panel-pop-enter-from,
.workbench-page.is-stable-grid .workbench-panel-pop-leave-to,
.workbench-page.is-stable-grid .workbench-panel-pop-enter-to,
.workbench-page.is-stable-grid .workbench-panel-pop-leave-from {
  filter: none;
  transform: none;
}

.workbench-ribbon {
  position: sticky;
  top: 0;
  z-index: 1200;
  gap: 0;
  padding: 0;
  border-radius: 0;
  background: #f7f9fb;
  box-shadow: 0 4px 10px rgba(17, 49, 42, 0.08);
}

.workbench-page .workbench-ribbon {
  padding: 0;
}

.workbench-ribbon__tabs {
  display: flex;
  align-items: center;
  min-height: 36px;
  border-bottom: 1px solid #d8e0e5;
  background: linear-gradient(180deg, #eef2f5, #e7edf1);
}

.workbench-ribbon.is-collapsed .workbench-ribbon__tabs {
  border-bottom: 0;
}

.workbench-ribbon__tab {
  align-self: stretch;
  min-width: 90px;
  padding: 0 16px;
  border: 0;
  border-right: 1px solid #d8e0e5;
  background: transparent;
  color: #17313b;
  font-weight: 600;
  box-shadow: none;
}

.workbench-ribbon__tab.is-active {
  border-bottom: 2px solid #0d7a68;
  background: #fff;
}

.workbench-ribbon__task {
  display: flex;
  flex: 1 1 auto;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
  padding: 0 14px;
  color: var(--text-secondary);
  font-size: 12px;
}

.workbench-ribbon__task strong {
  max-width: min(520px, 38vw);
  overflow: hidden;
  color: var(--text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbench-ribbon__top-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  flex: 0 0 auto;
  margin-left: auto;
  padding: 0 6px;
}

.workbench-page.is-alignment-workbench .workbench-ribbon__task {
  flex: 0 1 300px;
}

.workbench-page.is-alignment-workbench .workbench-ribbon__top-actions {
  flex: 1 1 auto;
  justify-content: flex-start;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: thin;
}

.workbench-ribbon__top-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 26px;
  min-width: max-content;
  padding: 3px 7px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: #44545c;
  font-size: 12px;
  line-height: 1;
  white-space: nowrap;
  box-shadow: none;
}

.workbench-ribbon__top-action svg {
  flex: 0 0 auto;
  color: #74b8e9;
}

.workbench-ribbon__top-action span {
  flex: 0 0 auto;
}

.workbench-ribbon__top-action:hover:not(:disabled),
.workbench-ribbon__top-action:focus-visible {
  border-color: #c6d8e2;
  background: #fff;
  color: #1f4250;
  outline: none;
}

.workbench-ribbon__top-action:disabled {
  cursor: not-allowed;
  opacity: 0.48;
}

.workbench-ribbon__help,
.workbench-ribbon__collapse,
.workbench-ribbon__fullscreen {
  display: inline-grid;
  place-items: center;
  height: 30px;
  margin-right: 4px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  box-shadow: none;
}

.workbench-ribbon__help {
  width: 30px;
}

.workbench-ribbon__collapse,
.workbench-ribbon__fullscreen {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 60px;
  padding: 0 8px;
  color: #30434c;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}

.workbench-ribbon__collapse svg,
.workbench-ribbon__fullscreen svg {
  flex: 0 0 auto;
}

.workbench-ribbon__help {
  margin-right: 8px;
}

.workbench-ribbon__help:hover,
.workbench-ribbon__collapse:hover,
.workbench-ribbon__collapse:focus-visible,
.workbench-ribbon__fullscreen:hover,
.workbench-ribbon__fullscreen:focus-visible {
  border-color: var(--line-soft);
  background: #fff;
  color: var(--brand-700);
  outline: none;
}

.workbench-ribbon__collapse.is-active,
.workbench-ribbon__fullscreen.is-active {
  border-color: #b9d3df;
  background: #fff;
  color: #0f6f83;
}

.workbench-ribbon__container {
  position: relative;
  z-index: 3;
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 0;
  min-height: 60px;
  overflow: visible;
  border-top: 1px solid #edf2f5;
  background: #fff;
}

.workbench-ribbon__ai-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 3px 10px;
  border-top: 1px solid #cce3ec;
  border-bottom: 1px solid #c5dfe9;
  background: linear-gradient(180deg, #edf8fb 0%, #dff1f6 100%);
  color: #164d60;
}

.ai-strip__field {
  display: grid;
  grid-template-columns: auto minmax(96px, 140px);
  align-items: center;
  gap: 5px;
  min-width: 0;
  color: #2d6274;
  font-size: 11px;
}

.ai-strip__field--model {
  grid-template-columns: auto minmax(150px, 240px);
}

.ai-strip__field .field__control {
  min-height: 25px;
  padding: 2px 18px 2px 6px;
  border-color: #9fc7d5;
  border-radius: 3px;
  background-color: #fff;
  color: #163f4d;
  font-size: 11px;
}

.ai-strip__context {
  min-width: 0;
  max-width: min(360px, 28vw);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 4px 8px;
  border: 1px solid rgba(15, 125, 120, 0.22);
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.58);
  color: #245d5b;
  font-size: 11px;
  line-height: 1.2;
}

.llm-scenario-note {
  margin: 0;
  padding: 6px 12px;
  font-size: 12px;
  line-height: 1.5;
  color: #52616f;
}

.ai-strip__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 25px;
  padding: 3px 8px;
  border: 1px solid #9fc7d5;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.62);
  color: #17495a;
  font-size: 11px;
  line-height: 1;
  white-space: nowrap;
  box-shadow: none;
}

.ai-strip__button:hover:not(:disabled),
.ai-strip__button:focus-visible {
  border-color: #6daabd;
  background: #fff;
  outline: none;
}

.ai-strip__button[aria-disabled='true'] {
  color: #5f7f89;
}

.ai-strip__button.is-active {
  border-color: #4197ad;
  background: #fff;
  color: #0f596d;
  box-shadow: inset 0 -2px 0 #4197ad;
}

.ai-strip__button--primary {
  border-color: #0f7d78;
  background: linear-gradient(180deg, #1f9d95, #0f756f);
  color: #fff;
}

.ai-strip__button--primary:hover:not(:disabled) {
  border-color: #0b6762;
  background: linear-gradient(180deg, #28aaa2, #0f756f);
}

.ai-strip__button--danger {
  border-color: #bf5457;
  background: linear-gradient(180deg, #d86b70, #b83c41);
  color: #fff;
}

.tool-group {
  display: inline-flex;
  align-items: center;
  flex: 0 1 auto;
  min-width: 0;
  min-height: 60px;
  padding: 2px 4px 3px;
  border-right: 1px solid #dde5ea;
  background: linear-gradient(180deg, #fff 0%, #fbfdfe 100%);
}

.tool-group--return {
  order: -1;
  flex: 0 0 auto;
  margin-left: 0;
  border-left: 0;
  background: #f7fafb;
}

.tool-group--revision {
  position: relative;
  gap: 3px;
  align-items: center;
  padding-inline: 5px;
  overflow: visible;
}

.workbench-revision-track {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: 64px;
  min-height: 58px;
}

.workbench-revision-track > .tool-button.tool-col--big {
  width: 64px;
  border-color: transparent;
}

.workbench-revision-track > .tool-button.tool-col--big:hover:not(:disabled),
.workbench-revision-track > .tool-button.tool-col--big:focus-visible,
.workbench-revision-track > .tool-button.tool-col--big.active {
  border-color: #b8cbd4;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

.workbench-revision-track__menu {
  position: absolute;
  right: 3px;
  bottom: 19px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  min-height: 0;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.72);
  color: #6b7a82;
  cursor: pointer;
}

.workbench-revision-track__menu:hover,
.workbench-revision-track__menu:focus-visible {
  border-color: #b8cbd4;
  background: rgba(0, 112, 192, 0.08);
  color: #0070c0;
  outline: none;
}

.revision-nav-col {
  width: 28px;
  min-height: 58px;
  grid-template-rows: 1fr 1fr;
  align-content: center;
  gap: 2px;
}

.revision-nav-button {
  justify-content: center;
  width: 26px;
  min-width: 26px;
  height: 28px;
  padding: 0;
  color: #68777f;
}

.revision-nav-button:hover:not(:disabled),
.revision-nav-button:focus-visible {
  color: #0f6f83;
}

.tool-group--confirm {
  position: relative;
  overflow: visible;
}

.workbench-confirm-menu__dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 4px;
  z-index: 1250;
  display: grid;
  min-width: 176px;
  padding: 4px;
  border: 1px solid var(--line-soft);
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.98);
  box-shadow: 0 8px 20px rgba(20, 45, 55, 0.16);
}

.workbench-confirm-menu__dropdown button {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 30px;
  padding: 6px 9px;
  border: none;
  border-radius: 3px;
  background: transparent;
  color: var(--text-primary);
  font-size: 12px;
  text-align: left;
  white-space: nowrap;
}

.workbench-confirm-menu__dropdown button:hover:not(:disabled) {
  background: rgba(13, 122, 104, 0.08);
}

.workbench-confirm-menu__dropdown button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.workbench-confirm-menu__dropdown button.is-danger {
  color: #a43a3d;
}

.workbench-confirm-menu__dropdown button.is-danger:hover:not(:disabled) {
  background: rgba(194, 59, 63, 0.08);
}

.workbench-confirm-menu__range {
  display: grid;
  gap: 5px;
  padding: 7px 6px;
  border-top: 1px solid var(--line-soft);
  border-bottom: 1px solid var(--line-soft);
}

.workbench-confirm-menu__scope {
  max-width: 250px;
  margin: 0;
  padding: 6px;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.6;
}

.workbench-confirm-menu__range-label {
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.2;
}

.workbench-confirm-menu__range-fields {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  gap: 4px;
  color: var(--text-secondary);
  font-size: 12px;
}

.workbench-confirm-menu__range-input {
  width: 100%;
  min-width: 0;
  height: 26px;
  padding: 3px 5px;
  border: 1px solid var(--line-soft);
  border-radius: 3px;
  background: #fff;
  color: var(--text-primary);
  font-size: 12px;
}

.workbench-confirm-menu__range-input:focus {
  border-color: color-mix(in srgb, var(--brand-700) 42%, var(--line-soft));
  outline: none;
  box-shadow: 0 0 0 2px rgba(13, 122, 104, 0.12);
}

.tool-col {
  display: inline-grid;
  grid-template-rows: 24px 24px;
  align-content: center;
  align-items: center;
  gap: 1px;
  min-width: 0;
}

.tool-col + .tool-col {
  margin-left: 3px;
}

.tool-col.align-left {
  justify-items: start;
}

.revision-action-col {
  width: 104px;
  min-height: 58px;
  grid-template-rows: 28px 28px;
  align-content: center;
  gap: 2px;
}

.tool-col--big {
  grid-template-rows: 39px 16px;
  justify-items: center;
  width: 58px;
  min-height: 58px;
  padding: 1px 2px 2px;
}

.tool-line {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  height: 24px;
  color: #43545c;
  font-size: 11px;
  line-height: 1;
}

.tool-line.line1.with-big-icon {
  position: relative;
  justify-content: center;
  width: 100%;
  height: 39px;
}

.tool-line.active,
.tool-button.active,
.tool-button.active-soft {
  color: #0a705f;
}

.tool-button.active {
  border-color: #b8cbd4;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

.tool-button {
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  box-shadow: none;
  cursor: pointer;
}

.tool-button.tool-line {
  justify-content: flex-start;
  width: 100%;
  max-width: none;
  padding: 1px 3px;
}

.tool-button.tool-col {
  color: #43545c;
}

.tool-button:hover:not(:disabled),
.tool-button:focus-visible {
  border-color: #b8cbd4;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
  outline: none;
}

.tool-button:disabled {
  cursor: not-allowed;
  opacity: 0.44;
}

.tool-button[aria-disabled='true'] {
  color: #7e8a90;
}

.tool-button.danger-soft {
  color: #a73a3f;
}

.tool-button.danger-soft:hover:not(:disabled) {
  border-color: #e0b3b6;
  background: #fff3f2;
}

.icon-text-area {
  display: inline-flex;
  align-items: center;
  min-width: 0;
}

.icon-text-area.has_dropdown {
  padding-right: 2px;
}

.tool-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.tool-item.disabled {
  opacity: 0.62;
}

.tool-label-icon {
  flex: 0 0 auto;
  color: #747d82;
  stroke-width: 2;
}

.tool-single-icon {
  flex: 0 0 auto;
  color: #6d767b;
  stroke-width: 1.9;
}

.tool-single-icon--confirm {
  color: #3c9b55;
  stroke-width: 2.35;
}

.dropdown-link {
  display: inline-grid;
  place-items: center;
  flex: 0 0 auto;
  width: 12px;
  color: #69767d;
}

.line1.with-big-icon .dropdown-link {
  position: absolute;
  right: 1px;
  bottom: 4px;
}

.label,
.text {
  display: inline-block;
  min-width: 0;
  white-space: nowrap;
}

.label {
  max-width: none;
  color: #334a55;
  font-size: 11px;
  text-align: center;
}

.text {
  max-width: none;
  color: currentColor;
}

.custom-style {
  gap: 0;
  padding-right: 5px;
  padding-left: 5px;
}

.custom-style__grid {
  display: grid;
  grid-template-columns: repeat(4, 24px);
  grid-auto-rows: 24px;
  gap: 2px;
  align-content: center;
  justify-content: start;
}

.style-item.tool-button {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  width: 23px;
  height: 23px;
  padding: 0;
}

.custom-style__placeholder {
  width: 23px;
  height: 23px;
  visibility: hidden;
  pointer-events: none;
}

.style-item .dropdown-link {
  width: 8px;
  margin-left: -3px;
}

.workbench-revision-menu--ribbon {
  position: relative;
  width: 100%;
}

.workbench-revision-menu--ribbon .tool-button {
  justify-content: space-between;
  min-width: 100%;
  height: 28px;
  padding: 1px 5px;
  border-radius: 4px;
}

.workbench-revision-menu--ribbon .tool-button .tool-item {
  gap: 4px;
}

.workbench-revision-menu--ribbon .tool-button .text {
  max-width: 72px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.workbench-revision-menu--ribbon .workbench-revision-menu__dropdown {
  top: calc(100% + 4px);
  left: 0;
  z-index: 1250;
  min-width: 146px;
  padding: 4px;
  border-radius: 4px;
  box-shadow: 0 8px 20px rgba(20, 45, 55, 0.16);
}

.workbench-revision-menu--ribbon .workbench-revision-menu__dropdown button {
  min-height: 30px;
  padding: 6px 9px;
  border-radius: 3px;
  font-size: 12px;
}

.workbench-revision-menu__dropdown.workbench-revision-menu__dropdown--track {
  top: calc(100% + 4px);
  left: 4px;
  z-index: 1250;
  min-width: 136px;
  padding: 4px;
  border-radius: 4px;
  box-shadow: 0 8px 20px rgba(20, 45, 55, 0.16);
}

.workbench-revision-menu__dropdown.workbench-revision-menu__dropdown--track button {
  justify-content: space-between;
  min-height: 30px;
  gap: 12px;
  padding: 6px 9px;
  border-radius: 3px;
  font-size: 12px;
}

.workbench-revision-menu__dropdown button.is-selected {
  color: #0070c0;
}

.workbench-revision-menu__check {
  flex: 0 0 auto;
  stroke-width: 2.3;
}

.workbench-ribbon__status {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 22px;
  padding: 2px 10px;
  border-top: 1px solid #e5ebef;
  background: #f9fbfc;
  color: var(--text-muted);
  font-size: 11px;
}

.workbench-ribbon__status span:not([aria-hidden='true']) {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbench-ribbon__status span.workbench-ribbon__modified-time {
  flex: 0 0 auto;
  max-width: min(360px, 44vw);
  color: #c2410c;
  font-weight: 700;
}

.workbench-ribbon__status span:last-child {
  flex: 1 1 auto;
}

.workbench-ribbon__status span[aria-hidden='true'] {
  flex: 0 0 auto;
}

.workbench-page.is-standalone .workbench-sidecar {
  top: var(--workbench-side-panel-top);
  height: calc(100vh - var(--workbench-side-panel-top) - 20px);
  max-height: calc(100vh - var(--workbench-side-panel-top) - 20px);
}

.workbench-page.is-standalone .workbench-sidecar__panel {
  height: calc(100vh - var(--workbench-side-panel-top) - 20px);
  max-height: calc(100vh - var(--workbench-side-panel-top) - 20px);
}

.workbench-page.is-standalone .workbench-sidecar__panel > .preview-panel,
.workbench-page.is-standalone .workbench-sidecar__panel > .split-preview {
  height: calc(100vh - var(--workbench-side-panel-top) - 20px);
}

.workbench-page.is-standalone .segment-editor-side-tools {
  top: var(--workbench-side-panel-top);
  max-height: calc(100vh - var(--workbench-side-panel-top) - 20px);
}

.workbench-toolbar {
  min-height: var(--route-top-panel-min-height, 90px);
  align-content: center;
}

.workbench-toolbar__group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
}

.workbench-toolbar__group > .workbench-action--back {
  align-self: center;
  margin-top: 0;
}

.workbench-toolbar__field {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 1 auto;
  min-width: 0;
  max-width: min(220px, 42vw);
  min-height: 32px;
}

.workbench-toolbar__field--model {
  max-width: min(300px, 58vw);
}

.workbench-toolbar__field .field__label {
  flex: 0 0 auto;
  font-size: 12px;
  line-height: 32px;
  color: var(--text-muted, #64748b);
  white-space: nowrap;
}

.workbench-toolbar__field .field__control {
  flex: 1 1 auto;
  width: auto;
  min-width: 120px;
  min-height: 32px;
  height: 32px;
  padding: 4px 8px;
  font-size: 12px;
  border-radius: 6px;
}

.workbench-toolbar__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  align-self: center;
  gap: 6px;
  margin-left: auto;
}

.workbench-toolbar__icon-btn {
  min-width: 34px;
  min-height: 32px;
  padding: 4px 8px;
  font-weight: 600;
  box-shadow: 0 2px 6px rgba(37, 61, 70, 0.08);
}

.workbench-action--back.workbench-toolbar__icon-btn {
  min-width: 46px;
  min-height: 32px;
  padding-inline: 12px;
}

.workbench-toolbar__status {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 6px;
  max-width: 100%;
  padding: 2px 0 0;
  border: none;
  background: transparent;
  color: var(--text-muted, #64748b);
  font-size: 11px;
  line-height: 1.35;
}

.workbench-toolbar__status-sep {
  opacity: 0.45;
  user-select: none;
}

.workbench-toolbar__status-llm {
  flex: 1 1 160px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbench-toolbar__status-sync {
  flex: 0 1 auto;
  white-space: nowrap;
}

.add-term-panel,
.save-to-tm-dialog {
  display: grid;
  gap: 12px;
}

.add-term-side-panel__header {
  align-items: center;
}

.add-term-panel {
  gap: 10px;
}

.add-term-panel__textarea {
  min-height: 72px;
  resize: vertical;
}

.add-term-panel__base {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 6px 0;
  color: var(--text-secondary);
  font-size: 13px;
}

.add-term-panel__base strong {
  min-width: 0;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.add-term-panel__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

.save-to-tm-dialog__scope {
  margin: 0;
  padding: 10px 12px;
  border: 1px solid var(--border-color, #dbe3ea);
  border-radius: 10px;
  display: grid;
  gap: 8px;
}

.save-to-tm-dialog__scope-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.save-to-tm-dialog__stats {
  display: grid;
  gap: 4px;
  color: var(--text-muted, #64748b);
  font-size: 12px;
}

.save-to-tm-dialog__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.term-qa-dialog {
  display: grid;
  gap: 12px;
}

.term-qa-dialog__summary,
.term-qa-dialog__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.term-qa-dialog__summary {
  color: var(--text-muted, #64748b);
  font-size: 12px;
}

.term-qa-stat {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  min-height: 26px;
  padding: 2px 8px;
  border: 1px solid #d7e7e3;
  border-radius: 6px;
  background: #f3faf8;
  white-space: nowrap;
}

.term-qa-stat.is-muted {
  border-color: var(--border-color, #dbe3ea);
  background: var(--surface-muted, #f8fafc);
}

.term-qa-stat__value {
  font-size: 13px;
  font-weight: 700;
  font-style: normal;
  color: #b4530f;
}

.term-qa-stat.is-muted .term-qa-stat__value {
  color: #2f4a53;
}

.term-qa-stat__label {
  font-size: 11px;
  color: var(--text-muted, #64748b);
}

.term-qa-dialog__meta {
  flex: 1 1 220px;
  min-width: 0;
  color: #8694a0;
  font-size: 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.term-qa-dialog__actions {
  justify-content: flex-end;
}

.term-qa-dialog__action-button {
  min-height: 30px;
  padding: 5px 9px;
  gap: 4px;
  font-size: 12px;
  white-space: nowrap;
}

.term-qa-dialog__warnings {
  display: grid;
  gap: 4px;
  margin-bottom: 8px;
  color: #9a5b12;
}

.qa-safe-review {
  display: grid;
  gap: 18px;
  max-height: min(68vh, 720px);
  overflow: auto;
}

.qa-safe-review__section {
  display: grid;
  gap: 10px;
}

.qa-safe-review__section-header,
.qa-safe-review__candidate-select,
.qa-safe-review__manual-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.qa-safe-review__section-header p,
.qa-safe-review__manual-item p,
.qa-safe-review__candidate p {
  margin: 0;
}

.qa-safe-review__candidate {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border-color, #dbe3ea);
  border-radius: 8px;
  background: #ffffff;
}

.qa-safe-review__candidate-select {
  justify-content: flex-start;
  color: #233941;
  font-weight: 700;
}

.qa-safe-review__rules {
  color: #637780;
  font-size: 12px;
  font-weight: 500;
}

.qa-safe-review__source,
.qa-safe-review__diff > div {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.qa-safe-review__source > span,
.qa-safe-review__diff span {
  color: #637780;
  font-size: 11px;
  font-weight: 700;
}

.qa-safe-review__source p,
.qa-safe-review__diff p {
  padding: 8px 10px;
  border-radius: 6px;
  background: #f6f8fa;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.qa-safe-review__diff {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.qa-safe-review__diff .is-suggested p {
  background: #edf8f1;
  box-shadow: inset 3px 0 0 #2f9e60;
}

.qa-safe-review__reason {
  color: #52666f;
  font-size: 12px;
}

.qa-safe-review__html-diff {
  display: grid;
  gap: 5px;
  padding: 8px 10px;
  border: 1px solid #e7c66a;
  border-radius: 6px;
  background: #fffaf0;
}

.qa-safe-review__html-diff > span {
  color: #8a5a00;
  font-size: 11px;
  font-weight: 700;
}

.qa-safe-review__html-diff code {
  display: block;
  padding: 6px 8px;
  border-radius: 4px;
  background: #f3f4f6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.qa-safe-review__html-diff code.is-suggested {
  background: #edf8f1;
}

.qa-safe-review__apply-error {
  color: #b42318;
  font-size: 12px;
  font-weight: 600;
}

.qa-safe-review__manual-list {
  display: grid;
  gap: 8px;
}

.qa-safe-review__manual-item {
  padding: 10px 12px;
  border: 1px solid #ead8b4;
  border-radius: 8px;
  background: #fffaf0;
}

.qa-safe-review__manual-item > div {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.qa-safe-review__manual-suggestion {
  color: #637780;
  white-space: pre-wrap;
}

@media (max-width: 720px) {
  .qa-safe-review__diff {
    grid-template-columns: 1fr;
  }
}

.term-qa-dialog__table-wrap {
  overflow: auto;
  border: 1px solid var(--border-color, #dbe3ea);
  border-radius: 6px;
}

.term-qa-dialog__pager {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 6px 10px;
  border-top: 1px solid var(--border-color, #dbe3ea);
  background: var(--surface-muted, #f8fafc);
  color: var(--text-muted, #64748b);
  font-size: 12px;
}

.term-qa-dialog__pager-range,
.term-qa-dialog__pager-page {
  white-space: nowrap;
}

.term-qa-dialog__pager-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}

.term-qa-dialog__pager-button {
  width: 28px;
  min-width: 28px;
  min-height: 28px;
  padding: 0;
  font-size: 12px;
}

.term-qa-dialog__pager-page {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 54px;
  height: 28px;
  padding: 0 8px;
  border: 1px solid var(--border-color, #dbe3ea);
  border-radius: 6px;
  background: #ffffff;
  color: #40515a;
  font-weight: 600;
}

.term-qa-dialog__table {
  width: 100%;
  min-width: 820px;
  border-collapse: collapse;
  font-size: 12px;
  table-layout: fixed;
}

.term-qa-dialog__table th,
.term-qa-dialog__table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--border-color, #dbe3ea);
  text-align: left;
  vertical-align: middle;
}

.term-qa-dialog__table th {
  position: sticky;
  top: 0;
  z-index: 1;
  color: var(--text-muted, #64748b);
  background: var(--surface-muted, #f8fafc);
  font-weight: 600;
}

.term-qa-dialog__col-select {
  width: 40px;
  text-align: center;
}

.term-qa-dialog__col-segment {
  width: 88px;
}

.term-qa-dialog__col-file {
  width: 160px;
}

.term-qa-dialog__col-type {
  width: 108px;
}

.term-qa-dialog__col-target {
  width: 28%;
}

.term-qa-dialog__col-action {
  width: 62px;
  text-align: center;
}

.term-qa-dialog__table td:last-child {
  text-align: center;
}

.term-qa-dialog__cell-text {
  max-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.term-qa-dialog__cell-text.is-empty {
  color: #9aa7af;
  font-style: italic;
}

.term-qa-dialog__issue-cell {
  min-width: 0;
}

.term-qa-dialog__issue-title,
.term-qa-dialog__issue-suggestion {
  display: block;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.term-qa-dialog__issue-title {
  color: #233941;
  font-weight: 600;
}

.term-qa-dialog__issue-suggestion {
  margin-top: 3px;
  color: #637780;
  font-size: 11px;
}

.term-qa-dialog__table tr:last-child td {
  border-bottom: 0;
}

.term-qa-dialog__row {
  cursor: pointer;
}

.term-qa-dialog__row:hover,
.term-qa-dialog__row:focus-visible,
.term-qa-dialog__row.is-locating,
.term-qa-dialog__row.is-current {
  background: #e4f3ff;
  outline: none;
  box-shadow: inset 3px 0 0 #2a7fb8;
}

.term-qa-dialog__row.is-ignored {
  color: #73828a;
  background: #f8faf9;
}

.term-qa-dialog__segment {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #195d6a;
  font-weight: 700;
}

.term-qa-dialog__inline-action {
  min-height: 26px;
  padding: 3px 8px;
  font-size: 12px;
}

.term-qa-dialog__inline-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.term-qa-dialog__filter-select {
  min-height: 28px;
  padding: 3px 8px;
  font-size: 12px;
  border: 1px solid #c5d6de;
  border-radius: 6px;
  background: #fff;
  color: #2b3a40;
  cursor: pointer;
}

.term-qa-dialog__filter-select:focus-visible {
  outline: 2px solid rgba(0, 112, 192, 0.28);
  outline-offset: -1px;
  border-color: #0070c0;
}

.term-qa-dialog__toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #5a737b;
  cursor: pointer;
  user-select: none;
}

.term-qa-dialog__toggle input {
  margin: 0;
  accent-color: #0d7a68;
}

.term-qa-dialog__toggle.is-disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.term-qa-dialog__batch-ignore-toggle {
  white-space: nowrap;
}

.number-check__col-reason {
  width: 34%;
}

.number-check__col-target {
  width: 34%;
}

.number-check__col-status {
  width: 104px;
}

.number-check__col-action {
  width: 124px;
}

.number-check__table {
  border-collapse: collapse;
  width: 100%;
  table-layout: fixed;
}

.number-check__table thead th,
.number-check__table tbody td {
  border: 1px solid #dce5ea !important;
  padding: 8px 10px;
}

.number-check__table thead th {
  background: #f3f7f9;
}

.number-check__table .term-qa-dialog__col-select {
  width: 40px;
}

.number-check__table .term-qa-dialog__col-segment {
  width: 64px;
}

.number-check__table .term-qa-dialog__col-file {
  width: 140px;
}

.number-check__cell {
  white-space: normal;
  word-break: break-word;
  overflow-wrap: anywhere;
  vertical-align: top;
  max-width: none;
  overflow: visible;
  text-overflow: clip;
}

.number-check__reason {
  font-weight: 500;
  line-height: 1.5;
}

.number-check__nums {
  margin-top: 3px;
  color: #5a737b;
  font-size: 11px;
  line-height: 1.4;
}

.number-check__fix {
  line-height: 1.5;
}

.number-check__ai-reason {
  margin-top: 3px;
  color: #8a6d00;
  font-size: 11px;
  line-height: 1.4;
}

.number-check__actions {
  gap: 6px;
  flex-wrap: nowrap;
}

.number-check__action {
  min-height: 32px;
  padding: 6px 14px;
  font-size: 13px;
}

.number-check__no-fix {
  color: #9aaab1;
}

.number-check__progress {
  display: grid;
  gap: 8px;
  padding: 16px 4px;
}

.number-check__progress-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  color: #2b3a40;
}

.number-check__progress-pct {
  font-weight: 600;
  color: #0070c0;
}

.number-check__progress-track {
  height: 8px;
  border-radius: 999px;
  background: #e6eef2;
  overflow: hidden;
}

.number-check__progress-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #2e8be6, #0070c0);
  transition: width 0.25s ease;
}

.number-check__status {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
}

.number-check__status-tag {
  display: inline-block;
  padding: 1px 7px;
  border-radius: 10px;
  font-size: 11px;
  line-height: 1.6;
  white-space: nowrap;
}

.number-check__status-tag--ok {
  background: #e6f4ea;
  color: #2e7d4f;
}

.number-check__status-tag--warn {
  background: #fdecec;
  color: #c0392b;
}

.number-check__status-tag--done {
  background: #e8f0fe;
  color: #1a5fb4;
}

.number-check__status-tag--muted {
  background: #eef2f4;
  color: #6b7a82;
}

.number-check__settings {
  position: relative;
}

.number-check__settings-dialog {
  display: grid;
  gap: 16px;
}

.number-check__settings-group {
  display: grid;
  gap: 6px;
}

.number-check__settings-label {
  font-size: 13px;
  font-weight: 600;
  color: #2b3a40;
}

.number-check__settings-option {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #40515a;
  cursor: pointer;
}

.number-check__table .term-qa-dialog__issue-title,
.number-check__table .term-qa-dialog__issue-suggestion,
.number-check__table .term-qa-dialog__cell-text {
  white-space: normal;
  overflow: visible;
  text-overflow: clip;
  word-break: break-word;
  display: block;
}

.number-check__table td {
  vertical-align: top;
}

.number-check__diff {
  background: #fff3cd;
  color: #8a6d00;
  border-radius: 3px;
  padding: 0 2px;
}

.number-check__count {
  padding: 8px 4px;
  font-size: 12px;
  color: #5a737b;
  text-align: center;
}

.number-check__count-hint {
  color: #9aaab1;
}

.quality-qa-adjust-dialog {
  display: grid;
  gap: 14px;
}

.quality-qa-adjust-dialog__loading {
  min-height: 180px;
}

.quality-qa-adjust-dialog__summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid var(--border-color, #dbe3ea);
  border-radius: 8px;
  background: var(--surface-muted, #f8fafc);
}

.quality-qa-adjust-dialog__summary span {
  color: var(--text-muted, #64748b);
  font-size: 13px;
}

.quality-qa-adjust-dialog__summary strong.is-ok {
  color: #227f58;
}

.quality-qa-adjust-dialog__summary strong.is-warn {
  color: #b54708;
}

.quality-qa-adjust-dialog__quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.quality-qa-adjust-dialog__quick-actions .button {
  min-height: 30px;
  padding: 5px 10px;
  font-size: 12px;
}

.quality-qa-adjust-dialog__options {
  display: grid;
  gap: 8px;
  max-height: min(360px, 48vh);
  overflow: auto;
  padding-right: 2px;
}

.quality-qa-adjust-dialog__option {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 38px;
  padding: 8px 10px;
  border: 1px solid var(--border-color, #dbe3ea);
  border-radius: 8px;
  background: #ffffff;
}

.quality-qa-adjust-dialog__option:hover {
  background: #f3faf8;
}

.quality-qa-adjust-dialog__option input {
  flex: 0 0 auto;
  width: 15px;
  height: 15px;
  margin: 0;
  accent-color: #0d7a68;
}

.quality-qa-adjust-dialog__option-main {
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  gap: 10px;
  min-width: 0;
  cursor: pointer;
}

.quality-qa-adjust-dialog__option-label {
  flex: 1 1 auto;
  min-width: 0;
  color: var(--text-primary, #1f2f36);
  font-size: 13px;
  line-height: 1.35;
}

.quality-qa-adjust-dialog__case-switch {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--text-secondary, #52646d);
  font-size: 12px;
  cursor: pointer;
}

.quality-qa-adjust-dialog__case-switch:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.quality-qa-adjust-dialog__case-switch-track {
  position: relative;
  width: 28px;
  height: 16px;
  border-radius: 999px;
  background: #b8c5ca;
  transition: background 0.18s ease;
}

.quality-qa-adjust-dialog__case-switch.is-active .quality-qa-adjust-dialog__case-switch-track {
  background: #0d7a68;
}

.quality-qa-adjust-dialog__case-switch-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 1px 2px rgb(0 0 0 / 24%);
  transition: transform 0.18s ease;
}

.quality-qa-adjust-dialog__case-switch.is-active .quality-qa-adjust-dialog__case-switch-thumb {
  transform: translateX(12px);
}

.workbench-toolbar__progress {
  gap: 4px;
}

.workbench-toolbar__progress .progress-bar__track {
  height: 6px;
}

.workbench-toolbar__progress .progress-bar__text {
  font-size: 11px;
}

.workbench-toolbar__progress .hint-text {
  font-size: 11px;
  line-height: 1.3;
}

.workbench-toolbar .workbench-action:not(.workbench-toolbar__icon-btn) {
  min-height: 32px;
  padding: 5px 10px;
  font-size: 12px;
  gap: 4px;
}

.workbench-toolbar .workbench-action.is-active {
  border-color: #69ad9d;
  background: linear-gradient(180deg, #e2f2ee, #cbe6df);
  color: #0b6658;
  box-shadow: 0 5px 14px rgba(13, 122, 104, 0.16);
}

.workbench-guidelines-panel {
  position: relative;
  padding: 10px 14px;
  display: grid;
  gap: 8px;
  overflow: hidden;
  transform-origin: top center;
}

.workbench-guidelines-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.workbench-guidelines-panel__title {
  font-weight: 600;
  font-size: 13px;
}

.workbench-guidelines-panel__actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.workbench-guidelines-panel__close,
.workbench-search-panel__close {
  min-width: 34px;
  padding-inline: 9px;
}

.workbench-search-panel__close {
  min-width: 64px;
}

.workbench-guidelines-panel__file {
  display: none;
}

.workbench-guidelines-panel__editor {
  resize: vertical;
  min-height: 60px;
  max-height: 200px;
  font-size: 12px;
  line-height: 1.5;
}

.workbench-action {
  --action-bg: linear-gradient(180deg, #f4f7f8, #e8eef1);
  --action-border: #ccd9de;
  --action-color: #2d4651;
  --action-shadow: rgba(37, 61, 70, 0.08);
  --action-hover-shadow: rgba(37, 61, 70, 0.12);

  border-color: var(--action-border);
  background: var(--action-bg);
  color: var(--action-color);
  font-weight: 600;
  box-shadow: 0 3px 8px var(--action-shadow);
  transition:
    border-color 160ms ease,
    background 160ms ease,
    color 160ms ease,
    box-shadow 160ms ease,
    transform 160ms ease;
}

.workbench-action:not(:disabled):hover {
  border-color: color-mix(in srgb, var(--action-border) 82%, #17313b);
  box-shadow: 0 4px 12px var(--action-hover-shadow);
  transform: translateY(-1px);
}

.workbench-action:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--action-border) 36%, transparent);
  outline-offset: 2px;
}

.workbench-action--save,
.workbench-action--ai {
  --action-bg: linear-gradient(180deg, #2f9786, #0d7a68);
  --action-border: #0d7a68;
  --action-color: #ffffff;
  --action-shadow: rgba(13, 122, 104, 0.2);
  --action-hover-shadow: rgba(13, 122, 104, 0.28);
}

.workbench-action--export {
  --action-bg: linear-gradient(180deg, #3f85c6, #2268a8);
  --action-border: #2268a8;
  --action-color: #ffffff;
  --action-shadow: rgba(34, 104, 168, 0.18);
  --action-hover-shadow: rgba(34, 104, 168, 0.26);
}

.workbench-action--review {
  --action-bg: linear-gradient(180deg, #ffe8a8, #f4ce72);
  --action-border: #dfb653;
  --action-color: #68430c;
  --action-shadow: rgba(154, 102, 13, 0.12);
  --action-hover-shadow: rgba(154, 102, 13, 0.2);
}

.workbench-action--issue {
  --action-bg: linear-gradient(180deg, #fff5df, #f4ddb2);
  --action-border: #d9b86f;
  --action-color: #6d4a12;
  --action-shadow: rgba(148, 103, 20, 0.1);
  --action-hover-shadow: rgba(148, 103, 20, 0.18);
}

.workbench-action--stop {
  --action-bg: linear-gradient(180deg, #d75f63, #b83c41);
  --action-border: #ad363a;
  --action-color: #ffffff;
  --action-shadow: rgba(184, 60, 65, 0.2);
  --action-hover-shadow: rgba(184, 60, 65, 0.28);
}

.workbench-action--help,
.workbench-action--settings {
  --action-bg: linear-gradient(180deg, #eef1fb, #dde5f7);
  --action-border: #c8d4ee;
  --action-color: #33486f;
  --action-shadow: rgba(51, 72, 111, 0.1);
  --action-hover-shadow: rgba(51, 72, 111, 0.16);
}

.workbench-action--import-tm,
.workbench-action--load {
  --action-bg: linear-gradient(180deg, #e4f2fb, #cfe6f5);
  --action-border: #afd1e7;
  --action-color: #24506f;
  --action-shadow: rgba(36, 80, 111, 0.1);
  --action-hover-shadow: rgba(36, 80, 111, 0.16);
}

.workbench-action--import-term {
  --action-bg: linear-gradient(180deg, #e6f4ef, #cfe9e0);
  --action-border: #abd7c7;
  --action-color: #145c4f;
  --action-shadow: rgba(20, 92, 79, 0.1);
  --action-hover-shadow: rgba(20, 92, 79, 0.16);
}

.workbench-action--search,
.workbench-action--back {
  --action-bg: linear-gradient(180deg, #f3f7f8, #e7eef1);
  --action-border: #cbd9df;
  --action-color: #2d4651;
  --action-shadow: rgba(45, 70, 81, 0.08);
  --action-hover-shadow: rgba(45, 70, 81, 0.14);
}

.workbench-action--review .workbench-revision-menu__badge {
  background: rgba(255, 255, 255, 0.54);
  color: #5d3d0c;
  box-shadow: inset 0 0 0 1px rgba(122, 80, 12, 0.12);
}

.workbench-load-all {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 10px;
  margin-top: 0;
  flex-wrap: wrap;
}

.workbench-load-all .hint-text {
  white-space: nowrap;
}

.workbench-search-panel {
  flex: 0 0 auto;
  margin-bottom: 4px;
  padding: 4px 8px;
  border: 1px solid #d4dee5;
  border-radius: 2px;
  background: #f5f8fa;
  overflow: hidden;
  transform-origin: top center;
}

.workbench-search-panel__form--compact {
  display: grid;
  gap: 4px;
}

.workbench-search-panel__line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.workbench-search-panel__line--replace {
  padding-left: 231px;
}

.workbench-search-panel__line--advanced {
  padding-left: 0;
}

.workbench-search-panel__field {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: 0 1 auto;
  min-width: 0;
  margin: 0;
}

.workbench-search-panel__field > span:not(.workbench-search-panel__input-wrap) {
  flex: 0 0 auto;
  color: #2f3d45;
  font-size: 13px;
  line-height: 1;
  white-space: nowrap;
}

.workbench-search-panel__input-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex: 0 0 auto;
}

.workbench-search-panel__field .field__control {
  width: 180px;
  min-height: 24px;
  padding: 2px 8px;
  border-color: #c7d2da;
  border-radius: 3px;
  background: #fff;
  font-size: 13px;
  box-shadow: inset 0 1px 2px rgba(17, 34, 51, 0.04);
}

.workbench-search-panel__field .field__control.has-clear-action {
  padding-right: 28px;
}

.workbench-search-panel__input-clear {
  position: absolute;
  right: 5px;
  top: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: #657580;
  cursor: pointer;
  transform: translateY(-50%);
}

.workbench-search-panel__input-clear:hover,
.workbench-search-panel__input-clear:focus-visible {
  background: #e8eef2;
  color: #26343d;
  outline: none;
}

.workbench-search-panel__field--replace .field__control {
  width: 180px;
}

.workbench-search-panel__toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 24px;
  margin: 0 4px 0 2px;
  color: #485861;
  font-size: 13px;
  white-space: nowrap;
}

.workbench-search-panel__toggle input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #0d7a68;
}

.workbench-search-panel__advanced-toggle {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 24px !important;
  padding: 2px 8px !important;
  border: 1px solid #c7d2da;
  border-radius: 3px;
  background: #fff;
  color: #485861;
  font-size: 13px !important;
  box-shadow: none !important;
}

.workbench-search-panel__advanced-toggle.is-active {
  border-color: #82b7ab;
  background: #e9f5f2;
  color: #0c6b5b;
}

.workbench-search-panel__advanced-toggle.has-value:not(.is-active) {
  border-color: #e2a272;
}

.workbench-search-panel__advanced-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #d9480f;
}

.workbench-search-panel__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.workbench-search-panel .button,
.segment-editor-toolbar__filter-select,
.segment-editor-toolbar__search {
  min-height: 34px;
  padding: 7px 10px;
  font-size: 13px;
  box-shadow: none;
}

.workbench-search-panel__nav {
  min-width: 26px;
  min-height: 28px !important;
  padding: 0 6px !important;
  border-color: #c7d2da;
  border-radius: 3px;
  background: #fff;
}

.workbench-search-panel__replace-button {
  min-height: 29px !important;
  padding: 5px 10px !important;
  border: 1px solid #c7d2da;
  border-radius: 3px;
  background: linear-gradient(180deg, #fff, #edf2f5);
  color: #2d4651;
  font-size: 13px !important;
  box-shadow: none;
}

.workbench-search-panel__replace-button:hover:not(:disabled) {
  border-color: #9fb2bd;
  background: #fff;
}

.workbench-search-panel__replace-button:disabled {
  cursor: not-allowed;
  opacity: 0.52;
}

.merge-proofreading-tasks { padding: 12px 16px; border-bottom: 1px solid var(--border-color, #e5e7eb); max-height: 240px; overflow: auto; }
.merge-proofreading-tasks section { margin-top: 10px; }
.merge-proofreading-tasks ul { margin: 6px 0; }
.workflow-transition-dialog {
  display: grid;
  gap: 14px;
}

.workflow-transition-grid {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr)) auto;
  align-items: end;
  gap: 12px;
}

.workflow-transition-check {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 38px;
  color: var(--text-secondary);
  font-size: 13px;
}

.workflow-source-statuses {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  min-height: 38px;
  padding: 7px 8px;
  border: 1px solid var(--line-soft);
  border-radius: 6px;
  background: var(--surface-panel);
}

.workflow-source-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  color: var(--text-secondary);
  font-size: 13px;
}

.workflow-transition-count {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
}

.workbench-search-panel__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 32px;
  min-height: 20px;
  padding: 0 5px;
  border-radius: 999px;
  background: rgba(13, 122, 104, 0.14);
  color: #0b6b5b;
  font-size: 11px;
}

.workbench-search-panel__badge.is-hidden {
  visibility: hidden;
}

.workbench-search-panel__meta {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 20px;
  margin-top: 2px;
}

.workbench-search-panel__actions .is-layout-placeholder {
  pointer-events: none;
  visibility: hidden;
}

.segment-editor-toolbar {
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  flex-wrap: wrap;
}

.panel--editor,
.segment-editor-shell,
.segment-editor-results,
.segment-editor-list-stage {
  min-width: 0;
  overflow-anchor: none;
  position: relative;
}

.workbench-workflow-readonly-notice {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-bottom: 1px solid #ead8a4;
  background: #fff8e6;
  color: #75520b;
  font-size: 12px;
  line-height: 1.5;
}

.workbench-workflow-readonly-notice svg {
  flex: 0 0 auto;
}

.segment-editor-list-loading {
  position: absolute;
  inset: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: var(--ink-500);
  font-size: 13px;
  background: rgba(255, 255, 255, 0.62);
  backdrop-filter: blur(1px);
  pointer-events: all;
}

.panel--editor {
  position: relative;
}

.segment-editor-shell {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: stretch;
  gap: 8px;
  container-type: inline-size;
  container-name: segment-editor-shell;
}

.segment-editor-shell.has-bottom-drawer {
  gap: 0;
}

.segment-editor-results {
  --segment-editor-grid-template: 72px minmax(0, 1fr) minmax(0, 1fr) 76px 76px;
  --segment-editor-scrollbar-gutter: 10px;
  --virtual-list-inline-end-gap: 4px;
  order: 1;
  display: grid;
  grid-template-rows: auto minmax(390px, var(--workbench-editor-stage-height));
  min-height: 0;
}

.workbench-page.has-proofreading-baseline .segment-editor-results {
  --segment-editor-grid-template: 64px minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr) minmax(210px, 0.78fr);
}

.workbench-page.has-workflow-proofreading .segment-editor-results {
  --segment-editor-grid-template: 64px minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr) 76px 76px;
}

.workbench-page.has-proofreading-baseline.is-alignment-workbench .segment-editor-results {
  --segment-editor-grid-template: 64px minmax(0, 1fr) minmax(0, 1fr);
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-translation-only) {
  background: #fff9e9;
  box-shadow: inset 4px 0 0 #d79000;
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-translation-only .segment-row__meta) {
  background: #ffedb7;
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-translation-only .segment-row__cell--source),
.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-translation-only .segment-row__cell--target) {
  background: #fff7df;
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-missing-translation) {
  background: #fff2f2;
  box-shadow: inset 4px 0 0 #c44747;
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-missing-translation .segment-row__meta) {
  background: #ffd6d6;
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-missing-translation .segment-row__cell--source),
.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-alignment-missing-translation .segment-row__cell--target) {
  background: #ffeded;
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-active.is-alignment-translation-only) {
  box-shadow: inset 4px 0 0 #d79000, inset 0 0 0 2px rgba(184, 120, 0, 0.36);
}

.workbench-page.is-stable-grid.is-alignment-workbench :deep(.segment-row.is-active.is-alignment-missing-translation) {
  box-shadow: inset 4px 0 0 #c44747, inset 0 0 0 2px rgba(196, 71, 71, 0.38);
}

.segment-editor-results.has-workflow-readonly-notice {
  grid-template-rows: auto auto minmax(390px, var(--workbench-editor-stage-height));
}

.workbench-layout {
  grid-template-columns: minmax(0, 1fr) var(--workbench-side-tools-width);
}

.workbench-layout.has-active-tool {
  grid-template-columns: minmax(0, 1fr) auto auto var(--workbench-side-tools-width);
}

.segment-editor-side-tools {
  grid-column: 2;
  grid-row: 1;
  position: sticky;
  top: 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  width: var(--workbench-side-tools-width);
  max-height: calc(100vh - 140px);
  overflow-y: auto;
  padding: 4px;
  border-left: 1px solid #d9e4e8;
  background: #f8fbfb;
  scrollbar-width: thin;
  scrollbar-color: #adc7ca transparent;
}

.segment-editor-side-tools::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.workbench-layout.has-active-tool .segment-editor-side-tools {
  grid-column: 4;
}

.segment-editor-footer {
  position: relative;
  z-index: 2;
  order: 3;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 36px;
  min-width: 0;
  padding: 3px 6px;
  border: 1px solid #cfd8df;
  background: #f4f7f9;
}

.segment-editor-footer__main {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1 1 680px;
  min-width: 0;
}

.segment-editor-footer__progress {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  width: min(290px, 38vw);
  min-width: 220px;
}

.segment-editor-footer__progress-label {
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
}

.segment-editor-shell.has-bottom-drawer .segment-editor-footer {
  border-top: 0;
  background: #edf3f6;
}

.segment-editor-footer :deep(.pagination) {
  flex: 1 1 auto;
  min-width: 0;
  padding: 0;
  gap: 5px;
  font-size: 12px;
}

.segment-editor-footer :deep(.pagination__info) {
  font-size: 12px;
}

.segment-editor-footer :deep(.pagination__btn),
.segment-editor-footer :deep(.pagination__ellipsis),
.segment-editor-footer :deep(.pagination__jump-input),
.segment-editor-footer :deep(.pagination__size-select) {
  height: 28px;
  min-height: 28px;
  font-size: 12px;
}

.segment-editor-footer :deep(.pagination__btn),
.segment-editor-footer :deep(.pagination__ellipsis) {
  min-width: 28px;
  padding: 0 6px;
}

.segment-editor-footer :deep(.pagination__jump) {
  gap: 4px;
  margin-left: 4px;
}

.segment-editor-footer :deep(.pagination__jump-input) {
  width: 44px;
  padding: 0 5px;
}

.segment-editor-footer :deep(.pagination__size-select) {
  padding: 0 6px;
}

.segment-editor-side-tool {
  display: inline-flex;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  gap: 0;
  width: 38px;
  min-height: 38px;
  height: 38px;
  padding: 0;
  border: 1px solid #bfd5d8;
  border-radius: 6px;
  background: linear-gradient(180deg, #ffffff, #edf8f6);
  color: #21515b;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.28;
  letter-spacing: 0;
  text-align: center;
  box-shadow: 0 1px 2px rgba(22, 54, 64, 0.06);
}

.segment-editor-side-tool svg {
  flex: 0 0 auto;
  color: #2d6f7c;
  stroke-width: 1.9;
}

.segment-editor-side-tool span {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  clip-path: inset(50%);
  white-space: nowrap;
}

.segment-editor-side-tool:hover,
.segment-editor-side-tool:focus-visible {
  border-color: #80b6bd;
  background: #fff;
  outline: none;
}

.segment-editor-side-tool.is-active {
  border-color: #40a391;
  background: linear-gradient(180deg, #e9f8f4, #d7eee8);
  color: #0b6658;
  box-shadow: inset 0 0 0 1px rgba(13, 122, 104, 0.12);
}

.segment-editor-side-tool.is-active svg {
  color: #0b6658;
}

.segment-editor-side-tool--search svg {
  color: #0d7bdc;
}

.segment-editor-side-tool--filter svg {
  color: #7a55b8;
}

.segment-screening-panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 0;
  height: 100%;
  padding: 12px 14px 14px;
  overflow-y: auto;
  background: #fbfcfd;
  color: #233943;
}

.segment-screening-popover {
  position: absolute;
  top: 46px;
  right: 12px;
  z-index: 1800;
  width: min(378px, calc(100vw - 32px));
  max-height: min(640px, calc(100vh - 160px));
  height: auto;
  border: 1px solid #d7e1e7;
  border-radius: 8px;
  box-shadow: 0 18px 42px rgba(20, 45, 55, 0.18);
}

.segment-screening-popover-enter-active,
.segment-screening-popover-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
}

.segment-screening-popover-enter-from,
.segment-screening-popover-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

.segment-screening-panel__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 32px;
}

.segment-screening-panel__title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.segment-screening-panel__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: #e6f2ef;
  color: #0b6658;
  font-size: 11px;
  font-weight: 700;
}

.segment-screening-panel__header-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}

.segment-screening-panel__clear {
  border: 0;
  background: transparent;
  color: #0070c9;
  font-size: 13px;
  cursor: pointer;
}

.segment-screening-panel__clear:disabled {
  color: #98a6ad;
  cursor: not-allowed;
}

.segment-screening-panel__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border: 1px solid #d2dee4;
  border-radius: 4px;
  background: #fff;
  color: #4a626d;
  cursor: pointer;
}

.segment-screening-panel__close:hover {
  border-color: #b8cbd4;
  background: #f4f8fa;
  color: #1f333c;
}

.segment-screening-panel__range {
  display: grid;
  gap: 6px;
}

.segment-screening-panel__field,
.segment-screening-panel__goto {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.segment-screening-panel__field {
  flex: 1 1 auto;
}

.segment-screening-panel__field > span {
  flex: 0 0 66px;
  color: #445a64;
  font-size: 13px;
  white-space: nowrap;
}

.segment-screening-panel__field .field__control {
  min-width: 0;
  height: 29px;
  padding: 4px 8px;
  border-color: #c7d3da;
  border-radius: 4px;
  background-color: #fff;
  font-size: 13px;
  box-shadow: none;
}

.segment-screening-panel__goto .button {
  flex: 0 0 auto;
  min-height: 29px;
  padding: 4px 12px;
  border-radius: 4px;
  font-size: 13px;
  box-shadow: none;
}

.segment-screening-panel__group {
  display: grid;
  gap: 5px;
  padding-top: 3px;
  border-top: 1px solid #eef2f4;
}

.segment-screening-panel__group-title {
  display: flex;
  align-items: center;
  gap: 4px;
  width: 100%;
  min-height: 24px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #384f59;
  font-size: 13px;
  font-weight: 600;
  text-align: left;
}

.segment-screening-panel__group-title span {
  flex: 1 1 auto;
}

.segment-screening-panel__checks {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 12px;
}

.segment-screening-panel__check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  min-height: 19px;
  color: #2e4650;
  font-size: 13px;
  line-height: 1.2;
}

.segment-screening-panel__check input {
  flex: 0 0 auto;
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #0d7a68;
}

.segment-screening-panel__check span {
  min-width: 0;
  overflow-wrap: anywhere;
}

.segment-screening-panel__check.is-disabled {
  color: #8a98a1;
}

.segment-screening-panel__check.is-disabled input {
  accent-color: #c7d0d5;
}

.resource-search-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
  height: 100%;
  padding: 18px;
  overflow: hidden;
  background: linear-gradient(180deg, #ffffff 0%, #f7fbfb 100%);
  container-type: inline-size;
  container-name: resource-search-panel;
}

.resource-search-panel__header {
  display: flex;
  flex: 0 0 auto;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.resource-search-panel__bar {
  position: relative;
  z-index: 2;
  display: grid;
  grid-template-columns: 118px minmax(0, 1fr) 44px;
  flex: 0 0 auto;
  align-items: center;
  min-height: 36px;
  overflow: hidden;
  border: 1px solid #c9d7dd;
  border-radius: 6px;
  background: #fff;
}

.resource-search-panel__select,
.resource-search-panel__input {
  min-width: 0;
  height: 34px;
  border: 0;
  background: transparent;
  color: #233943;
  font-size: 13px;
  line-height: 1.2;
  outline: none;
}

.resource-search-panel__select {
  padding: 0 8px;
  border-right: 1px solid #dbe5ea;
}

.resource-search-panel__input {
  padding: 0 10px;
  border-right: 1px solid #dbe5ea;
}

.resource-search-panel__button {
  width: 44px;
  height: 34px;
  min-height: 34px;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: #fff;
  color: #1f6fbc;
}

.resource-search-panel__button:hover,
.resource-search-panel__button:focus-visible {
  background: #eef6ff;
}

.resource-search-panel__message {
  flex: 0 0 auto;
  min-height: 20px;
  color: #647780;
  font-size: 12px;
  line-height: 1.5;
}

.resource-search-panel__table-wrap {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid #d6e1e5;
  border-radius: 6px;
  background: #fff;
  scrollbar-gutter: stable;
  scrollbar-width: thin;
  scrollbar-color: #9fb8bd transparent;
}

.resource-search-panel__table-wrap::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

.resource-search-panel__table-wrap::-webkit-scrollbar-track {
  background: transparent;
}

.resource-search-panel__table-wrap::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background-color: #9fb8bd;
  background-clip: content-box;
}

.resource-search-panel__table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 13px;
  color: #21343d;
}

.resource-search-panel__table th,
.resource-search-panel__table td {
  padding: 6px 8px;
  border-bottom: 1px solid #dce7ec;
  text-align: left;
  vertical-align: top;
}

.resource-search-panel__table th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #eef5f7;
  color: #49616b;
  font-weight: 600;
}

.resource-search-panel__table th:first-child,
.resource-search-panel__table td:first-child {
  width: 58px;
  text-align: center;
}

.resource-search-panel__table tbody tr:nth-child(even) {
  background: #f5fafc;
}

.resource-search-panel__text {
  word-break: break-word;
}

.resource-search-panel__table :deep(.resource-search-panel__highlight) {
  display: inline;
  padding: 1px 2px;
  border-radius: 3px;
  background: #fff176;
  color: inherit;
  box-shadow: inset 0 0 0 1px rgba(138, 103, 0, 0.2);
  font-weight: 700;
}

.resource-search-panel__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  min-height: 24px;
  border-radius: 2px;
  background: #987bdc;
  color: #fff;
  font-weight: 700;
  line-height: 1;
}

.resource-search-panel__badge.is-tm {
  background: #5b8edc;
}

.resource-search-panel__library-name {
  display: none;
}

.resource-search-panel__empty {
  margin-top: 16px;
}

@container resource-search-panel (max-width: 620px) {
  .resource-search-panel__table {
    display: block;
  }

  .resource-search-panel__table thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }

  .resource-search-panel__table tbody {
    display: grid;
    gap: 10px;
    padding: 10px;
  }

  .resource-search-panel__table tr {
    display: block;
    overflow: hidden;
    border: 1px solid #d8e4e9;
    border-radius: 7px;
    background: #fff;
    box-shadow: 0 2px 7px rgba(31, 69, 81, 0.06);
  }

  .resource-search-panel__table tbody tr:nth-child(even) {
    background: #fff;
  }

  .resource-search-panel__table td,
  .resource-search-panel__table td:first-child {
    display: block;
    width: auto;
    padding: 9px 11px;
    border-bottom: 1px solid #e4edf0;
    text-align: left;
  }

  .resource-search-panel__table td:first-child {
    display: flex;
    align-items: center;
    gap: 9px;
    background: #f3f8fa;
  }

  .resource-search-panel__table td:last-child {
    border-bottom: 0;
  }

  .resource-search-panel__table td:not(:first-child)::before {
    display: block;
    margin-bottom: 4px;
    color: #69808a;
    content: attr(data-label);
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.04em;
  }

  .resource-search-panel__library-name {
    display: block;
    min-width: 0;
    overflow: hidden;
    color: #526b75;
    font-size: 12px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.segment-editor-bottom-tools {
  position: static;
  order: -1;
  flex: 0 0 auto;
  right: auto;
  bottom: auto;
  left: auto;
  z-index: 1710;
  display: flex;
  justify-content: flex-start;
  align-items: center;
  gap: 0;
  min-height: 30px;
  min-width: 0;
  width: max-content;
  max-width: min(600px, 100%);
  overflow-x: auto;
  overflow-y: hidden;
  padding: 0;
  border: 1px solid #c6d4dc;
  border-radius: 4px;
  background: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.86);
  pointer-events: auto;
  scrollbar-width: none;
}

.segment-editor-bottom-tools::-webkit-scrollbar {
  display: none;
}

.segment-editor-bottom-tools.is-docked {
  position: static;
  right: auto;
  bottom: auto;
  left: auto;
  z-index: 1710;
  width: max-content;
  max-width: min(600px, 100%);
  min-height: 29px;
  padding: 0;
  border-color: #b8cbd5;
  border-radius: 4px;
  background: #ffffff;
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.55);
}

.segment-editor-bottom-tool {
  position: relative;
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 28px;
  min-width: 84px;
  padding: 0 7px;
  border: 0;
  border-left: 1px solid #d7e2e8;
  border-radius: 0;
  background: transparent;
  color: #334852;
  font-size: 13px;
  font-weight: 500;
  line-height: 1;
  letter-spacing: 0;
  white-space: nowrap;
  box-shadow: none;
  pointer-events: auto;
  transition:
    background-color 140ms ease,
    color 140ms ease;
}

.segment-editor-bottom-tools > .segment-editor-bottom-tool:first-child,
.segment-editor-bottom-tools > .segment-editor-bottom-tool-dropdown:first-child .segment-editor-bottom-tool {
  border-left: 0;
  border-radius: 0;
}

.segment-editor-bottom-tools > .segment-editor-bottom-tool:last-child,
.segment-editor-bottom-tools > .segment-editor-bottom-tool-dropdown:last-child .segment-editor-bottom-tool {
  border-radius: 0;
}

.segment-editor-bottom-tool-dropdown {
  position: relative;
  display: inline-flex;
  flex: 0 0 auto;
}

.segment-editor-bottom-tool-dropdown .segment-editor-bottom-tool {
  height: 100%;
}

.segment-editor-bottom-tool-dropdown__menu {
  display: grid;
  gap: 2px;
  max-width: calc(100vw - 16px);
  padding: 6px;
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  background: var(--surface-panel);
  box-shadow: var(--shadow-soft);
}

.segment-editor-bottom-tool-dropdown__item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 34px;
  padding: 6px 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: 13px;
  line-height: 1.2;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: none;
}

.segment-editor-bottom-tool-dropdown__item svg {
  flex: 0 0 auto;
  color: var(--text-muted);
}

.segment-editor-bottom-tool-dropdown__item span:first-of-type {
  flex: 1 1 auto;
}

.segment-editor-bottom-tool-dropdown__item:hover:not(:disabled),
.segment-editor-bottom-tool-dropdown__item:focus-visible {
  background: var(--surface-muted);
  color: var(--text-primary);
  outline: none;
}

.segment-editor-bottom-tool-dropdown__item.is-active {
  background: var(--surface-muted);
  color: var(--brand-700);
}

.segment-editor-bottom-tool-dropdown__item.is-active svg {
  color: var(--brand-700);
}

.segment-editor-bottom-tool-dropdown__item:disabled {
  cursor: wait;
  opacity: 0.6;
}

.segment-editor-bottom-tool-dropdown__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: #fff4e5;
  color: #9b4d07;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
}

.segment-editor-bottom-tool-dropdown__badge.is-clean {
  background: #e6f6ef;
  color: #15795d;
}

.segment-editor-bottom-tool--ai-capability {
  gap: 4px;
}

.segment-editor-bottom-tool svg {
  flex: 0 0 auto;
  color: #697b85;
}

.segment-editor-bottom-tool span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.segment-editor-bottom-tool:hover:not(:disabled),
.segment-editor-bottom-tool:focus-visible {
  z-index: 1;
  background: #f6fbfd;
  color: #0070c0;
  outline: none;
}

.segment-editor-bottom-tool.is-active {
  z-index: 2;
  background: #ffffff;
  color: #0070c0;
  box-shadow: inset 0 2px 0 #1e9bff, inset 0 -1px 0 #ffffff;
}

.segment-editor-bottom-tool.is-active svg {
  color: #0070c0;
}

.segment-editor-bottom-tool.is-loading {
  color: #0070c0;
}

.segment-editor-bottom-tool.is-loading svg {
  color: #0070c0;
}

.segment-editor-bottom-tool:disabled {
  cursor: wait;
  opacity: 0.66;
}

.segment-editor-bottom-tool--qa {
  padding-right: 22px;
}

.segment-editor-bottom-tool--qa svg {
  color: #23805f;
}

.segment-editor-bottom-tool--history svg {
  color: #5d6f85;
}

.segment-editor-bottom-tool--paper svg {
  color: #376f7e;
}

.segment-editor-bottom-tool--success svg {
  color: #1d7b61;
}

.segment-editor-bottom-tool--layout svg {
  color: #346fa6;
}

.segment-editor-bottom-tool__badge {
  position: absolute;
  top: 2px;
  right: 5px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: #fff4e5;
  color: #9b4d07;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
}

.segment-editor-bottom-tool__badge.is-clean {
  background: #e6f6ef;
  color: #15795d;
}

/*
 * 侧栏打开后，编辑区宽度会明显小于浏览器视口，不能只依赖 viewport 媒体查询。
 * 按编辑区自身宽度切换成图标模式，为分页控件保留稳定空间；按钮文字仍供
 * 屏幕阅读器读取，并可通过原有 title 查看。
 */
/*
 * 半屏或侧栏展开时，默认表格列最小宽度之和会超过编辑区，导致“状态/阶段”列被裁掉。
 * 按编辑器自身宽度收紧列宽，比 viewport 断点更可靠，也能覆盖可拖拽侧栏场景。
 */
@container segment-editor-shell (max-width: 940px) {
  .workbench-page.is-stable-grid .segment-editor-results {
    --segment-editor-grid-template: 56px minmax(190px, 0.9fr) minmax(230px, 1.1fr) 64px 56px;
  }

  .workbench-page.has-proofreading-baseline .segment-editor-results {
    --segment-editor-grid-template: 56px minmax(150px, 1fr) minmax(150px, 1fr) minmax(170px, 1.1fr) minmax(170px, 0.9fr);
  }

  .workbench-page.has-workflow-proofreading .segment-editor-results {
    --segment-editor-grid-template: 56px minmax(130px, 1fr) minmax(130px, 1fr) minmax(160px, 1.1fr) 64px 56px;
  }

  .workbench-page.has-proofreading-baseline.is-alignment-workbench .segment-editor-results,
  .workbench-page.is-alignment-workbench .segment-editor-results {
    --segment-editor-grid-template: 56px minmax(220px, 1fr) minmax(220px, 1fr);
  }
}

@container segment-editor-shell (max-width: 860px) {
  .segment-editor-bottom-tools,
  .segment-editor-bottom-tools.is-docked {
    flex: 0 0 auto;
    width: max-content;
    max-width: 100%;
  }

  .segment-editor-bottom-tool {
    width: 42px;
    min-width: 42px;
    padding: 0;
  }

  .segment-editor-bottom-tool--qa {
    padding-right: 0;
  }

  .segment-editor-bottom-tool > span:not(.segment-editor-bottom-tool__badge) {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    clip-path: inset(50%);
    white-space: nowrap;
  }

  .segment-editor-bottom-tool--qa > svg {
    transform: translateX(-5px);
  }

  .segment-editor-bottom-tool__badge {
    top: 1px;
    right: 1px;
    min-width: 15px;
    height: 15px;
    padding: 0 3px;
    font-size: 9px;
  }
}

.workbench-bottom-drawer {
  position: relative;
  z-index: 1;
  order: 2;
  width: 100%;
  height: var(--workbench-visible-bottom-panel-height);
  min-height: min(168px, var(--workbench-visible-bottom-panel-height));
  max-height: var(--workbench-visible-bottom-panel-height);
  overflow: hidden;
  border: 1px solid #cfd8df;
  border-bottom: 0;
  border-radius: 0;
  background: #ffffff;
  box-shadow: none;
}

.workbench-bottom-drawer.is-resizable {
  padding-top: 8px;
  border-top-color: #b6c9d2;
}

.workbench-bottom-drawer.is-resizing {
  border-top-color: #0070c0;
}

.workbench-bottom-drawer__resize-handle {
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  z-index: 10;
  height: 8px;
  padding: 0;
  border: 0;
  border-bottom: 1px solid #dde7ec;
  background: #edf3f6;
  cursor: ns-resize;
  touch-action: none;
}

.workbench-bottom-drawer__resize-handle::before {
  content: "";
  position: absolute;
  top: 2px;
  left: 50%;
  width: 46px;
  height: 3px;
  transform: translateX(-50%);
  border-radius: 999px;
  background: #8fa9b5;
  opacity: 0.85;
  transition:
    background-color 140ms ease,
    opacity 140ms ease;
}

.workbench-bottom-drawer__resize-handle:hover::before,
.workbench-bottom-drawer__resize-handle:focus-visible::before,
.workbench-bottom-drawer.is-resizing .workbench-bottom-drawer__resize-handle::before {
  background: #0070c0;
  opacity: 1;
}

.workbench-bottom-drawer__resize-handle:focus-visible {
  outline: 2px solid rgba(0, 112, 192, 0.28);
  outline-offset: -2px;
}

.workbench-bottom-drawer.is-wide {
  height: var(--workbench-visible-bottom-panel-height);
}

.workbench-bottom-drawer.is-loading {
  background: #f6fafb;
}

.workbench-bottom-drawer__loading {
  position: absolute;
  inset: 0;
  z-index: 8;
  display: grid;
  place-items: center;
  padding: 24px;
  background:
    linear-gradient(180deg, rgba(248, 252, 253, 0.96), rgba(238, 247, 248, 0.94));
  color: #244851;
}

.workbench-bottom-drawer__loading-body {
  display: inline-flex;
  align-items: center;
  gap: 14px;
  max-width: min(420px, 92%);
  padding: 16px 20px;
  border: 1px solid #b7d3db;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 12px 28px rgba(36, 72, 81, 0.14);
}

.workbench-bottom-drawer__loading-body svg {
  flex: 0 0 auto;
  color: #0070c0;
}

.workbench-bottom-drawer__loading-body div {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.workbench-bottom-drawer__loading-body strong,
.workbench-bottom-drawer__loading-body span {
  display: block;
  min-width: 0;
}

.workbench-bottom-drawer__loading-body strong {
  font-size: 15px;
  font-weight: 700;
  line-height: 1.25;
}

.workbench-bottom-drawer__loading-body span {
  color: #5a737b;
  font-size: 13px;
  line-height: 1.35;
}

.workbench-bottom-drawer__close {
  position: absolute;
  top: 12px;
  right: 8px;
  z-index: 3;
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid #cdd9de;
  border-radius: 4px;
  background: #ffffff;
  color: #40515a;
  box-shadow: none;
}

.workbench-bottom-drawer__close:hover,
.workbench-bottom-drawer__close:focus-visible {
  border-color: #95c4e8;
  background: #fff;
  color: #0070c0;
  outline: none;
}

.workbench-bottom-drawer__preview,
.workbench-bottom-drawer__history,
.workbench-bottom-drawer__qa {
  height: 100%;
  min-height: 0;
}

.workbench-bottom-drawer__history {
  width: 100%;
  max-width: none;
  overflow-y: auto;
  padding: 10px;
}

.workbench-bottom-drawer__qa {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 6px;
  overflow: hidden;
  padding: 8px 10px;
}

.workbench-bottom-drawer__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}

.workbench-bottom-drawer__header > div {
  min-width: 0;
}

.workbench-bottom-drawer__header--qa {
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 10px;
  padding-right: 34px;
}

.workbench-bottom-drawer__header-lead {
  flex: 0 1 auto;
}

.workbench-bottom-drawer__header--qa .term-qa-dialog__summary {
  flex: 1 1 auto;
}

.workbench-bottom-drawer__header--qa .term-qa-dialog__actions {
  flex: 0 0 auto;
  margin-left: auto;
}

.workbench-bottom-drawer__header .panel-subtitle {
  max-width: min(760px, 70vw);
  margin: 0;
  font-size: 12px;
  line-height: 1.25;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbench-bottom-drawer__qa > .empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  align-self: start;
  gap: 8px;
  width: 100%;
  min-height: 88px;
  padding: 14px 12px;
  border: 1px dashed #d5e3e8;
  border-radius: 5px;
  background: #f9fcfc;
}

.workbench-bottom-drawer__qa .term-qa-dialog__table-wrap {
  min-height: 0;
  overflow: auto;
  border-radius: 4px;
}

.workbench-bottom-drawer--translation-review :deep(.term-qa-dialog__table-wrap) {
  min-height: 0;
  height: max(80px, calc(var(--workbench-visible-bottom-panel-height) - 88px));
  max-height: max(80px, calc(var(--workbench-visible-bottom-panel-height) - 88px));
  overflow-x: auto;
  overflow-y: scroll;
  scrollbar-gutter: stable;
  scrollbar-width: thin;
  scrollbar-color: #8fa9b5 #eef3f5;
}

.workbench-bottom-drawer--translation-review :deep(.term-qa-dialog__table-wrap::-webkit-scrollbar) {
  width: 10px;
  height: 10px;
}

.workbench-bottom-drawer--translation-review :deep(.term-qa-dialog__table-wrap::-webkit-scrollbar-track) {
  background: #eef3f5;
}

.workbench-bottom-drawer--translation-review :deep(.term-qa-dialog__table-wrap::-webkit-scrollbar-thumb) {
  border: 2px solid #eef3f5;
  border-radius: 999px;
  background: #8fa9b5;
}

.workbench-bottom-drawer__qa .term-qa-dialog__table {
  min-width: 760px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__summary {
  gap: 5px;
}

.workbench-bottom-drawer__qa .term-qa-stat {
  min-height: 22px;
  padding: 1px 6px;
  border-radius: 4px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__actions {
  gap: 5px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__action-button {
  min-height: 26px;
  padding: 3px 7px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__filter-select {
  min-height: 26px;
  padding: 2px 7px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__toggle {
  min-height: 26px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__warnings {
  margin: 0;
  padding: 4px 6px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__table th,
.workbench-bottom-drawer__qa .term-qa-dialog__table td {
  padding: 5px 7px;
  line-height: 1.35;
}

.workbench-bottom-drawer__qa .term-qa-dialog__issue-suggestion {
  margin-top: 1px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__inline-action {
  min-height: 24px;
  padding: 2px 7px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__pager {
  min-height: 32px;
  padding: 4px 8px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__pager-button {
  width: 24px;
  min-width: 24px;
  min-height: 24px;
}

.workbench-bottom-drawer__qa .term-qa-dialog__pager-page {
  height: 24px;
  min-width: 48px;
}

.workbench-bottom-drawer__qa .number-check__table thead th,
.workbench-bottom-drawer__qa .number-check__table tbody td {
  padding: 5px 7px;
}

.workbench-bottom-drawer__qa .number-check__reason,
.workbench-bottom-drawer__qa .number-check__fix {
  line-height: 1.35;
}

.workbench-bottom-drawer__qa .number-check__nums {
  margin-top: 1px;
  line-height: 1.25;
}

.workbench-bottom-drawer__qa .number-check__ai-reason {
  margin-top: 1px;
  line-height: 1.25;
}

.workbench-bottom-drawer__qa .number-check__actions {
  gap: 4px;
}

.workbench-bottom-drawer__qa .number-check__action {
  min-height: 26px;
  padding: 3px 8px;
  font-size: 12px;
}

.workbench-bottom-drawer__qa .number-check__progress {
  gap: 5px;
  padding: 6px 2px;
}

.workbench-bottom-drawer__qa .number-check__progress-track {
  height: 6px;
}

.workbench-bottom-drawer__qa .number-check__count {
  padding: 5px 4px;
}

.workbench-bottom-drawer :deep(.preview-panel),
.workbench-bottom-drawer :deep(.split-preview) {
  height: 100%;
  min-height: 0;
  border: 0;
  border-radius: 0;
  gap: 8px;
  padding: 8px 12px 12px;
  box-shadow: none;
}

.workbench-bottom-drawer :deep(.preview-panel__header),
.workbench-bottom-drawer :deep(.split-preview__header) {
  align-items: center;
  min-height: 32px;
  gap: 8px;
}

.workbench-bottom-drawer :deep(.preview-panel__header > div:first-child),
.workbench-bottom-drawer :deep(.split-preview__header > div:first-child) {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  max-width: min(560px, 48vw);
}

.workbench-bottom-drawer :deep(.preview-panel__header .section-title),
.workbench-bottom-drawer :deep(.split-preview__header .section-title) {
  line-height: 1.2;
  white-space: nowrap;
}

.workbench-bottom-drawer :deep(.preview-panel__meta) {
  margin: 0;
  font-size: 11px;
  line-height: 1.2;
}

.workbench-bottom-drawer :deep(.split-preview__header .panel-subtitle) {
  display: none;
}

.workbench-bottom-drawer :deep(.preview-panel__zoom-button) {
  width: 26px;
  height: 26px;
  min-height: 26px;
}

.workbench-bottom-drawer :deep(.preview-panel__zoom-value) {
  min-width: 42px;
  height: 26px;
}

.workbench-bottom-drawer :deep(.preview-panel__close) {
  min-height: 30px;
  padding: 4px 10px;
}

.workbench-bottom-drawer :deep(.preview-panel--drawer) {
  position: relative;
  display: block;
  gap: 0;
  overflow: hidden;
}

.workbench-bottom-drawer :deep(.preview-panel--drawer .preview-panel__header) {
  position: absolute;
  top: 8px;
  right: 12px;
  left: 12px;
  z-index: 4;
  pointer-events: none;
}

.workbench-bottom-drawer :deep(.preview-panel--drawer .preview-panel__header > *) {
  pointer-events: auto;
}

.workbench-bottom-drawer :deep(.preview-panel--drawer .preview-panel__viewport) {
  height: 100%;
}

.workbench-bottom-drawer :deep(.preview-panel__viewport) {
  height: auto;
  min-height: 0;
}

.workbench-bottom-drawer :deep(.preview-panel__paper) {
  width: min(100%, 980px);
  max-width: 100%;
  height: 100%;
}

.workbench-bottom-drawer :deep(.split-preview__layout) {
  flex: 1;
  height: auto;
  min-height: 0;
}

.workbench-bottom-drawer-enter-active,
.workbench-bottom-drawer-leave-active {
  overflow: hidden;
  transition:
    max-height 220ms ease,
    opacity 160ms ease,
    transform 180ms cubic-bezier(0.2, 0.8, 0.2, 1);
}

.workbench-bottom-drawer-enter-from,
.workbench-bottom-drawer-leave-to {
  max-height: 0;
  opacity: 0;
  transform: translateY(6px);
}

.workbench-bottom-drawer-enter-to,
.workbench-bottom-drawer-leave-from {
  max-height: var(--workbench-visible-bottom-panel-height);
  opacity: 1;
  transform: translateY(0);
}

.segment-editor-list-stage {
  height: var(--workbench-editor-stage-height);
  min-height: 390px;
  overflow: hidden;
}

.segment-editor-list-stage > .virtual-list {
  height: 100%;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: scroll;
  scrollbar-width: thin;
  scrollbar-color: #52717a #e7f0ef;
}

.merge-segment-group {
  display: grid;
}

.merge-segment-group__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 38px;
  padding: 8px 12px;
  border-bottom: 1px solid color-mix(in srgb, var(--brand-700) 18%, var(--line-soft));
  background: color-mix(in srgb, var(--brand-050) 58%, var(--surface-panel));
  color: var(--text-primary);
}

.merge-segment-group__header > div {
  min-width: 0;
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.merge-segment-group__header strong,
.merge-segment-group__header span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.merge-segment-group__header strong {
  font-size: 13px;
}

.merge-segment-group__header span {
  color: var(--text-muted);
  font-size: 12px;
}

.merge-segment-group__export {
  flex: 0 0 auto;
  min-height: 28px;
  padding: 4px 8px;
  font-size: 12px;
}

.segment-editor-shell.has-bottom-drawer .segment-editor-results {
  grid-template-rows: auto minmax(140px, 1fr);
}

.segment-editor-shell.has-bottom-drawer .segment-editor-results.has-workflow-readonly-notice {
  grid-template-rows: auto auto minmax(140px, 1fr);
}

.segment-editor-shell.has-bottom-drawer .segment-editor-list-stage {
  height: 100%;
  min-height: 0;
}

.segment-editor-list-stage > .virtual-list::-webkit-scrollbar {
  width: 12px;
}

.segment-editor-list-stage > .virtual-list::-webkit-scrollbar-track {
  border-left: 1px solid #cfdfdd;
  background: #e7f0ef;
  border-radius: 999px;
}

.segment-editor-list-stage > .virtual-list::-webkit-scrollbar-thumb {
  border: 2px solid #e7f0ef;
  border-radius: 999px;
  background: #52717a;
}

.segment-editor-list-stage > .virtual-list::-webkit-scrollbar-thumb:hover {
  background: #31525b;
}

.segment-editor-toolbar__search.is-active {
  border-color: #69ad9d;
  background: linear-gradient(180deg, #edf7f4, #d7ece6);
  color: #0b6658;
  box-shadow: 0 6px 14px rgba(13, 122, 104, 0.12);
}

.segment-editor-toolbar .workbench-action:not(:disabled):hover,
.segment-editor-toolbar .workbench-action:not(:disabled):active {
  transform: none;
}

.segment-editor-toolbar__title {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.segment-editor-toolbar__overview {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: 1 1 520px;
  flex-wrap: nowrap;
  min-width: 0;
  overflow: hidden;
}

.proofreading-editor-overview > span:not(.segment-editor-toolbar__tip) {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border: 1px solid rgba(59, 130, 246, 0.16);
  border-radius: 999px;
  background: rgba(239, 246, 255, 0.86);
  color: #415b73;
  font-size: 11px;
  white-space: nowrap;
}

.proofreading-editor-overview > span strong {
  color: #1d4ed8;
  font-size: 12px;
}

.segment-editor-toolbar__overview .workbench-stat--compact {
  flex: 0 0 auto;
  min-height: 28px;
  padding: 4px 8px;
  gap: 5px;
  border-radius: 999px;
  box-shadow: none;
}

.segment-editor-toolbar__overview .workbench-stat--compact span {
  font-size: 11px;
  line-height: 1;
}

.segment-editor-toolbar__overview .workbench-stat--compact strong {
  font-size: 13px;
  line-height: 1;
}

.segment-editor-toolbar__tip,
.segment-editor-toolbar__loaded {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--text-muted);
  font-size: 11px;
  line-height: 1.2;
  white-space: nowrap;
}

.segment-editor-toolbar__tip {
  max-width: 160px;
}

.segment-editor-toolbar__load {
  min-height: 30px;
  padding: 5px 9px;
  font-size: 12.5px;
}

.segment-editor-toolbar__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  flex-wrap: wrap;
  min-width: 0;
  margin-left: auto;
}

.segment-editor-toolbar__font-zoom {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  min-height: 30px;
  padding: 2px;
  border: 1px solid #cbd9df;
  border-radius: 4px;
  background: #fff;
  box-shadow: none;
}

.segment-editor-toolbar__font-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 24px;
  min-width: 26px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 3px;
  background: transparent;
  color: #2d4651;
  box-shadow: none;
}

.segment-editor-toolbar__font-button:hover:not(:disabled),
.segment-editor-toolbar__font-button:focus-visible {
  border-color: #c6d8e2;
  background: #edf7f4;
  color: #0b6658;
  outline: none;
}

.segment-editor-toolbar__font-button:disabled {
  cursor: not-allowed;
  opacity: 0.42;
}

.segment-editor-toolbar__font-value {
  min-width: 42px;
  color: #2d4651;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  text-align: center;
  white-space: nowrap;
}

.segment-editor-toolbar__filter {
  flex: 0 1 auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 30px;
  min-width: 0;
  margin: 0;
}

.segment-editor-toolbar__filter-label {
  flex: 0 0 auto;
  margin: 0;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1;
  white-space: nowrap;
}

.segment-editor-toolbar__filter-select {
  width: 136px;
  min-width: 136px;
  min-height: 30px;
  height: 30px;
  padding: 4px 8px;
  background-color: var(--surface-panel);
  font-size: 12px;
  box-shadow: none;
}

.segment-editor-toolbar__screening {
  position: relative;
  flex: 0 0 30px;
  width: 30px;
  min-width: 30px;
  min-height: 30px;
  padding: 0;
  justify-content: center;
  gap: 0;
  border-color: #cbd9df;
  border-radius: 4px;
  background: #fff;
  color: #2d4651;
  box-shadow: none;
}

.segment-editor-toolbar__screening:hover,
.segment-editor-toolbar__screening.is-active {
  border-color: #8db9c4;
  background: #edf8f6;
  color: #0b6658;
}

.proofreading-hide-unchanged {
  flex: 0 0 auto;
  min-height: 30px;
  height: 30px;
  padding: 0 10px;
  gap: 5px;
  border-color: #cbd9df;
  border-radius: 4px;
  background: #fff;
  color: #2d4651;
  font-size: 12px;
  box-shadow: none;
}

.proofreading-hide-unchanged:hover,
.proofreading-hide-unchanged.is-active {
  border-color: #8db9c4;
  background: #edf8f6;
  color: #0b6658;
}

.proofreading-alignment-navigation {
  display: inline-flex;
  align-items: center;
  min-height: 30px;
  overflow: hidden;
  border: 1px solid #cbd9df;
  border-radius: 4px;
  background: #fff;
}

.proofreading-alignment-navigation button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 28px;
  padding: 0 8px;
  border: 0;
  border-right: 1px solid #dbe5e9;
  background: transparent;
  color: #2d4651;
  font-size: 12px;
  box-shadow: none;
}

.proofreading-alignment-navigation button:last-child {
  border-right: 0;
}

.proofreading-alignment-navigation button:hover:not(:disabled),
.proofreading-alignment-navigation button.is-active {
  background: #edf8f6;
  color: #0b6658;
}

.proofreading-alignment-navigation button.is-active {
  font-weight: 700;
}

.proofreading-alignment-navigation__scope {
  gap: 3px;
}

.proofreading-alignment-navigation__scope.is-translation-only:hover:not(:disabled),
.proofreading-alignment-navigation__scope.is-translation-only.is-active {
  background: #fff2c7;
  color: #8a5a00;
}

.proofreading-alignment-navigation__scope.is-missing:hover:not(:disabled),
.proofreading-alignment-navigation__scope.is-missing.is-active {
  background: #ffe2e2;
  color: #a83232;
}

.proofreading-alignment-navigation button:disabled {
  cursor: not-allowed;
  opacity: 0.42;
}

.proofreading-alignment-navigation__position {
  padding: 0 7px;
  color: var(--text-muted);
  font-size: 11px;
  white-space: nowrap;
}

.proofreading-alignment-navigation__move {
  width: 28px;
  padding: 0 !important;
}

.segment-editor-toolbar__screening-count {
  position: absolute;
  top: -6px;
  right: -6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: rgba(13, 122, 104, 0.14);
  color: #0b6658;
  font-size: 11px;
  line-height: 1;
}

.workbench-search-empty {
  min-height: 0;
  height: 100%;
  border: 1px dashed var(--line-soft);
  border-radius: 0 0 6px 6px;
  background: rgba(248, 250, 252, 0.72);
}

.workbench-panel-pop-enter-active,
.workbench-panel-pop-leave-active {
  overflow: hidden;
  transition:
    opacity 180ms cubic-bezier(0.2, 0.8, 0.2, 1),
    transform 200ms cubic-bezier(0.2, 0.8, 0.2, 1),
    filter 180ms ease,
    max-height 220ms ease,
    margin 220ms ease,
    padding-top 220ms ease,
    padding-bottom 220ms ease;
}

.workbench-panel-pop-enter-from,
.workbench-panel-pop-leave-to {
  max-height: 0;
  margin-top: 0;
  margin-bottom: 0;
  padding-top: 0;
  padding-bottom: 0;
  opacity: 0;
  filter: blur(1px);
  transform: translateY(-8px) scale(0.985);
}

.workbench-panel-pop-enter-to,
.workbench-panel-pop-leave-from {
  max-height: 520px;
  opacity: 1;
  filter: blur(0);
  transform: translateY(0) scale(1);
}

.workbench-resource-panel__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-left: auto;
}

.workbench-revision-menu {
  position: relative;
}

.workbench-revision-menu__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  min-height: 22px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(13, 122, 104, 0.14);
  color: #0b6b5b;
  font-size: 12px;
}

.workbench-revision-menu__dropdown {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  z-index: 20;
  display: grid;
  min-width: 160px;
  padding: 8px;
  border: 1px solid var(--line-soft);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.98);
  box-shadow: var(--shadow-medium);
}

.workbench-revision-menu__dropdown button {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 36px;
  padding: 8px 10px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--text-primary);
  text-align: left;
}

.workbench-revision-menu__dropdown button:hover:not(:disabled) {
  background: rgba(13, 122, 104, 0.08);
}

.workbench-revision-menu__dropdown button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.workbench-revision-menu__dropdown button.is-danger {
  color: #a43a3d;
}

.workbench-revision-menu__dropdown button.is-danger:hover:not(:disabled) {
  background: rgba(194, 59, 63, 0.08);
}

.workbench-page .workbench-rail__button {
  --rail-bg: linear-gradient(180deg, #f7faf9, #eaf1ef);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #edf4f1);
  --rail-active-bg: linear-gradient(180deg, #d8eee8, #bdded5);
  --rail-border: #cedbd8;
  --rail-hover-border: #b8cbc5;
  --rail-active-border: #69ad9d;
  --rail-color: #39565f;
  --rail-active-text: #0b6658;
  --rail-shadow: rgba(42, 68, 65, 0.08);
  --rail-active-shadow: rgba(13, 122, 104, 0.16);

  border-color: var(--rail-border);
  background: var(--rail-bg);
  color: var(--rail-color);
  box-shadow: 0 8px 16px var(--rail-shadow);
}

.workbench-page .workbench-rail__button:hover {
  border-color: var(--rail-hover-border);
  background: var(--rail-hover-bg);
  color: var(--rail-active-text);
  box-shadow: 0 10px 18px var(--rail-shadow);
  transform: translateX(-1px);
}

.workbench-page .workbench-rail__button.is-active {
  border-color: var(--rail-active-border);
  background: var(--rail-active-bg);
  color: var(--rail-active-text);
  box-shadow: 0 12px 22px var(--rail-active-shadow);
  transform: translateX(-2px);
}

.workbench-rail__button--paper {
  --rail-bg: linear-gradient(180deg, #f7fbfb, #e8f0f1);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #eef5f5);
  --rail-active-bg: linear-gradient(180deg, #d9ecef, #c2dde2);
  --rail-active-border: #79aebb;
  --rail-active-text: #285866;
  --rail-active-shadow: rgba(40, 88, 102, 0.15);
}

.workbench-rail__button--success {
  --rail-bg: linear-gradient(180deg, #f2faf6, #dcefe8);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #e6f5ef);
  --rail-active-bg: linear-gradient(180deg, #cdebe1, #a9d9c9);
  --rail-active-border: #5ea891;
  --rail-active-text: #116554;
  --rail-active-shadow: rgba(17, 101, 84, 0.16);
}

.workbench-rail__button--layout {
  --rail-bg: linear-gradient(180deg, #f2f6fb, #dde9f4);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #e8f1f8);
  --rail-active-bg: linear-gradient(180deg, #cfe2f5, #accce9);
  --rail-active-border: #6fa1cc;
  --rail-active-text: #2d5e87;
  --rail-active-shadow: rgba(45, 94, 135, 0.16);
}

.workbench-rail__button--info {
  --rail-bg: linear-gradient(180deg, #f1f5fb, #e1eafa);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #eaf0fb);
  --rail-active-bg: linear-gradient(180deg, #d4e1f6, #bacdf0);
  --rail-active-border: #839ed5;
  --rail-active-text: #3d558e;
  --rail-active-shadow: rgba(61, 85, 142, 0.16);
}

.workbench-rail__button--language {
  --rail-bg: linear-gradient(180deg, #f3faf7, #dfeee9);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #eaf6f1);
  --rail-active-bg: linear-gradient(180deg, #d1eadf, #b5dccc);
  --rail-active-border: #76ab95;
  --rail-active-text: #2b6754;
  --rail-active-shadow: rgba(43, 103, 84, 0.16);
}

.workbench-rail__button--note {
  --rail-bg: linear-gradient(180deg, #fbf6ed, #f2e4c8);
  --rail-hover-bg: linear-gradient(180deg, #fffdf8, #f7ead2);
  --rail-active-bg: linear-gradient(180deg, #f4dca8, #e4c27d);
  --rail-active-border: #c89c4f;
  --rail-active-text: #704d15;
  --rail-active-shadow: rgba(112, 77, 21, 0.16);
}

.workbench-rail__button--history {
  --rail-bg: linear-gradient(180deg, #f7f4fb, #e8e1f2);
  --rail-hover-bg: linear-gradient(180deg, #ffffff, #f0eaf8);
  --rail-active-bg: linear-gradient(180deg, #ddd1ee, #c9b7e1);
  --rail-active-border: #9a82bf;
  --rail-active-text: #5b4380;
  --rail-active-shadow: rgba(91, 67, 128, 0.16);
}

.workbench-settings-dialog {
  display: grid;
  gap: 16px;
}

.workbench-settings-tabs {
  display: inline-flex;
  width: fit-content;
  max-width: 100%;
  padding: 2px;
  border: 1px solid var(--line-soft);
  border-radius: 6px;
  background: var(--surface-muted);
}

.workbench-settings-tabs__item {
  min-height: 30px;
  padding: 5px 14px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
}

.workbench-settings-tabs__item:hover,
.workbench-settings-tabs__item:focus-visible {
  color: var(--brand-700);
  outline: none;
}

.workbench-settings-tabs__item.is-active {
  border-color: color-mix(in srgb, var(--brand-700) 24%, var(--line-soft));
  background: var(--surface-panel);
  color: var(--brand-700);
  box-shadow: 0 1px 4px rgba(17, 49, 42, 0.08);
}

.workbench-settings-panel {
  display: grid;
  gap: 18px;
}

.workbench-settings-section {
  display: grid;
  gap: 10px;
  padding-top: 2px;
}

.workbench-settings-section + .workbench-settings-section {
  padding-top: 16px;
  border-top: 1px solid var(--line-soft);
}

.workbench-settings-section__title {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 600;
}

.workbench-settings-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 34px;
  color: var(--text-primary);
  font-size: 13px;
}

.workbench-settings-segmented {
  display: inline-flex;
  flex: 0 0 auto;
  min-width: 0;
  padding: 2px;
  border: 1px solid var(--line-soft);
  border-radius: 6px;
  background: var(--surface-muted);
}

.workbench-settings-segmented button {
  min-height: 28px;
  padding: 4px 10px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}

.workbench-settings-segmented button:hover,
.workbench-settings-segmented button:focus-visible {
  color: var(--brand-700);
  outline: none;
}

.workbench-settings-segmented button.is-active {
  border-color: color-mix(in srgb, var(--brand-700) 26%, var(--line-soft));
  background: var(--surface-panel);
  color: var(--brand-700);
}

.workbench-settings-choice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  min-height: 26px;
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1.5;
  cursor: pointer;
}

.workbench-settings-choice input {
  flex: 0 0 auto;
  margin: 3px 0 0;
  accent-color: var(--brand-700);
}

.shortcut-list {
  display: grid;
  gap: 10px;
}

.shortcut-list--settings {
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
}

.shortcut-item {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  background: var(--surface-panel);
}

.shortcut-item strong {
  flex: 0 0 auto;
  color: var(--text-primary);
  white-space: nowrap;
}

.shortcut-item span {
  min-width: 0;
  color: var(--text-secondary);
  text-align: right;
}

@media (max-width: 1180px) {
  .workbench-page.is-stable-grid .workbench-layout,
  .workbench-page.is-stable-grid .workbench-layout.has-active-tool {
    grid-template-columns: minmax(0, 1fr);
  }

  .panel--editor {
    grid-column: 1;
    grid-row: 2;
  }

  .workbench-layout .segment-editor-side-tools,
  .workbench-layout.has-active-tool .segment-editor-side-tools {
    grid-column: 1;
    grid-row: 1;
    order: -1;
    position: static;
    flex-direction: row;
    align-items: stretch;
    width: 100%;
    max-height: none;
    overflow-x: auto;
    overflow-y: hidden;
    padding: 4px 0;
    border-left: 0;
    border-bottom: 1px solid #d9e4e8;
  }

  .workbench-page.is-standalone .workbench-layout.has-active-tool {
    grid-template-rows: auto minmax(0, 1fr);
  }

  .workbench-page.is-standalone .workbench-layout.has-active-tool .panel--editor,
  .workbench-page.is-standalone .workbench-layout.has-active-tool .workbench-sidecar {
    grid-column: 1;
    grid-row: 2;
  }

  .workbench-page.is-standalone .workbench-layout.has-active-tool .workbench-sidecar,
  .workbench-page.is-standalone .workbench-layout.has-active-tool .workbench-sidecar__panel {
    width: 100% !important;
    min-width: 0;
    height: 100%;
    max-height: 100%;
  }

  .workbench-page.is-standalone .workbench-layout.has-active-tool .workbench-sidecar {
    z-index: 4;
  }

  .segment-editor-side-tool {
    flex: 0 0 40px;
    width: 40px;
    height: 38px;
    min-height: 38px;
    flex-direction: row;
    justify-content: center;
    gap: 0;
    padding: 0;
  }

  .segment-editor-side-tool span {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    clip-path: inset(50%);
    white-space: nowrap;
  }

  .segment-editor-results {
    grid-template-rows: auto 420px;
  }

  .segment-editor-results.has-workflow-readonly-notice {
    grid-template-rows: auto auto 420px;
  }

  .segment-editor-list-stage {
    height: 420px;
    min-height: 0;
  }

  .segment-screening-panel__checks {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 980px) {
  .workbench-page {
    --workbench-toolbar-left: 12px;
    --workbench-drawer-left: 12px;
    --workbench-fixed-max: calc(100vw - 24px);
  }

  .workbench-ribbon__tab {
    min-width: 72px;
    padding-inline: 12px;
  }

  .workbench-ribbon__task {
    padding-inline: 10px;
  }

  .workbench-ribbon__task strong {
    max-width: min(300px, 32vw);
  }

  .workbench-ribbon__task span {
    display: none;
  }

  .workbench-ribbon__top-actions {
    gap: 2px;
    padding-inline: 2px;
  }

  .segment-editor-footer {
    flex-wrap: wrap;
  }

  .segment-editor-footer__main {
    flex-basis: 100%;
    flex-wrap: wrap;
    gap: 8px;
  }

  .segment-editor-footer__progress {
    width: 100%;
    max-width: none;
  }

  .segment-editor-footer :deep(.pagination) {
    flex-basis: 100%;
  }

  .segment-editor-bottom-tools {
    right: auto;
    max-width: 100%;
  }

  .segment-editor-bottom-tools.is-docked {
    right: auto;
    max-width: 100%;
  }

  .workbench-bottom-drawer {
    right: auto;
    left: auto;
  }
}

@media (max-width: 720px) {
  .segment-editor-toolbar__overview {
    flex: 1 1 100%;
  }

  .segment-editor-toolbar__tip {
    max-width: 100%;
  }

  .segment-editor-toolbar__actions {
    width: 100%;
    justify-content: stretch;
    margin-left: 0;
  }

  .segment-editor-bottom-tool {
    min-width: 88px;
    height: 34px;
    padding-inline: 10px;
    font-size: 12px;
  }

  .segment-editor-bottom-tool--qa {
    padding-right: 24px;
  }

  .segment-editor-toolbar__filter,
  .segment-editor-toolbar__search {
    flex: 1 1 100%;
  }

  .segment-editor-toolbar__screening {
    flex: 0 0 34px;
  }

  .segment-editor-toolbar__filter {
    align-items: stretch;
    flex-wrap: wrap;
  }

  .segment-editor-toolbar__filter-label {
    width: 100%;
  }

  .segment-editor-toolbar__filter-select {
    width: 100%;
    min-width: 0;
  }

  .workbench-search-panel__actions {
    width: auto;
    margin-left: 0;
  }

  .workbench-search-panel__actions .button {
    flex: 0 0 auto;
  }

  .workbench-search-panel__line--replace {
    padding-left: 0;
  }

  .workbench-search-panel__field,
  .workbench-search-panel__field .field__control,
  .workbench-search-panel__field .workbench-search-panel__input-wrap,
  .workbench-search-panel__field--replace .field__control {
    width: 100%;
  }

  .workbench-search-panel__field {
    flex: 1 1 100%;
  }

  .segment-editor-shell {
    grid-template-columns: minmax(0, 1fr);
  }

  .segment-editor-results {
    grid-template-rows: auto 520px;
  }

  .segment-editor-results.has-workflow-readonly-notice {
    grid-template-rows: auto auto 520px;
  }

  .segment-editor-list-stage {
    height: 520px;
    min-height: 0;
  }

  .workbench-guidelines-panel__head,
  .workbench-guidelines-panel__actions {
    align-items: stretch;
  }

  .workbench-guidelines-panel__head {
    flex-direction: column;
  }

  .shortcut-item {
    flex-direction: column;
    gap: 4px;
  }

  .shortcut-item span {
    text-align: left;
  }

  .workbench-settings-row {
    align-items: stretch;
    flex-direction: column;
    gap: 8px;
  }

  .workbench-settings-segmented {
    width: 100%;
  }

  .workbench-settings-segmented button {
    flex: 1 1 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .workbench-action,
  .workbench-panel-pop-enter-active,
  .workbench-panel-pop-leave-active {
    transition: none;
  }

  .workbench-action:not(:disabled):hover,
  .workbench-panel-pop-enter-from,
  .workbench-panel-pop-leave-to {
    transform: none;
  }
}

/* 确认句段下拉菜单 */
.confirm-segment-menu {
  position: relative;
  display: flex;
  flex-direction: row;
  align-items: stretch;
}

.confirm-segment-menu__main {
  border-radius: 4px 0 0 4px !important;
  border-right: none !important;
}

.confirm-segment-menu__main:hover:not(:disabled),
.confirm-segment-menu__main:focus-visible {
  border-right: none !important;
}

.confirm-segment-menu__toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 0 4px 4px 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}

.confirm-segment-menu:hover .confirm-segment-menu__main:not(:disabled) {
  border-color: #b8cbd4;
  border-right: none !important;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

.confirm-segment-menu:hover .confirm-segment-menu__toggle:not(:disabled) {
  border-color: #b8cbd4;
  border-left: 1px solid #b8cbd4;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

.confirm-segment-menu__toggle:hover:not(:disabled) {
  background: linear-gradient(180deg, #eef4f6 0%, #e3eef1 100%) !important;
}

.confirm-segment-menu__toggle:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.confirm-segment-menu__dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  z-index: 100;
  min-width: 140px;
  padding: 4px;
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  background: var(--surface-panel);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.confirm-segment-menu__dropdown button {
  display: flex;
  align-items: center;
  width: 100%;
  padding: 8px 12px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.confirm-segment-menu__dropdown button:hover {
  background: rgba(13, 122, 104, 0.08);
}

/* 大小写转换下拉菜单 */
.case-menu {
  position: relative;
  display: inline-flex;
}

.case-menu__dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  z-index: 100;
  display: flex;
  flex-direction: column;
  min-width: 120px;
  padding: 4px 0;
  border: 1px solid #d0d7dc;
  border-radius: 6px;
  background: #fff;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.case-menu__item {
  display: block;
  width: 100%;
  padding: 8px 12px;
  border: none;
  background: transparent;
  color: #43545c;
  font-size: 13px;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.case-menu__item:hover {
  background: rgba(13, 122, 104, 0.08);
}

/* 清除格式下拉菜单 */
.clear-format-menu {
  position: relative;
  display: flex;
  flex-direction: row;
  align-items: stretch;
}

.clear-format-menu__main {
  border-radius: 4px 0 0 4px !important;
  border-right: none !important;
}

.clear-format-menu__main:hover:not(:disabled),
.clear-format-menu__main:focus-visible {
  border-right: none !important;
}

.clear-format-menu__toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 0 4px 4px 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}

.clear-format-menu:hover .clear-format-menu__main:not(:disabled) {
  border-color: #b8cbd4;
  border-right: none !important;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

.clear-format-menu:hover .clear-format-menu__toggle:not(:disabled) {
  border-color: #b8cbd4;
  border-left: 1px solid #b8cbd4;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

.clear-format-menu__toggle:hover:not(:disabled) {
  background: linear-gradient(180deg, #eef4f6 0%, #e3eef1 100%) !important;
}

.clear-format-menu__toggle:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.clear-format-menu__dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  z-index: 100;
  min-width: 140px;
  padding: 4px;
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  background: var(--surface-panel);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.clear-format-menu__item {
  display: flex;
  align-items: center;
  width: 100%;
  padding: 8px 12px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.clear-format-menu__item:hover {
  background: rgba(13, 122, 104, 0.08);
}

/* 格式按钮激活状态（与 hover 一致） */
.tool-button.is-active {
  border-color: #b8cbd4;
  background: linear-gradient(180deg, #f8fbfc 0%, #edf5f7 100%);
}

/* “显示标记”开启后使用更明确的品牌色反馈，避免只靠浅灰背景判断状态。 */
.visible-characters-toggle.is-active {
  border-color: #65ad9f;
  background: linear-gradient(180deg, #effbf8 0%, #dff4ef 100%);
  color: #087667;
  box-shadow: inset 0 0 0 1px rgba(8, 118, 103, 0.12);
}

/* 特殊字符下拉菜单 */
.special-char-menu {
  position: relative;
  display: inline-flex;
}

.special-char-menu__dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  z-index: 200;
  padding: 12px;
  border: 1px solid #d0d7dc;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.15);
  min-width: 320px;
}

.special-char-menu__title {
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #43545c;
}

.special-char-menu__grid {
  display: grid;
  grid-template-columns: repeat(10, 1fr);
  gap: 2px;
}

.special-char-menu__char {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: 1px solid #e8edf0;
  border-radius: 4px;
  background: #fff;
  color: #2c3e50;
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
  transition: background-color 0.12s ease, border-color 0.12s ease;
}

.special-char-menu__char:hover {
  background: rgba(13, 122, 104, 0.08);
  border-color: #0d7a68;
  color: #0d7a68;
}

.special-char-menu__char:active {
  background: rgba(13, 122, 104, 0.16);
}

.special-char-menu__recent {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid #e8edf0;
}

.special-char-menu__recent-row {
  display: flex;
  gap: 2px;
  flex-wrap: wrap;
}

/* 导出下拉菜单 */
.export-dropdown {
  position: relative;
}

.export-dropdown .workbench-ribbon__top-action {
  display: flex;
  align-items: center;
  gap: 4px;
}

.export-dropdown__menu {
  position: absolute;
  top: calc(100% + 4px);
  right: 0;
  z-index: 100;
  min-width: 300px;
  max-width: min(360px, calc(100vw - 24px));
  max-height: min(520px, calc(100vh - 120px));
  padding: 8px;
  overflow-y: auto;
  border: 1px solid #e0e4e7;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.export-dropdown__loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px;
  color: #6b7c85;
  font-size: 13px;
}

.export-dropdown__other > summary { cursor: pointer; padding: 10px 12px; border-top: 1px solid #edf0f2; }

.export-dropdown__group + .export-dropdown__group {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid #edf0f2;
}

.export-dropdown__group-title {
  padding: 2px 8px 6px;
  color: #6b7c85;
  font-size: 11px;
  font-weight: 700;
}

.export-dropdown__filename-translate {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 0 8px 6px;
}

.export-dropdown__filename-translated {
  font-size: 13px;
  color: #2c3e50;
  overflow-wrap: anywhere;
}

.export-dropdown__filename-translated--empty {
  color: #9aa7ad;
}

.export-dropdown__filename-translate-btn {
  flex-direction: row;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-size: 13px;
  color: #0d7a68;
  background: rgba(13, 122, 104, 0.08);
}

.export-dropdown__filename-translate-btn:hover {
  background: rgba(13, 122, 104, 0.16);
}

.export-dropdown__item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  width: 100%;
  padding: 8px 10px;
  border: none;
  border-radius: 4px;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.12s ease;
}

.export-dropdown__item:hover {
  background: rgba(13, 122, 104, 0.08);
}

.export-dropdown__item--revision {
  margin-top: 2px;
  border: 1px solid #f2d3a2;
  background: #fffaf2;
}

.export-dropdown__item--revision:hover {
  background: #fff3df;
}

.export-dropdown__item:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.export-dropdown__item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  min-width: 0;
}

.export-dropdown__item-name {
  min-width: 0;
  font-size: 13px;
  font-weight: 500;
  color: #2c3e50;
  overflow-wrap: anywhere;
}

.export-dropdown__item-ext {
  flex: 0 0 auto;
  padding: 2px 6px;
  border: 1px solid #d7dde2;
  border-radius: 4px;
  background: #f6f8f9;
  color: #4d5c65;
  font-size: 10px;
  font-weight: 700;
}

.export-dropdown__item-ext--warning {
  border-color: #e8b665;
  background: #fff0d5;
  color: #8a4f00;
}

.export-dropdown__item-desc {
  font-size: 11px;
  color: #6b7c85;
  line-height: 1.35;
}

.export-dropdown--toolbar {
  display: inline-block;
}

.export-dropdown--toolbar .workbench-action--export {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.export-dropdown--toolbar .export-dropdown__menu {
  left: 0;
  right: auto;
}
</style>

