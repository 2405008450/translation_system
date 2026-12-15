<script setup lang="ts">
import axios from 'axios'
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Briefcase,
  Clock3,
  Crown,
  Languages,
  Layers,
  Minus,
  PieChart as PieChartIcon,
  RefreshCw,
  Sparkles,
  TrendingUp,
  Users,
} from 'lucide-vue-next'
import {
  NAlert,
  NConfigProvider,
  NDataTable,
  NEmpty,
  NSkeleton,
  NTag,
  type DataTableColumns,
} from 'naive-ui'
import type { EChartsCoreOption } from 'echarts/core'
import { computed, h, onMounted, ref, watch, type Component } from 'vue'
import { useI18n } from 'vue-i18n'

import { http } from '../api/http'
import EChart from '../components/charts/EChart.vue'
import { getLLMModelShortLabel } from '../constants/llm'
import { formatLanguagePair } from '../constants/languages'
import { useDashboardTheme } from '../composables/useDashboardTheme'
import type {
  AnalyticsDashboardResponse,
  AnalyticsGranularity,
  AnalyticsLlmModelSeries,
  AnalyticsUserStat,
} from '../types/api'

interface LlmModelLine extends AnalyticsLlmModelSeries {
  label: string
  color: string
}

interface TrendDelta {
  direction: 'up' | 'down' | 'flat'
  percent: number
}

interface KpiCard {
  key: string
  label: string
  value: string
  sub?: string
  foot: string
  icon: Component
  color: string
  spark: number[]
  sparkOption: EChartsCoreOption | null
  delta: TrendDelta | null
}

const { t } = useI18n()
const { isDark, naiveTheme, naiveThemeOverrides, chartTheme } = useDashboardTheme()

const granularity = ref<AnalyticsGranularity>('day')
const dashboard = ref<AnalyticsDashboardResponse | null>(null)
const loading = ref(false)
const pageError = ref('')
const lastLoadedAt = ref<Date | null>(null)

const rangeOptions = computed(() => [
  { value: 'day' as const, label: t('dashboard.range.day') },
  { value: 'month' as const, label: t('dashboard.range.month') },
])
const rangeLabel = computed(() => (
  granularity.value === 'day' ? t('dashboard.range.day') : t('dashboard.range.month')
))

const summary = computed(() => dashboard.value?.summary)
const series = computed(() => dashboard.value?.series ?? [])
const palette = computed(() => chartTheme.value.palette)

const llmModelLines = computed<LlmModelLine[]>(() => (
  (dashboard.value?.llm_model_series ?? []).map((item, index) => ({
    ...item,
    label: getLlmModelLabel(item.model),
    color: palette.value[index % palette.value.length],
  }))
))
const llmModelRanking = computed(() => {
  const total = llmModelLines.value.reduce((acc, line) => acc + Number(line.total_segment_count || 0), 0)
  return [...llmModelLines.value]
    .sort((a, b) => b.total_segment_count - a.total_segment_count)
    .map((line) => ({
      ...line,
      share: total > 0 ? (line.total_segment_count / total) * 100 : 0,
    }))
})

const topLanguagePairs = computed(() => (dashboard.value?.language_pairs ?? []).slice(0, 8))
const languagePairMax = computed(() => Math.max(
  1,
  ...topLanguagePairs.value.map((pair) => Math.max(
    Number(pair.translated_source_word_count || 0),
    Number(pair.llm_processed_source_word_count || 0),
  )),
))

const userStats = computed(() => dashboard.value?.user_stats ?? [])
const topUsers = computed(() => (
  [...userStats.value]
    .filter((user) => Number(user.total_source_word_count || 0) > 0 || Number(user.estimated_active_minutes || 0) > 0)
    .sort(compareUserStats)
    .slice(0, 3)
))

const sourceBreakdown = computed(() => dashboard.value?.source_breakdown ?? [])
const sourceTotal = computed(() => sourceBreakdown.value.reduce((acc, item) => acc + Number(item.source_word_count || 0), 0))
const sourceLegend = computed(() => sourceBreakdown.value.map((item, index) => ({
  ...item,
  color: palette.value[index % palette.value.length],
  share: sourceTotal.value > 0 ? (Number(item.source_word_count || 0) / sourceTotal.value) * 100 : 0,
})))

const hasSeriesData = computed(() => series.value.some((item) => (
  item.project_created_count
  || item.translated_source_word_count
  || item.llm_processed_source_word_count
  || item.active_user_count
)))
const hasLlmModelSeriesData = computed(() => llmModelLines.value.some((line) => (
  line.total_segment_count > 0
)))

const translatedSeries = computed(() => series.value.map((item) => Number(item.translated_source_word_count || 0)))
const llmSeries = computed(() => series.value.map((item) => Number(item.llm_processed_source_word_count || 0)))
const activeUserSeries = computed(() => series.value.map((item) => Number(item.active_user_count || 0)))
const projectSeries = computed(() => series.value.map((item) => Number(item.project_created_count || 0)))

const periodTranslated = computed(() => sumValues(translatedSeries.value))
const periodLlm = computed(() => sumValues(llmSeries.value))
const periodProjects = computed(() => sumValues(projectSeries.value))
const llmShare = computed(() => (
  periodTranslated.value > 0 ? Math.min(100, (periodLlm.value / periodTranslated.value) * 100) : 0
))

const progressValue = computed(() => Math.max(0, Math.min(100, Number(summary.value?.translation_progress || 0))))
const RING_RADIUS = 54
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS
const ringDashOffset = computed(() => RING_CIRCUMFERENCE * (1 - progressValue.value / 100))

const heroStats = computed(() => [
  { key: 'translated', label: t('dashboard.hero.periodTranslated'), value: formatCompact(periodTranslated.value) },
  { key: 'llm', label: t('dashboard.hero.periodLlm'), value: formatCompact(periodLlm.value) },
  { key: 'share', label: t('dashboard.hero.llmShare'), value: `${formatNumber(llmShare.value, 1)}%` },
  { key: 'projects', label: t('dashboard.hero.periodProjects'), value: formatNumber(periodProjects.value) },
])

const KPI_COLORS = {
  translated: '#2f9786',
  llm: '#7a5fb5',
  users: '#d48a1f',
  projects: '#3a7bd5',
}

