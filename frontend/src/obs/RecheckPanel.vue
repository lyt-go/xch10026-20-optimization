<template>
  <section class="obs-panel rc-panel" data-testid="obs-recheck-panel">
    <div class="obs-panel-head">
      <h4>复测凭据流转（执行人确认 → 负责人核准 → 正式交回 → 封孔端送达）</h4>
      <span class="obs-muted">两次封孔演练都从 K12 封孔入口处理：① 只核准未交回；② 已交回但确认没送达</span>
    </div>

    <form class="rc-form" @submit.prevent="onCreateSubmit">
      <label>原凭据
        <input v-model="form.source" data-testid="obs-rc-source" placeholder="G7" />
      </label>
      <label>复测执行人
        <input v-model="form.executor" data-testid="obs-rc-executor" />
      </label>
      <label>复测稳定水位
        <input v-model="form.stableWater" data-testid="obs-rc-stable" />
      </label>
      <label>水位状态
        <input v-model="form.waterState" data-testid="obs-rc-state" />
      </label>
      <label>核准/交回人
        <input v-model="form.leadActor" data-testid="obs-rc-lead-actor" />
      </label>
      <label>送达确认人
        <input v-model="form.deliveryActor" data-testid="obs-rc-delivery-actor" />
      </label>
      <button class="btn primary" type="submit" data-testid="obs-rc-create" :disabled="busy">
        {{ busy ? '处理中…' : '另一人执行复测并确认' }}
      </button>
    </form>
    <p v-if="error" class="error-text" role="alert" data-testid="obs-rc-error">{{ error }}</p>
    <p v-if="notice" class="obs-notice" data-testid="obs-rc-notice">{{ notice }}</p>

    <div v-if="rechecks.length" class="rc-list">
      <article v-for="rc in rechecks" :key="rc.rc_no" class="rc-card" :data-testid="`obs-rc-card-${rc.rc_no}`">
        <header class="rc-card-head">
          <strong data-testid="obs-rc-no">{{ rc.rc_no }}</strong>
          <span class="obs-code-chip">{{ rc.source_credential }} → {{ rc.credential }}</span>
          <span :class="['obs-badge', stageBadgeClass(rc.status)]" data-testid="obs-rc-status">{{ rc.status }}</span>
          <span :class="['obs-badge', rc.delivery_state === '已送达' ? 'badge-done' : rc.delivery_state === '未送达' ? 'badge-danger' : 'badge-info']"
                data-testid="obs-rc-delivery-state">送达：{{ rc.delivery_state }}</span>
        </header>
        <ol class="rc-stages">
          <li v-for="stage in STAGES" :key="stage.key"
              :class="{ done: stageDone(rc, stage.key), current: rc.status === stage.key }"
              :data-testid="`obs-rc-stage-${rc.rc_no}-${stage.key}`">
            {{ stage.label }}
            <em v-if="stage.key === '已核准' && rc.approved_by">· {{ rc.approved_by }}</em>
            <em v-if="stage.key === '已交回' && rc.returned_by">· {{ rc.returned_by }}</em>
          </li>
        </ol>
        <div class="rc-result">
          复测结果：稳定水位 {{ rc.result?.['稳定水位'] || '—' }}，
          初见水位 {{ rc.result?.['初见水位'] || '—' }}，
          {{ rc.result?.['水位状态'] || '' }}（执行人 {{ rc.executor }}）
        </div>
        <div v-if="rc.delivery_attempts?.length" class="rc-attempts" data-testid="obs-rc-attempts">
          <span v-for="(att, idx) in rc.delivery_attempts" :key="idx"
                :class="att.delivered ? 'att-ok' : 'att-fail'">
            送达尝试 {{ idx + 1 }}：{{ att.delivered ? '签收' : '确认没送达' }}（{{ att.actor }}；{{ att.note }}）
          </span>
        </div>
        <div class="rc-actions">
          <button v-if="rc.status === '已执行'" class="btn mini primary"
                  :data-testid="`obs-rc-approve-${rc.rc_no}`" :disabled="busy"
                  @click="approve(rc)">现场复测负责人核准</button>
          <button v-if="rc.status === '已核准'" class="btn mini primary"
                  :data-testid="`obs-rc-return-${rc.rc_no}`" :disabled="busy"
                  @click="doReturn(rc)">正式交回原编录</button>
          <template v-if="rc.status === '已交回' || (rc.status === '已送达' && rc.delivery_state !== '已送达') || rc.delivery_state === '未送达'">
            <button class="btn mini" :data-testid="`obs-rc-deliver-ok-${rc.rc_no}`" :disabled="busy"
                    @click="deliver(rc, true)">确认送达（封孔端签收）</button>
            <button class="btn mini danger" :data-testid="`obs-rc-deliver-fail-${rc.rc_no}`" :disabled="busy"
                    @click="deliver(rc, false)">确认没送达</button>
          </template>
          <span v-if="rc.status === '已送达' && rc.delivery_state === '已送达'" class="obs-ok-text">
            全链路完成：已核准、已交回、封孔端已接件
          </span>
        </div>
      </article>
    </div>
    <p v-else class="obs-muted">该钻孔暂无复测单。</p>
  </section>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  approveRecheck, createRecheck, deliverRecheck, listRechecks, returnRecheck,
  type Recheck,
} from '@/obs/api'

const props = defineProps<{ borehole: string; defaultSource?: string }>()
const emit = defineEmits<{ (e: 'changed'): void }>()

