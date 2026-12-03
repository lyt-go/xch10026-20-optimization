<template>
  <section class="obs-console" data-testid="obs-console">
    <div class="obs-console-head">
      <div>
        <h3>观测筛选 · 跨页选择 · 编录选择回执</h3>
        <p class="obs-hint">
          工长按「一口钻孔 + 观测日期范围」挑待复测记录，勾选凭据跨页保留；
          编录员采用时登记具体凭据（G7 旧凭据与复测版 G7-R 是两个凭据，选旧的不会自动取得复测版）；
          提交编录即产生观测选择回执。
        </p>
      </div>
      <div class="obs-head-actions">
        <button class="btn" type="button" data-testid="obs-reset-scenario" :disabled="busy" @click="resetScenario">
          重置 K12 演练数据
        </button>
      </div>
    </div>

    <!-- 筛选与稳定分页 -->
    <form class="obs-filter" @submit.prevent="search">
      <label class="obs-field">
        <span>钻孔编号（一口孔）</span>
        <input v-model="borehole" list="obs-borehole-list" data-testid="obs-filter-borehole"
               placeholder="如 K12" autocomplete="off" />
        <datalist id="obs-borehole-list">
          <option v-for="b in context?.boreholes ?? []" :key="b.borehole" :value="b.borehole">
            {{ b.status }} · 观测 {{ b.obs_count }} 条 · 异常 {{ b.abnormal_count }}
          </option>
        </datalist>
      </label>
      <label class="obs-field">
        <span>观测日期起</span>
        <input v-model="dateFrom" type="date" data-testid="obs-filter-date-from" />
      </label>
      <label class="obs-field">
        <span>观测日期止</span>
        <input v-model="dateTo" type="date" data-testid="obs-filter-date-to" />
      </label>
      <label class="obs-field obs-size-field">
        <span>每页条数（同一孔两页）</span>
        <select v-model.number="size" data-testid="obs-page-size">
          <option :value="5">5 条 / 页</option>
          <option :value="10">10 条 / 页</option>
          <option :value="20">20 条 / 页</option>
        </select>
      </label>
      <button class="btn primary" type="submit" data-testid="obs-query" :disabled="loading">筛选查询</button>
      <button class="btn ghost" type="button" data-testid="obs-filter-reset" @click="resetFilters">重置条件</button>
    </form>

    <!-- 跨页选择条 -->
    <div class="obs-cart" data-testid="obs-selection-bar">
      <div class="obs-cart-head">
        <strong>跨页已选具体凭据：{{ selectedCodes.length }} 项</strong>
        <span class="obs-cart-tools">
          <button class="link" type="button" data-testid="obs-inspect" @click="refreshInspection(true)">
            核对当前有效性与退出原因
          </button>
          <button class="link" type="button" data-testid="obs-select-clear" @click="clearCart">清空选择</button>
        </span>
      </div>
      <div class="obs-cart-codes">
        <span v-for="code in selectedCodes" :key="code" class="obs-code-chip"
              :class="{ stale: exitedCodeSet.has(code) }" :data-testid="`obs-selected-${code}`">
          {{ code }}
          <em v-if="exitedMap[code]" class="obs-exit-tag">已退出，替代 {{ exitedMap[code].replacement }}</em>
          <button type="button" class="obs-chip-x" :data-testid="`obs-remove-${code}`"
                  :aria-label="`移除 ${code}`" @click="removeCartCode(code)">×</button>
        </span>
        <span v-if="!selectedCodes.length" class="obs-muted">
          尚未选择：在下方表格勾选凭据；翻到第二页后已选仍保留（选择按凭据编号保存）。
        </span>
      </div>
      <div v-if="inspection" class="obs-inspect" data-testid="obs-inspection-result">
        <p class="obs-inspect-summary">{{ inspection.message }}</p>
        <ul v-if="inspection.exited.length" class="obs-exit-list">
          <li v-for="e in inspection.exited" :key="e.credential" class="obs-exit-reason"
              :data-testid="`obs-exit-${e.credential}`">
            <strong>{{ e.credential }}</strong>：{{ e.exit_reason }}
            <button v-if="e.replacement" class="btn mini primary" type="button"
                    :data-testid="`obs-use-replacement-${e.credential}`"
                    @click="replaceCartCode(e.credential, e.replacement)">
              改选有效凭据 {{ e.replacement }}
            </button>
          </li>
        </ul>
      </div>
      <div class="obs-cart-actions">
        <button class="btn" type="button" data-testid="obs-adopt" :disabled="busy || !selectedCodes.length"
                @click="adoptSelection">
          {{ compNo ? '把所选凭据登记进当前编录' : '登记采用所选凭据（创建编录）' }}
        </button>
        <button class="btn primary" type="button" data-testid="obs-submit" :disabled="busy || !compNo"
                @click="submitCurrent">
          提交编录 · 生成观测选择回执
        </button>
        <span v-if="compNo" class="obs-comp-no" data-testid="obs-comp-no">
          当前编录 <strong>{{ compNo }}</strong> · {{ comp?.status ?? '已登记' }}
        </span>
      </div>
    </div>

    <p v-if="error" class="error-text obs-banner" role="alert" data-testid="obs-error">{{ error }}</p>
    <p v-if="notice" class="obs-notice-banner" data-testid="obs-notice">{{ notice }}</p>

    <!-- 观测表 -->
    <div class="table-scroll obs-table-scroll">
      <table class="data-table obs-table">
        <thead>
          <tr>
            <th class="col-check">选</th>
            <th>凭据编号</th>
            <th>钻孔</th>
            <th>观测日期</th>
            <th>稳定水位</th>
            <th>状态</th>
            <th>当前有效性 / 退出原因</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in pageData?.items ?? []" :key="row.id"
              :data-testid="`obs-row-${row.id}`" :data-row-credential="row.credential"
              :class="{ 'obs-row-stale': !row.valid }">
            <td class="col-check">
              <input type="checkbox" class="obs-check"
                     :checked="isSelected(row.credential)"
                     :data-testid="`obs-check-${row.credential}`"
                     @change="toggleRow(row)" />
            </td>
            <td>
              <strong :data-testid="`obs-credential-${row.credential}`">{{ row.credential }}</strong>
              <span class="obs-kind" :class="{ recheck: row.credential_kind === '复测凭据' }">{{ row.credential_kind }}</span>
              <span v-if="row.abnormal" class="obs-abnormal-dot" title="异常观测">!</span>
            </td>
            <td>{{ row.borehole }}</td>
            <td>
              {{ row.obs_date || '—' }}
              <span v-if="row.recheck_date" class="obs-sub">复测 {{ row.recheck_date }}</span>
            </td>
            <td>{{ row.stable_water || '—' }}</td>
            <td><span :class="['obs-badge', statusBadgeClass(row.status)]">{{ row.status }}</span></td>
            <td class="obs-validity-cell">
              <span v-if="row.valid" class="obs-valid">有效，可计入本次编录</span>
              <span v-else class="obs-invalid" :data-testid="`obs-row-exit-${row.credential}`"
                    :title="row.exit_reason ?? ''">{{ row.exit_reason }}</span>
            </td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`obs-toggle-${row.credential}`"
                      @click="toggleRow(row)">
                {{ isSelected(row.credential) ? '取消选择' : '选择' }}
              </button>
            </td>
          </tr>
          <tr v-if="loading">
            <td colspan="8" class="empty-state">正在按稳定顺序读取观测…</td>
          </tr>
          <tr v-else-if="!pageData?.items?.length">
            <td colspan="8" class="empty-state">当前钻孔与日期范围内没有观测凭据</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 分页 -->
    <div class="obs-pager" data-testid="obs-pager">
      <button class="btn" type="button" data-testid="obs-page-prev"
              :disabled="loading || !(pageData?.has_prev ?? page > 1)" @click="goPage(page - 1)">
        上一页
      </button>
      <span class="obs-page-info" data-testid="obs-page-info">
        第 {{ pageData?.page ?? page }} / {{ pageData?.page_count ?? 1 }} 页 · 共 {{ pageData?.total ?? 0 }} 条
      </span>
      <button class="btn" type="button" data-testid="obs-page-next"
              :disabled="loading || !pageData?.has_next" @click="goPage(page + 1)">
        下一页
      </button>
      <span class="obs-order-note">{{ pageData?.order_by ?? '排序稳定，翻页不漂移' }}</span>
    </div>

    <!-- 当前编录 + 最新回执 + 冲突再确认 -->
    <div v-if="comp" class="obs-panel" data-testid="obs-comp-panel">
      <div class="obs-panel-head">
        <h4>本次编录与观测选择回执（提交后在钻孔档案据此核对实际采用记录）</h4>
      </div>
      <div class="obs-comp-meta">
        <span>编录单 <strong data-testid="obs-comp-detail-no">{{ comp.comp_no }}</strong></span>
        <span>状态 <b :class="comp.status === '已确认' ? 'obs-ok-text' : 'obs-warn-text'"
                  data-testid="obs-comp-status">{{ comp.status }}</b></span>
        <span>范围 {{ comp.date_from || '不限' }} ~ {{ comp.date_to || '不限' }}</span>
        <span>编录员 {{ comp.actor }}</span>
      </div>
      <div class="obs-adopted-chips" data-testid="obs-adopted-list">
        <span v-for="a in comp.adopted" :key="a.credential" class="obs-code-chip"
              :class="{ stale: compExitedSet.has(a.credential) }"
              :data-testid="`obs-adopted-chip-${a.credential}`">
          {{ a.credential }}
          <em>{{ a.obs_date }} · {{ a.stable_water }}</em>
        </span>
      </div>

      <div v-if="comp.latest_receipt" class="obs-receipt-card"
           :data-testid="`obs-latest-receipt-${comp.latest_receipt.receipt_no}`">
        <div class="obs-receipt-head">
          <strong>观测选择回执 {{ comp.latest_receipt.receipt_no }}</strong>
          <span :class="['obs-badge', receiptStateClass(comp.latest_receipt.state)]"
                data-testid="obs-receipt-state">{{ comp.latest_receipt.state }}</span>
          <span class="obs-muted">出具时间 {{ comp.latest_receipt.created_at }}</span>
        </div>
        <div class="table-scroll">
          <table class="data-table obs-receipt-table">
            <thead>
              <tr><th>采用凭据</th><th>类型</th><th>观测日期</th><th>采用的实际结果</th><th>水位状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="it in comp.latest_receipt.items" :key="it.credential"
                  :data-testid="`obs-receipt-item-${it.credential}`">
                <td><strong>{{ it.credential }}</strong></td>
                <td>{{ it.credential_kind }}</td>
                <td>{{ it.obs_date }}</td>
                <td>{{ it.stable_water }}</td>
                <td>{{ it.water_state }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="comp.latest_receipt.conflicts?.length" class="obs-conflicts" data-testid="obs-conflict-list">
          <h5>收到须复核结果：保留其他已选，调整冲突凭据后重新确认</h5>
          <div v-for="cf in comp.latest_receipt.conflicts" :key="`${cf.credential}-${cf.code}`"
               class="obs-conflict-item" :data-testid="`obs-conflict-${cf.credential}`">
            <p><strong>{{ cf.credential }}</strong>（{{ cf.code }}）：{{ cf.message }}</p>
            <div class="obs-conflict-actions">
              <button v-if="cf.can_adjust_to" class="btn mini primary" type="button"
                      :data-testid="`obs-adjust-reconfirm-${cf.credential}`" :disabled="busy"
                      @click="adjustAndReconfirm(cf)">
                保留其他已选，改采 {{ cf.can_adjust_to }} 并重新确认
              </button>
              <button class="btn mini" type="button"
                      :data-testid="`obs-drop-conflict-${cf.credential}`" :disabled="busy"
                      @click="dropConflictAndReconfirm(cf)">
                移除 {{ cf.credential }} 后重新确认
              </button>
            </div>
          </div>
        </div>
      </div>
      <p v-else class="obs-muted" data-testid="obs-no-receipt">
        编录单已登记具体凭据，尚未提交；点击「提交编录 · 生成观测选择回执」。
      </p>
    </div>

    <RecheckPanel :borehole="activeBorehole" :default-source="context?.scenario.target_credential ?? 'G7'"
                 @changed="refreshAfterWorkflowChange" />
    <ReceiptPanel :borehole="activeBorehole" :tick="receiptTick"
                  :history-no="context?.scenario.history_receipt_no ?? ''" />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import RecheckPanel from './RecheckPanel.vue'
import ReceiptPanel from './ReceiptPanel.vue'
import {
  adoptCredentials,
  createCompilation,
  fetchCompilation,
  fetchObservations,
  fetchObsContext,
  inspectSelection,
  listCompilations,
  reconfirmCompilation,
  resetObsScenario,
  submitCompilation,
  type Conflict,
  type CompDetail,
  type Inspection,
  type ObsContext,
  type ObsItem,
  type ObsPage,
} from '@/obs/api'
import { useCrossPageSelection } from '@/obs/selection'

const {
  selectedCodes,
  isSelected,
  toggleSelection,
  removeSelection,
  setSelection,
  clearSelection,
} = useCrossPageSelection()

const context = ref<ObsContext | null>(null)
const borehole = ref('K12')
const activeBorehole = ref('K12')
const dateFrom = ref('2026-11-01')
const dateTo = ref('2026-11-30')
const size = ref(5)
const page = ref(1)

const pageData = ref<ObsPage | null>(null)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const inspection = ref<Inspection | null>(null)

const comp = ref<CompDetail | null>(null)
const compNo = ref('')
const receiptTick = ref(0)

let listSeq = 0
let inspectSeq = 0

const exitedMap = computed<Record<string, Inspection['exited'][number]>>(() => {
  const map: Record<string, Inspection['exited'][number]> = {}
  for (const e of inspection.value?.exited ?? []) map[e.credential] = e
  return map
})
const exitedCodeSet = computed(() => new Set(Object.keys(exitedMap.value)))
const compExitedSet = computed(() => {
  const set = new Set<string>()
  for (const e of comp.value?.selection_validity?.exited ?? []) set.add(e.credential)
  return set
})

function messageOf(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

function statusBadgeClass(status: string): string {
  if (status === '异常水位') return 'badge-danger'
  if (status === '已确认' || status === '已复测') return 'badge-done'
  if (status === '已观测' || status === '已执行') return 'badge-warn'
  return 'badge-info'
}

function receiptStateClass(state: string): string {
  if (state === '已确认' || state === '已完成封孔') return 'badge-done'
  if (state === '须复核') return 'badge-warn'
  return 'badge-info'
}

async function loadContext() {
  try {
    context.value = await fetchObsContext()
  } catch (e) {
    error.value = messageOf(e)
  }
}

async function reloadList() {
  const seq = ++listSeq
  loading.value = true
  try {
    const data = await fetchObservations({
      borehole: borehole.value.trim(),
      date_from: dateFrom.value,
      date_to: dateTo.value,
      page: page.value,
      size: size.value,
      selected: selectedCodes.value,
    })
    if (seq !== listSeq) return
    pageData.value = data
  } catch (e) {
    if (seq === listSeq) error.value = messageOf(e)
  } finally {
    if (seq === listSeq) loading.value = false
  }
}

async function refreshInspection(manual = false) {
  const codes = [...selectedCodes.value]
  if (!codes.length) {
    inspection.value = null
    return
  }
  const seq = ++inspectSeq
  try {
    const result = await inspectSelection({
      borehole: borehole.value.trim(),
      date_from: dateFrom.value,
      date_to: dateTo.value,
      credentials: codes,
    })
    if (seq === inspectSeq) inspection.value = result
  } catch (e) {
    if (manual) error.value = messageOf(e)
  }
}

async function search() {
  error.value = ''
  notice.value = ''
  page.value = 1
  activeBorehole.value = borehole.value.trim() || 'K12'
  await Promise.all([reloadList(), refreshInspection()])
  await loadLatestComp()
}

function resetFilters() {
  const d = context.value?.default_filter
  borehole.value = d?.borehole ?? 'K12'
  dateFrom.value = d?.date_from ?? '2026-11-01'
  dateTo.value = d?.date_to ?? '2026-11-30'
  size.value = d?.size ?? 5
  page.value = 1
  void search()
}

function goPage(target: number) {
  const max = pageData.value?.page_count ?? 1
  const next = Math.min(Math.max(1, target), max)
  if (next === page.value) return
  page.value = next
  void reloadList()
}

function toggleRow(row: ObsItem) {
  toggleSelection(row.credential)
  void refreshInspection()
}

function removeCartCode(code: string) {
  removeSelection(code)
  void refreshInspection()
}

function clearCart() {
  clearSelection()
  inspection.value = null
}

function replaceCartCode(oldCode: string, newCode: string) {
  setSelection(selectedCodes.value.map((c) => (c === oldCode ? newCode : c)))
  void refreshInspection()
}

async function loadLatestComp() {
  try {
    const res = await listCompilations(activeBorehole.value)
    const latest = res.items[0]
    if (latest) {
      const detail = await fetchCompilation(latest.comp_no)
      comp.value = detail.comp
      compNo.value = detail.comp.comp_no
    } else {
      comp.value = null
      compNo.value = ''
    }
  } catch {
    /* 没有编录单时静默 */
  }
}

async function adoptSelection() {
  if (!selectedCodes.value.length) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const codes = [...selectedCodes.value]
    if (!compNo.value) {
      const created = await createCompilation({
        borehole: borehole.value.trim() || activeBorehole.value,
        date_from: dateFrom.value,
        date_to: dateTo.value,
        actor: '编录员孙编录',
        credentials: codes,
      })
      comp.value = created.comp
      compNo.value = created.comp.comp_no
      notice.value = created.message
    } else {
      const res = await adoptCredentials(compNo.value, codes, '编录员孙编录')
      comp.value = res.comp
      notice.value = res.message
    }
    receiptTick.value += 1
    await refreshInspection(true)
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

async function submitCurrent() {
  if (!compNo.value) {
    await adoptSelection()
    if (!compNo.value) return
  }
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const res = await submitCompilation(compNo.value, { actor: '编录员孙编录' })
    comp.value = res.comp
    notice.value = res.message
    receiptTick.value += 1
    await Promise.all([reloadList(), refreshInspection()])
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

function codesFromLatestReceipt(): string[] {
  return (
    comp.value?.latest_receipt?.items.map((i) => i.credential)
    ?? comp.value?.adopted.map((a) => a.credential)
    ?? [...selectedCodes.value]
  )
}

async function doReconfirm(codes: string[], successText: string) {
  if (!compNo.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const res = await reconfirmCompilation(compNo.value, {
      credentials: codes,
      actor: '编录员孙编录',
    })
    comp.value = res.comp
    notice.value = res.message || successText
    receiptTick.value += 1
    setSelection(codes)
    await Promise.all([reloadList(), refreshInspection()])
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

function adjustAndReconfirm(cf: Conflict) {
  if (!cf.can_adjust_to) return
  const replacement = cf.can_adjust_to
  const adjusted = codesFromLatestReceipt().map((c) => (c === cf.credential ? replacement : c))
  return doReconfirm(adjusted, `已保留其他已选并改采 ${replacement}，回执重新确认`)
}

function dropConflictAndReconfirm(cf: Conflict) {
  const adjusted = codesFromLatestReceipt().filter((c) => c !== cf.credential)
  if (!adjusted.length) {
    error.value = '不能移除全部凭据：本次编录至少保留一条观测'
    return
  }
  return doReconfirm(adjusted, `已移除 ${cf.credential} 并重新确认`)
}

async function refreshAfterWorkflowChange() {
  await Promise.all([reloadList(), refreshInspection()])
  if (compNo.value) {
    try {
      const detail = await fetchCompilation(compNo.value)
      comp.value = detail.comp
    } catch {
      /* 编录可能已被重置 */
    }
  }
  receiptTick.value += 1
}

async function resetScenario() {
  if (!window.confirm('确定重置 K12/G7 演练场景？编录、复测与封孔回执将清空并恢复初始两页数据。')) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await resetObsScenario()
    clearSelection()
    inspection.value = null
    comp.value = null
    compNo.value = ''
    receiptTick.value += 1
    page.value = 1
    borehole.value = 'K12'
    activeBorehole.value = 'K12'
    dateFrom.value = '2026-11-01'
    dateTo.value = '2026-11-30'
    size.value = 5
    notice.value = '场景已重置：K12 恢复 7 条两页观测，G7 回到异常待复测初始状态'
    await loadContext()
    await reloadList()
    await loadLatestComp()
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  await loadContext()
  await Promise.all([reloadList(), refreshInspection()])
  await loadLatestComp()
})
</script>

<style scoped>
.obs-console { margin: 12px 0 20px; }
.obs-console-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
.obs-console-head h3 { margin: 0 0 6px; font-size: 17px; color: #101828; }
.obs-hint { margin: 0; color: #64748b; font-size: 12.5px; max-width: 920px; line-height: 1.7; }
.obs-filter { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; background: #fff; border: 1px solid var(--border, #d8dee6); border-radius: 10px; padding: 12px 14px; margin: 12px 0; }
.obs-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #64748b; }
.obs-field input, .obs-field select { border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; font: inherit; min-width: 150px; background: #fff; }
.obs-size-field select { min-width: 130px; }
.obs-cart { background: #f8fafc; border: 1px solid #c7d2fe; border-radius: 10px; padding: 12px 14px; margin: 12px 0; }
.obs-cart-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
.obs-cart-tools { display: flex; gap: 14px; }
.obs-cart-codes { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; min-height: 24px; }
.obs-code-chip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; background: #eef2ff; color: #3730a3; font-size: 12px; font-weight: 600; }
.obs-code-chip em { font-style: normal; font-weight: 400; color: #6366f1; }
.obs-code-chip.stale { background: #fee2e2; color: #b42318; }
.obs-code-chip.stale em { color: #b42318; }
.obs-chip-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 14px; line-height: 1; padding: 0 2px; }
.obs-exit-tag { font-size: 11px; }
.obs-inspect { background: #fff; border: 1px solid #dbeafe; border-radius: 8px; padding: 8px 12px; margin: 6px 0; font-size: 13px; }
.obs-inspect-summary { margin: 2px 0; font-weight: 600; color: #1e40af; }
.obs-exit-list { margin: 6px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; }
.obs-exit-reason { color: #7f1d1d; font-size: 12.5px; line-height: 1.6; }
.obs-cart-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 6px; }
.obs-comp-no { font-size: 12.5px; color: #374151; }
.obs-banner { background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 8px 12px; font-size: 13px; }
.obs-notice-banner { background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; border-radius: 8px; padding: 8px 12px; font-size: 13px; }
.obs-table-scroll { margin-top: 4px; }
.obs-table .col-check { width: 40px; text-align: center; }
.obs-check { width: 16px; height: 16px; cursor: pointer; }
.obs-kind { display: inline-block; margin-left: 6px; font-size: 10.5px; padding: 0 6px; border-radius: 8px; background: #e5e7eb; color: #4b5563; vertical-align: middle; }
.obs-kind.recheck { background: #dcfce7; color: #166534; }
.obs-abnormal-dot { display: inline-block; width: 9px; height: 9px; background: #ef4444; border-radius: 50%; margin-left: 6px; vertical-align: middle; }
.obs-sub { display: block; color: #64748b; font-size: 11px; }
.obs-badge { padding: 1px 8px; border-radius: 10px; font-size: 11px; font-weight: 700; white-space: nowrap; }
.badge-done { background: #dcfce7; color: #166534; }
.badge-warn { background: #fef3c7; color: #92400e; }
.badge-danger { background: #fee2e2; color: #b42318; }
.badge-info { background: #dbeafe; color: #1e40af; }
.obs-valid { color: #166534; font-size: 12px; }
.obs-invalid { color: #b42318; font-size: 12px; line-height: 1.5; display: inline-block; max-width: 320px; }
.obs-row-stale { background: #fff7f7; }
.obs-pager { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 12px 0; }
.obs-page-info { font-size: 13px; font-weight: 600; color: #374151; }
.obs-order-note { color: #94a3b8; font-size: 12px; }
.obs-panel { background: #fff; border: 1px solid var(--border, #d8dee6); border-radius: 10px; padding: 14px 16px; margin: 14px 0; }
.obs-panel-head h4 { margin: 0; font-size: 15px; }
.obs-comp-meta { display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; color: #374151; margin: 10px 0; }
.obs-warn-text { color: #92400e; }
.obs-ok-text { color: #166534; }
.obs-adopted-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.obs-receipt-card { border: 1px solid #bbf7d0; background: #f0fdf4; border-radius: 10px; padding: 12px; }
.obs-receipt-head { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 8px; }
.obs-receipt-head strong { font-size: 14px; }
.obs-receipt-table { background: #fff; }
.obs-conflicts { margin-top: 10px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 10px 12px; }
.obs-conflicts h5 { margin: 0 0 8px; color: #92400e; font-size: 13.5px; }
.obs-conflict-item { background: #fff; border: 1px solid #fde68a; border-radius: 6px; padding: 8px 10px; margin-bottom: 8px; }
.obs-conflict-item p { margin: 0 0 8px; font-size: 13px; color: #78350f; line-height: 1.6; }
.obs-conflict-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.btn.mini { min-height: 30px; padding: 3px 10px; font-size: 12px; }
.obs-muted { color: #64748b; font-size: 12.5px; }
@media (max-width: 720px) {
  .obs-field input, .obs-field select { min-width: 120px; width: 100%; }
  .obs-field { flex: 1 1 140px; }
  .obs-console-head { flex-direction: column; }
}
</style>
