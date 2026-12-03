/** 观测编录工作流接口封装：与 /api/obs/* 后端契约一一对应。 */
import { request } from '@/api/client'

export interface ObsFilter {
  borehole: string
  date_from: string
  date_to: string
}

export interface ObsItem {
  id: number
  credential: string
  credential_kind: string
  credential_version: number
  rev: number
  borehole: string
  obs_date: string
  recheck_date: string
  initial_water: string
  stable_water: string
  water_temp: string
  observer: string
  water_state: string
  remark: string
  status: string
  abnormal: boolean
  credential_state: string
  superseded_by: string
  recheck_no: string
  linked_source: string
  valid: boolean
  reason_code: string | null
  exit_reason: string | null
  replacement: string | null
  selected: boolean
}

export interface ObsPage {
  ok: boolean
  items: ObsItem[]
  total: number
  page: number
  size: number
  page_count: number
  has_prev: boolean
  has_next: boolean
  order_by: string
  filters: ObsFilter
}

export interface BoreholeCard {
  borehole: string
  name: string
  status: string
  depth: string
  abnormal_flag: boolean
  obs_count: number
  abnormal_count: number
  credential_count: number
  has_compilation: boolean
  latest_comp_no: string | null
  sealed: boolean
  sealing_receipt_no: string | null
}

export interface ScenarioCoordinates {
  target_borehole: string
  target_credential: string
  recheck_credential: string
  decoy_borehole: string
  history_borehole: string
  history_receipt_no: string
}

export interface EventRow {
  ts: string
  kind: string
  ref: string | null
  actor: string | null
  detail: string
}

export interface ObsContext {
  ok: boolean
  business_date: string
  default_filter: ObsFilter & { size: number }
  scenario: ScenarioCoordinates
  roles: string[]
  boreholes: BoreholeCard[]
  events: EventRow[]
}

export interface Conflict {
  code: string
  severity: string
  credential: string
  message: string
  replacement: string | null
  can_adjust_to?: string | null
  recheck_no?: string | null
  recheck_stage?: string | null
  keep_other_selection: boolean
}

export interface ReceiptItem {
  credential: string
  obs_id: number
  borehole: string
  credential_kind: string
  credential_version: number
  rev?: number
  obs_date: string
  recheck_date?: string
  initial_water: string
  stable_water: string
  water_temp: string
  observer: string
  water_state: string
  result_snapshot?: Record<string, string>
  adopted_by?: string
  adopted_at?: string
}

export interface Receipt {
  receipt_no: string
  kind: 'selection' | 'sealing' | string
  comp_no?: string | null
  borehole: string
  version: number
  state: string
  actor?: string
  created_at: string
  date_from?: string
  date_to?: string
  items: ReceiptItem[]
  conflicts?: Conflict[]
  observations?: ReceiptItem[]
  linked_credentials?: string[]
  obs_receipt_no?: string
  summary?: Record<string, unknown>
  message?: string
}

export interface ReceiptListItem {
  receipt_no: string
  kind: string
  state: string
  borehole: string
  comp_no?: string | null
  obs_receipt_no?: string | null
  created_at: string
  credential_count: number
  credentials: string[]
  message?: string
}

export interface CompSummaryLine {
  comp_no: string
  borehole: string
  status: string
  actor: string
  date_from: string
  date_to: string
  credential_count: number
  latest_receipt_no: string | null
  confirmed_receipt_no: string | null
  created_at: string
  updated_at: string
}

export interface InspectionEntry {
  credential: string
  exists?: boolean
  in_scope?: boolean
  valid: boolean
  reason_code?: string | null
  exit_reason?: string | null
  replacement?: string | null
  borehole?: string
  obs_date?: string
  stable_water?: string
  status?: string
  abnormal?: boolean
  borehole_match?: boolean
  date_in_range?: boolean
  recheck_no?: string | null
  recheck_stage?: string | null
}

export interface Inspection {
  ok: boolean
  context: ObsFilter
  requested: string[]
  duplicates: string[]
  valid_credentials: string[]
  exited: InspectionEntry[]
  items: InspectionEntry[]
  all_valid: boolean
  message: string
}