const kpiItems = computed<KpiCard[]>(() => {
  const data = summary.value
  const cards: Array<Omit<KpiCard, 'sparkOption'>> = [
    {
      key: 'translated',
      label: t('dashboard.kpis.translatedWords'),
      value: formatNumber(data?.translated_source_word_count),
      foot: t('dashboard.kpis.periodTotal', { range: rangeLabel.value, value: formatNumber(periodTranslated.value) }),
      icon: TrendingUp,
      color: KPI_COLORS.translated,
      spark: translatedSeries.value,
      delta: computeDelta(translatedSeries.value),
    },
    {
      key: 'llm',
      label: t('dashboard.kpis.llmWords'),
      value: formatNumber(data?.llm_processed_source_word_count),
      foot: t('dashboard.kpis.periodTotal', { range: rangeLabel.value, value: formatNumber(periodLlm.value) }),
      icon: Sparkles,
      color: KPI_COLORS.llm,
      spark: llmSeries.value,
      delta: computeDelta(llmSeries.value),
    },
    {
      key: 'activeUsers',
      label: t('dashboard.kpis.activeUsers'),
      value: formatNumber(data?.active_users_today),
      foot: t('dashboard.kpis.peakUsers', { value: formatNumber(Math.max(0, ...activeUserSeries.value)) }),
      icon: Users,
      color: KPI_COLORS.users,
      spark: activeUserSeries.value,
      delta: computeDelta(activeUserSeries.value),
    },
    {
      key: 'resources',
      label: t('dashboard.kpis.projects'),
      value: formatNumber(data?.total_projects),
      sub: t('dashboard.kpis.filesMeta', { files: formatNumber(data?.total_files) }),
      foot: t('dashboard.kpis.periodNewProjects', { range: rangeLabel.value, value: formatNumber(periodProjects.value) }),
      icon: Briefcase,
      color: KPI_COLORS.projects,
      spark: projectSeries.value,
      delta: computeDelta(projectSeries.value),
    },
  ]
  return cards.map((card) => ({
    ...card,
    sparkOption: card.spark.some((value) => value > 0) ? sparklineOption(card.spark, card.color) : null,
  }))
})

async function loadDashboard() {
  loading.value = true
  pageError.value = ''
  try {
    const { data } = await http.get<AnalyticsDashboardResponse>('/analytics/dashboard', {
      params: { granularity: granularity.value },
    })
    dashboard.value = data
    lastLoadedAt.value = new Date()
  } catch (error) {
    if (axios.isAxiosError(error)) {
      pageError.value = String(error.response?.data?.detail || t('dashboard.errors.load'))
      return
    }
    pageError.value = error instanceof Error ? error.message : t('dashboard.errors.load')
  } finally {
    loading.value = false
  }
}

// ---------- 工具函数 ----------

function sumValues(values: number[]) {
  return values.reduce((acc, value) => acc + value, 0)
}

/** 后半周期对比前半周期的变化率 */
function computeDelta(values: number[]): TrendDelta | null {
  if (values.length < 2) {
    return null
  }
  const half = Math.floor(values.length / 2)
  const previous = sumValues(values.slice(0, half))
  const current = sumValues(values.slice(values.length - half))
  if (previous === 0) {
    return null
  }
  const percent = ((current - previous) / previous) * 100
  if (Math.abs(percent) < 0.05) {
    return { direction: 'flat', percent: 0 }
  }
  return { direction: percent > 0 ? 'up' : 'down', percent: Math.abs(percent) }
}

function formatNumber(value: number | null | undefined, maximumFractionDigits = 0) {
  return Number(value || 0).toLocaleString('zh-CN', {
    maximumFractionDigits,
  })
}

function formatCompact(value: number | null | undefined) {
  const numeric = Number(value || 0)
  if (Math.abs(numeric) < 10000) {
    return formatNumber(numeric)
  }
  return new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 }).format(numeric)
}

function formatDuration(minutes: number | null | undefined) {
  const totalMinutes = Math.max(0, Math.round(Number(minutes || 0)))
  const hours = Math.floor(totalMinutes / 60)
  const remainingMinutes = totalMinutes % 60
  if (hours > 0 && remainingMinutes > 0) {
    return t('dashboard.userStats.durationHoursMinutes', { hours, minutes: remainingMinutes })
  }
  if (hours > 0) {
    return t('dashboard.userStats.durationHours', { hours })
  }
  return t('dashboard.userStats.durationMinutes', { minutes: totalMinutes })
}

