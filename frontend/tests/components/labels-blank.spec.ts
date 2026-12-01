// Blank labels on the Labels page: Add blank puts entries in To print with
// a free code each and `____` for the name, never a code a Thing has or the
// list has, shown before they are added; they are remembered and asked about
// with the rest, removed like a Thing's; once printed the server keeps their
// codes from new Things, so the next ones start past them.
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
  freeAssetIds: vi.fn(),
  issueAssetIds: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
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
// The server: the codes Things hold, and the highest printed on a blank
// label; the next free code is past both.
let held = new Set<number>()
let issued = 0
/** The free codes asked for, by `start` and `count`. */
const asked: [number, number][] = []

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>
beforeEach(() => {
  held = new Set([1, 2, 3, 5, 40])
  api.getThing.mockImplementation(async (one: string) => {
    if (!/^[0-9a-f-]{36}$/.test(one)) throw notFound()
    return thing(Number(one.slice(-12)))
  })
  issued = 0
  asked.length = 0
  api.nextAssetId.mockImplementation(async () => {
    const next = Math.max(issued, ...held) + 1
    return { asset_id: next, asset_label: code(next) }
  })
  api.freeAssetIds.mockImplementation(async (start: number, count: number) => {
    asked.push([start, count])
    const items = []
    for (let one = start; items.length < count; one++)
      if (!held.has(one)) items.push({ asset_id: one, asset_label: code(one) })
    return { items }
  })
  api.issueAssetIds.mockImplementation(async (through: number, seen?: number) => {
    const next = Math.max(issued, ...held) + 1
    if (seen !== undefined && seen !== next)
      throw new ApiError(new Response(null, { status: 409 }), 'Conflict', {
        detail: { code: 'thing.asset_ids_moved', message: 'Moved', params: {} },
      })
    issued = Math.max(issued, through)
    return api.nextAssetId()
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

async function labels(query: Record<string, string>, role = 'owner') {
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role }],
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
    // A workspace of its own each time: none of its codes kept yet.
    issued = 0
  }
})

it('asks the server once for the codes the dialog says, the list\u2019s own asked for too and left out', async () => {
  await labels({ ids: id(1) })
  await addBlanks(2)
  asked.length = 0
  await openBlanks()
  await type('How many', '3')
  await type('First code', '000-041')
  // 41 and 42 are in the list: 3 + 2 asked for, those 2 left out.
  expect(await shown()).toBe('Codes 000-043 – 000-045')
  expect(asked.at(-1)).toEqual([41, 5])
})

it('has the server keep the blank labels\u2019 codes from new Things as they are added: another device starts past them', async () => {
  await labels({ ids: id(1) })
  await addBlanks(3)
  expect(api.issueAssetIds.mock.calls).toEqual([[43, 41]])
  expect(codesListed()).toEqual(['000-001', '000-041', '000-042', '000-043'])

  // Another device, its own list empty: the next free code is past them.
  wrapper!.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  await labels({})
  await openBlanks()
  expect(input('First code').value).toBe('000-044')
  expect(await shown()).toBe('Code 000-044')
})

it('prints blank labels with no further request: their codes were kept as they were added', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ ids: id(1), out: 'sheets' })
  await addBlanks(2)
  api.issueAssetIds.mockClear()
  document.querySelector<HTMLButtonElement>('[data-testid="labels-print"]')!.click()
  await flushPromises()
  expect(print).toHaveBeenCalled()
  expect(api.issueAssetIds).not.toHaveBeenCalled()
})

it('adds nothing when the server could not keep the codes, says so, and adds them on a second try', async () => {
  await labels({ ids: id(1) })
  api.issueAssetIds.mockRejectedValueOnce(
    new ApiError(new Response(null, { status: 503 }), 'Unavailable', { detail: 'Down' }),
  )
  await openBlanks()
  await type('How many', '2')
  await shown()
  button('Add 2 blank labels', dialog()!)!.click()
  await flushPromises()
  expect(dialog()!.textContent).toContain('The codes could not be kept for the blank labels')
  expect(listed()).toEqual(['Thing 1'])
  expect(remembered()).toEqual([id(1)])

  button('Add 2 blank labels', dialog()!)!.click()
  await flushPromises()
  expect(dialog()).toBeNull()
  expect(codesListed()).toEqual(['000-001', '000-041', '000-042'])
  expect(issued).toBe(42)
})

