// ⋮ → Export…: what the modal asks for, what it saves, and who is offered it.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  exportWorkspace: vi.fn(),
  exportThing: vi.fn(),
}))
const saved = vi.hoisted(() => vi.fn())
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})
vi.mock('@inator3000/ui-kit/runtime', async (original) => {
  const real = await original<typeof import('@inator3000/ui-kit/runtime')>()
  return { ...real, downloadBlob: saved }
})

import type { Thing } from '../../src/api/contracts'
import ExportModal from '../../src/components/ExportModal.vue'
import { attachmentName } from '../../src/lib/imports'
import { thingMenu } from '../../src/lib/thingSpecs'

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

function zipResponse(name: string) {
  return new Response(new Blob(['zip']), {
    headers: {
      'content-disposition': `attachment; filename="x.zip"; filename*=UTF-8''${encodeURIComponent(name)}`,
    },
  })
}

const thing = (descendants: number) =>
  ({ id: 'thing-1', name: 'Сервер', descendants_count: descendants }) as unknown as Thing

function open(props: { thing?: Thing }) {
  const show = ref(true)
  wrapper = mount(
    defineComponent({
      setup: () => () =>
        h(ExportModal, {
          ...props,
          show: show.value,
          'onUpdate:show': (value: boolean) => (show.value = value),
        }),
    }),
    { attachTo: document.body },
  )
  return show
}

function button(label: string): HTMLButtonElement {
  const found = [...document.querySelectorAll('button')].find((item) =>
    item.textContent?.includes(label),
  )
  if (!found) throw new Error(`no button ${label}`)
  return found
}

function toggle(label: string): HTMLElement {
  // By its accessible name: the label it points at.
  const found = [...document.querySelectorAll<HTMLElement>('[role="switch"]')].find(
    (item) =>
      document.getElementById(item.getAttribute('aria-labelledby') ?? '')?.textContent === label,
  )
  if (!found) throw new Error(`no switch ${label}`)
  return found
}

describe('ExportModal', () => {
  it('saves the whole workspace under the name the server gives', async () => {
    api.exportWorkspace.mockResolvedValue(zipResponse('thinginator-export-2026-11-01.zip'))
    const show = open({})
    await flushPromises()

    expect(document.body.textContent).toContain('Export all things')
    expect(document.body.textContent).not.toContain("Without what's inside")
    button('Export').click()
    await flushPromises()

    expect(saved.mock.calls[0][1]).toBe('thinginator-export-2026-11-01.zip')
    expect(show.value).toBe(false)
  })

  it('offers leaving the contents behind only for a Thing that holds something', async () => {
    api.exportThing.mockResolvedValue(zipResponse('Сервер 2026-11-01.zip'))
    open({ thing: thing(3) })
    await flushPromises()

    expect(document.body.textContent).toContain('It holds 3 things')
    toggle("Without what's inside").click()
    await flushPromises()
    button('Export').click()
    await flushPromises()

    expect(api.exportThing).toHaveBeenCalledWith('thing-1', false, false)
    expect(saved.mock.calls[0][1]).toBe('Сервер 2026-11-01.zip')
  })

  it('exports a Thing with its contents unless told otherwise', async () => {
    api.exportThing.mockResolvedValue(zipResponse('a.zip'))
    open({ thing: thing(0) })
    await flushPromises()

    expect(document.body.textContent).not.toContain("Without what's inside")
    button('Export').click()
    await flushPromises()

    expect(api.exportThing).toHaveBeenCalledWith('thing-1', true, false)
  })

  it('keeps the names outside the export in its history unless asked to hide them', async () => {
    api.exportThing.mockResolvedValue(zipResponse('a.zip'))
    open({ thing: thing(2) })
    await flushPromises()

    toggle('Hide names outside this export').click()
    await flushPromises()
    button('Export').click()
    await flushPromises()

    expect(api.exportThing).toHaveBeenCalledWith('thing-1', true, true)
  })

  it('opens again with the names kept', async () => {
    api.exportThing.mockResolvedValue(zipResponse('a.zip'))
    const show = open({ thing: thing(0) })
    await flushPromises()
    toggle('Hide names outside this export').click()
    show.value = false
    await flushPromises()
    show.value = true
    await flushPromises()

    button('Export').click()
    await flushPromises()

    expect(api.exportThing).toHaveBeenCalledWith('thing-1', true, false)
  })

  it('stays open and says why when the server refuses', async () => {
    api.exportWorkspace.mockRejectedValue(new Error('nope'))
    const show = open({})
    await flushPromises()

    button('Export').click()
    await flushPromises()

    expect(show.value).toBe(true)
    expect(document.body.textContent).toContain('nope')
    expect(saved).not.toHaveBeenCalled()
  })
})

describe('the ⋮ menu of a Thing', () => {
  it('offers Export… only to who may export', () => {
    const owned = { status: 'owned' } as Thing
    expect(thingMenu(owned, true).map((item) => 'key' in item && item.key)).toContain('export')
    expect(thingMenu(owned, false).map((item) => 'key' in item && item.key)).not.toContain('export')
  })
})

describe('attachmentName', () => {
  it('prefers the UTF-8 name and falls back', () => {
    expect(attachmentName(`attachment; filename="a.zip"; filename*=UTF-8''%D0%B6.zip`, 'f')).toBe(
      'ж.zip',
    )
    expect(attachmentName('attachment; filename="a.zip"', 'f')).toBe('a.zip')
    expect(attachmentName(`attachment; filename*=UTF-8''%E0%A4%A`, 'f')).toBe('f')
    expect(attachmentName(null, 'f')).toBe('f')
  })
})