function formatDateTime(value: string | null | undefined) {
  if (!value) {
    return '--'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return '--'
  }
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

const lastLoadedLabel = computed(() => {
  if (!lastLoadedAt.value) {
    return ''
  }
  const time = new Intl.DateTimeFormat('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(lastLoadedAt.value)
  return t('dashboard.hero.updatedAt', { time })
})

function formatBucket(bucket: string) {
  // 日粒度 2026-12-15 → 12-15，月粒度保持原样
  return /^\d{4}-\d{2}-\d{2}$/.test(bucket) ? bucket.slice(5) : bucket
}

function hexToRgba(hex: string, alpha: number) {
  const normalized = hex.replace('#', '')
  if (normalized.length !== 6) {
    return hex
  }
  const r = Number.parseInt(normalized.slice(0, 2), 16)
  const g = Number.parseInt(normalized.slice(2, 4), 16)
  const b = Number.parseInt(normalized.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function verticalGradient(color: string, fromAlpha: number, toAlpha: number) {
  return {
    type: 'linear',
    x: 0,
    y: 0,
    x2: 0,
    y2: 1,
    colorStops: [
      { offset: 0, color: hexToRgba(color, fromAlpha) },
      { offset: 1, color: hexToRgba(color, toAlpha) },
    ],
  }
}

function compareUserStats(left: AnalyticsUserStat, right: AnalyticsUserStat) {
  return (
    Number(right.total_source_word_count || 0) - Number(left.total_source_word_count || 0)
    || Number(right.estimated_active_minutes || 0) - Number(left.estimated_active_minutes || 0)
    || Number(right.request_count || 0) - Number(left.request_count || 0)
    || left.display_name.localeCompare(right.display_name, 'zh-CN')
  )
}

function parseUserLastSeenTime(user: AnalyticsUserStat) {
  if (!user.last_seen_at) {
    return null
  }
  const timestamp = new Date(user.last_seen_at).getTime()
  return Number.isNaN(timestamp) ? null : timestamp
}

function getUserDisplayName(user: AnalyticsUserStat) {
  return user.display_name?.trim() || t('dashboard.userStats.unassignedUsername')
}

function getUserInitial(user: AnalyticsUserStat) {
  return getUserDisplayName(user).charAt(0).toUpperCase()
}

function getUserRoleLabel(user: AnalyticsUserStat) {
  if (!user.user_id) {
    return t('dashboard.userStats.historicalRole')
  }
  if (user.role === 'super_admin') {
    return t('common.roles.superAdmin')
  }
  if (user.role === 'admin') {
    return t('common.roles.admin')
  }
  return t('common.roles.user')
}

function getUserRoleTagType(user: AnalyticsUserStat) {
  if (!user.user_id) {
    return 'default' as const
  }
  if (user.role === 'super_admin') {
    return 'error' as const
  }
  if (user.role === 'admin') {
    return 'warning' as const
  }
  return 'success' as const
}

function getUserStatusLabel(user: AnalyticsUserStat) {
  if (!user.user_id) {
    return t('dashboard.userStats.historicalStatus')
  }
  return user.is_active ? t('dashboard.userStats.activeStatus') : t('dashboard.userStats.disabledStatus')
}

function getTranslatorTypeLabel(user: AnalyticsUserStat) {
  if (!user.user_id || user.role !== 'user') {
    return ''
  }
  return user.translator_type === 'internal'
    ? t('dashboard.userStats.internalTranslator')
    : t('dashboard.userStats.externalTranslator')
}

function getLlmModelLabel(model: string) {
  if (model === '__other__') {
    return t('dashboard.charts.otherModels')
  }
  if (model === '__unknown__') {
    return t('dashboard.charts.unknownModel')
  }
  return getLLMModelShortLabel(model)
}

function getPairLabel(sourceLanguage: string | null, targetLanguage: string | null) {
  return formatLanguagePair(sourceLanguage, targetLanguage)
}

function percentWidth(value: number, max: number) {
  if (max <= 0 || value <= 0) {
    return '0%'
  }
  return `${Math.max(2, (value / max) * 100)}%`
}

// ---------- ECharts 配置 ----------

const chartGrid = { left: 8, right: 16, top: 44, bottom: 4, containLabel: true }

function tooltipBase() {
  return {
    backgroundColor: chartTheme.value.tooltipBg,
    borderColor: chartTheme.value.tooltipBorder,
    borderWidth: 1,
    padding: [10, 14],
    textStyle: { color: chartTheme.value.textColor, fontSize: 12 },
    extraCssText: `border-radius: 10px; box-shadow: 0 12px 32px ${isDark.value ? 'rgba(0,0,0,0.45)' : 'rgba(20,53,45,0.14)'};`,
  }
}

function axisTooltip() {
  return {
    ...tooltipBase(),
    trigger: 'axis' as const,
    axisPointer: {
      type: 'line' as const,
      lineStyle: { color: chartTheme.value.axisLineColor, type: 'dashed' as const },
    },
  }
}

function categoryAxis(data: string[]) {
  return {
    type: 'category' as const,
    data: data.map(formatBucket),
    boundaryGap: true,
    axisLine: { lineStyle: { color: chartTheme.value.axisLineColor } },
    axisTick: { show: false },
    axisLabel: { color: chartTheme.value.axisLabelColor, fontSize: 11, margin: 12 },
  }
}

function valueAxis() {
  return {
    type: 'value' as const,
    axisLabel: {
      color: chartTheme.value.axisLabelColor,
      fontSize: 11,
      formatter: (value: number) => formatCompact(value),
    },
    splitLine: { lineStyle: { color: chartTheme.value.splitLineColor, type: 'dashed' as const } },
  }
}

function legendConfig() {
  return {
    top: 0,
    right: 0,
    icon: 'circle',
    itemWidth: 8,
    itemHeight: 8,
    itemGap: 18,
    textStyle: { color: chartTheme.value.textColor, fontSize: 12 },
  }
}

function sparklineOption(data: number[], color: string): EChartsCoreOption {
  return {
    animationDuration: 900,
    grid: { left: 0, right: 0, top: 6, bottom: 0 },
    tooltip: { show: false },
    xAxis: { type: 'category', show: false, boundaryGap: false, data: data.map((_, index) => index) },
    yAxis: { type: 'value', show: false, min: 0 },
    series: [
      {
        type: 'line',
        data,
        smooth: 0.4,
        symbol: 'none',
        silent: true,
        lineStyle: { width: 2, color },
        areaStyle: { color: verticalGradient(color, 0.32, 0) },
      },
    ],
  }
}

const translationChartOption = computed<EChartsCoreOption>(() => {
  const colors = [KPI_COLORS.translated, KPI_COLORS.llm]
  return {
    color: colors,
    tooltip: axisTooltip(),
    legend: legendConfig(),
    grid: chartGrid,
    xAxis: { ...categoryAxis(series.value.map((item) => item.bucket)), boundaryGap: false },
    yAxis: valueAxis(),
    series: [
      {
        name: t('dashboard.charts.translatedWords'),
        type: 'line',
        smooth: 0.35,
        showSymbol: false,
        symbol: 'circle',
        symbolSize: 8,
        data: translatedSeries.value,
        areaStyle: { color: verticalGradient(colors[0], 0.3, 0.02) },
        lineStyle: { width: 3 },
        emphasis: { focus: 'series' as const },
      },
      {
        name: t('dashboard.charts.llmWords'),
        type: 'line',
        smooth: 0.35,
        showSymbol: false,
        symbol: 'circle',
        symbolSize: 8,
        data: llmSeries.value,
        areaStyle: { color: verticalGradient(colors[1], 0.22, 0.01) },
        lineStyle: { width: 3 },
        emphasis: { focus: 'series' as const },
      },
    ],
  }
})

const activityChartOption = computed<EChartsCoreOption>(() => ({
  color: [KPI_COLORS.projects, KPI_COLORS.users],
  tooltip: axisTooltip(),
  legend: legendConfig(),
  grid: chartGrid,
  xAxis: categoryAxis(series.value.map((item) => item.bucket)),
  yAxis: [
    { ...valueAxis(), minInterval: 1 },
    { ...valueAxis(), minInterval: 1, splitLine: { show: false } },
  ],
  series: [
    {
      name: t('dashboard.charts.createdProjects'),
      type: 'bar',
      barMaxWidth: 18,
      itemStyle: {
        borderRadius: [6, 6, 2, 2],
        color: verticalGradient(KPI_COLORS.projects, 0.95, 0.45),
      },
      data: projectSeries.value,
    },
    {
      name: t('dashboard.charts.activeUsers'),
      type: 'line',
      yAxisIndex: 1,
      smooth: 0.35,
      symbol: 'circle',
      symbolSize: 7,
      showSymbol: false,
      lineStyle: { width: 3 },
      itemStyle: { borderWidth: 2, borderColor: chartTheme.value.tooltipBg },
      data: activeUserSeries.value,
    },
  ],
}))

const llmModelChartOption = computed<EChartsCoreOption>(() => ({
  color: llmModelLines.value.map((line) => line.color),
  tooltip: axisTooltip(),
  legend: { ...legendConfig(), type: 'scroll', left: 0, right: 0 },
  grid: chartGrid,
  xAxis: { ...categoryAxis(llmModelLines.value[0]?.points.map((point) => point.bucket) ?? []), boundaryGap: false },
  yAxis: { ...valueAxis(), minInterval: 1 },
  series: llmModelLines.value.map((line, index) => ({
    name: line.label,
    type: 'line',
    smooth: 0.35,
    showSymbol: false,
    symbol: 'circle',
    symbolSize: 7,
    lineStyle: { width: index === 0 ? 3 : 2 },
    areaStyle: index === 0 ? { color: verticalGradient(line.color, 0.18, 0) } : undefined,
    emphasis: { focus: 'series' as const },
    data: line.points.map((point) => point.segment_count),
  })),
}))

const sourcePieOption = computed<EChartsCoreOption>(() => ({
  color: sourceLegend.value.map((item) => item.color),
  tooltip: {
    ...tooltipBase(),
    trigger: 'item' as const,
    valueFormatter: (value: number) => formatNumber(value),
  },
  series: [
    {
      type: 'pie',
      radius: ['62%', '86%'],
      center: ['50%', '50%'],
      padAngle: 2,
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 8 },
      label: { show: false },
      labelLine: { show: false },
      emphasis: { scale: true, scaleSize: 6 },
      data: sourceLegend.value.map((item) => ({
        name: item.label,
        value: item.source_word_count,
      })),
    },
  ],
}))

// ---------- 用户统计表 ----------

const userStatColumns = computed<DataTableColumns<AnalyticsUserStat>>(() => [
  {
    title: t('dashboard.userStats.account'),
    key: 'account',
    fixed: 'left',
    minWidth: 180,
    render(row) {
      const displayName = getUserDisplayName(row)
      const username = row.username?.trim()
      const showUsername = Boolean(username && username.toLocaleLowerCase() !== displayName.toLocaleLowerCase())
      return h('div', { class: 'user-stat-account' }, [
        h('span', { class: 'user-stat-account__avatar' }, getUserInitial(row)),
        h('div', { class: 'user-stat-account__text' }, [
          h('strong', null, displayName),
          showUsername ? h('span', null, username) : null,
        ]),
      ])
    },
  },
  {
    title: t('dashboard.userStats.roleStatus'),
    key: 'roleStatus',
    minWidth: 130,
    render(row) {
      const translatorLabel = getTranslatorTypeLabel(row)
      return h('div', { class: 'user-stat-role' }, [
        h(NTag, { size: 'small', type: getUserRoleTagType(row), bordered: false, round: true }, {
          default: () => getUserRoleLabel(row),
        }),
        h('small', null, translatorLabel
          ? `${getUserStatusLabel(row)} / ${translatorLabel}`
          : getUserStatusLabel(row)),
      ])
    },
  },
  {
    title: t('dashboard.userStats.activeTime'),
    key: 'estimated_active_minutes',
    align: 'right',
    minWidth: 110,
    sorter: (a, b) => Number(a.estimated_active_minutes || 0) - Number(b.estimated_active_minutes || 0),
    render: (row) => formatDuration(row.estimated_active_minutes),
  },
  {
    title: t('dashboard.userStats.activeDays'),
    key: 'active_day_count',
    align: 'right',
    minWidth: 90,
    sorter: (a, b) => Number(a.active_day_count || 0) - Number(b.active_day_count || 0),
    render: (row) => formatNumber(row.active_day_count),
  },
  {
    title: t('dashboard.userStats.requests'),
    key: 'request_count',
    align: 'right',
    minWidth: 90,
    sorter: (a, b) => Number(a.request_count || 0) - Number(b.request_count || 0),
    render: (row) => formatNumber(row.request_count),
  },
  {
    title: t('dashboard.userStats.newModifiedWords'),
    key: 'source_word_breakdown',
    align: 'right',
    minWidth: 140,
    render: (row) => h('span', {
      title: `${t('dashboard.userStats.newWords')}: ${formatNumber(row.new_source_word_count)}\n${t('dashboard.userStats.modifiedWords')}: ${formatNumber(row.modified_source_word_count)}`,
    }, `${formatNumber(row.new_source_word_count)} / ${formatNumber(row.modified_source_word_count)}`),
  },
  {
    title: t('dashboard.userStats.totalWords'),
    key: 'total_source_word_count',
    align: 'right',
    minWidth: 110,
    defaultSortOrder: 'descend',
    sorter: (a, b) => compareUserStats(a, b),
    render: (row) => h('strong', { class: 'user-stat-total' }, formatNumber(row.total_source_word_count)),
  },
  {
    title: t('dashboard.userStats.lastSeen'),
    key: 'last_seen_at',
    align: 'right',
    minWidth: 150,
    sorter: (a, b) => (parseUserLastSeenTime(a) ?? -1) - (parseUserLastSeenTime(b) ?? -1),
    render: (row) => formatDateTime(row.last_seen_at),
  },
])

function getUserStatRowKey(row: AnalyticsUserStat) {
  return row.user_id || 'unassigned'
}

watch(granularity, () => {
  void loadDashboard()
})

onMounted(() => {
  void loadDashboard()
})
</script>

<template>
  <n-config-provider
    class="dashboard-theme"
    :theme="naiveTheme"
    :theme-overrides="naiveThemeOverrides"
  >
    <main class="dashboard-page" data-testid="dashboard-page">
      <!-- ========== Hero ========== -->
      <section class="dash-hero">
        <div class="dash-hero__decor" aria-hidden="true">
          <span class="dash-hero__blob dash-hero__blob--a" />
          <span class="dash-hero__blob dash-hero__blob--b" />
          <span class="dash-hero__grid" />
        </div>

        <div class="dash-hero__main">
          <div class="dash-hero__heading">
            <span class="dash-hero__icon">
              <BarChart3 :size="22" />
            </span>
            <div>
              <span class="dash-hero__kicker">{{ t('dashboard.hero.kicker') }}</span>
              <h2>{{ t('dashboard.title') }}</h2>
              <p>{{ t('dashboard.subtitle') }}</p>
            </div>
          </div>

          <div class="dash-hero__controls">
            <div class="dash-segmented" role="radiogroup" :aria-label="t('dashboard.range.label')">
              <button
                v-for="option in rangeOptions"
                :key="option.value"
                type="button"
                role="radio"
                class="dash-segmented__item"
                :class="{ 'is-active': granularity === option.value }"
                :aria-checked="granularity === option.value"
                @click="granularity = option.value"
              >
                {{ option.label }}
              </button>
            </div>
            <button
              type="button"
              class="dash-refresh"
              :class="{ 'is-loading': loading }"
              :title="t('common.actions.refresh')"
              :disabled="loading"
              @click="loadDashboard"
            >
              <RefreshCw :size="16" />
            </button>
            <span v-if="lastLoadedLabel" class="dash-hero__updated">
              <Clock3 :size="13" />
              {{ lastLoadedLabel }}
            </span>
          </div>

          <div class="dash-hero__stats">
            <div v-for="stat in heroStats" :key="stat.key" class="dash-hero__stat">
              <span>{{ stat.label }}</span>
              <strong>{{ dashboard ? stat.value : '--' }}</strong>
            </div>
          </div>
        </div>

        <div class="dash-hero__ring">
          <svg viewBox="0 0 132 132" class="dash-ring" aria-hidden="true">
            <defs>
              <linearGradient id="dashRingGradient" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#ffffff" />
                <stop offset="100%" stop-color="#c8f3e6" />
              </linearGradient>
            </defs>
            <circle cx="66" cy="66" :r="RING_RADIUS" class="dash-ring__track" />
            <circle
              cx="66"
              cy="66"
              :r="RING_RADIUS"
              class="dash-ring__value"
              :stroke-dasharray="RING_CIRCUMFERENCE"
              :stroke-dashoffset="ringDashOffset"
            />
          </svg>
          <div class="dash-ring__center">
            <strong>{{ formatNumber(progressValue, 1) }}<small>%</small></strong>
            <span>{{ t('dashboard.kpis.progress') }}</span>
          </div>
          <p class="dash-hero__ring-detail">
            {{ t('dashboard.hero.progressDetail', {
              translated: formatCompact(summary?.translated_source_word_count),
              total: formatCompact(summary?.total_source_word_count),
            }) }}
          </p>
        </div>
      </section>

      <n-alert v-if="pageError" type="error" :bordered="false" class="dash-alert">
        <div class="dash-alert__body">
          <span>{{ pageError }}</span>
          <button type="button" class="dash-link-button" @click="loadDashboard">
            {{ t('common.actions.refresh') }}
          </button>
        </div>
      </n-alert>

      <!-- ========== 加载骨架 ========== -->
      <template v-if="loading && !dashboard">
        <section class="dash-kpis">
          <div v-for="index in 4" :key="index" class="dash-card dash-kpi">
            <n-skeleton text style="width: 50%" />
            <n-skeleton text style="width: 70%; height: 28px; margin-top: 12px" />
            <n-skeleton style="height: 44px; margin-top: 16px; border-radius: 8px" />
          </div>
        </section>
        <section class="dash-grid">
          <div class="dash-card dash-span-8"><n-skeleton style="height: 320px; border-radius: 10px" /></div>
          <div class="dash-card dash-span-4"><n-skeleton style="height: 320px; border-radius: 10px" /></div>
        </section>
      </template>

      <template v-else-if="dashboard">
        <!-- ========== KPI 卡片 ========== -->
        <section class="dash-kpis" aria-live="polite">
          <article
            v-for="(item, index) in kpiItems"
            :key="item.key"
            class="dash-card dash-kpi"
            :style="{ '--accent': item.color, '--delay': `${index * 60}ms` }"
          >
            <header class="dash-kpi__head">
              <span class="dash-kpi__icon">
                <component :is="item.icon" :size="18" />
              </span>
              <span class="dash-kpi__label">{{ item.label }}</span>
              <span
                v-if="item.delta"
                class="dash-delta"
                :class="`is-${item.delta.direction}`"
                :title="t('dashboard.kpis.trendHint')"
              >
                <ArrowUpRight v-if="item.delta.direction === 'up'" :size="13" />
                <ArrowDownRight v-else-if="item.delta.direction === 'down'" :size="13" />
                <Minus v-else :size="13" />
                {{ item.delta.direction === 'flat' ? t('dashboard.kpis.noChange') : `${formatNumber(item.delta.percent, 1)}%` }}
              </span>
            </header>
            <div class="dash-kpi__value">
              <strong>{{ item.value }}</strong>
              <span v-if="item.sub">{{ item.sub }}</span>
            </div>
            <div class="dash-kpi__spark">
              <EChart v-if="item.sparkOption" :option="item.sparkOption" height="48px" />
              <div v-else class="dash-kpi__spark-empty" />
            </div>
            <footer class="dash-kpi__foot">{{ item.foot }}</footer>
          </article>
        </section>

        <section class="dash-grid">
          <!-- 翻译处理趋势 -->
          <article class="dash-card dash-span-8" style="--delay: 120ms">
            <header class="dash-card__head">
              <span class="dash-card__icon" style="--accent: #2f9786"><TrendingUp :size="16" /></span>
              <div class="dash-card__title">
                <h3>{{ t('dashboard.charts.translationTitle') }}</h3>
                <p>{{ t('dashboard.charts.translationHint') }}</p>
              </div>
            </header>
            <EChart v-if="hasSeriesData" :option="translationChartOption" height="320px" />
            <n-empty v-else :description="t('dashboard.empty.series')" class="dash-empty" />
          </article>

          <!-- 来源构成 -->
          <article class="dash-card dash-span-4" style="--delay: 160ms">
            <header class="dash-card__head">
              <span class="dash-card__icon" style="--accent: #7a5fb5"><PieChartIcon :size="16" /></span>
              <div class="dash-card__title">
                <h3>{{ t('dashboard.sources.title') }}</h3>
                <p>{{ t('dashboard.sources.hint') }}</p>
              </div>
            </header>
            <template v-if="sourceLegend.length">
              <div class="dash-donut">
                <EChart :option="sourcePieOption" height="200px" />
                <div class="dash-donut__center">
                  <strong>{{ formatCompact(sourceTotal) }}</strong>
                  <span>{{ t('dashboard.sources.total') }}</span>
                </div>
              </div>
              <ul class="dash-legend">
                <li v-for="item in sourceLegend" :key="item.source">
                  <span class="dash-legend__dot" :style="{ background: item.color }" />
                  <span class="dash-legend__label" :title="t('dashboard.sources.events', { count: formatNumber(item.event_count) })">
                    {{ item.label }}
                  </span>
                  <span class="dash-legend__value">{{ formatNumber(item.source_word_count) }}</span>
                  <span class="dash-legend__share">{{ formatNumber(item.share, 1) }}%</span>
                </li>
              </ul>
            </template>
            <n-empty v-else :description="t('dashboard.empty.sources')" class="dash-empty" />
          </article>

          <!-- 用户与项目趋势 -->
          <article class="dash-card dash-span-7" style="--delay: 200ms">
            <header class="dash-card__head">
              <span class="dash-card__icon" style="--accent: #3a7bd5"><Activity :size="16" /></span>
              <div class="dash-card__title">
                <h3>{{ t('dashboard.charts.activityTitle') }}</h3>
                <p>{{ t('dashboard.charts.activityHint') }}</p>
              </div>
            </header>
            <EChart v-if="hasSeriesData" :option="activityChartOption" height="300px" />
            <n-empty v-else :description="t('dashboard.empty.series')" class="dash-empty" />
          </article>

          <!-- 语种方向 -->
          <article class="dash-card dash-span-5" style="--delay: 240ms">
            <header class="dash-card__head">
              <span class="dash-card__icon" style="--accent: #d48a1f"><Languages :size="16" /></span>
              <div class="dash-card__title">
                <h3>{{ t('dashboard.languagePairs.title') }}</h3>
                <p>{{ t('dashboard.languagePairs.hint') }}</p>
              </div>
              <div class="dash-mini-legend">
                <span><i :style="{ background: KPI_COLORS.translated }" />{{ t('dashboard.languagePairs.translated') }}</span>
                <span><i :style="{ background: KPI_COLORS.llm }" />{{ t('dashboard.languagePairs.llm') }}</span>
              </div>
            </header>
            <ol v-if="topLanguagePairs.length" class="dash-pairs">
              <li
                v-for="(pair, index) in topLanguagePairs"
                :key="`${pair.source_language}-${pair.target_language}`"
                class="dash-pair"
              >
                <span class="dash-pair__rank" :class="{ 'is-top': index < 3 }">{{ index + 1 }}</span>
                <div class="dash-pair__body">
                  <div class="dash-pair__row">
                    <strong>{{ getPairLabel(pair.source_language, pair.target_language) }}</strong>
                    <span class="dash-pair__meta">
                      {{ t('dashboard.languagePairs.meta', { projects: formatNumber(pair.project_count), files: formatNumber(pair.file_count) }) }}
                    </span>
                  </div>
                  <div class="dash-pair__bars">
                    <div class="dash-bar">
                      <span
                        class="dash-bar__fill"
                        :style="{ width: percentWidth(pair.translated_source_word_count, languagePairMax), background: KPI_COLORS.translated }"
                      />
                    </div>
                    <em>{{ formatCompact(pair.translated_source_word_count) }}</em>
                    <div class="dash-bar">
                      <span
                        class="dash-bar__fill"
                        :style="{ width: percentWidth(pair.llm_processed_source_word_count, languagePairMax), background: KPI_COLORS.llm }"
                      />
                    </div>
                    <em>{{ formatCompact(pair.llm_processed_source_word_count) }}</em>
                  </div>
                </div>
              </li>
            </ol>
            <n-empty v-else :description="t('dashboard.empty.languagePairs')" class="dash-empty" />
          </article>

          <!-- LLM 模型 -->
          <article class="dash-card dash-span-12" style="--delay: 280ms">
            <header class="dash-card__head">
              <span class="dash-card__icon" style="--accent: #7a5fb5"><Sparkles :size="16" /></span>
              <div class="dash-card__title">
                <h3>{{ t('dashboard.charts.llmModelsTitle') }}</h3>
                <p>{{ t('dashboard.charts.llmModelsHint') }}</p>
              </div>
            </header>
            <div v-if="hasLlmModelSeriesData" class="dash-models">
              <div class="dash-models__chart">
                <EChart :option="llmModelChartOption" height="320px" />
              </div>
              <aside class="dash-models__rank">
                <h4><Layers :size="14" />{{ t('dashboard.models.ranking') }}</h4>
                <ul>
                  <li v-for="model in llmModelRanking" :key="model.model">
                    <div class="dash-models__row">
                      <span class="dash-legend__dot" :style="{ background: model.color }" />
                      <span class="dash-models__name" :title="model.model">{{ model.label }}</span>
                      <strong>{{ formatNumber(model.total_segment_count) }}</strong>
                    </div>
                    <div class="dash-bar dash-bar--thin">
                      <span class="dash-bar__fill" :style="{ width: percentWidth(model.share, 100), background: model.color }" />
                    </div>
                    <span class="dash-models__share">
                      {{ t('dashboard.models.share', { value: formatNumber(model.share, 1) }) }}
                    </span>
                  </li>
                </ul>
              </aside>
            </div>
            <n-empty v-else :description="t('dashboard.empty.llmModels')" class="dash-empty" />
          </article>

          <!-- 团队工作量 -->
          <article class="dash-card dash-span-12" style="--delay: 320ms">
            <header class="dash-card__head">
              <span class="dash-card__icon" style="--accent: #2f9786"><Users :size="16" /></span>
              <div class="dash-card__title">
                <h3>{{ t('dashboard.userStats.title') }}</h3>
                <p>{{ t('dashboard.userStats.hint') }}</p>
              </div>
            </header>

            <template v-if="userStats.length">
              <div v-if="topUsers.length" class="dash-podium">
                <div
                  v-for="(user, index) in topUsers"
                  :key="getUserStatRowKey(user)"
                  class="dash-podium__card"
                  :class="`is-rank-${index + 1}`"
                >
                  <span class="dash-podium__rank">
                    <Crown v-if="index === 0" :size="14" />
                    <template v-else>{{ index + 1 }}</template>
                  </span>
                  <span class="dash-podium__avatar">{{ getUserInitial(user) }}</span>
                  <div class="dash-podium__info">
                    <strong :title="getUserDisplayName(user)">{{ getUserDisplayName(user) }}</strong>
                    <span>{{ getUserRoleLabel(user) }} · {{ formatDuration(user.estimated_active_minutes) }}</span>
                  </div>
                  <div class="dash-podium__value">
                    <strong>{{ formatCompact(user.total_source_word_count) }}</strong>
                    <span>{{ t('dashboard.userStats.totalWords') }}</span>
                  </div>
                </div>
              </div>

              <n-data-table
                class="dash-table"
                :columns="userStatColumns"
                :data="userStats"
                :row-key="getUserStatRowKey"
                :pagination="false"
                :scroll-x="1000"
                :max-height="460"
                size="small"
                :bordered="false"
              />
            </template>
            <n-empty v-else :description="t('dashboard.empty.userStats')" class="dash-empty" />
          </article>
        </section>
      </template>
    </main>
  </n-config-provider>
</template>

<style scoped>
.dashboard-theme {
  display: block;
}

.dashboard-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding-bottom: 32px;
}

/* ================= Hero ================= */
.dash-hero {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 28px;
  align-items: center;
  padding: 26px 30px;
  overflow: hidden;
  border-radius: 18px;
  color: #ffffff;
  background:
    radial-gradient(120% 140% at 100% 0%, rgba(122, 214, 190, 0.45) 0%, rgba(122, 214, 190, 0) 55%),
    linear-gradient(135deg, #0b5f53 0%, #0d7a68 38%, #2f9786 78%, #4aae9a 100%);
  box-shadow: 0 18px 40px rgba(13, 122, 104, 0.22);
  animation: dash-rise 0.5s ease both;
}

:root[data-theme='dark'] .dash-hero {
  background:
    radial-gradient(120% 140% at 100% 0%, rgba(88, 176, 156, 0.32) 0%, rgba(88, 176, 156, 0) 55%),
    linear-gradient(135deg, #0a2f2b 0%, #0d4a41 45%, #146b5d 100%);
  box-shadow: 0 18px 40px rgba(0, 0, 0, 0.35);
}

.dash-hero__decor {
  position: absolute;
  inset: 0;
  pointer-events: none;
}

.dash-hero__blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(2px);
}

.dash-hero__blob--a {
  top: -90px;
  right: 180px;
  width: 260px;
  height: 260px;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0) 70%);
}

.dash-hero__blob--b {
  bottom: -120px;
  left: -60px;
  width: 300px;
  height: 300px;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.1) 0%, rgba(255, 255, 255, 0) 70%);
}

