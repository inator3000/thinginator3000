// Maintenance → Rules: each rule shows what its search finds, overdue first
// with its due day; a row opens its thing, and its menu snoozes it or ignores
// it under the rule; the snoozed and ignored can be brought back. A rule is
// made or changed in a dialog with the Things page's search box and a live
// count of what it finds; Things' "Create maintenance rule…" opens one with
// the page's search. A viewer only looks.
import { ApiError } from '@inator3000/ui-kit/api'
import { clearToasts, toasts as toastQueue } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import type { MaintenanceRule, MaintenanceRuleThing } from '../../src/api/contracts'
import { asRole, type Role } from './workspace-role'

const api = vi.hoisted(() => ({
  maintenanceRules: vi.fn(),
  maintenanceRuleThings: vi.fn(),
  setMaintenanceRuleThing: vi.fn(),
  createMaintenanceRule: vi.fn(),
  updateMaintenanceRule: vi.fn(),
  deleteMaintenanceRule: vi.fn(),
  listThings: vi.fn(),
  classes: vi.fn(),
  tags: vi.fn(),
  placeTree: vi.fn(),
  builtinClasses: vi.fn(),
  maintenanceSummary: vi.fn(),
  workspaceMaintenance: vi.fn(),
  places: vi.fn(),
  lists: vi.fn(),
  updateThing: vi.fn(),
  purchases: vi.fn(),
  addPurchase: vi.fn(),
  documents: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListSwitcher from '../../src/components/ListSwitcher.vue'
import {
  refreshMaintenanceSummary,
  resetMaintenanceSummary,
} from '../../src/lib/maintenanceSummary'
import MaintenanceView from '../../src/views/maintenance/MaintenanceView.vue'

const SIM1 = '019f0000-0000-7000-8000-0000000000a1'
const SIM2 = '019f0000-0000-7000-8000-0000000000a2'
const rule = {
  id: '019f0000-0000-7000-8000-0000000000r1',
  name: 'SIM expiry',
  q: 'sim.expiry<+60d',
  due_key: 'sim.expiry',
  due_name: 'Expiry',
  matching: 2,
  overdue: 1,
  snoozed: 0,
  ignored: 1,
  problem: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
} as unknown as MaintenanceRule
const thing = (id: string, name: string) =>
  ({
    id,
    name,
    cover: null,
    quantity: 1,
  }) as unknown as MaintenanceRuleThing['thing']
const matching = [
  {
    thing: thing(SIM1, 'SIM 1'),
    due_on: '2026-10-30',
    overdue: true,
    snoozed_until: null,
    ignored: false,
  },
  {
    thing: thing(SIM2, 'SIM 2'),
    due_on: '2026-11-20',
    overdue: false,
    snoozed_until: null,
    ignored: false,
  },
] as MaintenanceRuleThing[]

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  api.maintenanceRules.mockResolvedValue({ items: [rule], today: '2026-11-02' })
  api.maintenanceRuleThings.mockImplementation(async (_id: string, show: string) =>
    show === 'ignored'
      ? {
          items: [{ ...matching[1], ignored: true }],
          total: 1,
          today: '2026-11-02',
        }
      : { items: show === 'matching' ? matching : [], total: 2, today: '2026-11-02' },
  )
  api.setMaintenanceRuleThing.mockImplementation(async (id, thingId, body) => ({
    rule_id: id,
    thing_id: thingId,
    ...body,
  }))
  api.listThings.mockResolvedValue({ items: [matching[0].thing, matching[1].thing], total: 2 })
  api.classes.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.placeTree.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-02' })
  api.workspaceMaintenance.mockResolvedValue({
    items: [],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  api.places.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.settings.mockResolvedValue({ default_currency: 'UAH', default_classes: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  resetMaintenanceSummary()
  vi.useRealTimers()
  document.body.innerHTML = ''
})

async function open(path: string, role: Role = 'editor') {
  asRole(role)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/maintenance', component: MaintenanceView },
      { path: '/things/:id', component: { template: '<p>thing</p>' } },
      { path: '/things', component: { template: '<p>things</p>' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const visible = (node: Element) => !node.closest('dialog:not([open])')
const button = (label: string, within: ParentNode = document.body) =>
  [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (node) => node.textContent?.trim() === label && visible(node),
  )
const card = () => document.body.querySelector<HTMLElement>('[data-testid="rule-SIM expiry"]')
const dialog = () => document.body.querySelector<HTMLElement>('dialog[open]')

async function rowMenu(name: string, label: string) {
  const trigger = document.body.querySelector<HTMLButtonElement>(
    `button[aria-label="${name}: rule actions"]`,
  )
  trigger?.click()
  await flushPromises()
  const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  const item = [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find((one) =>
    one.textContent?.trim().startsWith(label),
  )
  item?.click()
  await flushPromises()
}

async function typeInto(input: HTMLInputElement | HTMLTextAreaElement | null, text: string) {
  if (!input) throw new Error('no input')
  input.value = text
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

it('lists what each rule finds, overdue first, with its due day; a row opens its thing', async () => {
  await open('/maintenance?view=rules')
  expect(api.maintenanceRuleThings).toHaveBeenCalledWith(rule.id, 'matching')
  const text = card()?.textContent ?? ''
  expect(text).toContain('SIM expiry')
  // An expiry past its date is "expired", not "overdue".
  expect(text).toContain('2 things · 1 expired')
  expect(text).toContain('sim.expiry<+60d')
  expect(text).toContain('3 days ago')
  expect(text).toContain('in 18 days')
  expect(text).not.toContain('due')
  expect(text).toContain('Expiry')
  const row = card()?.querySelector<HTMLAnchorElement>(`a[href="/things/${SIM1}"]`)
  expect(row).not.toBeNull()
  // The rules have the page's search, and none of the other views' filters.
  expect(document.body.querySelector('input[type="search"]')).not.toBeNull()
  expect(document.body.querySelector('button[aria-label^="Filters"]')).toBeNull()
})

it('Snooze 30 days hides a thing until then; Ignore hides it under this rule', async () => {
  await open('/maintenance?view=rules')
  await rowMenu('SIM 2', 'Snooze 30 days')
  expect(api.setMaintenanceRuleThing).toHaveBeenCalledWith(rule.id, SIM2, {
    snoozed_until: '2026-12-02',
    ignored: false,
  })
  await rowMenu('SIM 1', 'Ignore')
  expect(api.setMaintenanceRuleThing).toHaveBeenLastCalledWith(rule.id, SIM1, {
    snoozed_until: null,
    ignored: true,
  })
  // Each change reads the rule again.
  expect(api.maintenanceRules.mock.calls.length).toBeGreaterThanOrEqual(3)
})

it('Buy more on a row starts from its latest purchase and adds it to the quantity', async () => {
  api.purchases.mockResolvedValue({
    items: [
      {
        id: '019f0000-0000-7000-8000-0000000000p1',
        purchased_at: '2026-09-01',
        vendor: 'Kyivstar',
        link: null,
        quantity: 1,
        total: '50.00',
        unit_price: '50.00',
        currency: 'UAH',
        receipt_file_id: null,
        receipt_name: null,
        created_at: '2026-09-01T10:00:00Z',
      },
    ],
    stats: [],
  })
  api.addPurchase.mockResolvedValue({ purchase: {}, thing_quantity: 2 })
  await open('/maintenance?view=rules')

  await rowMenu('SIM 1', 'Buy more')

  expect(api.purchases).toHaveBeenCalledWith(SIM1)
  const vendor = dialog()?.querySelector<HTMLInputElement>('input[placeholder="Shop or seller"]')
  expect(vendor?.value).toBe('Kyivstar')
  expect(dialog()?.textContent).toContain('Add 1 to the quantity (1 → 2)')
  button('Add purchase', dialog() ?? document.body)?.click()
  await flushPromises()
  expect(api.addPurchase).toHaveBeenCalledWith(
    SIM1,
    expect.objectContaining({ vendor: 'Kyivstar', unit_price: '50.00', add_to_stock: true }),
  )
  // Bought, it may no longer be low: the rule reads again.
  expect(api.maintenanceRuleThings.mock.calls.length).toBeGreaterThan(1)
})

it('the toast of a snooze or an ignore takes it back with Undo', async () => {
  await open('/maintenance?view=rules')
  for (const [label, said] of [
    ['Ignore', 'SIM 1 ignored'],
    ['Snooze 7 days', 'SIM 1 snoozed'],
  ]) {
    clearToasts()
    await rowMenu('SIM 1', label)
    const toast = toastQueue.find((item) => item.text.startsWith(said))
    // Undo is the only way back from here, so the toast stays until dismissed.
    expect(toast?.duration).toBe(0)
    expect(toast?.action?.label).toBe('Undo')
    toast?.action?.run()
    await flushPromises()
    expect(api.setMaintenanceRuleThing.mock.lastCall?.slice(0, 3)).toEqual([
      rule.id,
      SIM1,
      { snoozed_until: null, ignored: false },
    ])
  }
})

it('Undo after a switch of workspace is asked in the workspace of the rule', async () => {
  const [home, office] = [{ id: 'w-home' }, { id: 'w-office' }].map((one) => ({
    ...one,
    name: one.id,
    kind: 'shared',
    role: 'owner',
  }))
  await open('/maintenance?view=rules')
  workspaceStore.sync({ workspaces: [home, office], default_workspace_id: 'w-home' } as never)
  workspaceStore.setActiveWorkspace('w-home')
  clearToasts()
  await rowMenu('SIM 1', 'Ignore')
  workspaceStore.setActiveWorkspace('w-office')
  toastQueue.find((item) => item.text.startsWith('SIM 1 ignored'))?.action?.run()
  await flushPromises()
  expect(api.setMaintenanceRuleThing.mock.lastCall?.[3]).toEqual({
    workspace: false,
    headers: { 'X-Workspace-ID': 'w-home' },
  })
})

it('a snooze that was saved is not said to have failed when the reading after it fails', async () => {
  await open('/maintenance?view=rules')
  clearToasts()
  api.maintenanceRules.mockRejectedValueOnce(new TypeError('Failed to fetch'))
  await rowMenu('SIM 1', 'Snooze 7 days')
  const said = toastQueue.map((item) => item.text)
  expect(said.some((one) => one.startsWith('SIM 1 snoozed'))).toBe(true)
  expect(said).toContain(
    'Saved, but the rule could not be read again. Reload the page to see it as it is now.',
  )
  expect(said).toHaveLength(2)
})

it('the ignored ones are listed apart and can be brought back', async () => {
  await open('/maintenance?view=rules')
  const ignored = [...(card()?.querySelectorAll<HTMLElement>('[role="tab"]') ?? [])].find((node) =>
    node.textContent?.includes('Ignored'),
  )
  ignored?.click()
  await flushPromises()
  expect(api.maintenanceRuleThings).toHaveBeenLastCalledWith(rule.id, 'ignored')
  expect(card()?.textContent).toContain('Ignored')
  await rowMenu('SIM 2', 'Stop ignoring')
  expect(api.setMaintenanceRuleThing).toHaveBeenCalledWith(rule.id, SIM2, {
    snoozed_until: null,
    ignored: false,
  })
})

// The Rules badge on the view switch is what the unmuted rules find (the
// server leaves the snoozed, the ignored and a muted rule's out): a snooze or
// a mute reads it again, and the badge follows without a reload.
it('the Rules badge follows a snooze and a mute, and goes at none', async () => {
  const rulesBadge = () =>
    document.body
      .querySelector('[aria-label="Maintenance view"] [role="radio"][aria-label^="Rules"]')
      ?.querySelector('.ik-segments__badge')
      ?.textContent?.trim() ?? null
  const summary = (ruleThings: number) =>
    api.maintenanceSummary.mockResolvedValue({
      overdue: 0,
      due_soon: 0,
      rule_things: ruleThings,
      today: '2026-11-02',
    })
  api.updateMaintenanceRule.mockImplementation(async (id: string, patch: object) => ({
    ...rule,
    id,
    ...patch,
  }))
  summary(2)
  await refreshMaintenanceSummary()
  await open('/maintenance?view=rules')
  expect(rulesBadge()).toBe('2')
  summary(1)
  await rowMenu('SIM 2', 'Snooze 30 days')
  expect(rulesBadge()).toBe('1')
  summary(0)
  await ruleMenu('SIM expiry', 'Mute')
  expect(api.updateMaintenanceRule).toHaveBeenLastCalledWith(rule.id, { muted: true })
  expect(rulesBadge()).toBeNull()
})

async function ruleMenu(name: string, label: string) {
  const trigger = document.body.querySelector<HTMLButtonElement>(
    `button[aria-label="${name}: actions"]`,
  )
  trigger?.click()
  await flushPromises()
  const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  const item = [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
  if (!item) throw new Error(`no ${label} in the rule's menu`)
  item.click()
  await flushPromises()
}

it('a rule’s menu mutes it (its things stay), unmutes it, edits and deletes it after asking', async () => {
  api.updateMaintenanceRule.mockImplementation(async (id: string, patch: object) => ({
    ...rule,
    id,
    ...patch,
  }))
  await open('/maintenance?view=rules')
  await ruleMenu('SIM expiry', 'Mute')
  expect(api.updateMaintenanceRule).toHaveBeenLastCalledWith(rule.id, { muted: true })
  expect(card()?.textContent).toContain('Muted')
  expect(card()?.textContent).toContain('SIM 1')
  await ruleMenu('SIM expiry', 'Unmute')
  expect(api.updateMaintenanceRule).toHaveBeenLastCalledWith(rule.id, { muted: false })
  expect(card()?.textContent).not.toContain('Muted')

  await ruleMenu('SIM expiry', 'Edit')
  expect(dialog()?.querySelector<HTMLInputElement>('input[aria-label="Name"]')?.value).toBe(
    'SIM expiry',
  )
  dialog()?.querySelector<HTMLButtonElement>('button[aria-label="Close"]')?.click()
  await flushPromises()

  // No ConfirmHost here: the kit asks with the browser's confirm().
  const asked = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true)
  vi.stubGlobal('confirm', asked)
  await ruleMenu('SIM expiry', 'Delete')
  expect(api.deleteMaintenanceRule).not.toHaveBeenCalled()
  expect(card()).not.toBeNull()
  await ruleMenu('SIM expiry', 'Delete')
  expect(asked).toHaveBeenCalledTimes(2)
  expect(api.deleteMaintenanceRule).toHaveBeenCalledWith(rule.id)
  expect(card()).toBeNull()
  vi.unstubAllGlobals()
})

it('the search keeps the rules whose name or search has its words', async () => {
  const warranty = {
    ...rule,
    id: '019f0000-0000-7000-8000-0000000000r2',
    name: 'Warranty ending',
    q: 'warranty<+30d',
  } as unknown as MaintenanceRule
  api.maintenanceRules.mockResolvedValue({ items: [rule, warranty], today: '2026-11-02' })
  await open('/maintenance?view=rules')
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  const cards = () =>
    [...document.body.querySelectorAll<HTMLElement>('[data-testid^="rule-"]')]
      .map((node) => node.dataset.testid)
      .filter((id) => id !== 'rule-summary' && id !== 'rule-preview')
  expect(cards()).toEqual(['rule-SIM expiry', 'rule-Warranty ending'])
  const search = document.body.querySelector<HTMLInputElement>('input[type="search"]')
  // A word of the search, not of the name.
  await typeInto(search, 'SIM.EXPIRY')
  vi.advanceTimersByTime(300)
  await flushPromises()
  expect(cards()).toEqual(['rule-SIM expiry'])
  await typeInto(search, 'nothing like it')
  vi.advanceTimersByTime(300)
  await flushPromises()
  expect(cards()).toEqual([])
  expect(document.body.textContent).toContain('No rule matches')
})

it('a new rule takes a name and a search, and shows what the search finds as it is typed', async () => {
  api.createMaintenanceRule.mockResolvedValue({ ...rule, id: 'new', name: 'SIMs' })
  await open('/maintenance?view=rules')
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  button('New rule')?.click()
  await flushPromises()
  const form = dialog()
  expect(form?.textContent).toContain('New maintenance rule')
  await typeInto(form?.querySelector('input[aria-label="Name"]') ?? null, 'SIMs')
  await typeInto(
    form?.querySelector<HTMLInputElement | HTMLTextAreaElement>(
      '[aria-label="Search"]',
    ) as HTMLInputElement,
    'class:sim',
  )
  vi.advanceTimersByTime(300)
  await flushPromises()
  expect(api.listThings).toHaveBeenLastCalledWith({ q: 'class:sim', limit: 6 })
  const preview = form?.querySelector('[data-testid="rule-preview"]')?.textContent ?? ''
  expect(preview).toContain('2 things match now')
  expect(preview).toContain('SIM 1')
  button('Create rule', form ?? document)?.click()
  await flushPromises()
  expect(api.createMaintenanceRule).toHaveBeenCalledWith({ name: 'SIMs', q: 'class:sim' })
})

it('a search that does not read says why and cannot be saved', async () => {
  api.listThings.mockRejectedValue(
    new ApiError(
      new Response(null, { status: 422 }),
      'Put a value after sim.expiry<',
      {
        detail: {
          code: 'thing.query_invalid',
          message: 'Put a value after sim.expiry<',
          params: { start: 0, end: 11 },
        },
      },
      'GET',
    ),
  )
  await open('/maintenance?view=rules&new_rule=sim.expiry%3C')
  const form = dialog()
  expect(form?.textContent).toContain('Put a value after sim.expiry<')
  await typeInto(form?.querySelector('input[aria-label="Name"]') ?? null, 'Broken')
  expect(button('Create rule', form ?? document)?.disabled).toBe(true)
})

it('Create maintenance rule on Things opens a new rule with the page’s search', async () => {
  await open('/maintenance?view=rules&new_rule=class%3Asim%20sim.expiry%3C%2B60d')
  const form = dialog()
  expect(form?.textContent).toContain('New maintenance rule')
  const search = form?.querySelector<HTMLInputElement>('[aria-label="Search"]')
  expect(search?.value ?? search?.textContent).toContain('class:sim sim.expiry<+60d')
  // The address keeps the view, not the search it opened with.
  expect(router.currentRoute.value.query).toEqual({ view: 'rules' })
})

it('a rule from a search closes on Escape without asking until something is typed', async () => {
  const asked = () =>
    [...document.body.querySelectorAll('dialog[open]')].some((one) =>
      one.textContent?.includes('Discard changes?'),
    )
  const escape = async () => {
    dialog()?.dispatchEvent(new Event('cancel', { cancelable: true }))
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 400))
  }
  await open('/maintenance?view=rules&new_rule=class%3Asim')
  await escape()
  expect(asked()).toBe(false)
  expect(dialog()).toBeNull()

  await router.push('/maintenance?view=rules&new_rule=class%3Asim')
  await flushPromises()
  await typeInto(dialog()?.querySelector('input[aria-label="Name"]') ?? null, 'SIMs')
  await escape()
  expect(asked()).toBe(true)
})

it('a viewer sees the rules but no New rule, Edit or row menu', async () => {
  await open('/maintenance?view=rules', 'viewer')
  expect(card()?.textContent).toContain('SIM 1')
  expect(button('New rule')).toBeUndefined()
  expect(button('Edit')).toBeUndefined()
  expect(document.body.querySelector('button[aria-label="SIM expiry: actions"]')).toBeNull()
  expect(document.body.querySelector('button[aria-label="SIM 1: rule actions"]')).toBeNull()
})

it('the Things search menu offers Create maintenance rule… for a search, not for All things', async () => {
  asRole('editor')
  const state = {
    q: 'class:sim',
    place: '',
    view: 'rows',
    columns: [],
    pins: [],
    sort: 'name',
    direction: 'asc',
  }
  router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: {} }] })
  await router.push('/')
  wrapper = mount(ListSwitcher, {
    attachTo: document.body,
    props: { state, canEdit: true, plain: false } as never,
    global: { plugins: [router, createPinia()] },
  })
  await flushPromises()
  const items = async () => {
    const trigger = document.body.querySelector<HTMLButtonElement>('.t-lists button')
    trigger?.click()
    await flushPromises()
    const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    return [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
  }
  const offered = (await items()).find((one) =>
    one.textContent?.includes('Create maintenance rule'),
  )
  offered?.click()
  await flushPromises()
  expect(wrapper.emitted('rule')).toHaveLength(1)

  wrapper.unmount()
  document.body.innerHTML = ''
  wrapper = mount(ListSwitcher, {
    attachTo: document.body,
    props: { state: { ...state, q: '' }, canEdit: true, plain: true } as never,
    global: { plugins: [router, createPinia()] },
  })
  await flushPromises()
  const plain = await items()
  // The menu opened: Save as list is there, the rule is not.
  expect(plain.some((one) => one.textContent?.includes('Save as list'))).toBe(true)
  const none = plain.find((one) => one.textContent?.includes('Create maintenance rule'))
  expect(none).toBeUndefined()
})

it('steps a counted thing (low stock) from its row, saved at once, and shows a viewer its count', async () => {
  const low = {
    ...rule,
    name: 'Low stock',
    q: 'class:consumable quantity<consumable.keep',
    due_key: null,
    due_name: null,
    matching: 1,
    overdue: 0,
    ignored: 0,
  } as unknown as MaintenanceRule
  const fuse = {
    ...thing(SIM1, 'Fuse'),
    quantity: 1,
    counted: true,
  } as unknown as MaintenanceRuleThing['thing']
  api.maintenanceRules.mockResolvedValue({ items: [low], today: '2026-11-02' })
  api.maintenanceRuleThings.mockResolvedValue({
    items: [
      { thing: fuse, due_on: '2026-11-02', overdue: false, snoozed_until: null, ignored: false },
    ],
    total: 1,
    today: '2026-11-02',
  })
  api.updateThing.mockImplementation(async (id: string, patch: { quantity: number }) => ({
    ...fuse,
    id,
    quantity: patch.quantity,
  }))
  await open('/maintenance?view=rules')
  const row = () => document.body.querySelector<HTMLElement>('[data-testid="rule-Low stock"]')

  // To act on today: the search compares no date.
  expect(row()?.textContent).toContain('today')
  document.body.querySelector<HTMLButtonElement>('button[aria-label="One more Fuse"]')?.click()
  await flushPromises()

  expect(api.updateThing).toHaveBeenCalledTimes(1)
  expect(api.updateThing.mock.calls[0]?.[1]).toEqual({ quantity: 2 })
  expect(row()?.querySelector('.t-steps__count')?.textContent?.trim()).toBe('2')
  // The press opened nothing.
  expect(router.currentRoute.value.path).toBe('/maintenance')
  wrapper?.unmount()
  document.body.innerHTML = ''

  await open('/maintenance?view=rules', 'viewer')
  expect(document.body.querySelector('button[aria-label="One more Fuse"]')).toBeNull()
  expect(row()?.textContent).toContain('Quantity 1')
})

it('Buy more on a counted row adds to the count the row shows after its − and +', async () => {
  const low = {
    ...rule,
    name: 'Low stock',
    q: 'class:consumable quantity<consumable.keep',
    due_key: null,
    due_name: null,
    matching: 1,
    overdue: 0,
    ignored: 0,
  } as unknown as MaintenanceRule
  const fuse = {
    ...thing(SIM1, 'Fuse'),
    quantity: 1,
    counted: true,
  } as unknown as MaintenanceRuleThing['thing']
  api.maintenanceRules.mockResolvedValue({ items: [low], today: '2026-11-02' })
  api.maintenanceRuleThings.mockResolvedValue({
    items: [
      { thing: fuse, due_on: '2026-11-02', overdue: false, snoozed_until: null, ignored: false },
    ],
    total: 1,
    today: '2026-11-02',
  })
  api.updateThing.mockImplementation(async (id: string, patch: { quantity: number }) => ({
    ...fuse,
    id,
    quantity: patch.quantity,
  }))
  api.purchases.mockResolvedValue({ items: [], stats: [] })
  await open('/maintenance?view=rules')
  document.body.querySelector<HTMLButtonElement>('button[aria-label="One more Fuse"]')?.click()
  await flushPromises()

  await rowMenu('Fuse', 'Buy more')

  expect(dialog()?.textContent).toContain('Add 1 to the quantity (2 → 3)')
})