it('offers no Add blank to a viewer, who numbers no Things', async () => {
  await labels({ ids: id(1) }, 'viewer')
  expect(listed()).toEqual(['Thing 1'])
  expect(button('Add blank')).toBeUndefined()
})

it('shows the codes for the first code typed last, though an answer for one typed before comes after it', async () => {
  await labels({})
  await openBlanks()
  await shown()
  const fast = api.freeAssetIds.getMockImplementation()!
  api.freeAssetIds.mockImplementation(async (start: number, count: number) => {
    if (start === 1) await new Promise((done) => setTimeout(done, 400))
    return fast(start, count)
  })
  await type('First code', '1')
  // Its request is out, and slow; then another code.
  await new Promise((done) => setTimeout(done, 300))
  await type('First code', '39')
  expect(await shown()).toBe('Code 000-039')
  await new Promise((done) => setTimeout(done, 400))
  await flushPromises()
  expect(await shown()).toBe('Code 000-039')
})

it('finds the codes again when another device kept them while the dialog was open, and adds the next free ones', async () => {
  await labels({ ids: id(1) })
  await openBlanks()
  await type('How many', '2')
  expect(await shown()).toBe('Codes 000-041, 000-042')
  // Another device adds 000-041 to 000-043 meanwhile.
  issued = 43
  button('Add 2 blank labels', dialog()!)!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 1'])
  expect(dialog()!.querySelector('[data-testid="labels-blanks-moved"]')).not.toBeNull()
  expect(input('First code').value).toBe('000-044')
  expect(await shown()).toBe('Codes 000-044, 000-045')

  button('Add 2 blank labels', dialog()!)!.click()
  await flushPromises()
  expect(codesListed()).toEqual(['000-001', '000-044', '000-045'])
  expect(api.issueAssetIds.mock.calls).toEqual([
    [42, 41],
    [45, 44],
  ])
})

it('keeps the dialog open while Add waits on the server: Cancel and Escape wait too', async () => {
  await labels({ ids: id(1) })
  let answer = () => {}
  const real = api.issueAssetIds.getMockImplementation()!
  api.issueAssetIds.mockImplementationOnce(async (through: number, seen?: number) => {
    await new Promise<void>((done) => {
      answer = done
    })
    return real(through, seen)
  })
  await openBlanks()
  await shown()
  button('Add 1 blank label', dialog()!)!.click()
  await flushPromises()
  expect(button('Cancel', dialog()!)!.disabled).toBe(true)
  dialog()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  dialog()!.dispatchEvent(new Event('cancel', { cancelable: true }))
  await flushPromises()
  expect(dialog()).not.toBeNull()

  answer()
  await flushPromises()
  expect(dialog()).toBeNull()
  expect(codesListed()).toEqual(['000-001', '000-041'])
})

it('warns before blank labels past the next free code: every Thing added later is numbered past them', async () => {
  await labels({})
  await openBlanks()
  await shown()
  expect(dialog()!.querySelector('[data-testid="labels-blanks-past"]')).toBeNull()
  expect(button('Add 1 blank label', dialog()!)).toBeDefined()

  await type('First code', '41000')
  expect(await shown()).toBe('Code 041-000')
  expect(dialog()!.querySelector('[data-testid="labels-blanks-past"]')!.textContent).toContain(
    '000-041 is the next free code',
  )
  button('Add anyway', dialog()!)!.click()
  await flushPromises()
  expect(codesListed()).toEqual(['041-000'])
  expect(api.issueAssetIds.mock.calls).toEqual([[41000, 41]])
})
