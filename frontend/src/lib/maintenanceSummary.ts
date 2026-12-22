import { ref } from 'vue'
import { api, workspaceStore } from '../api/client'
import { dayKey } from './maintenance'

/**
 * What needs doing in the active workspace, on the reader's calendar day: the
 * nav's "Maintenance" badge. The overdue entries, and the things the unmuted
 * rules find besides (each thing once, however many rules find it), and the
 * unmuted rules whose search no longer works: they would find nothing without
 * a word. Read when the app opens, on every route change and after a maintenance change; a failed read
 * keeps the last count. Maintenance's view switch splits it: Upcoming the
 * overdue entries, Rules the rest; the two add up to the nav's.
 */
const overdue = ref(0)
const ruleThings = ref(0)
// The workspace the count is for. One read in flight per workspace, and one
// more after it when asked meanwhile: the one out may have counted before the
// change that asks. A switch while one is out asks the new workspace, and an
// answer for a workspace left meanwhile is dropped. Another workspace's count
// is never shown, not even until the new one's answer comes.
let countedFor: string | null = null
const pending = new Map<string, Promise<void>>()
const next = new Map<string, Promise<void>>()

export function refreshMaintenanceSummary(): Promise<void> {
  const key = String(workspaceStore.activeWorkspaceId ?? '')
  if (key !== countedFor) {
    overdue.value = 0
    ruleThings.value = 0
    countedFor = key
  }
  const out = pending.get(key)
  if (out) {
    let after = next.get(key)
    if (!after) {
      after = out.then(() => {
        next.delete(key)
        return countedFor === key ? refreshMaintenanceSummary() : undefined
      })
      next.set(key, after)
    }
    return after
  }
  // The header is pinned to the key: the kit's retry after a 401's refresh
  // would otherwise read the active workspace again, which may be another by then.
  const read = api
    .maintenanceSummary(
      dayKey(new Date()),
      key ? { workspace: false, headers: { 'X-Workspace-ID': key } } : {},
    )
    .then((summary) => {
      if (countedFor !== key) return
      overdue.value = summary.overdue
      ruleThings.value = (summary.rule_things ?? 0) + (summary.rules_unreadable ?? 0)
    })
    .catch(() => undefined)
    .finally(() => {
      pending.delete(key)
    })
  pending.set(key, read)
  return read
}

/** The badge's text: that count, nothing at none. */
export function maintenanceBadge(): string {
  const total = overdue.value + ruleThings.value
  return total ? String(total) : ''
}

/**
 * The view switch's badges, the nav's count split: Upcoming's the overdue
 * entries, Rules' the things the unmuted rules find that are not overdue
 * already, and the rules that no longer work. Nothing at none.
 */
export function maintenanceViewBadges(): { upcoming: string; rules: string } {
  return {
    upcoming: overdue.value ? String(overdue.value) : '',
    rules: ruleThings.value ? String(ruleThings.value) : '',
  }
}

export function resetMaintenanceSummary() {
  overdue.value = 0
  ruleThings.value = 0
  countedFor = null
}
