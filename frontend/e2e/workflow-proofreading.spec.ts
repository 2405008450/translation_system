import { expect, test, type Page } from '@playwright/test'
import type { ProofreadingBatch } from '../src/api/proofreading'

const templates = [
  { id: 'proofread', name: '对齐-校对', steps: [{ step_key: 'alignment', name: '对齐', step_type: 'alignment' }, { step_key: 'proofread', name: '校对', step_type: 'proofread' }] },
  { id: 'proofread_only', name: '校对', steps: [{ step_key: 'proofread', name: '校对', step_type: 'proofread' }] },
  { id: 'translate', name: '翻译', steps: [{ step_key: 'translate', name: '翻译', step_type: 'translation' }] },
  { id: 'translate_review', name: '翻译-审校', steps: [{ step_key: 'translate', name: '翻译', step_type: 'translation' }, { step_key: 'review', name: '审校', step_type: 'review' }] },
  { id: 'translate_review_proofread', name: '翻译-审校-校对', steps: [{ step_key: 'translate', name: '翻译', step_type: 'translation' }, { step_key: 'review', name: '审校', step_type: 'review' }, { step_key: 'proofread', name: '校对', step_type: 'proofread' }] },
]
const workflow = templates[4]!.steps.map((step, index) => ({ ...step, id: `step-${index}`, sort_order: index }))
const segments = [0, 1].map((index) => ({
  id: `segment-${index}`, file_record_id: 'file-1', sentence_id: `s${index}`, source_text: `Source ${index}`,
  display_text: `Source ${index}`, target_text: `Traduction ${index}`, target_html: null, status: 'none',
  source: 'manual', workflow_step_id: index === 0 ? 'step-2' : 'step-1',
  workflow_step_name: index === 0 ? '校对' : '审校', can_write: true, version: 1, display_index: index,
  sequence_index: index, score: 0, block_type: 'paragraph', block_index: index, qa_issues: [],
}))

async function mockApi(page: Page, standalone = false, options: { batchStatus?: string; wordUnavailable?: boolean; normalWorkflow?: boolean; documentPair?: boolean; formula?: boolean; allProofread?: boolean } = {}) {
  const errors: string[] = []
  const fileSegments = segments.map(segment => {
    if (options.formula && segment.sentence_id === 's0') {
      return { ...segment, source_text: '⟦MATH_1⟧圆柱销', display_text: '⟦MATH_1⟧圆柱销', target_text: '⟦MATH_1⟧ Dowel pin' }
    }
    if (options.allProofread) return { ...segment, workflow_step_id: 'step-2', workflow_step_name: '校对' }
    return segment
  })
  page.on('pageerror', (error) => { errors.push(error.message); console.error('Browser error:', error.message) })
  await page.route('http://127.0.0.1:5182/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api', '')
    let data: unknown = []
    if (path === '/workflow-templates') data = { items: templates }
    else if (path === '/projects') data = { items: [], total: 0 }
    else if (path.endsWith('/proofreading-batches')) data = { items: [] }
    else if (path.endsWith('/prepare')) data = { batch_id: 'batch-1' }
    else if (path.endsWith('/export-readiness')) data = {
      batch_id: 'batch-1', total: 1, confirmed: 0, unconfirmed: 1, missing_translation: 0,
      translation_only: 0, translation_only_unreviewed: 0, llm_failed: 0, has_warnings: false,
      available_formats: standalone
        ? ['proofreading_docx_ordered', 'proofreading_xlsx_original', 'proofreading_docx_layout', 'proofreading_docx_target_revisions', 'proofreading_audit_xlsx']
        : options.wordUnavailable ? ['proofreading_audit_xlsx'] : ['proofreading_audit_xlsx', 'proofreading_docx_revisions'],
      unavailable_formats: options.wordUnavailable ? { proofreading_docx_revisions: 'Word 源文件缺失，无法生成保留排版的校对修订版。' } : {},
    }
    else if (path.endsWith('/export-options')) data = { export_options: [
      { id: 'original', name: '原格式译文', description: '按原文件格式导出当前译文', extension: '.txt' },
    ] }
    else if (path.endsWith('/export-tasks') && route.request().method() === 'POST') data = {
      task_id: 'export-1', file_record_id: 'file-1', export_type: route.request().postDataJSON().format,
      status: 'completed', progress: 100, filename: '校对交付文件.docx',
    }
    else if (path === '/file-records/export-tasks/export-1/download') return route.fulfill({
      contentType: 'application/octet-stream', body: 'test-export',
      headers: { 'Content-Disposition': "attachment; filename*=UTF-8''proofreading.docx" },
    })
    else if (path.endsWith('/proofreading-baselines')) data = {
      is_proofreading: standalone,
      proofreading_context: options.normalWorkflow ? null : { batch_id: 'batch-1', batch_kind: options.documentPair ? 'document_pair' : standalone ? 'xlsx_columns' : 'workflow_segments',
        target_revision_export_available: Boolean(options.documentPair),
        workflow_step_id: 'step-2',
        workflow_stage: 'proofreading', batch_status: options.batchStatus || 'ready', sheet_name: '测试资料', provider: 'auto', model: '',
        user_instructions: '', can_generate: true, eligible_segments: 1, failed_segments: 0 },
      items: [{ segment_id: 'segment-0', sentence_id: 's0', original_target_text: options.formula ? '⟦MATH_1⟧ Cylindrical Pin' : 'Traduction initiale',
        review_category: 'accuracy', review_suggestion: '统一术语', llm_reviewed: true }],
    }
    else if (path === '/file-records/file-1') data = {
      id: 'file-1', project_id: 'project-1', filename: 'source.txt', status: 'in_progress',
      source_language: 'en-US', target_language: 'fr-FR', segments: fileSegments, total_segments: 2,
      status_stats: { total: 2, confirmed: 0, none: 2, exact: 0, fuzzy: 0 },
      workflow_steps: workflow, workflow_progress: workflow.map((step) => ({ ...step, total_segments: 2, completed_segments: 0 })),
      collection_ids: [], term_base_ids: [], qa_term_base_ids: [], term_base_write_ids: [],
      term_base_names: [], qa_term_base_names: [], term_base_write_names: [], document_parse_options: {}, document_statistics: {},
      can_write: true, can_manage: true, can_export: true, is_edit_locked: false, reference_files: [],
    }
    else if (path.endsWith('/segments/auto-write-protection')) {
      const body = route.request().postDataJSON()
      data = { updated_count: body.items.length, items: body.items.map((item: { segment_id: string; expected_version: number }) => ({
        segment_id: item.segment_id, version: item.expected_version + 1, updated: true,
        auto_write_protection: body.state, auto_write_protection_reason: 'manual',
      })) }
    }
    else if (path.endsWith('/revision-settings')) data = { track_changes: true }
    else if (path.endsWith('/comments')) data = { items: [], total: 0 }
    else if (path.endsWith('/segments/changes')) data = { items: [], segments: [], has_more: false }
    else if (path.endsWith('/segments/events')) return route.fulfill({ status: 404, body: '' })
    else if (path.endsWith('/segments')) data = { segments: fileSegments, total_segments: 2, matched_segments: 2, skip: 0, limit: 100 }
    else if (path.endsWith('/match-result')) data = null
    else if (path.includes('/reference-match')) data = { items: [], matches: [] }
    await route.fulfill({ json: data })
  })
  return errors
}

