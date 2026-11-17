import { ref } from 'vue'
import { api } from '../api/client'
import { dayKey } from './maintenance'

/**
 * How many maintenance entries are overdue in the active workspace, on the
 * reader's calendar day: the nav's "Maintenance" badge. Read when the app
 * opens, on every route change and after a maintenance change; a failed read
 * keeps the last count.
 */
const overdue = ref(0)
let reading: Promise<void> | null = null

export function refreshMaintenanceSummary(): Promise<void> {
  reading ??= api
    .maintenanceSummary(dayKey(new Date()))
    .then((summary) => {
      overdue.value = summary.overdue
    })
    .catch(() => undefined)
    .finally(() => {
      reading = null
    })
  return reading
}

/** The badge's text: the overdue count, nothing at none. */
export function maintenanceBadge(): string {
  return overdue.value ? String(overdue.value) : ''
}

export function resetMaintenanceSummary() {
  overdue.value = 0
}
