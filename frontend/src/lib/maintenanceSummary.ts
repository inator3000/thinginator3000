import { ref } from 'vue'
import { api, workspaceStore } from '../api/client'
import { dayKey } from './maintenance'

/**
 * What needs doing in the active workspace, on the reader's calendar day: the
 * nav's "Maintenance" badge. The overdue entries, and the things the unmuted
 * rules find besides (each thing once, however many rules find it). Read when the app
 * opens, on every route change and after a maintenance change; a failed read
 * keeps the last count.
 */
const overdue = ref(0)
// The workspace the count is for. One read in flight per workspace: a switch
// while one is out asks the new workspace, and an answer for a workspace left
// meanwhile is dropped. Another workspace's count is never shown, not even
// until the new one's answer comes.
let countedFor: string | null = null
const pending = new Map<string, Promise<void>>()

export function refreshMaintenanceSummary(): Promise<void> {
  const key = String(workspaceStore.activeWorkspaceId ?? '')
  if (key !== countedFor) {
    overdue.value = 0
    countedFor = key
  }
  let read = pending.get(key)
  if (!read) {
    // The header is pinned to the key: the kit's retry after a 401's refresh
    // would otherwise read the active workspace again, which may be another by then.
    read = api
      .maintenanceSummary(
        dayKey(new Date()),
        key ? { workspace: false, headers: { 'X-Workspace-ID': key } } : {},
      )
      .then((summary) => {
        if (countedFor === key) overdue.value = summary.overdue + (summary.rule_things ?? 0)
      })
      .catch(() => undefined)
      .finally(() => {
        pending.delete(key)
      })
    pending.set(key, read)
  }
  return read
}

/** The badge's text: that count, nothing at none. */
export function maintenanceBadge(): string {
  return overdue.value ? String(overdue.value) : ''
}

export function resetMaintenanceSummary() {
  overdue.value = 0
  countedFor = null
}
