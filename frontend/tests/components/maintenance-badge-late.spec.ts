// The Maintenance badge asked for again while it is being read: the change that
// asked is counted.
import { flushPromises } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  maintenanceSummary: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import {
  maintenanceBadge,
  refreshMaintenanceSummary,
  resetMaintenanceSummary,
} from '../../src/lib/maintenanceSummary'

beforeEach(() => resetMaintenanceSummary())

it('a change made while the badge is being read ends up in the badge', async () => {
  const answers: ((v: unknown) => void)[] = []
  api.maintenanceSummary.mockImplementation(() => new Promise((r) => answers.push(r)))
  void refreshMaintenanceSummary() // the route change's read: the server counts 1 overdue
  void refreshMaintenanceSummary() // Mark done went through meanwhile: ask again
  answers[0]!({ overdue: 1, rule_things: 0 })
  await flushPromises()
  answers[1]?.({ overdue: 0, rule_things: 0 })
  await flushPromises()
  expect({ asked: answers.length, badge: maintenanceBadge() }).toEqual({ asked: 2, badge: '' })
})
it('asked many times while one read is out, it is read once more', async () => {
  const answers: ((v: unknown) => void)[] = []
  api.maintenanceSummary.mockReset()
  api.maintenanceSummary.mockImplementation(() => new Promise((r) => answers.push(r)))
  const asked = [1, 2, 3, 4].map(() => refreshMaintenanceSummary())
  answers[0]!({ overdue: 1, rule_things: 0 })
  await flushPromises()
  answers[1]!({ overdue: 3, rule_things: 0 })
  await Promise.all(asked)
  expect({ asked: answers.length, badge: maintenanceBadge() }).toEqual({ asked: 2, badge: '3' })
})
