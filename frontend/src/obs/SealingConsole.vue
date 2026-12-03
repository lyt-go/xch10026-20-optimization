<template>
  <section class="seal-console" data-testid="seal-console">
    <div class="seal-head">
      <div>
        <h3>钻孔封孔核验入口（观测异常 · 复测交回 · 编录采用 · 送达接件）</h3>
        <p class="seal-hint">
          同一次封孔只核对<strong>本孔原编录回执</strong>是否合法采用了<strong>本孔已核复测凭据</strong>：
          待提交的旧选择不能代替，其他钻孔的复测不能补上；阶段缺失时接口指出异常并指导补办。
        </p>
      </div>
      <div class="seal-borehole-picker">
        <label>封孔钻孔
          <input v-model="borehole" list="seal-borehole-list" data-testid="seal-borehole-input"
                 placeholder="K12" @change="loadPrecheck" />
          <datalist id="seal-borehole-list">
            <option v-for="b in boreholeOptions" :key="b.borehole" :value="b.borehole">
              {{ b.status }} · {{ b.sealed ? '已封孔' : '未封孔' }}
            </option>
          </datalist>
        </label>
        <button class="btn" type="button" data-testid="seal-refresh" :disabled="loading" @click="loadPrecheck">
          重新核验
        </button>
      </div>
    </div>

    <p v-if="error" class="error-text seal-banner-error" role="alert" data-testid="seal-error">{{ error }}</p>

    <div v-if="precheck" class="seal-verdict"
         :class="precheck.already_sealed ? 'verdict-done' : precheck.can_seal ? 'verdict-ok' : 'verdict-block'"
         data-testid="seal-verdict">
      <span class="verdict-icon">{{ precheck.already_sealed ? '✓' : precheck.can_seal ? '✓' : '!' }}</span>
      <div>
        <strong data-testid="seal-verdict-text">
          {{ precheck.already_sealed ? '该孔已完成封孔' : precheck.can_seal ? '封孔核验通过，可以执行封孔' : '封孔核验未通过，须先补办' }}
        </strong>
        <p>{{ precheck.message }}</p>
        <p v-if="precheck.primary_blocker && !precheck.can_seal" class="verdict-primary"
           data-testid="seal-primary-blocker">
          首要阻断：{{ precheck.primary_blocker.label }} —— {{ precheck.primary_blocker.message }}
        </p>
      </div>
      <button v-if="!precheck.already_sealed" class="btn primary seal-execute-btn" type="button"
              data-testid="seal-execute" :disabled="busy || loading || !precheck.can_seal"
              @click="execute">
        {{ busy ? '封孔处理中…' : '执行封孔并出具封孔回执' }}
      </button>
    </div>

    <!-- 核验明细 -->
    <div v-if="precheck" class="seal-checks" data-testid="seal-check-list">
      <article v-for="check in precheck.checks" :key="check.code"
               class="seal-check" :class="{ ok: check.ok, bad: !check.ok }"
               :data-testid="`seal-check-${check.code}`">
        <span class="check-mark">{{ check.ok ? '✓' : '✕' }}</span>
        <div class="check-body">
          <div class="check-label">
            <strong>{{ check.label }}</strong>
            <code class="check-code">{{ check.code }}</code>
          </div>
          <p class="check-message" :data-testid="`seal-check-message-${check.code}`">{{ check.message }}</p>
          <ul v-if="check.guidance?.length" class="check-guidance" :data-testid="`seal-guidance-${check.code}`">
            <li v-for="g in check.guidance" :key="g.endpoint + g.step">
              <span class="guidance-step">第 {{ g.step }} 步</span>
              {{ g.action }}
              <code class="guidance-endpoint">{{ g.endpoint }}</code>
            </li>
          </ul>
        </div>
      </article>
    </div>

    <!-- 补办指引汇总 -->
    <div v-if="precheck?.guidance?.length && !precheck.can_seal" class="seal-guidance-summary"
         data-testid="seal-guidance-summary">
      <h4>补办指引（按顺序处理后回到本入口重新核验）</h4>
      <ol>
        <li v-for="(g, idx) in precheck.guidance" :key="g.endpoint + idx">
          {{ g.action }} <code>{{ g.endpoint }}</code>
        </li>
      </ol>
      <RouterLink class="btn mini" to="/groundwater_obs" data-testid="seal-goto-obs">
        前往水文观测工作台处理复测与编录
      </RouterLink>
    </div>

    <!-- 当前编录实际采用观测（钻孔档案核对） -->
    <div v-if="precheck?.current_compilation" class="seal-comp" data-testid="seal-current-comp">
      <h4>钻孔档案 · 当次编录实际采用的观测记录</h4>
      <div class="seal-comp-meta">
        <span>编录单 <strong>{{ precheck.current_compilation.comp_no }}</strong></span>
        <span>状态 <b :class="precheck.current_compilation.status === '已确认' ? 'obs-ok' : 'obs-warn'">
          {{ precheck.current_compilation.status }}</b></span>
        <span>最新回执 {{ precheck.current_compilation.latest_receipt_no ?? '—' }}
          （{{ precheck.current_compilation.latest_receipt_state ?? '未出具' }}）</span>
      </div>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>实际采用凭据</th><th>类型</th><th>观测日期</th><th>稳定水位（采用结果）</th><th>水位状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="it in precheck.current_compilation.latest_receipt_items ?? []" :key="it.credential"
                :data-testid="`seal-adopted-${it.credential}`">
              <td><strong>{{ it.credential }}</strong></td>
              <td>{{ it.credential_kind }}</td>
              <td>{{ it.obs_date }}</td>
              <td>{{ it.stable_water }}</td>
              <td>{{ it.water_state }}</td>
            </tr>
            <tr v-if="!(precheck.current_compilation.latest_receipt_items?.length)">
              <td colspan="5" class="empty-state">编录尚未提交回执，无实际采用记录可核对</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 跨孔隔离说明 -->
    <div v-if="precheck?.other_borehole_rechecks?.length" class="seal-cross" data-testid="seal-cross-borehole">
      <h4>跨孔复测隔离（以下复测不属于 {{ borehole }}，不能补本孔封孔）</h4>
      <ul>
        <li v-for="o in precheck.other_borehole_rechecks" :key="o.rc_no"
            :data-testid="`seal-cross-${o.borehole}-${o.credential}`">
          {{ o.borehole }} 孔 {{ o.credential }}（{{ o.rc_no }}，{{ o.status }} / 送达 {{ o.delivery_state }}）
          —— {{ o.reason }}
        </li>
      </ul>
    </div>

    <!-- 封孔回执 -->
    <div v-if="sealingReceipt" class="seal-receipt-card" data-testid="seal-receipt-card">
      <h4>封孔回执 {{ sealingReceipt.receipt_no }}</h4>
      <p class="seal-receipt-link" data-testid="seal-receipt-link">
        关联当次观测选择回执：<strong>{{ sealingReceipt.obs_receipt_no }}</strong>；
        关联实际观测凭据：
        <span v-for="c in sealingReceipt.linked_credentials ?? []" :key="c" class="obs-code-chip">{{ c }}</span>
      </p>
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>凭据</th><th>观测日期</th><th>封孔时采用的结果</th></tr></thead>
          <tbody>
            <tr v-for="it in sealingReceipt.observations ?? []" :key="it.credential"
                :data-testid="`seal-receipt-obs-${it.credential}`">
              <td>{{ it.credential }}</td><td>{{ it.obs_date }}</td><td>{{ it.stable_water }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  executeSealing,
  fetchObsContext,
  sealingPrecheck,
  type BoreholeCard,
  type Precheck,
  type Receipt,
} from '@/obs/api'