.dash-hero__grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.06) 1px, transparent 1px);
  background-size: 28px 28px;
  mask-image: linear-gradient(90deg, transparent 0%, #000 60%, transparent 100%);
}

.dash-hero__main {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}

.dash-hero__heading {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}

.dash-hero__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 46px;
  height: 46px;
  border: 1px solid rgba(255, 255, 255, 0.28);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(6px);
}

.dash-hero__kicker {
  display: inline-block;
  margin-bottom: 4px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  opacity: 0.78;
}

.dash-hero__heading h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: 0.01em;
}

.dash-hero__heading p {
  margin: 6px 0 0;
  font-size: 13px;
  opacity: 0.85;
}

.dash-hero__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.dash-segmented {
  display: inline-flex;
  padding: 3px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.12);
}

.dash-segmented__item {
  padding: 6px 14px;
  border: 0;
  border-radius: 999px;
  color: rgba(255, 255, 255, 0.86);
  background: transparent;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s ease, color 0.2s ease, box-shadow 0.2s ease;
}

.dash-segmented__item:hover {
  color: #ffffff;
}

.dash-segmented__item.is-active {
  color: #0d7a68;
  background: #ffffff;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.dash-refresh {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 50%;
  color: #ffffff;
  background: rgba(255, 255, 255, 0.12);
  cursor: pointer;
  transition: background 0.2s ease, transform 0.2s ease;
}