const STAGES = [
  { key: '已执行', label: '执行确认' },
  { key: '已核准', label: '负责人核准' },
  { key: '已交回', label: '正式交回' },
  { key: '已送达', label: '封孔送达' },
] as const

const form = ref({
  source: props.defaultSource ?? 'G7',
  executor: '复测员丁',
  stableWater: '8.88 m',
  initialWater: '8.92 m',
  waterState: '稳定（复测正常）',
  leadActor: '现场复测负责人郑',
  deliveryActor: '封孔端接收人钱',
})

const rechecks = ref<Recheck[]>([])
const busy = ref(false)
const error = ref('')
const notice = ref('')

function messageOf(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

async function reload() {
  try {
    const res = await listRechecks(props.borehole)
    rechecks.value = res.items
  } catch (e) {
    error.value = messageOf(e)
  }
}

watch(() => props.borehole, async (bh) => {
  form.value.source = props.defaultSource ?? (bh === 'K12' ? 'G7' : '')
  error.value = ''
  notice.value = ''
  await reload()
}, { immediate: true })

function stageDone(rc: Recheck, key: string): boolean {
  const order = ['已执行', '已核准', '已交回', '已送达']
  return order.indexOf(rc.status) >= order.indexOf(key)
}

function stageBadgeClass(status: string): string {
  if (status === '已送达') return 'badge-done'
  if (status === '已交回' || status === '已核准') return 'badge-warn'
  return 'badge-info'
}

async function run(action: () => Promise<unknown>, okText: string) {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await action()
    notice.value = okText
    await reload()
    emit('changed')
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

function onCreateSubmit() {
  return run(async () => {
    const res = await createRecheck({
      source_credential: form.value.source.trim(),
      executor: form.value.executor.trim(),
      stable_water: form.value.stableWater.trim(),
      initial_water: form.value.initialWater.trim(),
      water_state: form.value.waterState.trim(),
      note: `复测执行人 ${form.value.executor} 对 ${form.value.source} 执行复测并确认`,
    })
    return res.message
  }, '复测凭据已生成，旧凭据已退出；请继续核准/交回/送达或在编录中改采复测凭据')
}

function approve(rc: Recheck) {
  return run(() => approveRecheck(rc.rc_no, form.value.leadActor), `复测单 ${rc.rc_no} 已核准（尚未正式交回）`)
}

function doReturn(rc: Recheck) {
  return run(() => returnRecheck(rc.rc_no, form.value.leadActor), `复测凭据 ${rc.credential} 已正式交回原编录`)
}

function deliver(rc: Recheck, delivered: boolean) {
  return run(
    () => deliverRecheck(
      rc.rc_no,
      delivered,
      form.value.deliveryActor,
      delivered ? '封孔端核对接件无误并签收' : '接件链路异常，封孔端确认本次没送达',
    ),
    delivered ? '封孔端已确认送达接件' : '已记录“确认没送达”，封孔核验仍会拦截，请重新送达',
  )
}

defineExpose({ reload })
</script>

<style scoped>
.rc-panel { margin: 14px 0; }
.obs-panel { background: #fff; border: 1px solid var(--border, #d8dee6); border-radius: 10px; padding: 14px 16px; margin: 14px 0; }
.obs-panel-head h4 { margin: 0 0 4px; font-size: 15px; color: #1f2937; }
.obs-muted { color: #64748b; font-size: 12px; }
.rc-form { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 10px 0; }
.rc-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #64748b; }
.rc-form input { border: 1px solid #9eafa4; border-radius: 6px; padding: 7px 9px; font: inherit; min-width: 130px; }
.rc-list { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
.rc-card { border: 1px solid #d8dee6; border-radius: 8px; padding: 10px 12px; background: #f8fafc; }
.rc-card-head { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.rc-stages { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; padding: 0; margin: 10px 0; }
.rc-stages li { font-size: 12px; padding: 3px 10px; border-radius: 999px; background: #e5e7eb; color: #6b7280; }
.rc-stages li.done { background: #dcfce7; color: #166534; }
.rc-stages li.current { outline: 2px solid #1f6feb; font-weight: 700; }
.rc-stages em { font-style: normal; opacity: 0.8; }
.rc-result, .rc-attempts { font-size: 12px; color: #374151; margin: 4px 0; display: flex; flex-direction: column; gap: 3px; }
.att-ok { color: #166534; }
.att-fail { color: #b42318; font-weight: 600; }
.rc-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; align-items: center; }
.btn.mini { min-height: 30px; padding: 3px 10px; font-size: 12px; }
.btn.danger { border-color: #fca5a5; color: #b42318; background: #fef2f2; }
.obs-badge { padding: 1px 8px; border-radius: 10px; font-size: 11px; font-weight: 600; }
.badge-done { background: #dcfce7; color: #166534; }
.badge-warn { background: #fef3c7; color: #92400e; }
.badge-danger { background: #fee2e2; color: #b42318; }
.badge-info { background: #dbeafe; color: #1e40af; }
.obs-code-chip { display: inline-flex; align-items: center; gap: 6px; padding: 2px 9px; border-radius: 999px; background: #eef2ff; color: #3730a3; font-size: 12px; font-weight: 600; }
.obs-notice { color: #047857; font-size: 13px; }
.obs-ok-text { color: #166534; font-weight: 600; font-size: 13px; }
</style>
