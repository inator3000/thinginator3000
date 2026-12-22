// The nav's Maintenance badge counts what needs doing: the overdue entries
// and the things the unmuted rules find (the server counts each thing once).
import { afterEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ maintenanceSummary: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import {
  maintenanceBadge,
  maintenanceViewBadges,
  refreshMaintenanceSummary,
  resetMaintenanceSummary,
} from '../../src/lib/maintenanceSummary'

afterEach(() => resetMaintenanceSummary())

it('adds what the rules find to the overdue entries', async () => {
  api.maintenanceSummary.mockResolvedValue({
    overdue: 2,
    due_soon: 1,
    rule_things: 3,
    today: '2026-11-30',
  })
  await refreshMaintenanceSummary()
  expect(maintenanceBadge()).toBe('5')
})

it('counts a rule that no longer works, in the nav and on Rules', async () => {
  api.maintenanceSummary.mockResolvedValue({
    overdue: 1,
    due_soon: 0,
    rule_things: 2,
    rules_unreadable: 1,
    today: '2026-11-30',
  })
  await refreshMaintenanceSummary()
  expect(maintenanceBadge()).toBe('4')
  expect(maintenanceViewBadges()).toEqual({ upcoming: '1', rules: '3' })
})

it('shows nothing when nothing is overdue and no rule finds anything', async () => {
  api.maintenanceSummary.mockResolvedValue({
    overdue: 0,
    due_soon: 4,
    rule_things: 0,
    today: '2026-11-30',
  })
  await refreshMaintenanceSummary()
  expect(maintenanceBadge()).toBe('')
})
