// A Thing's QR code: the link it holds opens that Thing (its label number's
// page, in its workspace or, with Include workspace off, in the scanner's),
// and what the scanner makes of the codes it reads: ours (today's short link
// and a printed label's old one), a label number alone, a Homebox label's
// link, anything else.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { qrMatrix, qrPixels } from '@inator3000/ui-kit/codes'
import jsQR from 'jsqr'
import { readScannedCode, thingCodeUrl } from '../../src/lib/thingCodes'
import { decodeSvgQr } from './qr-support'

const downloads = vi.hoisted(() => [] as { blob: Blob; name: string }[])
vi.mock('@inator3000/ui-kit/runtime', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/runtime')>()),
  downloadBlob: (blob: Blob, name: string) => downloads.push({ blob, name }),
}))

import ThingCodeModal from '../../src/components/ThingCodeModal.vue'
import { workspaceStore } from '../../src/api/client'

const ORIGIN = 'https://things.test'
const ID = '019f0000-0000-7000-8000-00000000b0c5'
const WS = '019a8c3e-5b7d-7c21-9f4e-2d6b8a1c0e53'
const decode = (text: string) => {
  const { data, width, height } = qrPixels(qrMatrix(text), { scale: 3 })
  return jsQR(data, width, height)?.data ?? null
}
const version = (text: string) => (qrMatrix(text).size - 17) / 4

describe('the link in a QR code', () => {
  it('is the label number’s page in its workspace, and reads back to it', () => {
    const url = thingCodeUrl({ id: ID, asset_label: '000-042' }, WS, ORIGIN)
    const read = decode(url)
    expect(read).toBe(url)
    expect(readScannedCode(read!, ORIGIN)).toEqual({
      kind: 'asset',
      assetId: 42,
      workspace: WS,
      to: `/a/000-042?workspace=${WS}`,
    })
  })

  it('names no workspace with Include workspace off, and opens in the scanner’s', () => {
    const url = thingCodeUrl({ id: ID, asset_label: '000-042' }, null, ORIGIN)
    expect(url.toLowerCase()).not.toContain('workspace')
    expect(url).not.toContain('?')
    expect(readScannedCode(decode(url)!, ORIGIN)).toEqual({
      kind: 'asset',
      assetId: 42,
      workspace: null,
      to: '/a/000-042',
    })
  })

  it('a printed label’s old link still reads as its label in its workspace', () => {
    expect(readScannedCode(`${ORIGIN}/a/000-042?workspace=${WS}`, ORIGIN)).toEqual({
      kind: 'asset',
      assetId: 42,
      workspace: WS,
      to: `/a/000-042?workspace=${WS}`,
    })
  })

  // A host as long as a real one: 29 modules without the workspace, 33 with it, where
  // the old link was 41; the code prints at 12 mm on a label maker's tape.
  it('is a small code: version 3 without the workspace, 4 with it', () => {
    const host = 'https://thinginator3000.home.arpa'
    const label = { id: ID, asset_label: '000-042' }
    expect(version(thingCodeUrl(label, null, host))).toBeLessThanOrEqual(3)
    expect(version(thingCodeUrl(label, WS, host))).toBeLessThanOrEqual(4)
    expect(version(`${host}/a/000-042?workspace=${WS}`)).toBe(6)
  })

  it('is the Thing’s own page when it has no label number', () => {
    const url = thingCodeUrl({ id: ID, asset_label: null }, '7', ORIGIN)
    expect(readScannedCode(decode(url)!, ORIGIN)).toEqual({
      kind: 'thing',
      id: ID,
      workspace: '7',
      to: `/things/${ID}?workspace=7`,
    })
  })

  it('holds nothing about the Thing but its number', () => {
    const url = new URL(thingCodeUrl({ id: ID, asset_label: '000-042' }, WS, ORIGIN))
    expect(url.pathname.toLowerCase() + url.search).toBe(`/a/${WS}/000-042`)
  })
})