const props = defineProps<{ defaultBorehole?: string }>()

const borehole = ref(props.defaultBorehole ?? 'K12')
const boreholeOptions = ref<BoreholeCard[]>([])
const precheck = ref<Precheck | null>(null)
const sealingReceipt = ref<Receipt | null>(null)
const loading = ref(false)
const busy = ref(false)
const error = ref('')

function messageOf(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

async function loadContext() {
  try {
    const ctx = await fetchObsContext()
    boreholeOptions.value = ctx.boreholes
    if (!props.defaultBorehole && ctx.scenario?.target_borehole) {
      borehole.value = ctx.scenario.target_borehole
    }
  } catch {
    /* 预检本身会报错 */
  }
}

async function loadPrecheck() {
  const code = borehole.value.trim()
  if (!code) {
    error.value = '请填写要封孔的钻孔编号'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const data = await sealingPrecheck(code)
    precheck.value = data
    sealingReceipt.value = data.sealing_receipt ?? null
  } catch (e) {
    precheck.value = null
    sealingReceipt.value = null
    error.value = messageOf(e)
  } finally {
    loading.value = false
  }
}

async function execute() {
  const code = borehole.value.trim()
  busy.value = true
  error.value = ''
  try {
    const result = await executeSealing(code, '封孔班组（钻孔记录封孔入口）')
    if (!result.ok) {
      precheck.value = result as Precheck
      sealingReceipt.value = null
      error.value = result.message ?? '封孔核验未通过'
    } else {
      sealingReceipt.value = result.sealing_receipt ?? null
      await loadPrecheck()
    }
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  await loadContext()
  await loadPrecheck()
})
</script>

<style scoped>
.seal-console { margin: 12px 0 20px; background: #fff; border: 1px solid var(--border, #d8dee6); border-radius: 12px; padding: 16px; }
.seal-head { display: flex; justify-content: space-between; gap: 14px; align-items: flex-start; flex-wrap: wrap; }
.seal-head h3 { margin: 0 0 6px; font-size: 17px; color: #101828; }
.seal-hint { margin: 0; color: #64748b; font-size: 12.5px; line-height: 1.7; max-width: 820px; }
.seal-borehole-picker { display: flex; gap: 8px; align-items: flex-end; }
.seal-borehole-picker label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #64748b; }
.seal-borehole-picker input { border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; font: inherit; min-width: 150px; }
.seal-banner-error { background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 8px 12px; }
.seal-verdict { display: flex; gap: 12px; align-items: flex-start; border-radius: 10px; padding: 12px 14px; margin: 14px 0; border: 1px solid; }
.verdict-ok { background: #f0fdf4; border-color: #86efac; }
.verdict-block { background: #fef2f2; border-color: #fca5a5; }
.verdict-done { background: #eff6ff; border-color: #93c5fd; }
.verdict-icon { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font-weight: 800; color: #fff; flex: none; }
.verdict-ok .verdict-icon, .verdict-done .verdict-icon { background: #16a34a; }
.verdict-block .verdict-icon { background: #dc2626; }
.seal-verdict strong { font-size: 15px; }
.seal-verdict p { margin: 4px 0 0; font-size: 13px; color: #374151; line-height: 1.6; }
.verdict-primary { color: #b42318 !important; font-weight: 600; }
.seal-execute-btn { margin-left: auto; align-self: center; white-space: nowrap; }
.seal-checks { display: flex; flex-direction: column; gap: 8px; }
.seal-check { display: flex; gap: 10px; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; background: #fafbfc; }
.seal-check.ok { border-color: #bbf7d0; background: #f6fef9; }
.seal-check.bad { border-color: #fecaca; background: #fff7f7; }
.check-mark { width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-weight: 800; font-size: 13px; flex: none; margin-top: 2px; }
.seal-check.ok .check-mark { background: #dcfce7; color: #166534; }
.seal-check.bad .check-mark { background: #fee2e2; color: #b42318; }
.check-label { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.check-code { font-size: 11px; color: #94a3b8; background: #f1f5f9; padding: 1px 6px; border-radius: 4px; }
.check-message { margin: 4px 0 0; font-size: 13px; line-height: 1.6; color: #374151; }
.seal-check.bad .check-message { color: #7f1d1d; }
.check-guidance { margin: 8px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; }
.check-guidance li { font-size: 12.5px; color: #1e40af; line-height: 1.6; }
.guidance-step { display: inline-block; background: #dbeafe; color: #1e40af; border-radius: 6px; padding: 0 6px; margin-right: 6px; font-weight: 700; }
.guidance-endpoint { display: block; margin-top: 2px; font-size: 11px; color: #64748b; word-break: break-all; }
.seal-guidance-summary { margin-top: 12px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 10px; padding: 12px 16px; }
.seal-guidance-summary h4 { margin: 0 0 6px; color: #92400e; font-size: 14px; }
.seal-guidance-summary ol { margin: 0 0 10px; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: #78350f; }
.seal-guidance-summary code { font-size: 11px; background: #fef3c7; padding: 1px 5px; border-radius: 4px; }
.btn.mini { min-height: 30px; padding: 3px 10px; font-size: 12px; text-decoration: none; display: inline-flex; align-items: center; }
.seal-comp, .seal-cross, .seal-receipt-card { margin-top: 16px; }
.seal-comp h4, .seal-cross h4, .seal-receipt-card h4 { margin: 0 0 8px; font-size: 15px; }
.seal-comp-meta { display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; margin-bottom: 8px; color: #374151; }
.obs-ok { color: #166534; }
.obs-warn { color: #92400e; }
.seal-cross ul { margin: 0; padding-left: 20px; font-size: 12.5px; color: #92400e; display: flex; flex-direction: column; gap: 4px; }
.seal-receipt-card { background: #f0fdf4; border: 1px solid #86efac; border-radius: 10px; padding: 12px 14px; }
.seal-receipt-link { font-size: 13px; line-height: 1.8; }
.obs-code-chip { display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px; background: #dcfce7; color: #166534; font-size: 12px; font-weight: 600; margin: 2px 3px 2px 0; }
@media (max-width: 720px) {
  .seal-head { flex-direction: column; }
  .seal-execute-btn { margin-left: 0; width: 100%; }
}
</style>