export interface CompDetail {
  comp_no: string
  borehole: string
  date_from: string
  date_to: string
  actor: string
  actor_role: string
  status: string
  adopted: ReceiptItem[]
  history: Array<Record<string, unknown>>
  latest_receipt_no: string | null
  confirmed_receipt_no: string | null
  created_at: string
  updated_at: string
  receipts: Array<{ receipt_no: string; state: string; created_at: string; version: number; conflicts: number }>
  latest_receipt: Receipt | null
  selection_validity: Inspection
}

export interface Attempt {
  at: string
  actor: string
  delivered: boolean
  note: string
}

export interface Recheck {
  rc_no: string
  borehole: string
  source_credential: string
  source_obs_id?: number
  credential: string
  result_row_id?: number
  executor: string
  executor_role?: string
  result: Record<string, string>
  status: string
  approved_by: string | null
  approved_at: string | null
  returned_by: string | null
  returned_at: string | null
  return_note: string | null
  return_target_comp_no: string | null
  delivery_state: string
  delivery_attempts: Attempt[]
  created_at: string
  updated_at: string
}

export interface CheckItem {
  code: string
  ok: boolean
  label: string
  message: string
  guidance?: Array<{ step: number; action: string; endpoint: string }>
  concern?: Record<string, unknown>
  [key: string]: unknown
}

export interface CompSummary {
  comp_no: string
  status: string
  actor: string
  date_from: string
  date_to: string
  latest_receipt_no: string | null
  confirmed_receipt_no: string | null
  latest_receipt_state: string | null
  adopted_credentials: string[]
  latest_receipt_items: ReceiptItem[] | null
}

export interface OtherBoreholeRecheck {
  rc_no: string
  borehole: string
  source_credential: string
  credential: string
  status: string
  delivery_state: string
  applicable: boolean
  reason: string
}

export interface Precheck {
  ok: boolean
  borehole: string
  can_seal: boolean
  already_sealed: boolean
  primary_blocker: { code: string; label: string; message: string } | null
  checks: CheckItem[]
  blockers: CheckItem[]
  guidance: Array<{ step: number; action: string; endpoint: string }>
  concerns: Array<Record<string, unknown>>
  current_compilation: CompSummary | null
  sealing_receipt: Receipt | null
  other_borehole_rechecks: OtherBoreholeRecheck[]
  message: string
}

export interface ActionResponse<T = Record<string, unknown>> {
  ok: boolean
  message?: string
  code?: string
  [key: string]: unknown
}

async function obsRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  let data: unknown = null
  try {
    data = await response.json()
  } catch {
    throw new Error(`接口返回 ${response.status}，数据未更新`)
  }
  if (!response.ok) {
    const detail = (data as { message?: string; detail?: string })?.message
      ?? (data as { detail?: string })?.detail
      ?? `接口返回 ${response.status}，操作未完成`
    const error = new Error(detail) as Error & { status?: number; data?: unknown }
    error.status = response.status
    error.data = data
    throw error
  }
  return data as T
}

function post<T>(path: string, body: Record<string, unknown> | unknown[] = {}): Promise<T> {
  return obsRequest<T>(path, { method: 'POST', body: JSON.stringify(body) })
}

function get<T>(path: string): Promise<T> {
  return obsRequest<T>(path)
}

function query(params: Record<string, string | number | undefined | null>): string {
  const usp = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') usp.set(key, String(value))
  }
  const text = usp.toString()
  return text ? `?${text}` : ''
}

// ---- 上下文 / 重置 ----
export const fetchObsContext = () => get<ObsContext>('/api/obs/context')
export const resetObsScenario = () => post<{ ok: boolean; message: string }>('/api/obs/reset')
export const fetchObsEvents = () => get<{ ok: boolean; items: EventRow[] }>(`/api/obs/events`)

// ---- 筛选分页 / 选择核对 ----
export function fetchObservations(params: {
  borehole?: string
  date_from?: string
  date_to?: string
  page: number
  size: number
  selected?: string[]
}): Promise<ObsPage> {
  return get<ObsPage>(`/api/obs/observations${query({
    borehole: params.borehole,
    date_from: params.date_from,
    date_to: params.date_to,
    page: params.page,
    size: params.size,
    selected: params.selected?.join(','),
  })}`)
}

