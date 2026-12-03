<template>
  <section class="obs-panel receipt-panel" data-testid="obs-receipt-panel">
    <div class="obs-panel-head">
      <h4>回执核对（观测选择回执 / 封孔回执；历史编录按原回执核对日期与实际结果）</h4>
    </div>

    <form class="receipt-query" @submit.prevent="viewByNo">
      <input v-model="queryNo" data-testid="obs-receipt-query-input"
             placeholder="输入回执号，如 OBSRCP-K11-20261021-01 / SEAL-K12-..." />
      <button class="btn" type="submit" data-testid="obs-receipt-query">按回执号核对</button>
      <button class="btn ghost" type="button" data-testid="obs-receipt-refresh" @click="reloadList">刷新清单</button>
      <button v-if="historyNo" class="btn ghost" type="button"
              :data-testid="`obs-history-receipt-${historyNo}`" @click="viewReceipt(historyNo)">
        核对历史回执 {{ historyNo }}
      </button>
    </form>
    <p v-if="error" class="error-text" role="alert" data-testid="obs-receipt-error">{{ error }}</p>

    <div class="receipt-layout">
      <ul class="receipt-list" data-testid="obs-receipt-list">
        <li v-for="r in receipts" :key="r.receipt_no">
          <button type="button" class="receipt-list-item"
                  :class="{ active: activeNo === r.receipt_no }"
                  :data-testid="`obs-receipt-item-${r.receipt_no}`"
                  @click="viewReceipt(r.receipt_no)">
            <span class="receipt-kind" :class="r.kind">{{ kindLabel(r.kind) }}</span>
            <strong>{{ r.receipt_no }}</strong>
            <span class="obs-muted">{{ r.borehole }} · {{ r.state }} · {{ r.credential_count }} 项</span>
          </button>
        </li>
        <li v-if="!receipts.length" class="obs-muted">该钻孔暂无回执。</li>
      </ul>

      <div class="receipt-detail" data-testid="obs-receipt-detail">
        <template v-if="detail">
          <header class="receipt-detail-head">
            <div>
              <h5>{{ kindLabel(detail.kind) }} {{ detail.receipt_no }}</h5>
              <p class="obs-muted">
                钻孔 {{ detail.borehole }}<span v-if="detail.comp_no"> · 编录单 {{ detail.comp_no }}</span>
                <span v-if="detail.obs_receipt_no"> · 关联观测回执 {{ detail.obs_receipt_no }}</span>
                · {{ detail.created_at }}
              </p>
            </div>
            <span :class="['obs-badge', detail.state === '已确认' || detail.state === '已完成封孔' ? 'badge-done' : 'badge-warn']"
                  data-testid="obs-receipt-detail-state">{{ detail.state }}</span>
          </header>
          <p v-if="detail.message" class="receipt-message">{{ detail.message }}</p>
          <table class="data-table">
            <thead>
              <tr>
                <th>凭据</th><th>类型</th><th>钻孔</th><th>观测日期</th>
                <th>初见水位</th><th>采用实际结果（稳定水位）</th><th>水位状态</th><th>观测人</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="it in detailItems" :key="it.credential"
                  :data-testid="`obs-receipt-detail-item-${it.credential}`">
                <td><strong>{{ it.credential }}</strong></td>
                <td>{{ it.credential_kind }}</td>
                <td>{{ it.borehole }}</td>
                <td>{{ it.obs_date }}<span v-if="it.recheck_date" class="obs-sub"> / 复测 {{ it.recheck_date }}</span></td>
                <td>{{ it.initial_water || '—' }}</td>
                <td><strong>{{ it.stable_water || '—' }}</strong></td>
                <td>{{ it.water_state || '—' }}</td>
                <td>{{ it.observer || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="detail.conflicts?.length" class="obs-conflicts">
            <h5>回执留存的须复核冲突</h5>
            <p v-for="cf in detail.conflicts" :key="cf.credential + cf.code" class="obs-conflict-line">
              [{{ cf.code }}] {{ cf.credential }}：{{ cf.message }}
            </p>
          </div>
        </template>
        <p v-else class="obs-muted">选择左侧回执，或输入历史回执号核对观测日期与采用的实际结果。</p>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { fetchReceipt, listReceipts, type Receipt, type ReceiptListItem } from '@/obs/api'

const props = defineProps<{ borehole: string; tick?: number; historyNo?: string }>()

const receipts = ref<ReceiptListItem[]>([])
const detail = ref<Receipt | null>(null)
const activeNo = ref('')
const queryNo = ref('')
const error = ref('')

const detailItems = computed(() => detail.value?.items ?? detail.value?.observations ?? [])

function kindLabel(kind: string): string {
  if (kind === 'sealing') return '封孔回执'
  if (kind === 'selection') return '观测选择回执'
  return kind
}

function messageOf(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

async function reloadList() {
  error.value = ''
  try {
    const res = await listReceipts(props.borehole)
    receipts.value = res.items
  } catch (e) {
    error.value = messageOf(e)
  }
}

async function viewReceipt(no: string) {
  error.value = ''
  try {
    const res = await fetchReceipt(no)
    detail.value = res.receipt
    activeNo.value = no
    queryNo.value = no
  } catch (e) {
    error.value = messageOf(e)
  }
}

async function viewByNo() {
  const no = queryNo.value.trim()
  if (!no) return
  await viewReceipt(no)
}

watch(() => props.borehole, async () => {
  detail.value = null
  activeNo.value = ''
  await reloadList()
}, { immediate: true })

watch(() => props.tick, () => {
  void reloadList()
  if (activeNo.value) void viewReceipt(activeNo.value)
})

defineExpose({ reloadList, viewReceipt })
</script>

<style scoped>
.obs-panel { background: #fff; border: 1px solid var(--border, #d8dee6); border-radius: 10px; padding: 14px 16px; margin: 14px 0; }
.obs-panel-head h4 { margin: 0 0 8px; font-size: 15px; }
.obs-muted { color: #64748b; font-size: 12px; }
.receipt-query { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.receipt-query input { flex: 1; min-width: 240px; border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; font: inherit; }
.receipt-layout { display: grid; grid-template-columns: minmax(240px, 320px) 1fr; gap: 12px; align-items: start; }
.receipt-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; max-height: 420px; overflow: auto; }
.receipt-list-item { width: 100%; text-align: left; border: 1px solid #d8dee6; background: #f8fafc; border-radius: 8px; padding: 8px 10px; cursor: pointer; display: flex; flex-direction: column; gap: 3px; font: inherit; }
.receipt-list-item.active { border-color: #1f6feb; box-shadow: 0 0 0 2px rgba(31, 111, 235, 0.15); background: #eff6ff; }
.receipt-kind { align-self: flex-start; font-size: 11px; padding: 1px 8px; border-radius: 10px; font-weight: 700; }
.receipt-kind.selection { background: #dbeafe; color: #1e40af; }
.receipt-kind.sealing { background: #dcfce7; color: #166534; }
.receipt-detail { border: 1px solid #d8dee6; border-radius: 8px; padding: 12px; min-width: 0; }
.receipt-detail-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.receipt-detail-head h5 { margin: 0 0 4px; font-size: 14px; word-break: break-all; }
.receipt-message { font-size: 13px; color: #374151; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 8px 10px; }
.obs-sub { color: #64748b; font-size: 11px; }
.obs-badge { padding: 1px 8px; border-radius: 10px; font-size: 11px; font-weight: 600; white-space: nowrap; }
.badge-done { background: #dcfce7; color: #166534; }
.badge-warn { background: #fef3c7; color: #92400e; }
.obs-conflicts { margin-top: 10px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 10px; }
.obs-conflicts h5 { margin: 0 0 6px; color: #92400e; }
.obs-conflict-line { font-size: 12px; color: #78350f; margin: 3px 0; }
@media (max-width: 900px) { .receipt-layout { grid-template-columns: 1fr; } }
</style>
