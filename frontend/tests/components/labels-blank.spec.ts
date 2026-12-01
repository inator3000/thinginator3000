// Blank labels on the Labels page: Add blank puts entries in To print with
// a free code each and `____` for the name, never a code a Thing has or the
// list has, shown before they are added; they are remembered and asked about
// with the rest, removed like a Thing's, and the next ones start past the
// highest printed.
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  nextAssetId: vi.fn(),
  thingByAsset: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import NiimbotPrintPanel from '../../src/components/NiimbotPrintPanel.vue'
import LabelsView from '../../src/views/things/LabelsView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const code = (n: number) => `000-${String(n).padStart(3, '0')}`
const thing = (n: number) => ({
  id: id(n),
  name: `Thing ${n}`,
  asset_label: code(n),
  path: [],
  is_place: false,
  cover: null,
})
const KEY = 'thinginator.labels.queue.7'
const remembered = () => JSON.parse(localStorage.getItem(KEY) ?? 'null')
const notFound = () =>
  new ApiError(new Response(null, { status: 404 }), 'Not Found', { detail: 'Thing not found' })
/** The codes Things hold; the next free one is past the highest. */
let held = new Set<number>()

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>
beforeEach(() => {
  held = new Set([1, 2, 3, 5, 40])
  api.getThing.mockImplementation(async (one: string) => {
    if (!/^[0-9a-f-]{36}$/.test(one)) throw notFound()
    return thing(Number(one.slice(-12)))
  })
  api.nextAssetId.mockImplementation(async () => {
    const next = Math.max(0, ...held) + 1
    return { asset_id: next, asset_label: code(next) }
  })
  api.thingByAsset.mockImplementation(async (label: string) => {
    const n = Number(label.replace('-', ''))
    if (!held.has(n)) throw notFound()
    return thing(n)
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

async function labels(query: Record<string, string>) {
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}
const rows = () => [...document.querySelectorAll('[aria-label="To print"] [role="listitem"]')]
const listed = () => rows().map((one) => one.querySelector('strong')?.textContent)
const codesListed = () => rows().map((one) => one.querySelector('.t-labels__code')?.textContent)
const button = (text: string, within: ParentNode = document) =>
  [...within.querySelectorAll('button')].find((one) => one.textContent?.trim() === text)
const dialog = () => document.querySelector('dialog[open][data-testid="labels-blanks"]')
const input = (label: string) =>
  [...dialog()!.querySelectorAll('.ik-field')]
    .find((one) => one.querySelector('.ik-field__label')?.textContent?.trim() === label)!
    .querySelector('input')!
async function type(label: string, value: string) {
  const one = input(label)
  one.value = value
  one.dispatchEvent(new Event('input', { bubbles: true }))
  one.dispatchEvent(new Event('change', { bubbles: true }))
  one.dispatchEvent(new Event('blur'))
  await flushPromises()
}
/** The codes the dialog says it will add, once it has found them. */
async function shown() {
  let said = ''
  await vi.waitFor(() => {
    said = dialog()!.querySelector('[data-testid="labels-blanks-codes"]')!.textContent!.trim()
  })
  return said
}
async function openBlanks() {
  button('Add blank')!.click()
  await flushPromises()
  expect(dialog()).not.toBeNull()
}
async function addBlanks(count: number, start?: string) {
  await openBlanks()
  await type('How many', String(count))
  if (start !== undefined) await type('First code', start)
  await shown()
  button(`Add ${count} blank label${count === 1 ? '' : 's'}`, dialog()!)!.click()
  await flushPromises()
}

it('adds blank labels after the Things, from the next free code, named ____, with no Thing made', async () => {
  await labels({ ids: id(1) })
  await openBlanks()
  expect(input('First code').value).toBe('000-041')
  await type('How many', '2')
  expect(await shown()).toBe('Codes 000-041, 000-042')
  button('Add 2 blank labels', dialog()!)!.click()
  await flushPromises()

  expect(dialog()).toBeNull()
  expect(listed()).toEqual(['Thing 1', '____', '____'])
  expect(codesListed()).toEqual(['000-001', '000-041', '000-042'])
  // A Thing's row opens it; a blank's opens nothing, and says it is blank.
  expect(rows()[0]!.querySelector('a')?.getAttribute('href')).toBe(`/things/${id(1)}`)
  expect(rows()[1]!.querySelector('a')).toBeNull()
  expect(rows()[1]!.textContent).toContain('Blank label')
  expect(document.querySelector('[data-testid="labels-print"]')!.textContent).toContain(
    'Print 3 labels',
  )
  expect(api.getThing).not.toHaveBeenCalledWith(expect.stringContaining('blank'))
})

it('skips the codes Things hold and those already in the list, from a first code typed', async () => {
  await labels({ ids: id(1) })
  await addBlanks(1, '4')
  expect(codesListed()).toEqual(['000-001', '000-004'])

  await openBlanks()
  await type('How many', '4')
  await type('First code', '000-001')
  // 1, 2, 3 and 5 are Things', 4 is in the list already.
  expect(await shown()).toBe('Codes 000-006 – 000-009')
  await type('First code', '39')
  expect(await shown()).toBe('Codes 000-039, 000-041 – 000-043')
  await type('First code', 'abc')
  await vi.waitFor(() => expect(dialog()!.textContent).toContain('Type a code, like 000-042.'))
  expect(button('Add', dialog()!)!.disabled).toBe(true)
})

it('does not add the same code twice: the next ones go on past those in the list', async () => {
  await labels({})
  await addBlanks(2)
  await addBlanks(1)
  expect(codesListed()).toEqual(['000-041', '000-042', '000-043'])
})

it('remembers blank labels with the list, shows them again on /labels opened bare, and removes one', async () => {
  await labels({ ids: id(2) })
  await addBlanks(2)
  expect(remembered()).toHaveLength(3)
  wrapper!.unmount()
  wrapper = undefined
  document.body.innerHTML = ''

  await labels({})
  expect(listed()).toEqual(['Thing 2', '____', '____'])
  expect(codesListed()).toEqual(['000-002', '000-041', '000-042'])
  document
    .querySelector<HTMLButtonElement>('button[aria-label="Remove blank label 000-041"]')!
    .click()
  await flushPromises()
  expect(codesListed()).toEqual(['000-002', '000-042'])
  expect(remembered()).toHaveLength(2)
})

it('keeps blank labels when a set arrives: Keep leaves them, Add puts the set after them, Replace drops them', async () => {
  for (const [answer, expected] of [
    ['Keep', ['000-041', '000-042']],
    ['Add', ['000-041', '000-042', '000-003']],
    ['Replace', ['000-003']],
  ] as const) {
    await labels({})
    await addBlanks(2)
    wrapper!.unmount()
    document.body.innerHTML = ''

    await labels({ ids: id(3) })
    const asked = document.querySelector('dialog[open][data-testid="labels-arriving"]')!
    expect(asked.textContent).toContain('You already have 2 labels to print')
    button(answer, asked)!.click()
    await flushPromises()
    expect(codesListed()).toEqual(expected)
    wrapper!.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
    localStorage.clear()
  }
})

it('starts the next blank labels past the highest printed on sheets, though no Thing has those codes yet', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ ids: id(1), out: 'sheets' })
  await addBlanks(3)
  document.querySelector<HTMLButtonElement>('[data-testid="labels-print"]')!.click()
  await flushPromises()
  expect(print).toHaveBeenCalled()

  button('Clear')!.click()
  await flushPromises()
  await openBlanks()
  expect(input('First code').value).toBe('000-044')
  // A Thing numbered past them since: the next free code is the start.
  held.add(50)
  button('Cancel', dialog()!)!.click()
  await flushPromises()
  await openBlanks()
  expect(input('First code').value).toBe('000-051')
})

it('starts the next blank labels past the highest the Niimbot printed, not past those it did not', async () => {
  await labels({ ids: id(1), out: 'niimbot' })
  await addBlanks(3)
  const panel = await vi.waitFor(() => {
    const found = wrapper!.findComponent(NiimbotPrintPanel)
    expect(found.exists()).toBe(true)
    return found
  })
  // Stopped after the Thing and the first blank label.
  const items = panel.props('items') as { id: string }[]
  panel.vm.$emit('printed', items.slice(0, 2))
  await flushPromises()
  await openBlanks()
  // 41 printed; 42 and 43 are still in the list, so the next free from 42 is 44.
  expect(input('First code').value).toBe('000-042')
  expect(await shown()).toBe('Code 000-044')
})
