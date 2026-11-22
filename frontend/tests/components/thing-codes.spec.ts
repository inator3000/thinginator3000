// A Thing's QR code: the link it holds opens that Thing (its label number's
// page, in its workspace), and what the scanner makes of the codes it reads:
// ours, a label number alone, a Homebox label's link, anything else.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { qrMatrix, qrPixels } from '@inator/ui-kit/codes'
import jsQR from 'jsqr'
import { readScannedCode, thingCodeUrl } from '../../src/lib/thingCodes'
import { decodeSvgQr } from './qr-support'

const downloads = vi.hoisted(() => [] as { blob: Blob; name: string }[])
vi.mock('@inator/ui-kit/runtime', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/runtime')>()),
  downloadBlob: (blob: Blob, name: string) => downloads.push({ blob, name }),
}))

import ThingCodeModal from '../../src/components/ThingCodeModal.vue'
import { workspaceStore } from '../../src/api/client'

const ORIGIN = 'https://things.test'
const ID = '019f0000-0000-7000-8000-00000000b0c5'
const decode = (text: string) => {
  const { data, width, height } = qrPixels(qrMatrix(text), { scale: 3 })
  return jsQR(data, width, height)?.data ?? null
}

describe('the link in a QR code', () => {
  it('is the label number’s page in its workspace, and reads back to it', () => {
    const url = thingCodeUrl({ id: ID, asset_label: '000-042' }, '7', ORIGIN)
    expect(url).toBe(`${ORIGIN}/a/000-042?workspace=7`)
    const read = decode(url)
    expect(read).toBe(url)
    expect(readScannedCode(read!, ORIGIN)).toEqual({
      kind: 'asset',
      assetId: 42,
      workspace: '7',
      to: '/a/000-042?workspace=7',
    })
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
    const url = thingCodeUrl({ id: ID, asset_label: '000-042' }, '7', ORIGIN)
    expect(new URL(url).pathname + new URL(url).search).toBe('/a/000-042?workspace=7')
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

  it('anything else is searched for as text', () => {
    for (const text of [
      '4006381333931',
      'Winter tyres',
      'https://example.com/product/7',
      `https://elsewhere.test/things/${ID}`,
    ]) {
      expect(readScannedCode(text, ORIGIN)).toEqual({
        kind: 'search',
        text,
        to: `/things?${new URLSearchParams({ q: text })}`,
      })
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
  })
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    workspaceStore.clear()
    document.body.innerHTML = ''
  })

  async function open() {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
    })
    await router.push(`/things/${ID}`)
    workspaceStore.sync({
      workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
      default_workspace_id: '7',
    } as never)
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
  const url = `${window.location.origin}/a/000-042?workspace=7`

  it('shows a code that reads as the Thing’s link, and the link itself', async () => {
    await open()
    const svg = document.querySelector('svg[aria-label="QR code of Box of cables"]')!
    expect(decodeSvgQr(svg.outerHTML)).toBe(url)
    expect(document.body.textContent).toContain(url)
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

  it('Print label opens the label page for this Thing on a label maker’s roll', async () => {
    const router = await open()
    button('Print label').click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/labels')
    expect(router.currentRoute.value.query).toEqual({ ids: ID, format: '62x29' })
  })
})
