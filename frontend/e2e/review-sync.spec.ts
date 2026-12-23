import { test, expect } from '@playwright/test'

for (const merge of [false, true]) {
  test(`${merge ? '合并视图同名句段' : '单文件'}失焦保存、刷新修订并联动拒绝`, async ({ page }) => {
    await page.goto(`/e2e/review-sync-harness.html${merge ? '?merge' : ''}`)
    const first = page.getByTestId('one').locator('input')
    const second = page.getByTestId('two').locator('input')
    await first.fill('B')
    await second.focus()
    await expect(second).toHaveValue('B', { timeout: 10000 })
    await expect(page.getByTestId('trace-two')).toHaveText('A→B')
    const requests = await page.evaluate(() => (window as any).reviewHarness.requests)
    const save = requests.findIndex((r: any) => r.method === 'put' && r.url.endsWith('/segments'))
    const sync = requests.findIndex((r: any) => r.url.includes('/project-sync'))
    expect(sync).toBeGreaterThan(save)
    expect(requests[sync].body).toMatchObject({ mode: 'review', group_id: 'group1', expected_version: 2 })
    await page.getByTestId('two').getByRole('button', { name: '拒绝关联修订' }).click()
    await expect(first).toHaveValue('A')
    await expect(second).toHaveValue('A')
    await expect(page.getByTestId('trace-one')).toHaveText('')
    await expect(page.getByTestId('trace-two')).toHaveText('')
  })
}

test('请求失败保留当前编辑并可重试', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html')
  await expect(page.getByTestId('one')).toBeVisible()
  await page.evaluate(() => (window as any).reviewHarness.setFailure(true))
  await page.getByTestId('one').locator('input').fill('B')
  await page.getByTestId('two').locator('input').focus()
  await expect(page.getByRole('button', { name: '重试修订同步' })).toBeVisible()
  await expect(page.getByTestId('one').locator('input')).toHaveValue('B')
  await page.evaluate(() => (window as any).reviewHarness.setFailure(false))
  await page.getByRole('button', { name: '重试修订同步' }).click()
  await expect(page.getByTestId('two').locator('input')).toHaveValue('B', { timeout: 10000 })
})

test('真实编辑框组合输入结束后失焦只保存一次，随保存提交同步请求', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html?editor')
  const editors = page.getByTestId('segment-target-editor')
  const first = editors.first()
  await first.focus()
  await first.dispatchEvent('compositionstart')
  await first.evaluate(el => {
    el.textContent = '输入法'
    el.dispatchEvent(new InputEvent('input', { isComposing: true, bubbles: true }))
  })
  await editors.nth(1).focus()
  expect(await page.evaluate(() => (window as any).reviewHarness.store.dirtyCount)).toBe(0)
  await first.dispatchEvent('compositionend')
  await expect(first).toHaveText('输入法')
  const requests = await page.evaluate(() => (window as any).reviewHarness.requests)
  const saves = requests.filter((r: any) => r.method === 'put')
  expect(saves).toHaveLength(1)
  expect(saves[0].body.updates[0]).toMatchObject({ target_text: '输入法', sync_on_blur: true })
  expect(requests.some((r: any) => r.url.endsWith('/project-sync'))).toBe(false)
})

test('增量请求中到达的通知会补拉，旧快照不覆盖正在输入的文本', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html?editor')
  await expect(page.getByTestId('segment-target-editor').first()).toBeVisible()
  const result = await page.evaluate(async () => {
    const { store, http } = (window as any).reviewHarness
    const old = { ...store.segments[0] }
    let calls = 0
    let release!: () => void
    const wait = new Promise<void>(r => { release = r })
    const adapter = http.defaults.adapter
    http.defaults.adapter = async (config: any) => {
      if (!config.url.endsWith('/changes')) return adapter(config)
      const first = ++calls === 1
      if (first) await wait
      const remote = first ? old : { ...store.segments[1], version: 2, target_text: '远端译文' }
      return { config, data: { segments: [remote], next_cursor: String(calls) } }
    }
    const initial = store.pollSegmentChanges()
    store.updateTarget('s1', '本地输入')
    await store.pollSegmentChanges()
    await store.pollSegmentChanges()
    release()
    await initial
    await new Promise(resolve => setTimeout(resolve, 30))
    return { calls, texts: store.segments.map((s: any) => s.target_text) }
  })
  expect(result).toEqual({ calls: 2, texts: ['本地输入', '远端译文'] })
})

