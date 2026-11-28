// The Classes and Things headers, in Chromium with the kit's and the app's
// styles at 1280 and 390 (Misaka): Classes has no Examples group any more
// (it confused people), and its Import and Export are one ⋮ beside New
// class, not two buttons on the other side; Things' Scan is its icon alone
// beside Add thing. Each icon button is named for a screen reader and has a
// tooltip, and nothing in a header runs past the page's column. A class's
// field row says how many things use a field beside its name, and no longer
// repeats its settings in an "A thing sees" line.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import type { Component } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import { emptyField } from '../../src/lib/classes'
import ClassesView from '../../src/views/classes/ClassesView.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.lists.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({
    items: [
      { id: id(1), name: 'Server', description: null, fields: [], things_count: 3 },
      { id: id(2), name: 'Phone', description: null, fields: [], things_count: 0 },
    ],
  })
})

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
  await page.viewport(800, 600)
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function open(path: string, view: Component) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path, component: view },
      { path: '/:rest(.*)', component: { render: () => null } },
    ],
  })
  await router.push(path)
  await router.isReady()
  // The app's frame pads a phone's page by 16px (AppScaffold).
  const host = document.createElement('div')
  host.style.padding = window.innerWidth < 768 ? '16px' : '0'
  document.body.append(host)
  wrapper = mount(RouterView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await document.fonts.load('14px Inter')
  await settle()
}

const header = () => {
  const node = document.querySelector<HTMLElement>('.ik-page-header')
  if (!node) throw new Error('no header')
  return node
}
/** What the header's actions show, in order: a name for an icon, words otherwise. */
const actions = () =>
  [...header().querySelectorAll<HTMLElement>('button, a')]
    .filter((node) => node.getBoundingClientRect().width > 0)
    .map((node) =>
      node.querySelector('.ik-button__label')
        ? `"${node.textContent?.trim()}"`
        : (node.getAttribute('aria-label') ?? '?'),
    )
const named = (name: string) =>
  [...header().querySelectorAll<HTMLElement>('button, a')].find(
    (node) => node.getAttribute('aria-label') === name,
  )

function expectIconButton(node: HTMLElement | undefined) {
  expect(node).toBeDefined()
  const box = node!.getBoundingClientRect()
  // Its icon alone, on a square, with a tooltip.
  expect(node!.querySelector('.ik-button__label')).toBeNull()
  expect(Math.abs(box.width - box.height)).toBeLessThan(1)
  expect(node!.title).not.toBe('')
  // Inside the page's column.
  expect(box.right).toBeLessThanOrEqual(window.innerWidth)
  expect(box.left).toBeGreaterThanOrEqual(0)
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
] as const) {
  const phone = width < 768
  describe(`at ${width}`, () => {
    beforeEach(async () => {
      await page.viewport(width, height)
    })

    it('Classes: one ⋮ for Import and Export beside New class, and no Examples', async () => {
      await open('/classes', ClassesView)
      // On a phone New class floats over the page, out of the header.
      expect(actions()).toEqual(
        phone ? ['Import or export classes'] : ['"New class"', 'Import or export classes'],
      )
      const menu = named('Import or export classes')
      expectIconButton(menu)
      if (!phone) {
        const add = [...header().querySelectorAll<HTMLElement>('a, button')].find((node) =>
          node.textContent?.includes('New class'),
        )
        // Beside it, on its line.
        const [a, b] = [add!.getBoundingClientRect(), menu!.getBoundingClientRect()]
        expect(b.left - a.right).toBeGreaterThanOrEqual(0)
        expect(b.left - a.right).toBeLessThan(16)
        expect(Math.abs(a.top + a.height / 2 - (b.top + b.height / 2))).toBeLessThan(1)
      }
      expect(document.body.textContent).not.toContain('Examples')

      await userEvent.click(menu!)
      await settle()
      const rows = [...document.querySelectorAll('[role="menuitem"]')].map((node) =>
        node.textContent?.trim(),
      )
      expect(rows).toEqual(['Import classes…', 'YAML file', 'Select classes to export…'])
      expect(document.body.textContent).toContain('Export all 2 classes')
    })

    it('Things: Scan is its icon alone, named Scan, beside Add thing', async () => {
      await open('/things', ThingsView)
      expect(actions()).toEqual(phone ? ['Scan'] : ['Scan', '"Add thing"'])
      const scan = named('Scan')
      expectIconButton(scan)
      expect(scan!.getAttribute('href')).toBe('/scan')
    })
  })
}

describe("a class's field row", () => {
  it('says how many things use the field beside its name, and does not repeat its settings', async () => {
    await page.viewport(1280, 900)
    const field = { ...emptyField('number'), id: id(9), name: 'Capacity', unit: 'GB' }
    wrapper = mount(ClassFieldsCard, {
      attachTo: document.body,
      props: {
        fields: [{ ...field, required: true }],
        errors: {},
        empty: 'No fields',
        stored: [{ ...field, values_count: 6, slotted_count: 0 }] as never,
      },
    })
    await flushPromises()
    const row = document.querySelector<HTMLElement>('[data-field-row]')
    const caption = [...(row?.querySelectorAll('.ik-field__label') ?? [])][0]
    expect(caption?.textContent?.replace(/\s+/g, ' ').trim()).toBe('Field name — 6 values')
    expect(row?.textContent).not.toContain('A thing sees')
    // The input keeps its own name, without the count.
    expect(row?.querySelector('input')?.getAttribute('aria-label')).toBe('Field 1 name')
  })
})
