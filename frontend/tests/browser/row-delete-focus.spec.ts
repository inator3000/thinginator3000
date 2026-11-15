// Deleting a maintenance entry or a document by keyboard: ⋮, Delete, then
// Delete in the confirmation. Focus does not drop to the page once the row is
// gone: it goes to the ⋮ of the row now in its place (the one above when the
// last row went), or to the card's heading when no row is left. Cancel puts
// it back on the ⋮ that asked. Run in Chromium, where focus and the native
// <dialog> behave as they do for the user.
import '@inator/ui-kit/style/core.css'
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import type { MaintenanceEntry, ThingDocument } from '../../src/api/contracts'

const BOILER = '019f0000-0000-7000-8000-0000000000b1'

const api = vi.hoisted(() => ({
  maintenance: vi.fn(),
  deleteMaintenance: vi.fn(),
  documents: vi.fn(),
  deleteDocument: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingDocuments from '../../src/components/ThingDocuments.vue'
import ThingMaintenance from '../../src/components/ThingMaintenance.vue'

const entry = (n: number, title: string): MaintenanceEntry => ({
  id: `019f0000-0000-7000-8000-0000000000e${n}`,
  thing_id: BOILER,
  title,
  notes: null,
  cost: null,
  currency: null,
  scheduled_on: '2026-12-01',
  done_on: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
})
const descale = entry(1, 'Descale')
const filter = entry(2, 'New filter')

const file = (n: number, name: string): ThingDocument => ({
  id: `019f0000-0000-7000-8000-0000000000d${n}`,
  thing_id: BOILER,
  name,
  kind: 'manual',
  content_type: 'application/pdf',
  size_bytes: 120_000,
  download_url: `/api/things/${BOILER}/documents/${n}/file`,
  created_at: '2026-10-19T10:00:00Z',
})
const manual = file(1, 'Manual.pdf')
const receipt = file(2, 'Receipt.pdf')

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.deleteMaintenance.mockResolvedValue({ ok: true })
  api.deleteDocument.mockResolvedValue({ ok: true })
  api.settings.mockResolvedValue({ default_currency: 'EUR' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function mountCard(card: 'maintenance' | 'documents') {
  const Card = card === 'maintenance' ? ThingMaintenance : ThingDocuments
  wrapper = mount(() => [h(Card, { thingId: BOILER }), h(ConfirmHost)], {
    attachTo: document.body,
  })
  await flushPromises()
}

const trigger = (name: string) =>
  document.querySelector<HTMLElement>(`[aria-label="${name} actions"]`)
const question = () => document.querySelector('dialog.ik-confirm[open]')

/** Waits for what follows a key: the menu, the dialog, the reload and focus moving. */
async function until(check: () => boolean) {
  await vi.waitFor(() => {
    if (!check()) throw new Error('not yet')
  })
}

/** From the row's ⋮ to the confirmation, by keyboard alone. */
async function askToDelete(name: string) {
  trigger(name)?.focus()
  await userEvent.keyboard('{Enter}')
  await until(() => document.activeElement?.getAttribute('role') === 'menuitem')
  await userEvent.keyboard('{End}')
  expect(document.activeElement?.textContent?.trim()).toBe('Delete')
  await userEvent.keyboard('{Enter}')
  await until(() => !!question())
  expect(question()?.textContent).toContain(`Delete “${name}”?`)
}

/** Picks the confirmation's Delete: Cancel has focus first. */
async function confirmDelete() {
  await userEvent.keyboard('{End}')
  expect(document.activeElement?.textContent?.trim()).toBe('Delete')
  await userEvent.keyboard('{Enter}')
}

describe('maintenance', () => {
  it('puts focus on the next entry’s ⋮ once an entry is deleted', async () => {
    api.maintenance.mockResolvedValueOnce({ items: [descale, filter], spent: [], limit: 500 })
    api.maintenance.mockResolvedValue({ items: [filter], spent: [], limit: 500 })
    await mountCard('maintenance')

    await askToDelete('Descale')
    await confirmDelete()

    await until(() => !trigger('Descale'))
    expect(api.deleteMaintenance).toHaveBeenCalledTimes(1)
    await until(() => document.activeElement === trigger('New filter'))
  })

  it('puts focus on the card’s heading once the last entry is deleted', async () => {
    api.maintenance.mockResolvedValueOnce({ items: [descale], spent: [], limit: 500 })
    api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
    await mountCard('maintenance')

    await askToDelete('Descale')
    await confirmDelete()

    await until(() => !trigger('Descale'))
    await until(() => /^H[1-6]$/.test(document.activeElement?.tagName ?? ''))
    expect(document.activeElement?.textContent).toContain('Maintenance')
  })

  it('gives focus back to the ⋮ and deletes nothing on Cancel', async () => {
    api.maintenance.mockResolvedValue({ items: [descale, filter], spent: [], limit: 500 })
    await mountCard('maintenance')

    await askToDelete('Descale')
    await userEvent.keyboard('{Escape}')

    await until(() => document.activeElement === trigger('Descale'))
    expect(api.deleteMaintenance).not.toHaveBeenCalled()
  })
})

describe('documents', () => {
  it('puts focus on the ⋮ of the document above once the last one is deleted', async () => {
    api.documents.mockResolvedValueOnce({ items: [manual, receipt], limit: 50 })
    api.documents.mockResolvedValue({ items: [manual], limit: 50 })
    await mountCard('documents')

    await askToDelete('Receipt.pdf')
    await confirmDelete()

    await until(() => !trigger('Receipt.pdf'))
    expect(api.deleteDocument).toHaveBeenCalledTimes(1)
    await until(() => document.activeElement === trigger('Manual.pdf'))
  })
})
