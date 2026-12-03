/**
 * 跨页选择状态：模块级单例，翻页、改每页条数、甚至离开水文页面再回来都保留。
 * 选择的最小单位是“具体观测凭据编号”（如 G7），不是表格行序号；
 * 持久化到 localStorage，刷新页面后仍可继续编录。
 */
import { ref, watch } from 'vue'

const STORAGE_KEY = 'geotech.obs-cross-page-selection.v1'

function load(): string[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (Array.isArray(parsed)) {
      return [...new Set(parsed.filter((code): code is string => typeof code === 'string' && !!code.trim()))]
    }
  } catch {
    /* 存储不可用时退化为内存选择 */
  }
  return []
}

export const selectedCodes = ref<string[]>(load())

watch(
  selectedCodes,
  (value) => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
    } catch {
      /* 忽略持久化失败 */
    }
  },
  { deep: true },
)

export function isSelected(code: string): boolean {
  return selectedCodes.value.includes(code)
}

export function toggleSelection(code: string, force?: boolean): void {
  const idx = selectedCodes.value.indexOf(code)
  const shouldSelect = force === undefined ? idx === -1 : force
  if (shouldSelect && idx === -1) {
    selectedCodes.value = [...selectedCodes.value, code]
  } else if (!shouldSelect && idx !== -1) {
    selectedCodes.value = selectedCodes.value.filter((c) => c !== code)
  }
}

export function removeSelection(code: string): void {
  selectedCodes.value = selectedCodes.value.filter((c) => c !== code)
}

export function setSelection(codes: string[]): void {
  selectedCodes.value = [...new Set(codes.filter((c) => !!c.trim()))]
}

export function clearSelection(): void {
  selectedCodes.value = []
}

export function useCrossPageSelection() {
  return {
    selectedCodes,
    isSelected,
    toggleSelection,
    removeSelection,
    setSelection,
    clearSelection,
  }
}
