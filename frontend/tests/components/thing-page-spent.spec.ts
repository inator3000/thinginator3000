// On a Thing's page, what its done maintenance cost is said by History's
// Maintenance tab, not by the Maintenance card, which lists only the plan.
import { clearToasts } from '@inator3000/ui-kit/v2'
import { flushPromises } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  thingLists: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  places: vi.fn(async () => ({ items: [] })),
  placesTree: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { inWorkspaceAs } from './workspace-role'
import { LAMP, openThingPage, thing } from './thing-page-support'

inWorkspaceAs('owner')

let wrapper: Awaited<ReturnType<typeof openThingPage>> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  localStorage.clear()
})

const planned = {
  id: '019f0000-0000-7000-8000-0000000000f1',
  thing_id: LAMP,
  title: 'Descale',
  notes: null,
  cost: null,
  currency: null,
  scheduled_on: '2099-01-01',
  done_on: null,
  skipped_on: null,
  state: 'planned',
  series_id: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
}

/** The header of the card titled `title`. */
const header = (title: string) =>
  [...document.body.querySelectorAll('.ik-card__header')].find((item) =>
    item.textContent?.includes(title),
  )?.textContent ?? ''

it('says what maintenance cost on History’s Maintenance tab, not on the Maintenance card', async () => {
  const shown = thing()
  wrapper = await openThingPage(api, () => shown, {
    items: [planned],
    series: [],
    spent: [{ currency: 'UAH', total: '2880.00', entries: 3 }],
    limit: 500,
  })

  expect(header('Maintenance')).not.toContain('spent')
  expect(header('History')).not.toContain('spent')

  const tab = [...document.body.querySelectorAll<HTMLElement>('[role="tab"]')].find(
    (item) => item.textContent?.trim() === 'Maintenance',
  )
  if (!tab) throw new Error('no Maintenance tab in History')
  tab.click()
  await flushPromises()

  expect(header('History')).toContain('₴2,880 spent')
})