test('合并视图只更新对应文件的同名句段，保留全局序号', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html?merge&editor')
  await expect(page.getByTestId('segment-target-editor').first()).toBeVisible()
  const result = await page.evaluate(async () => {
    const { store, http } = (window as any).reviewHarness
    store.segments[1].display_index = 111
    const adapter = http.defaults.adapter
    http.defaults.adapter = async (config: any) => {
      if (!config.url.endsWith('/changes')) return adapter(config)
      return { config, data: { segments: [{ ...store.segments[1], version: 2, display_index: 0, target_text: '已同步' }] } }
    }
    await store.pollSegmentChanges()
    return store.segments.map((s: any) => [s.target_text, s.display_index ?? null])
  })
  expect(result).toEqual([['A', null], ['已同步', 111]])
})

test('连续切换时术语请求只查询最后的原文，相同原文复用结果', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html?editor')
  await expect(page.getByTestId('segment-target-editor').first()).toBeVisible()
  const result = await page.evaluate(async () => {
    const { store, http } = (window as any).reviewHarness
    store.fileRecord.term_base_ids = ['base1']
    const adapter = http.defaults.adapter
    const calls: string[] = []
    http.defaults.adapter = async (config: any) => {
      if (config.url !== '/termbase/match') return adapter(config)
      calls.push(config.params.get('text'))
      return { config, data: { matches: [{ term_id: 'm1' }] } }
    }
    store.segments[0].source_text = '旧原文'
    store.setActiveSentence('s1')
    store.setActiveSentence('s2')
    store.setActiveSentence('s2')
    await new Promise(resolve => setTimeout(resolve, 250))
    store.segments[0].source_text = '相同原文'
    store.setActiveSentence('s1')
    return { calls, matches: store.getTermMatches('s1') }
  })
  expect(result).toEqual({ calls: ['相同原文'], matches: [{ term_id: 'm1' }] })
})

test('保存途中继续输入会跟进保存最新版本，协同冲突保留本地内容', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html?editor')
  await expect(page.getByTestId('segment-target-editor').first()).toBeVisible()
  const state = await page.evaluate(async () => {
    const { store, http, requests } = (window as any).reviewHarness
    store.updateTarget('s1', '先输入')
    const saving = store.syncToBackend()
    store.updateTarget('s1', '继续输入')
    const ok = await saving
    const saves = requests.filter((r: any) => r.method === 'put').map((r: any) => r.body.updates[0])
    const adapter = http.defaults.adapter
    http.defaults.adapter = async (config: any) => {
      if (config.method !== 'put') return adapter(config)
      return { config, data: { updated_count: 0, segments: [], conflicts: [{
        sentence_id: 's1', current_target_text: '同事的译文', current_version: 4, conflict_source: 'manual',
      }] } }
    }
    store.updateTarget('s1', '我的修改')
    const conflicting = await store.syncToBackend()
    return { ok, saves, conflicting, conflicts: store.conflictCount, dirty: store.dirtyCount,
      target: store.segments[0].target_text }
  })
  expect(state.saves.map((s: any) => [s.target_text, s.base_version])).toEqual([['先输入', 1], ['继续输入', 2]])
  expect(state).toMatchObject({ ok: true, conflicting: false, conflicts: 1, dirty: 1, target: '我的修改' })
})

test('全选删除后失焦保存空译文，不写入浏览器占位换行', async ({ page }) => {
  await page.goto('/e2e/review-sync-harness.html?editor')
  const editors = page.getByTestId('segment-target-editor')
  await editors.first().focus()
  await editors.first().press('Control+a')
  await editors.first().press('Backspace')
  await editors.nth(1).focus()
  const target = await page.evaluate(() => (window as any).reviewHarness.requests.find((r: any) => r.method === 'put')?.body.updates[0].target_text)
  expect(target).toBe('')
})