.dash-refresh:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.22);
}

.dash-refresh:disabled {
  cursor: progress;
}

.dash-refresh.is-loading svg {
  animation: dash-spin 0.9s linear infinite;
}

.dash-hero__updated {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  opacity: 0.78;
}

.dash-hero__stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  max-width: 720px;
}

.dash-hero__stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 14px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(4px);
}

.dash-hero__stat span {
  font-size: 12px;
  opacity: 0.8;
}

.dash-hero__stat strong {
  font-size: 20px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.dash-hero__ring {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
}

.dash-ring {
  width: 156px;
  height: 156px;
  transform: rotate(-90deg);
}

.dash-ring__track {
  fill: none;
  stroke: rgba(255, 255, 255, 0.16);
  stroke-width: 11;
}

.dash-ring__value {
  fill: none;
  stroke: url(#dashRingGradient);
  stroke-width: 11;
  stroke-linecap: round;
  transition: stroke-dashoffset 1s cubic-bezier(0.22, 1, 0.36, 1);
  filter: drop-shadow(0 0 6px rgba(255, 255, 255, 0.35));
}

.dash-ring__center {
  position: absolute;
  top: 6px;
  left: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 156px;
  height: 156px;
  transform: translateX(-50%);
}

.dash-ring__center strong {
  font-size: 30px;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.dash-ring__center strong small {
  margin-left: 2px;
  font-size: 15px;
  opacity: 0.85;
}

.dash-ring__center span {
  margin-top: 6px;
  font-size: 12px;
  opacity: 0.8;
}

.dash-hero__ring-detail {
  margin: 0;
  font-size: 12px;
  opacity: 0.82;
  white-space: nowrap;
}

/* ================= 通用卡片 ================= */
.dash-card {
  position: relative;
  min-width: 0;
  padding: 18px 20px;
  border: 1px solid var(--line-soft);
  border-radius: 16px;
  background: var(--surface-0);
  box-shadow: var(--shadow-soft);
  transition: box-shadow 0.25s ease, transform 0.25s ease, border-color 0.25s ease;
  animation: dash-rise 0.5s ease both;
  animation-delay: var(--delay, 0ms);
}

.dash-card:hover {
  border-color: var(--line-strong);
  box-shadow: var(--shadow-medium);
}

.dash-card__head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 10px;
}

.dash-card__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 14%, transparent);
}

