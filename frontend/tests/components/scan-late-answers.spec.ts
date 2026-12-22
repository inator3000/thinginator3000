// A label's look-up that answers late or fails: the page the user went on to
// stays, and a label that could not be looked up once can be read again.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  thingByAsset: vi.fn(),
  getThing: vi.fn(),
  listThings: vi.fn(),
  scanSession: vi.fn(async () => ({ items: [], expires_at: null })),
  addToScanSession: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})
import { workspaceStore } from '../../src/api/client'
import AssetView from '../../src/views/things/AssetView.vue'
import ScanView from '../../src/views/things/ScanView.vue'
import { useAuthStore } from '../../src/stores/auth'
import { cardTitle, lookupLine, useScan } from '../../src/views/things/scan/useScan'
import { thing } from './lists-support'

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
})
afterEach(() => {
  wrapper?.unmount()
  workspaceStore.clear()
  document.body.innerHTML = ''
})
async function open(at: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/scan', component: ScanView },
      { path: '/a/:asset', component: AssetView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push(at)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router] }, attachTo: document.body },
  )
  await flushPromises()
  return router
}
async function type(text: string) {
  const input = document.querySelector<HTMLInputElement>(
    'input[aria-label="Label number or text"]',
  )!
  input.value = text
  input.dispatchEvent(new Event('input'))
  await flushPromises()
  input.form!.requestSubmit()
  await flushPromises()
}

describe('late look-ups', () => {
  it('AssetView: leaving while the label is looked up stays where the user went', async () => {
    let answer = (_: unknown) => {}
    api.thingByAsset.mockReturnValue(new Promise((r) => (answer = r)))
    const router = await open('/a/000-042')
    await router.push('/lists')
    answer({ ...thing('Box'), asset_label: '000-042' })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/lists')
  })
  it('AssetView: another label opened meanwhile is the one that opens', async () => {
    const answers = new Map<string, (_: unknown) => void>()
    api.thingByAsset.mockImplementation(
      (number: string) => new Promise((r) => answers.set(number, r)),
    )
    const router = await open('/a/000-042')
    await router.push('/a/000-043')
    await flushPromises()
    answers.get('42')?.({ ...thing('Box'), id: 'first' })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/a/000-043')
    answers.get('43')?.({ ...thing('Crate'), id: 'second' })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/things/second')
  })
  it('Scan: leaving while a typed number is looked up stays where the user went', async () => {
    let answer = (_: unknown) => {}
    api.thingByAsset.mockReturnValue(new Promise((r) => (answer = r)))
    const router = await open('/scan')
    await type('42')
    await router.push('/lists')
    answer({ ...thing('Box'), asset_label: '000-042', children_count: 0 })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/lists')
  })
})
describe('a look-up that failed once', () => {
  it('Scan several: the same label read again is asked again', async () => {
    localStorage.setItem('thinginator.scan.mode', 'several')
    const box = { ...thing('Box'), asset_label: '000-042', children_count: 0 }
    api.thingByAsset.mockReset()
    api.thingByAsset.mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValue(box)
    api.addToScanSession.mockResolvedValue({
      added: true,
      session: { items: [{ thing: box }], expires_at: null },
    })
    await open('/scan')
    await type('42')
    await type('42')
    expect({
      asked: api.thingByAsset.mock.calls.length,
      added: api.addToScanSession.mock.calls.length,
    }).toEqual({ asked: 2, added: 1 })
  })
  it('Open: the same number typed again is asked again', async () => {
    api.thingByAsset.mockReset()
    api.thingByAsset
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValue({ ...thing('Box'), asset_label: '000-042', children_count: 0 })
    const router = await open('/scan')
    await type('42')
    await type('42')
    expect({
      asked: api.thingByAsset.mock.calls.length,
      at: router.currentRoute.value.path,
    }).toEqual({
      asked: 2,
      at: `/things/${thing('Box').id}`,
    })
  })
})
it('What’s inside: a label that failed is asked again once it comes back into view, not on every look', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  try {
    api.thingByAsset.mockReset()
    api.thingByAsset
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValue({ ...thing('Box'), asset_label: '000-042', children_count: 0 })
    let scan!: ReturnType<typeof useScan>
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
    })
    wrapper = mount(
      {
        setup() {
          scan = useScan()
          return () => scan.cards.value.map((one) => h('p', lookupLine(one.lookup)))
        },
      },
      { global: { plugins: [router] } },
    )
    scan.setMode('look')
    const box = { left: 0, top: 0, width: 1, height: 1 }
    const look = async (...values: string[]) => {
      scan.onCodes(values.map((value) => ({ value, box })) as never)
      await flushPromises()
      vi.advanceTimersByTime(300)
    }
    await look('42')
    await look('42')
    await look('42')
    expect(api.thingByAsset).toHaveBeenCalledTimes(1)
    expect(scan.cards.value[0]?.lookup.state).toBe('failed')
    await look()
    await look()
    await look()
    await look()
    await look('42')
    expect(api.thingByAsset).toHaveBeenCalledTimes(2)
    expect(cardTitle(scan.cards.value[0]!.lookup)).toBe('Box')
  } finally {
    vi.useRealTimers()
  }
})
it('a label of a workspace the account is not in says so, and does not offer to open it there', async () => {
  useAuthStore().user = {
    workspaces: [
      { id: '7', name: 'Home' },
      { id: '8', name: 'Office' },
    ],
  } as never
  await open('/scan')
  await type(`${window.location.origin}/a/000-042?workspace=9`)
  expect(document.body.textContent).toContain('one you are not in')
  expect(document.body.textContent).not.toContain('tap to open it there')
})