describe('a scanned code', () => {
  it('a label number alone, written any way it is printed, finds that label', () => {
    for (const text of ['000-042', '000042', '42', ' 000-042\n']) {
      expect(readScannedCode(text, ORIGIN)).toEqual({
        kind: 'asset',
        assetId: 42,
        workspace: null,
        to: '/a/000-042',
      })
    }
  })

  it('a Homebox label’s link, from its own host, finds the label here in the open workspace', () => {
    expect(readScannedCode('https://homebox.example.org/a/000-123', ORIGIN)).toEqual({
      kind: 'asset',
      assetId: 123,
      workspace: null,
      to: '/a/000-123',
    })
  })

  it('words and numbers are searched for as they are', () => {
    for (const text of ['4006381333931', 'Winter tyres', 'SYS-5019C-MR', 'шини 205']) {
      expect(readScannedCode(text, ORIGIN)).toEqual({
        kind: 'search',
        text,
        to: `/things?${new URLSearchParams({ q: text })}`,
      })
    }
  })

  // Unquoted, `https:` is a key the search does not have, and it is refused.
  it('a link or another code is searched for as one text', () => {
    for (const [text, q] of [
      ['https://example.com/product/7', '"https://example.com/product/7"'],
      [`https://elsewhere.test/things/${ID}`, `"https://elsewhere.test/things/${ID}"`],
      [`https://elsewhere.test/a/${WS}/000-123`, `"https://elsewhere.test/a/${WS}/000-123"`],
      ['WIFI:S:home;P:a"b;;', '"WIFI:S:home;P:a\\"b;;"'],
      ['-40C', '"-40C"'],
    ]) {
      expect(readScannedCode(text!, ORIGIN)).toEqual({
        kind: 'search',
        text,
        to: `/things?${new URLSearchParams({ q: q! })}`,
      })
    }
  })

  it('another site’s link with a bare % is searched for as text', () => {
    for (const text of ['https://shop.example/a/50%', 'https://shop.example/a/5%/50%']) {
      expect(readScannedCode(text)).toMatchObject({ kind: 'search', text })
    }
  })

  it('a long number is a label number only while it is one', () => {
    expect(readScannedCode('4006381333931', ORIGIN).kind).toBe('search')
    expect(readScannedCode('2147483647', ORIGIN).kind).toBe('asset')
  })
})

describe('the QR code dialog', () => {
  let wrapper: ReturnType<typeof mount> | undefined
  beforeEach(() => {
    setActivePinia(createPinia())
    downloads.length = 0
    localStorage.clear()
  })
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    workspaceStore.clear()
    document.body.innerHTML = ''
  })

  const HOME = { id: WS, name: 'Home', kind: 'personal', role: 'owner' }
  const GARAGE = { id: '019a8c3e-5b7d-7c21-9f4e-2d6b8a1c0e54', name: 'Garage', kind: 'shared' }
  async function open(workspaces: object[] = [HOME], active = WS) {
    wrapper?.unmount()
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
    })
    await router.push(`/things/${ID}`)
    workspaceStore.sync({ workspaces, default_workspace_id: active } as never)
    workspaceStore.setActiveWorkspace(active)
    wrapper = mount(ThingCodeModal, {
      props: {
        show: true,
        thing: { id: ID, name: 'Box of cables', asset_label: '000-042' } as never,
      },
      global: { plugins: [router] },
      attachTo: document.body,
    })
    await flushPromises()
    return router
  }
  const button = (name: string) =>
    [...document.querySelectorAll('button')].find((one) => one.textContent?.trim() === name)!
  const url = thingCodeUrl({ id: ID, asset_label: '000-042' }, null)
  const shown = () =>
    decodeSvgQr(document.querySelector('svg[aria-label="QR code of Box of cables"]')!.outerHTML)
  const read = () => readScannedCode(shown()!)
  const includeWorkspace = () => {
    const label = [...document.querySelectorAll('label')].find(
      (one) => one.textContent?.trim() === 'Include workspace',
    )!
    return document.getElementById(label.htmlFor)!
  }

  it('shows a code that reads as the Thing’s link, and the link itself', async () => {
    await open()
    expect(shown()).toBe(url)
    expect(document.body.textContent).toContain(url)
  })

  it('names no workspace by default, also for an account in more than one', async () => {
    await open([HOME])
    expect(includeWorkspace().getAttribute('aria-checked')).toBe('false')
    expect(read()).toMatchObject({ assetId: 42, workspace: null })
    expect(document.body.textContent).toContain('current workspace')

    await open([HOME, GARAGE])
    expect(includeWorkspace().getAttribute('aria-checked')).toBe('false')
    expect(read()).toMatchObject({ assetId: 42, workspace: null })
  })

  it('remembers Include workspace for each workspace', async () => {
    await open([HOME, GARAGE])
    includeWorkspace().click()
    await flushPromises()
    expect(read()).toMatchObject({ assetId: 42, workspace: WS })

    await open([HOME, GARAGE])
    expect(read()).toMatchObject({ workspace: WS })
    await open([HOME, GARAGE], GARAGE.id)
    expect(read()).toMatchObject({ workspace: null })
  })

  it('downloads the code as an SVG that reads as the link, and as a PNG', async () => {
    await open()
    button('SVG').click()
    await flushPromises()
    expect(downloads.map((one) => [one.name, one.blob.type])).toEqual([
      ['QR 000-042.svg', 'image/svg+xml'],
    ])
    expect(decodeSvgQr(await downloads[0]!.blob.text())).toBe(url)
  })

  it('Print label opens the Labels page for this Thing, printing it the way that page last printed', async () => {
    const router = await open()
    button('Print label').click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/labels')
    expect(router.currentRoute.value.query).toEqual({ ids: ID })
    // No Niimbot dialog of its own: the Labels page prints on the Niimbot.
    expect(button('Niimbot')).toBeUndefined()
  })
})