.dash-card__title {
  flex: 1;
  min-width: 0;
}

.dash-card__title h3 {
  margin: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 650;
}

.dash-card__title p {
  margin: 3px 0 0;
  color: var(--text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.dash-empty {
  padding: 40px 0;
}

.dash-alert__body {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.dash-link-button {
  border: 0;
  color: inherit;
  background: transparent;
  font-weight: 600;
  text-decoration: underline;
  cursor: pointer;
}

/* ================= KPI ================= */
.dash-kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.dash-kpi {
  display: flex;
  flex-direction: column;
  padding: 16px 18px 14px;
  overflow: hidden;
}

.dash-kpi::before {
  content: '';
  position: absolute;
  top: 0;
  left: 18px;
  right: 18px;
  height: 3px;
  border-radius: 0 0 4px 4px;
  background: var(--accent, var(--brand-500));
  opacity: 0.85;
}

.dash-kpi:hover {
  transform: translateY(-2px);
}

.dash-kpi__head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.dash-kpi__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 14%, transparent);
}

.dash-kpi__label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--text-secondary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-delta {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex: 0 0 auto;
  padding: 2px 8px 2px 6px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.dash-delta.is-up {
  color: #0f8a5f;
  background: rgba(15, 138, 95, 0.12);
}

.dash-delta.is-down {
  color: #c23b3f;
  background: rgba(194, 59, 63, 0.12);
}

.dash-delta.is-flat {
  color: var(--text-muted);
  background: var(--surface-muted);
}

:root[data-theme='dark'] .dash-delta.is-up {
  color: #5fd3a4;
}

:root[data-theme='dark'] .dash-delta.is-down {
  color: #f08a8d;
}

.dash-kpi__value {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 14px;
}

.dash-kpi__value strong {
  color: var(--text-primary);
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: -0.01em;
  font-variant-numeric: tabular-nums;
}

.dash-kpi__value span {
  color: var(--text-muted);
  font-size: 13px;
}

.dash-kpi__spark {
  height: 48px;
  margin: 10px -4px 0;
}

.dash-kpi__spark-empty {
  height: 100%;
  border-bottom: 2px dashed var(--line-soft);
}

.dash-kpi__foot {
  margin-top: 8px;
  padding-top: 10px;
  border-top: 1px dashed var(--line-soft);
  color: var(--text-muted);
  font-size: 12px;
}

/* ================= 网格 ================= */
.dash-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 14px;
}

.dash-span-4 { grid-column: span 4; }
.dash-span-5 { grid-column: span 5; }
.dash-span-7 { grid-column: span 7; }
.dash-span-8 { grid-column: span 8; }
.dash-span-12 { grid-column: span 12; }

/* ================= 来源环形图 ================= */
.dash-donut {
  position: relative;
  margin-top: 4px;
}

.dash-donut__center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  pointer-events: none;
}

