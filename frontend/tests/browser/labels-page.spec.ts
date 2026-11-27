// The Labels page in Chromium with the kit's styles, over a fake API and a
// fake Niimbot in place of niimbluelib's Bluetooth client: it has its own
// place in the app's menu and three tabs (Print, Printer, Templates), the tab
// in the address; Printer connects, says what the printer says of its
// battery and roll, keeps this device's print settings and prints a test
// label with them; a browser without Web Bluetooth says so there, the rest of
// the page still works; a 390 phone keeps every tab its width.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { clearToasts, ConfirmHost, toasts } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const printer = vi.hoisted(() => {
  const state = {
    tasks: [] as { density: number; totalPages: number }[],
    pages: [] as { rows: number; cols: number }[],
  }
  type Listener = (event: unknown) => void
  class FakeClient {
    private listeners = new Map<string, Set<Listener>>()
    protocol = {
      newPrintTask: (_name: string, options: { totalPages: number; density: number }) => {
        state.tasks.push({ density: options.density, totalPages: options.totalPages })
        return {
          printInit: async () => {},
          printPage: async (image: { rows: number; cols: number }) => {
            state.pages.push({ rows: image.rows, cols: image.cols })
          },
          waitForPageFinished: async () => {},
          waitForFinished: async () => {
            for (let page = 1; page <= options.totalPages; page++)
              this.emit('printprogress', { page })
          },
          printEnd: async () => true,
        }
      },
    }
    on(name: string, listener: Listener) {
      if (!this.listeners.has(name)) this.listeners.set(name, new Set())
      this.listeners.get(name)!.add(listener)
    }
    off(name: string, listener: Listener) {
      this.listeners.get(name)?.delete(listener)
    }
    emit(name: string, event: unknown) {
      for (const listener of this.listeners.get(name) ?? []) listener(event)
    }
    async connect() {
      return { deviceName: 'D11_H-G613000000', result: 1 }
    }
    async disconnect() {
      this.emit('disconnect', {})
    }
    getModelMetadata() {
      return { model: 'D11_H', dpi: 300, printheadPixels: 142, printDirection: 'left' }
    }
    getPrinterInfo() {
      return { batteryPercents: 75 }
    }
    getRfidInfo() {
      return { labelRfidInfo: { tagPresent: true, allPaper: 155, usedPaper: 35 } }
    }
    getHeartbeatData() {
      return { paperInserted: true, lidClosed: true }
    }
    getPrintTaskType() {
      return 'D110M_V4'
    }
  }
  return { state, FakeClient }
})
vi.mock('@mmote/niimbluelib', async (original) => ({
  ...(await original<typeof import('@mmote/niimbluelib')>()),
  NiimbotBluetoothClient: printer.FakeClient,
}))

import { CodeEditor } from '@inator/ui-kit/code-editor'
import { workspaceStore } from '../../src/api/client'
import { disconnectNiimbot } from '../../src/lib/niimbot/session'
import LabelsView from '../../src/views/things/LabelsView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>

function withBluetooth(on: boolean) {
  Object.defineProperty(navigator, 'bluetooth', { value: on ? {} : undefined, configurable: true })
}
const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text,
  )
