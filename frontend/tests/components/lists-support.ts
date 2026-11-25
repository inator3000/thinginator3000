import { flushPromises } from '@vue/test-utils'
import { expect } from 'vitest'

// Shared rows of the lists specs: a dynamic list, a static one, and a Thing
// as the lists' items carry it.
export const SEARCH = {
  id: 'l-search',
  kind: 'dynamic',
  name: 'Big servers',
  description: null,
  q: 'class:server',
  status: 'owned',
  place_id: null,
  tag: null,
  view: 'table',
  columns: ['name', 'status'],
  sort: 'name',
  sort_field: null,
  direction: 'asc',
  item_count: null,
  shared: false,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

export const WISHLIST = {
  ...SEARCH,
  id: 'l-wish',
  kind: 'static',
  name: 'Wishlist',
  q: '',
  status: null,
  view: 'rows',
  columns: [],
  sort: 'manual',
  direction: null,
  item_count: 3,
}

export const thing = (name: string, fields: Record<string, string | null> = {}) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'wanted',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 0,
  inside_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields,
})

export const item = (name: string, position: number, note: string | null = null) => ({
  thing: thing(name),
  note,
  position,
  added_at: '2026-01-02T00:00:00Z',
})

/** Lets the kit's dialogs and menus open or close. */
export async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

/** Opens the ⋮ menu named `menu` and presses its row that starts with `label`. */
export async function pick(menu: string, label: string) {
  const trigger = document.querySelector<HTMLElement>(`[aria-label="${menu}"]`)
  expect(trigger, menu).not.toBeNull()
  trigger?.click()
  await flushPromises()
  const list = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  const row = [...(list?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find((one) =>
    one.textContent?.trim().startsWith(label),
  )
  expect(row, label).toBeDefined()
  row?.click()
  await settle()
}

/** A button of the open dialog that reads `label`. */
export const dialogButton = (label: string) =>
  [...(document.querySelector('dialog[open]')?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )

/** Types `value` into the open dialog's field named `label`. */
export async function typeInto(label: string, value: string) {
  const input = document.querySelector<HTMLInputElement>(
    `dialog[open] input[aria-label="${label}"]`,
  )
  expect(input, label).not.toBeNull()
  input!.value = value
  input!.dispatchEvent(new Event('input'))
  await flushPromises()
}