.dash-donut__center strong {
  color: var(--text-primary);
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.dash-donut__center span {
  margin-top: 2px;
  color: var(--text-muted);
  font-size: 12px;
}

.dash-legend {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}

.dash-legend li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto 56px;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  border-radius: 10px;
  font-size: 13px;
  transition: background 0.2s ease;
}

.dash-legend li:hover {
  background: var(--surface-2);
}

.dash-legend__dot {
  display: inline-block;
  flex: 0 0 auto;
  width: 9px;
  height: 9px;
  border-radius: 50%;
}

.dash-legend__label {
  overflow: hidden;
  color: var(--text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-legend__value {
  color: var(--text-primary);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.dash-legend__share {
  color: var(--text-muted);
  font-size: 12px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

/* ================= 语种方向 ================= */
.dash-mini-legend {
  display: flex;
  flex: 0 0 auto;
  gap: 12px;
  padding-top: 4px;
  color: var(--text-muted);
  font-size: 12px;
}

.dash-mini-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.dash-mini-legend i {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dash-pairs {
  display: flex;
  flex-direction: column;
  gap: 2px;
  max-height: 300px;
  margin: 4px 0 0;
  padding: 0 4px 0 0;
  overflow-y: auto;
  list-style: none;
}

.dash-pair {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 8px;
  border-radius: 10px;
  transition: background 0.2s ease;
}

.dash-pair:hover {
  background: var(--surface-2);
}

.dash-pair__rank {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  border-radius: 8px;
  color: var(--text-muted);
  background: var(--surface-muted);
  font-size: 12px;
  font-weight: 700;
}

.dash-pair__rank.is-top {
  color: #ffffff;
  background: linear-gradient(135deg, #2f9786, #0d7a68);
}

.dash-pair__body {
  flex: 1;
  min-width: 0;
}

.dash-pair__row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.dash-pair__row strong {
  overflow: hidden;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-pair__meta {
  flex: 0 0 auto;
  color: var(--text-muted);
  font-size: 11px;
}

.dash-pair__bars {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 52px;
  align-items: center;
  column-gap: 8px;
  row-gap: 4px;
  margin-top: 6px;
}

.dash-pair__bars em {
  color: var(--text-secondary);
  font-size: 11px;
  font-style: normal;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.dash-bar {
  height: 6px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--surface-muted);
}

.dash-bar--thin {
  height: 5px;
}

.dash-bar__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  transition: width 0.8s cubic-bezier(0.22, 1, 0.36, 1);
}

/* ================= LLM 模型 ================= */
.dash-models {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 280px;
  gap: 20px;
}

.dash-models__chart {
  min-width: 0;
}

.dash-models__rank {
  padding: 14px 16px;
  border: 1px solid var(--line-soft);
  border-radius: 14px;
  background: var(--surface-1);
}

.dash-models__rank h4 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 12px;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 600;
}

.dash-models__rank ul {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 270px;
  margin: 0;
  padding: 0 4px 0 0;
  overflow-y: auto;
  list-style: none;
}

.dash-models__row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  font-size: 13px;
}

.dash-models__name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-models__row strong {
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}

.dash-models__share {
  display: block;
  margin-top: 4px;
  color: var(--text-muted);
  font-size: 11px;
}

/* ================= 团队 ================= */
.dash-podium {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 6px 0 16px;
}

.dash-podium__card {
  --medal: #9db0b1;
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  overflow: hidden;
  border: 1px solid var(--line-soft);
  border-radius: 14px;
  background:
    linear-gradient(135deg, color-mix(in srgb, var(--medal) 14%, transparent) 0%, transparent 70%),
    var(--surface-1);
}

.dash-podium__card.is-rank-1 { --medal: #e0a43a; }
.dash-podium__card.is-rank-2 { --medal: #8fa3b3; }
.dash-podium__card.is-rank-3 { --medal: #c27c4e; }

.dash-podium__rank {
  position: absolute;
  top: 8px;
  right: 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 22px;
  padding: 0 6px;
  border-radius: 999px;
  color: #ffffff;
  background: var(--medal);
  font-size: 12px;
  font-weight: 700;
}

.dash-podium__avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 42px;
  height: 42px;
  border: 2px solid var(--medal);
  border-radius: 50%;
  color: #ffffff;
  background: linear-gradient(135deg, #2f9786, #0d7a68);
  font-size: 16px;
  font-weight: 700;
}

.dash-podium__info {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.dash-podium__info strong {
  overflow: hidden;
  color: var(--text-primary);
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-podium__info span {
  overflow: hidden;
  color: var(--text-muted);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-podium__value {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  padding-top: 14px;
}

.dash-podium__value strong {
  color: var(--text-primary);
  font-size: 20px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.dash-podium__value span {
  color: var(--text-muted);
  font-size: 11px;
}

.dash-table {
  overflow: hidden;
  border: 1px solid var(--line-soft);
  border-radius: 12px;
}

.dash-table :deep(.n-data-table-th) {
  font-weight: 600;
}

.dash-table :deep(.user-stat-account) {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.dash-table :deep(.user-stat-account__avatar) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  color: var(--brand-700);
  background: var(--brand-100);
  font-size: 12px;
  font-weight: 700;
}

.dash-table :deep(.user-stat-account__text) {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.dash-table :deep(.user-stat-account__text strong) {
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dash-table :deep(.user-stat-account__text span),
.dash-table :deep(.user-stat-role small) {
  color: var(--text-muted);
  font-size: 12px;
}

.dash-table :deep(.user-stat-role) {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dash-table :deep(.user-stat-role .n-tag) {
  width: max-content;
}

.dash-table :deep(.user-stat-total) {
  color: var(--brand-700);
  font-variant-numeric: tabular-nums;
}

/* ================= 动画 ================= */
@keyframes dash-rise {
  from {
    opacity: 0;
    transform: translateY(10px);
  }

  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes dash-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .dash-hero,
  .dash-card {
    animation: none;
  }

  .dash-ring__value,
  .dash-bar__fill {
    transition: none;
  }
}

/* ================= 响应式 ================= */
@media (max-width: 1280px) {
  .dash-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .dash-span-4,
  .dash-span-5,
  .dash-span-7,
  .dash-span-8 {
    grid-column: span 12;
  }

  .dash-models {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 900px) {
  .dash-hero {
    grid-template-columns: 1fr;
    padding: 22px;
  }

  .dash-hero__stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .dash-podium {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .dash-kpis {
    grid-template-columns: 1fr;
  }
}
</style>