const tabNamed = (text: string) =>
  [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(
    (one) => one.textContent?.trim() === text,
  )

async function labels(query: Record<string, string> = {}, width = 1280) {
  await page.viewport(width, 900)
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
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

afterEach(async () => {
  await disconnectNiimbot()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  clearToasts()
  printer.state.tasks = []
  printer.state.pages = []
  document.body.innerHTML = ''
  withBluetooth(false)
})

describe('the Labels page', () => {
  it('opens on Print, saying how to pick Things when none were named, the tab in the address', async () => {
    withBluetooth(true)
    await labels()
    expect(tabNamed('Print')?.getAttribute('aria-selected')).toBe('true')
    expect(document.body.textContent).toContain('Nothing to print yet')
    tabNamed('Printer')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe('printer'))
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-printer"]')?.textContent).toContain(
        'Not connected',
      ),
    )
    tabNamed('Templates')!.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain('Label templates'))
    expect(router.currentRoute.value.query.tab).toBe('templates')
    tabNamed('Print')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBeUndefined())
  })

  it('Printer connects, says its battery and the labels left, and prints a test label with the settings', async () => {
    withBluetooth(true)
    await labels({ tab: 'printer' })
    button('Connect')!.click()
    const status = () => document.querySelector('[data-testid="niimbot-printer"]')?.textContent
    await vi.waitFor(() => expect(status()).toContain('Connected'))
    expect(status()).toContain('D11_H-G613000000')
    const facts = document.querySelector('dl[aria-label="The printer"]')!.textContent
    expect(facts).toContain('75%')
    expect(facts).toContain('120 of 155 left')

    const density = document.querySelector('[aria-label="Density"]')!
    const five = [...density.querySelectorAll<HTMLElement>('button, [role="radio"]')].find(
      (one) => one.textContent?.trim() === '5',
    )!
    five.click()
    await flushPromises()
    await vi.waitFor(() => expect(button('Print test label')?.disabled).toBe(false))
    button('Print test label')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain('Printed the test label.'),
    )
    expect(printer.state.tasks).toEqual([{ density: 5, totalPages: 1 }])
    // One 40 mm label: 472 rows of dots.
    expect(printer.state.pages.map((one) => one.rows)).toEqual([472])
    // Kept on the device for the next print.
    expect(JSON.parse(localStorage.getItem('thinginator.niimbot.settings')!).density).toBe(5)
  })

  it('Printer, in a browser without Web Bluetooth, says so and still keeps the settings and the test label', async () => {
    withBluetooth(false)
    await labels({ tab: 'printer' })
    expect(document.querySelector('[data-testid="niimbot-unsupported"]')?.textContent).toContain(
      'Web Bluetooth',
    )
    expect(button('Connect')).toBeUndefined()
    expect(document.querySelector('[aria-label="Density"]')).not.toBeNull()
    await vi.waitFor(() =>
      expect(document.querySelector('canvas[aria-label="The test label"]')).not.toBeNull(),
    )
    expect(button('Print test label')?.disabled).toBe(true)
  })

  it('asks before another tab, Labels in the menu, another page or a reload drops a template’s changes not saved', async () => {
    withBluetooth(true)
    await labels({ tab: 'templates' })
    const newTemplate = await vi.waitFor(() => {
      const found = button('New template')
      expect(found).toBeDefined()
      return found!
    })
    newTemplate.click()
    const editor = await vi.waitFor(() => {
      const found = wrapper!.findComponent(CodeEditor)
      expect(found.exists()).toBe(true)
      return found
    })
    editor.vm.$emit('update:modelValue', 'name: Box\nsize: 12x40\nitems: []\n')
    await flushPromises()
    // The menu's Labels: the same page, the query alone changes.
    void router.push('/labels')
    await vi.waitFor(() => expect(document.body.textContent).toContain('Discard changes?'))
    button('Keep editing')!.click()
    await vi.waitFor(() => expect(button('Keep editing')).toBeUndefined())
    expect(router.currentRoute.value.query.tab).toBe('templates')
    expect(wrapper!.findComponent(CodeEditor).props('modelValue')).toContain('name: Box')
    // A reload or closing the tab: the browser asks.
    const unload = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(unload)
    expect(unload.defaultPrevented).toBe(true)
    // Another page.
    void router.push('/things')
    await vi.waitFor(() => expect(document.body.textContent).toContain('Discard changes?'))
    button('Keep editing')!.click()
    await vi.waitFor(() => expect(button('Keep editing')).toBeUndefined())
    expect(router.currentRoute.value.path).toBe('/labels')
    expect(wrapper!.findComponent(CodeEditor).props('modelValue')).toContain('name: Box')
    tabNamed('Printer')!.click()
    await vi.waitFor(() => expect(button('Discard')).toBeDefined())
    button('Discard')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe('printer'))
  })

  it('keeps the labels being printed when the print dialog’s Templates… opens the Templates tab', async () => {
    withBluetooth(true)
    api.getThing.mockImplementation(async (id: string) => ({
      id,
      name: 'Drill',
      asset_label: '000-001',
      path: [],
    }))
    const id = '019f0000-0000-7000-8000-000000000001'
    await labels({ ids: id, format: 'a4-3x8' })
    const open = await vi.waitFor(() => {
      const found = button('Print on Niimbot')
      expect(found?.disabled).toBe(false)
      return found!
    })
    open.click()
    const templates = await vi.waitFor(() => {
      const found = button('Templates…')
      expect(found).toBeDefined()
      return found!
    })
    templates.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe('templates'))
    expect(router.currentRoute.value.query).toMatchObject({ ids: id, format: 'a4-3x8' })
  })

  it('shows Disconnect whole beside a long printer name on a 412 phone', async () => {
    withBluetooth(true)
    await labels({ tab: 'printer' }, 412)
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    await flushPromises()
    const disconnect = button('Disconnect')!
    for (const one of [disconnect, ...disconnect.querySelectorAll<HTMLElement>('*')]) {
      expect(one.scrollWidth).toBeLessThanOrEqual(one.clientWidth)
    }
    expect(disconnect.getBoundingClientRect().right).toBeLessThanOrEqual(412)
  })

  for (const tab of ['print', 'printer', 'templates']) {
    it(`keeps a 390 phone's ${tab} tab its width`, async () => {
      withBluetooth(true)
      await labels({ tab }, 390)
      await vi.waitFor(() =>
        expect(document.querySelector('#t-labels-panel')?.textContent?.length).toBeGreaterThan(40),
      )
      await flushPromises()
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
      for (const one of document.querySelectorAll<HTMLElement>('#t-labels-panel button')) {
        expect(one.getBoundingClientRect().right).toBeLessThanOrEqual(390)
      }
    })
  }
})
