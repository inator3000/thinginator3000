// Print on Niimbot on the label page, in Chromium with the kit's styles, over
// a fake printer in place of niimbluelib's Bluetooth client: a browser without
// Web Bluetooth gets the hint instead of the button; with it, the dialog
// shows each label's dots as they print (one canvas pixel a printer dot),
// Print connects first and prints the batch with its progress, the
// connection stays with its battery and a Disconnect, and a printer error is
// a toast to act on.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { clearToasts, toasts } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({ getThing: vi.fn(), listThings: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const printer = vi.hoisted(() => {
  const state = { pages: 0, initError: null as Error | null }
  type Listener = (event: unknown) => void
  class FakeClient {
    private listeners = new Map<string, Set<Listener>>()
    protocol = {
      newPrintTask: (_name: string, options: { totalPages: number }) => ({
        printInit: async () => {
          if (state.initError) throw state.initError
        },
        printPage: async () => {
          state.pages++
        },
        waitForPageFinished: async () => {},
        waitForFinished: async () => {
          for (let page = 1; page <= options.totalPages; page++)
            this.emit('printprogress', { page })
        },
        printEnd: async () => true,
      }),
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

import { PrintError } from '@mmote/niimbluelib'
import { workspaceStore } from '../../src/api/client'
import { disconnectNiimbot } from '../../src/lib/niimbot/session'
import LabelsView from '../../src/views/things/LabelsView.vue'

const things = Array.from({ length: 3 }, (_, i) => ({
  id: `019f0000-0000-7000-8000-${String(i).padStart(12, '0')}`,
  name: `Thing ${i + 1}`,
  asset_label: `000-${String(i + 1).padStart(3, '0')}`,
  path: [],
}))
let wrapper: ReturnType<typeof mount> | undefined

function withBluetooth(on: boolean) {
  Object.defineProperty(navigator, 'bluetooth', { value: on ? {} : undefined, configurable: true })
}

async function labelPage(width = 1280) {
  await page.viewport(width, 900)
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  api.getThing.mockImplementation(async (id: string) => things.find((one) => one.id === id))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query: { ids: things.map((one) => one.id).join(',') } })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await vi.waitFor(() => expect(document.querySelector('.t-labels-print .t-label')).not.toBeNull())
  await flushPromises()
}

const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text,
  )

async function openDialog() {
  button('Print on Niimbot')!.click()
  await vi.waitFor(() =>
    expect(document.querySelectorAll('canvas.t-niimbot__label')).toHaveLength(3),
  )
}

afterEach(async () => {
  await disconnectNiimbot()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  clearToasts()
  printer.state.pages = 0
  printer.state.initError = null
  document.body.innerHTML = ''
  withBluetooth(false)
})

describe('Print on Niimbot', () => {
  it('is a hint, not a button, in a browser without Bluetooth', async () => {
    withBluetooth(false)
    await labelPage()
    expect(button('Print on Niimbot')).toBeUndefined()
    expect(document.querySelector('[data-testid="niimbot-hint"]')?.textContent).toContain(
      'needs Chrome or Edge with Bluetooth',
    )
  })

  for (const bluetooth of [true, false]) {
    it(`leaves a 390 phone's label page its width ${bluetooth ? 'with the button' : 'with the hint'}`, async () => {
      withBluetooth(bluetooth)
      await labelPage(390)
      expect(!!button('Print on Niimbot')).toBe(bluetooth)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
      const header = document.querySelector('.ik-page-header__actions')!
      for (const one of header.querySelectorAll('button')) {
        expect(one.getBoundingClientRect().right).toBeLessThanOrEqual(390)
      }
    })
  }

  it('shows every label’s dots, 472 × 142 for the 12 × 40 roll, before printing', async () => {
    withBluetooth(true)
    await labelPage()
    await openDialog()
    const canvases = [...document.querySelectorAll<HTMLCanvasElement>('canvas.t-niimbot__label')]
    expect(canvases.map((one) => [one.width, one.height])).toEqual([
      [472, 142],
      [472, 142],
      [472, 142],
    ])
    // Black dots and white ones only: what the printer gets.
    const pixels = canvases[0]!.getContext('2d')!.getImageData(0, 0, 472, 142).data
    const values = new Set<number>()
    for (let at = 0; at < pixels.length; at += 4) values.add(pixels[at]!)
    expect([...values].sort((a, b) => a - b)).toEqual([0, 255])
    expect(document.querySelector('[data-testid="niimbot-printer"]')?.textContent).toContain(
      'No printer connected',
    )
  })

  it('connects on Print, prints the batch, and stays connected with the battery and a Disconnect', async () => {
    withBluetooth(true)
    await labelPage()
    await openDialog()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toBe(3)
    const status = document.querySelector('[data-testid="niimbot-printer"]')!
    expect(status.textContent).toContain('Connected to D11_H · battery 75%')
    button('Disconnect')!.click()
    await vi.waitFor(() => expect(status.textContent).toContain('No printer connected'))
  })

  it('says a busy printer is held by the NIIMBOT app', async () => {
    withBluetooth(true)
    printer.state.initError = new PrintError('Print error 9: PrinterBusy', 9)
    await labelPage()
    await openDialog()
    button('Print 3 labels')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text).join(' ')).toContain('Close the NIIMBOT app'),
    )
    expect(toasts.find((one) => one.text.includes('NIIMBOT'))?.tone).toBe('error')
  })
})