test('校对匹配可多选未绑定记忆库，丢弃过期结果并重试超时', async ({ page }) => {
  const errors = await mockApi(page, false, { allProofread: true })
  const scopes: string[][] = []
  let finishOldRequest!: () => void
  const oldRequest = new Promise<void>(resolve => { finishOldRequest = resolve })
  let shouldTimeOut = true
  let shouldDelay = true
  const savedTargets: string[] = []
  await page.route('**/file-records/file-1/segments', route => {
    if (route.request().method() !== 'PUT') return route.fallback()
    const update = route.request().postDataJSON().updates[0]
    savedTargets.push(update.target_text)
    return route.fulfill({ json: { updated_count: 1, conflicts: [], segments: [
      { ...segments[0], target_text: update.target_text, target_html: update.target_html, version: 2 },
    ] } })
  })
  await page.route(/\/translation-memory\/collections\?/, route => {
    const params = new URL(route.request().url()).searchParams
    expect(params.get('source_language')).toBe('en-US')
    expect(params.get('target_language')).toBe('fr-FR')
    return route.fulfill({ json: [{ id: 'extra-a', name: '供应商记忆库' }, { id: 'extra-b', name: '产品记忆库' }] })
  })
  await page.route('**/tm-candidates*', async route => {
    const ids = new URL(route.request().url()).searchParams.getAll('collection_ids')
    scopes.push(ids)
    if (ids.length === 1 && shouldDelay) {
      shouldDelay = false
      await oldRequest
    }
    if (ids.length === 2 && shouldTimeOut) {
      shouldTimeOut = false
      return route.fulfill({ json: { timed_out: true, candidates: [] } })
    }
    return route.fulfill({ json: { candidates: [{
      entry_id: 'entry-1', source_text: 'Source 0', target_text: ids.join(' / ') || '文件默认候选',
      collection_name: ids.length ? '供应商记忆库' : '文件记忆库', score: 1,
    }] } })
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const panelButton = page.getByRole('button', { name: '匹配信息', exact: true })
  await panelButton.click()
  const picker = page.getByTestId('proofreading-tm-collections')
  const candidates = page.getByRole('table', { name: '匹配信息列表' })
  await expect(candidates).toContainText('文件默认候选')
  await picker.click()
  await page.getByRole('option', { name: '供应商记忆库' }).click()
  try {
    await expect.poll(() => scopes).toContainEqual(['extra-a'])
    await page.getByRole('option', { name: '产品记忆库' }).click()
    await picker.getByRole('combobox').press('Escape')
    await expect(page.getByText('记忆库匹配超时。')).toBeVisible()
    await page.getByRole('button', { name: '重试匹配' }).click()
    await expect(candidates).toContainText('extra-a / extra-b')
  } finally {
    finishOldRequest()
  }
  await expect(candidates).toContainText('extra-a / extra-b')
  await page.getByRole('button', { name: '应用', exact: true }).click()
  await expect.poll(() => savedTargets).toContain('extra-a / extra-b')
  const editor = page.getByTestId('segment-target-editor').first()
  await panelButton.click()
  await expect(picker).toHaveCount(0)
  const previousRequestCount = scopes.length
  await editor.focus()
  await page.keyboard.press('Control+1')
  await expect.poll(() => scopes.slice(previousRequestCount)).toContainEqual(['extra-a', 'extra-b'])
  await panelButton.click()
  await expect(candidates).toContainText('extra-a / extra-b')
  const nextSegmentRequest = page.waitForRequest(request =>
    request.url().includes('/segments/segment-1/tm-candidates')
    && new URL(request.url()).searchParams.getAll('collection_ids').join(',') === 'extra-a,extra-b')
  await page.getByTestId('segment-target-editor').last().click()
  await nextSegmentRequest
  await page.getByRole('button', { name: '恢复文件设置' }).click()
  await expect(candidates).toContainText('文件默认候选')
  await expect(picker).toBeVisible()
  expect(errors).toEqual([])
})

test('公式占位符在校对差异渲染和再次保存后保留下划线', async ({ page }) => {
  const errors = await mockApi(page, false, { formula: true })
  const saved: string[] = []
  page.on('request', request => {
    if (request.method() !== 'PUT' && request.method() !== 'POST') return
    const body = request.postDataJSON()
    for (const item of body?.items || body?.segments || body?.updates || []) {
      if (item.sentence_id === 's0' && typeof item.target_text === 'string') saved.push(item.target_text)
    }
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const editor = page.getByTestId('segment-target-editor').first()
  const acceptedText = () => editor.evaluate(element => Array.from(element.childNodes)
    .filter(node => !(node instanceof Element && node.getAttribute('data-revision-type') === 'delete'))
    .map(node => node.textContent || '').join(''))
  await expect(editor).toHaveAttribute('data-revision-visible', 'true')
  expect(await acceptedText()).toBe('⟦MATH_1⟧ Dowel pin')
  await editor.focus()
  await page.keyboard.press('End')
  await page.keyboard.type('!')
  await page.getByTestId('segment-target-editor').last().focus()
  await expect.poll(acceptedText).toBe('⟦MATH_1⟧ Dowel pin!')
  await expect.poll(() => saved).toContain('⟦MATH_1⟧ Dowel pin!')
  expect(errors).toEqual([])
})

test('五种模板按名称区分，独立流程展示准确阶段', async ({ page }) => {
  const errors = await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html')
  await page.getByTestId('project-create-button').click()
  const select = page.getByTestId('project-create-workflow-template')
  await expect(select.locator('option:not([disabled])')).toHaveText(['翻译', '翻译-审校', '翻译-审校-校对', '校对', '对齐-校对'])
  await select.selectOption('proofread_only')
  await expect(page.locator('.workflow-editor__row input')).toHaveValue('校对')
  await expect(page.getByTestId('project-create-source-language')).toHaveCount(0)
  await expect(page.getByText('导入已有对应关系的 Excel 原文列和译文列，直接校对，无需对齐。')).toBeVisible()
  await select.selectOption('proofread')
  await expect(page.locator('.workflow-editor__row input')).toHaveCount(2)
  await expect(page.locator('.workflow-editor__row input').first()).toHaveValue('对齐')
  await expect(page.locator('.workflow-editor__row input').last()).toHaveValue('校对')
  expect(errors).toEqual([])
})

test('纯校对只提供表格列映射', async ({ page }) => {
  await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=pure')
  await expect(page.getByTestId('proofreading-import-spreadsheet')).toBeVisible()
  await expect(page.getByTestId('proofreading-import-document-pair')).toHaveCount(0)
  await expect(page.getByText('原文与译文按行对应，映射列后直接校对，无需对齐。')).toBeVisible()
})

test('含图片模板可显示保留提示并继续配置列映射', async ({ page }) => {
  const errors = await mockApi(page)
  await page.route('**/projects/project-1/proofreading/preview', route => route.fulfill({ json: {
    preview_token: 'template-preview', filename: 'template.xlsx', file_hash: 'template-hash',
    sheets: [{ sheet_index: 0, name: '总表', header_row: 2, max_row: 731, max_column: 23,
      supported: true, blocked_reasons: [],
      capability_message: '支持校对；图片和图表不参与处理，原模板保留，校对结果列追加到工作表末尾。',
      header_candidates: [{ row_index: 2, values: ['中文', '英语'] }],
      columns: [
        { index: 1, letter: 'A', header: '中文', samples: ['文件'], suggested_role: 'source', suggested_language: 'zh-CN' },
        { index: 2, letter: 'B', header: '英语', samples: ['File'], suggested_role: 'target', suggested_language: 'en-US' },
      ],
    }],
  } }))
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=pure')
  await page.locator('input[type="file"][accept=".xlsx"]').setInputFiles({
    name: 'template.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: Buffer.from('mock'),
  })
  await expect(page.getByText('支持校对；图片和图表不参与处理，原模板保留，校对结果列追加到工作表末尾。')).toBeVisible()
  await expect(page.locator('.proofreading-sheet__settings')).toBeVisible()
  await expect(page.locator('.proofreading-sheet__head input')).toBeChecked()
  await page.locator('.proofreading-source-language select').selectOption('zh-CN')
  await expect(page.getByRole('button', { name: '创建校对批次' })).toBeEnabled()
  expect(errors).toEqual([])
})

test('对齐-校对只提供双文档导入', async ({ page }) => {
  await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=combined')
  await expect(page.getByTestId('proofreading-import-document-pair')).toBeVisible()
  await expect(page.getByTestId('proofreading-import-spreadsheet')).toHaveCount(0)
  await expect(page.getByText('分别上传原文与译文，完成对齐后再校对。')).toBeVisible()
})

test('普通工作台保留阶段与状态列，仅校对句段展示建议且手动启动', async ({ page }) => {
  const errors = await mockApi(page)
  const starts: string[] = []
  page.on('request', (request) => { if (request.url().endsWith('/generate')) starts.push(request.url()) })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await expect(page.getByTestId('workflow-proofreading-actions')).toBeVisible()
  await expect(page.locator('.segment-row__workflow-suggestion')).toHaveCount(1)
  await expect(page.locator('.segment-row__cell--workflow')).toHaveCount(2)
  await expect(page.locator('.segment-row__cell--state')).toHaveCount(2)
  await expect(page.locator('.segment-row__cell--original-target')).toHaveCount(2)
  await expect(page.locator('.segment-row__cell--original-target').last()).toHaveText('—')
  const columns = await page.locator('.segment-table-head').evaluate((element) => getComputedStyle(element).gridTemplateColumns.split(' ').length)
  expect(columns).toBe(6)
  expect(starts).toEqual([])
  await page.getByTestId('workflow-proofreading-actions').getByRole('button', { name: '开始 LLM 校对' }).click()
  await expect(page.getByRole('dialog').getByText('校对模型', { exact: true })).toBeVisible()
  expect(errors).toEqual([])
})

test('纯校对工作台阶段编号不包含对齐', async ({ page }) => {
  await mockApi(page, true)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=standalone')
  await expect(page.getByTestId('proofreading-workbench-toolbar')).toBeVisible()
  await expect(page.getByText('阶段 2/2 · 校对（无需对齐）')).toBeVisible()
  await expect(page.getByTestId('proofreading-reopen-alignment-button')).toHaveCount(0)
})

test('显示修订开关的选中状态与实际修订显示一致', async ({ page }) => {
  await mockApi(page, false, { formula: true })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const toggle = page.getByTestId('workflow-proofreading-actions').getByRole('button', { name: '显示修订', exact: true })
  const editor = page.locator('[data-segment-target="true"]').first()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
  await expect(editor).toHaveAttribute('data-revision-visible', 'true')
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-pressed', 'false')
  await expect(editor).toHaveAttribute('data-revision-visible', 'false')
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
  await expect(editor).toHaveAttribute('data-revision-visible', 'true')
})

test('独立纯校对提供带整句批注的 Word 并使用导出队列', async ({ page }) => {
  const errors = await mockApi(page, true)
  const formats: string[] = []
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().endsWith('/export-tasks')) formats.push(request.postDataJSON().format)
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=standalone')
  await page.getByTestId('proofreading-export-button').click()
  const word = page.getByRole('button', { name: /上下对照 Word/ })
  await expect(word).toContainText('修改建议整句批注')
  await expect(page.getByRole('button', { name: /校对版 Excel/ })).toBeVisible()
  const download = page.waitForEvent('download')
  await word.click()
  await download
  expect(formats).toEqual(['proofreading_docx_ordered'])
  expect(errors).toEqual([])
})

test('独立对齐校对的三种 Word 导出均说明包含整句批注', async ({ page }) => {
  const errors = await mockApi(page, true, { documentPair: true })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=standalone')
  await page.getByTestId('proofreading-export-button').click()
  for (const name of [/目标原格式（含修订）/, /源格式双语 Word/, /上下对照 Word/]) {
    await expect(page.getByRole('button', { name })).toContainText('修改建议整句批注')
  }
  expect(errors).toEqual([])
})

test('校对顶部与操作栏提供相同交付格式，普通导出收起保留', async ({ page }) => {
  const errors = await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.getByTestId('workbench-export-button').click()
  const choices = page.getByTestId('workflow-proofreading-export-options')
  await expect(choices.getByRole('button')).toHaveText([
    /Excel 校对报告/, /Word 校对修订版/,
  ])
  await expect(choices.getByRole('button').last()).toBeEnabled()
  await expect(choices.getByRole('button').last()).toContainText('包含修改建议批注')
  const others = page.locator('details.export-dropdown__other')
  await expect(others).not.toHaveAttribute('open', '')
  await expect(page.getByText('按原文件格式导出当前译文')).toBeHidden()
  await others.locator('summary').click()
  await expect(page.getByText('按原文件格式导出当前译文')).toBeVisible()
  await page.getByTestId('workbench-export-button').click()
  await page.getByTestId('workflow-proofreading-export-button').click()
  await expect(choices.getByRole('button')).toHaveText([
    /Excel 校对报告/, /Word 校对修订版/,
  ])
  await expect(page.locator('details.export-dropdown__other')).toHaveCount(0)
  await page.screenshot({ path: '../logs/workflow-proofreading-export-menu.png', fullPage: true })
  expect(errors).toEqual([])
})

test('校对两个入口都使用校对导出队列，运行期间显示共同进度', async ({ page }) => {
  const errors = await mockApi(page)
  const formats: string[] = []
  await page.route('**/proofreading-batches/batch-1/export-tasks', async (route) => {
    formats.push(route.request().postDataJSON().format)
    await route.fulfill({ json: { task_id: 'export-1', status: 'queued', progress: 20 } })
  })
  await page.route('**/file-records/export-tasks/export-1', async (route) => {
    await route.fulfill({ json: { task_id: 'export-1', status: 'completed', progress: 100, filename: '校对.docx' } })
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  for (const [buttonId, format] of [
    ['workbench-export-button', 'proofreading_audit_xlsx'],
    ['workflow-proofreading-export-button', 'proofreading_docx_revisions'],
  ] as const) {
    await page.getByTestId(buttonId).click()
    const download = page.waitForEvent('download')
    await page.getByTestId(`export-${format}`).click()
    await expect(page.getByRole('progressbar', { name: '校对文件导出进度' })).toBeVisible()
    await expect(page.getByTestId('workbench-export-button')).toBeDisabled()
    await download
    await expect(page.getByTestId('workbench-export-button')).toBeEnabled()
  }
  expect(formats).toEqual(['proofreading_audit_xlsx', 'proofreading_docx_revisions'])
  expect(errors).toEqual([])
})

test('缺失 Word 原件时保留 Excel 并展示不可用原因', async ({ page }) => {
  await mockApi(page, false, { wordUnavailable: true })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.getByTestId('workbench-export-button').click()
  await expect(page.getByTestId('export-proofreading_audit_xlsx')).toBeEnabled()
  await expect(page.getByTestId('export-proofreading_docx_revisions')).toBeDisabled()
  await expect(page.getByTestId('workflow-proofreading-export-options')).toContainText('Word 源文件缺失')
})

test('LLM 运行期间两个入口均禁止校对导出', async ({ page }) => {
  await mockApi(page, false, { batchStatus: 'running' })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await expect(page.getByTestId('workflow-proofreading-export-button')).toBeDisabled()
  await page.getByTestId('workbench-export-button').click()
  await expect(page.getByTestId('export-proofreading_audit_xlsx')).toBeDisabled()
  await expect(page.getByTestId('export-proofreading_docx_revisions')).toBeDisabled()
})

test('普通翻译阶段保持原有导出菜单', async ({ page }) => {
  await mockApi(page, false, { normalWorkflow: true })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.getByTestId('workbench-export-button').click()
  await expect(page.getByTestId('workflow-proofreading-export-options')).toHaveCount(0)
  await expect(page.getByText('按原文件格式导出当前译文')).toBeVisible()
  await expect(page.locator('summary', { hasText: '其他导出' })).toHaveCount(0)
})

test('校对导出等待当前人工编辑保存成功', async ({ page }) => {
  await mockApi(page)
  const events: string[] = []
  await page.route('**/file-records/file-1/segments', async (route) => {
    if (route.request().method() !== 'PUT') return route.fallback()
    const update = route.request().postDataJSON().updates[0]
    expect(update.target_text).toBe('Manually saved translation')
    events.push('saved')
    await route.fulfill({ json: { updated_count: 1, conflicts: [], segments: [
      { ...segments[0], target_text: update.target_text, target_html: update.target_html, version: 2 },
    ] } })
  })
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().endsWith('/export-tasks')) events.push('export')
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.locator('[data-segment-target="true"]').first().fill('Manually saved translation')
  await page.getByTestId('workflow-proofreading-export-button').click()
  const download = page.waitForEvent('download')
  await page.getByTestId('export-proofreading_docx_revisions').click()
  await download
  expect(events).toEqual(['saved', 'export'])
})

test('人工编辑保存失败时不创建校对导出任务', async ({ page }) => {
  await mockApi(page)
  const exports: string[] = []
  await page.route('**/file-records/file-1/segments', async (route) => {
    if (route.request().method() !== 'PUT') return route.fallback()
    await route.fulfill({ status: 400, json: { detail: '测试保存失败' } })
  })
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().endsWith('/export-tasks')) exports.push(request.url())
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.locator('[data-segment-target="true"]').first().fill('Unsaved translation')
  await page.getByTestId('workflow-proofreading-export-button').click()
  await page.getByTestId('export-proofreading_audit_xlsx').click()
  await expect(page.getByText('当前编辑尚未保存，已取消导出。', { exact: true })).toBeVisible()
  expect(exports).toEqual([])
})

async function mockBatchPanel(page: Page, options: {
  status?: ProofreadingBatch['status']; failedSegments?: number; documentPair?: boolean; savedModel?: string
} = {}) {
  const errors = await mockApi(page, true)
  const batch: ProofreadingBatch = {
    id: 'batch-1', project_id: 'project-1', filename: '批量校对.xlsx', source_language: 'zh-CN',
    batch_kind: options.documentPair ? 'document_pair' : 'xlsx_columns', workflow_stage: 'proofreading',
    alignment_status: options.documentPair ? 'confirmed' : 'not_applicable',
    status: options.status || 'ready', progress: 0, message: '', error_message: '',
    total_segments: 1820, changed_segments: 11, skipped_segments: 0, failed_segments: options.failedSegments || 0,
    export_status: 'idle', export_progress: 0, export_error_message: '', export_filename: '',
    created_at: null, finished_at: null,
    generation_settings: { provider: 'openrouter', model: options.savedModel ?? 'google/gemini-4-argon',
      user_instructions: '保留原文缩写，统一术语。', actual_provider: 'openrouter', actual_model: 'google/gemini-4-argon' },
    bindings: [{ id: 'binding-1', file_record_id: 'file-1', sheet_index: 0, sheet_name: 'Sheet1',
      header_row: 1, source_column: 1, target_column: 2, output_column: 3, source_header: '原文', target_header: '译文', target_language: 'fr-FR' }],
  }
  const starts: Record<string, unknown>[] = []
  await page.route('**/projects/project-1/proofreading-batches', route => route.fulfill({ json: { items: [batch] } }))
  await page.route('**/proofreading-batches/batch-1/generate', async route => {
    const payload = route.request().postDataJSON()
    starts.push(payload)
    batch.status = 'queued'
    batch.generation_settings = { ...batch.generation_settings, ...payload }
    await route.fulfill({ json: { batch_id: batch.id, status: 'queued' } })
  })
  return { batch, starts, errors }
}

for (const status of ['ready', 'canceled', 'partial_failed'] as const) {
  test(`批量校对 ${status} 必须先配置再确认启动`, async ({ page }) => {
    const { starts, errors } = await mockBatchPanel(page, { status, failedSegments: status === 'partial_failed' ? 3 : 0 })
    await page.goto('/e2e/workflow-proofreading-harness.html?mode=pure')
    const name = status === 'ready' ? '开始 LLM 校对' : status === 'canceled' ? '重新开始校对' : '重试失败项'
    await page.getByRole('button', { name, exact: true }).click()
    const dialog = page.getByRole('dialog', { name: 'LLM 校对设置' })
    await expect(dialog).toBeVisible()
    await expect(dialog.getByLabel('模型提供方')).toHaveValue('openrouter')
    await expect(dialog.locator('.llm-model-select')).toContainText('Gemini 4 Argon')
    await expect(dialog.getByLabel('本批次校对提示词')).toHaveValue('保留原文缩写，统一术语。')
    expect(starts).toEqual([])
    await dialog.getByLabel('模型提供方').selectOption('deepseek')
    await expect(dialog.locator('.llm-model-select')).toContainText('DeepSeek Chat')
    await dialog.getByLabel('本批次校对提示词').fill('  本轮保留缩写，校正法语术语。  ')
    await dialog.getByLabel('全部可校对句段').check()
    await page.getByTestId('batch-confirm-generation').click()
    await expect(dialog).toBeHidden()
    expect(starts).toEqual([{ provider: 'deepseek', model: 'deepseek-chat',
      user_instructions: '本轮保留缩写，校正法语术语。', retry_scope: 'all' }])
    expect(errors).toEqual([])
  })
}

test('双文档批量重试保留历史模型，关闭设置不会调用 LLM', async ({ page }) => {
  const { starts, errors } = await mockBatchPanel(page, {
    documentPair: true, status: 'partial_failed', failedSegments: 7, savedModel: 'saved/custom-model',
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=combined')
  await page.getByRole('button', { name: '校对设置', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'LLM 校对设置' })
  await expect(dialog.locator('.llm-model-select')).toContainText('saved/custom-model')
  await dialog.getByRole('combobox', { name: '校对模型' }).click()
  await expect(page.getByRole('option', { name: /^saved\/custom-model/ })).toContainText('暂无参考报价')
  await dialog.getByRole('combobox', { name: '校对模型' }).press('Escape')
  await expect(dialog.getByLabel('仅重试生成失败项（7 条）')).toBeChecked()
  await dialog.getByRole('button', { name: '取消', exact: true }).click()
  await expect(dialog).toBeHidden()
  expect(starts).toEqual([])
  await page.getByRole('button', { name: '重试失败项', exact: true }).click()
  await page.getByTestId('batch-confirm-generation').click()
  await expect(dialog).toBeHidden()
  expect(starts[0]).toMatchObject({ model: 'saved/custom-model', retry_scope: 'failed_only' })
  expect(errors).toEqual([])
})

test('批量校对提交失败保留弹窗和配置，提交期间阻止重复启动', async ({ page }) => {
  const { starts, errors } = await mockBatchPanel(page)
  let finishRequest: (() => void) | undefined
  const pending = new Promise<void>(resolve => { finishRequest = resolve })
  await page.route('**/proofreading-batches/batch-1/generate', async route => {
    starts.push(route.request().postDataJSON())
    await pending
    await route.fulfill({ status: 409, json: { detail: '已有校对任务正在运行。' } })
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=pure')
  await page.getByRole('button', { name: '开始 LLM 校对', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'LLM 校对设置' })
  await dialog.getByLabel('本批次校对提示词').fill('保留输入的提示词')
  await page.getByTestId('batch-confirm-generation').click()
  await expect(page.getByTestId('batch-confirm-generation')).toBeDisabled()
  await expect(dialog.getByLabel('本批次校对提示词')).toBeDisabled()
  await dialog.getByRole('button', { name: '关闭', exact: true }).click()
  await expect(dialog).toBeVisible()
  expect(starts).toHaveLength(1)
  finishRequest!()
  await expect(dialog.getByRole('alert')).toHaveText('已有校对任务正在运行。')
  await expect(page.getByTestId('batch-confirm-generation')).toBeEnabled()
  await expect(dialog.getByLabel('本批次校对提示词')).toHaveValue('保留输入的提示词')
  expect(errors).toEqual([])
})

test('取消完成后批量入口恢复重新配置且不会自动启动', async ({ page }) => {
  const { batch, starts, errors } = await mockBatchPanel(page, { status: 'canceling' })
  await page.clock.install()
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=pure')
  await expect(page.getByRole('button', { name: '取消中…', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: '重新开始校对', exact: true })).toHaveCount(0)
  batch.status = 'canceled'
  await page.clock.fastForward(2100)
  await page.getByRole('button', { name: '重新开始校对', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'LLM 校对设置' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByLabel('仅重试生成失败项（0 条）')).toBeDisabled()
  expect(starts).toEqual([])
  expect(errors).toEqual([])
})

test('翻译校对和独立校对默认选择 Argon，模型选项保持唯一且名称正确', async ({ page }) => {
  await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.getByTestId('workflow-proofreading-actions').getByRole('button', { name: '开始 LLM 校对' }).click()
  let dialog = page.getByRole('dialog', { name: 'LLM 校对设置' })
  await dialog.getByLabel('模型提供方').selectOption('openrouter')
  await expect(dialog.locator('.llm-model-select')).toContainText('Gemini 4 Argon')
  await dialog.getByRole('combobox', { name: '校对模型' }).click()
  await expect(page.getByRole('option', { name: /^Gemini 4 Argon/ })).toHaveCount(1)
  await expect(page.getByRole('option', { name: /^Gemini 3.8 Flash/ })).toHaveCount(1)
  await dialog.getByRole('combobox', { name: '校对模型' }).press('Escape')
  await dialog.getByRole('button', { name: '取消', exact: true }).click()
  const { starts, errors } = await mockBatchPanel(page, { savedModel: '' })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=pure')
  await page.getByRole('button', { name: '开始 LLM 校对', exact: true }).click()
  dialog = page.getByRole('dialog', { name: 'LLM 校对设置' })
  await expect(dialog.locator('.llm-model-select')).toContainText('Gemini 4 Argon')
  await dialog.getByLabel('模型提供方').selectOption('deepseek')
  await dialog.getByLabel('模型提供方').selectOption('openrouter')
  await expect(dialog.locator('.llm-model-select')).toContainText('Gemini 4 Argon')
  expect(starts).toEqual([])
  expect(errors).toEqual([])
})


test('确认菜单输入范围保持打开，校验范围并在提交后关闭', async ({ page }) => {
  const errors = await mockApi(page)
  const requests: unknown[] = []
  await page.route('**/segments/confirmation', route => {
    requests.push(route.request().postDataJSON())
    return route.fulfill({ json: { updated_count: 2 } })
  })
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const menu = page.locator('.workbench-confirm-menu__dropdown')
  await page.getByTestId('workbench-confirm-menu').click()
  await page.getByRole('spinbutton', { name: '确认范围起始编号' }).click()
  await expect(menu).toBeVisible()
  await page.getByRole('spinbutton', { name: '确认范围起始编号' }).fill('1')
  const end = page.getByRole('spinbutton', { name: '确认范围结束编号' })
  await end.fill('3')
  await page.getByTestId('workbench-confirm-range').click()
  await expect(menu).toBeVisible()
  expect(requests).toEqual([])
  await end.fill('2')
  await end.press('Tab')
  await expect(menu).toBeVisible()
  await page.screenshot({ path: '../logs/workbench-confirm-menu-fixed-20261201.png' })
  await page.getByTestId('workbench-confirm-range').click()
  await expect(menu).toBeHidden()
  expect(requests).toEqual([{ action: 'confirm', range_start: 1, range_end: 2 }])
  await page.getByTestId('workbench-confirm-menu').click()
  await page.getByRole('spinbutton', { name: '确认范围起始编号' }).press('Escape')
  await expect(menu).toBeHidden()
  await page.getByTestId('workbench-confirm-menu').click()
  await page.getByText('source.txt', { exact: true }).click()
  await expect(menu).toBeHidden()
  expect(errors).toEqual([])
})

test('全选本页可切换、显示数量，筛选后清除隐藏选择', async ({ page }) => {
  const errors = await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const selectPage = page.getByTestId('workbench-select-page')
  await selectPage.click()
  await expect(selectPage).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: '取消选择句段', exact: true })).toHaveCount(2)
  await expect(page.getByText('已选 2 条', { exact: true })).toBeVisible()
  await selectPage.click()
  await expect(page.getByRole('button', { name: '取消选择句段', exact: true })).toHaveCount(0)
  await selectPage.click()
  await page.getByRole('button', { name: '取消选择句段', exact: true }).first().click()
  await expect(selectPage).toHaveAttribute('aria-pressed', 'false')
  await expect(page.getByText('已选 1 条', { exact: true })).toBeVisible()
  await page.getByTestId('workbench-clear-selection').click()
  await expect(page.getByTestId('workbench-clear-selection')).toHaveCount(0)
  await selectPage.click()
  await page.route(/\/file-records\/file-1\/segments\?/, route => route.fulfill({ json: {
    segments: [segments[0]], total_segments: 2, matched_segments: 1, skip: 0, limit: 100,
  } }))
  await page.locator('.workbench-stat').first().click()
  await expect(page.getByRole('button', { name: '取消选择句段', exact: true })).toHaveCount(1)
  await expect(page.getByText('已选 1 条', { exact: true })).toBeVisible()
  expect(errors).toEqual([])
})

test('取消全部确认后立即恢复校对入口，并保留译文', async ({ page }) => {
  const errors = await mockApi(page, false, { allProofread: true })
  let confirmed = true
  let submitted = 0
  await page.route('**/segments/confirmation', route => {
    expect(route.request().postDataJSON()).toEqual({ action: 'cancel' })
    confirmed = false
    submitted += 1
    return route.fulfill({ json: { updated_count: 2 } })
  })
  await page.route('**/proofreading-baselines', route => route.fulfill({ json: {
    is_proofreading: false, proofreading_context: { batch_id: 'batch-1', batch_kind: 'workflow_segments',
      workflow_step_id: 'step-2', workflow_stage: 'proofreading', batch_status: 'ready',
      can_generate: !confirmed, eligible_segments: confirmed ? 0 : 2 }, items: [],
  } }))
  await page.route(/\/file-records\/file-1(?:\?.*)?$/, route => route.fulfill({ json: {
    id: 'file-1', filename: 'source.txt', total_segments: 2,
    source_language: 'en-US', target_language: 'fr-FR', can_write: true,
    segments: segments.map(segment => ({ ...segment, status: confirmed ? 'confirmed' : 'none', workflow_step_id: 'step-2' })),
    status_stats: { total: 2, confirmed: confirmed ? 2 : 0, none: confirmed ? 0 : 2, exact: 0, fuzzy: 0 },
    workflow_steps: workflow, workflow_progress: [],
  } }))
  await page.route(/\/file-records\/file-1\/segments\?/, route => route.fulfill({ json: {
    segments: segments.map(segment => ({ ...segment, status: confirmed ? 'confirmed' : 'none', workflow_step_id: 'step-2' })),
    total_segments: 2, matched_segments: 2, skip: 0, limit: 100,
    status_stats: { total: 2, confirmed: confirmed ? 2 : 0, none: confirmed ? 0 : 2, exact: 0, fuzzy: 0 },
  } }))
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const generate = page.getByRole('button', { name: '开始 LLM 校对', exact: true })
  await expect(generate).toBeDisabled()
  await page.getByTestId('workbench-confirm-menu').click()
  await page.getByTestId('workbench-cancel-all-confirmations').click()
  await page.getByRole('button', { name: '取消全部确认', exact: true }).click()
  await expect(generate).toBeEnabled()
  expect(submitted).toBe(1)
  await expect(page.locator('.segment-row__cell--target').first()).toContainText('Traduction 0')
  expect(errors).toEqual([])
})

test('保护开关使用版本校验，保留人工编辑并提供筛选', async ({ page }) => {
  const errors = await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  const first = page.getByTestId('segment-auto-write-protection').first()
  await expect(first).toHaveAttribute('aria-pressed', 'false')
  const request = page.waitForRequest(req => req.url().endsWith('/segments/auto-write-protection') && req.method() === 'POST')
  await first.click()
  expect((await request).postDataJSON()).toEqual({ state: 'protected', items: [{ segment_id: 'segment-0', expected_version: 1 }] })
  await expect(first).toHaveAttribute('aria-pressed', 'true')
  await expect(first).toHaveAttribute('title', /自动修改已保护/)
  await page.screenshot({ path: '../logs/auto-write-protection-workbench.png', fullPage: true })
  await expect(page.locator('.segment-row__cell--target [contenteditable="true"]').first()).toBeVisible()
  const release = page.waitForRequest(req => req.url().endsWith('/segments/auto-write-protection') && req.method() === 'POST')
  await first.click()
  expect((await release).postDataJSON()).toEqual({ state: 'released', items: [{ segment_id: 'segment-0', expected_version: 2 }] })
  await expect(first).toHaveAttribute('aria-pressed', 'false')
  await expect(page.getByRole('button', { name: '保护选中', exact: true })).toBeVisible()
  expect(errors).toEqual([])
})


test('批量保护支持选中行，冲突项保留保护状态', async ({ page }) => {
  await mockApi(page)
  await page.goto('/e2e/workflow-proofreading-harness.html?mode=workbench')
  await page.getByRole('button', { name: '选择句段', exact: true }).first().click()
  const request = page.waitForRequest(req => req.url().endsWith('/segments/auto-write-protection') && req.method() === 'POST')
  await page.getByRole('button', { name: '保护选中', exact: true }).click()
  expect((await request).postDataJSON().state).toBe('protected')
  const toggle = page.getByTestId('segment-auto-write-protection').first()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
  await page.route('**/segments/auto-write-protection', route => route.fulfill({ json: {
    updated_count: 0, items: [{ segment_id: 'segment-0', error: 'version_conflict', current_version: 3 }],
  } }))
  await page.getByRole('button', { name: '解除选中保护', exact: true }).click()
  await expect(page.getByText('1 条句段因权限或版本变化未更新，请刷新后重试。')).toBeVisible()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
})