export const inspectSelection = (body: {
  borehole?: string
  date_from?: string
  date_to?: string
  credentials: string[]
}): Promise<Inspection> => post('/api/obs/selection/inspect', body)

// ---- 编录单 / 回执 ----
export const listCompilations = (borehole?: string) =>
  get<{ ok: boolean; items: CompSummaryLine[]; total: number }>(
    `/api/obs/compilations${query({ borehole })}`,
  )
export const createCompilation = (body: {
  borehole: string
  date_from?: string
  date_to?: string
  actor?: string
  credentials?: string[]
}): Promise<{ ok: boolean; message: string; comp: CompDetail }> =>
  post('/api/obs/compilations', body)
export const fetchCompilation = (compNo: string) =>
  get<{ ok: boolean; comp: CompDetail }>(`/api/obs/compilations/${encodeURIComponent(compNo)}`)
export const adoptCredentials = (compNo: string, credentials: string[], actor?: string) =>
  post<{ ok: boolean; message: string; added: string[]; duplicated: string[]; comp: CompDetail }>(
    `/api/obs/compilations/${encodeURIComponent(compNo)}/adopt`,
    { credentials, actor },
  )
export const submitCompilation = (compNo: string, body: { credentials?: string[]; actor?: string; reconfirm?: boolean }) =>
  post<{ ok: boolean; review_required: boolean; message: string; comp: CompDetail; receipt: Receipt; conflicts: Conflict[] }>(
    `/api/obs/compilations/${encodeURIComponent(compNo)}/submit`, body,
  )
export const reconfirmCompilation = (compNo: string, body: { credentials: string[]; actor?: string }) =>
  post<{ ok: boolean; review_required: boolean; message: string; comp: CompDetail; receipt: Receipt; conflicts: Conflict[] }>(
    `/api/obs/compilations/${encodeURIComponent(compNo)}/reconfirm`, body,
  )
export const listReceipts = (borehole?: string, kind?: string) =>
  get<{ ok: boolean; items: ReceiptListItem[]; total: number }>(
    `/api/obs/receipts${query({ borehole, kind })}`,
  )
export const fetchReceipt = (receiptNo: string) =>
  get<{ ok: boolean; receipt: Receipt }>(`/api/obs/receipts/${encodeURIComponent(receiptNo)}`)

// ---- 复测流转 ----
export const listRechecks = (borehole?: string) =>
  get<{ ok: boolean; items: Recheck[]; total: number }>(`/api/obs/rechecks${query({ borehole })}`)
export const createRecheck = (body: Record<string, unknown>) =>
  post<{ ok: boolean; created: boolean; message: string; recheck: Recheck; obs_row: ObsItem; source_view?: ObsItem }>(
    '/api/obs/rechecks', body,
  )
export const approveRecheck = (rcNo: string, actor?: string) =>
  post<{ ok: boolean; message: string; recheck: Recheck }>(
    `/api/obs/rechecks/${encodeURIComponent(rcNo)}/approve`, { actor },
  )
export const returnRecheck = (rcNo: string, actor?: string, note?: string) =>
  post<{ ok: boolean; message: string; recheck: Recheck }>(
    `/api/obs/rechecks/${encodeURIComponent(rcNo)}/return`, { actor, note },
  )
export const deliverRecheck = (rcNo: string, delivered: boolean, actor?: string, note?: string) =>
  post<{ ok: boolean; message: string; recheck: Recheck }>(
    `/api/obs/rechecks/${encodeURIComponent(rcNo)}/delivery`, { delivered, actor, note },
  )

// ---- 封孔 ----
export const sealingPrecheck = (borehole: string) =>
  get<Precheck>(`/api/obs/sealing/${encodeURIComponent(borehole)}/precheck`)
export const executeSealing = (borehole: string, actor?: string) =>
  post<Precheck & { ok: boolean; sealing_receipt?: Receipt; already_sealed?: boolean }>(
    `/api/obs/sealing/${encodeURIComponent(borehole)}/execute`, { actor },
  )
