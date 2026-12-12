// The dashboard's card dialogs (Add card, Edit card, a group of tiles, a
// chart) keep what was typed: Escape or a click beside the dialog asks
// "Discard changes?" first, as the Thing form does. They once closed at once
// and the next open started empty. Left as they opened, they still close
// without a question, and so do they when an edit was undone (a format
// picked and picked back). In Chromium: a real Escape on the native dialog, a
// real click on its backdrop.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { type Component, defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { DashboardCard } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
  // A number field to add up besides the price.
  classes: vi.fn(async () => ({
    items: [{ name: 'Server', fields: [{ name: 'RAM', type: 'number', unit: 'GB' }] }],
  })),
  tags: vi.fn(async () => []),
  placeTree: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  previewDashboardCard: vi.fn(async () => ({
    title: 'Things',
    field_label: null,
    unit: null,
    result: { things: 3 },
  })),
  previewDashboardGroup: vi.fn(async () => ({ title: null, tiles: [] })),
  previewDashboardChart: vi.fn(async () => ({
    title: 'Things',
    chart: { buckets: [], lines: [] },
  })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardCardDialog from '../../src/components/dashboard/DashboardCardDialog.vue'
import DashboardChartDialog from '../../src/components/dashboard/DashboardChartDialog.vue'
import DashboardGroupDialog from '../../src/components/dashboard/DashboardGroupDialog.vue'

const edited: DashboardCard = {
  key: 'c1',
  id: 'c1',
  kind: 'query',
  title: 'GPUs',
  query: 'class:GPU',
  aggregate: 'count',
  column: 'narrow',
  click_through: true,
  hidden: false,
  result: { things: 3 },
} as DashboardCard

const RAM = 'Server · RAM (GB)'

const DIALOGS: [string, Component, DashboardCard | null][] = [
  ['Add card', DashboardCardDialog, null],
  ['Edit card', DashboardCardDialog, edited],
  ['Group of tiles', DashboardGroupDialog, null],
  ['Chart', DashboardChartDialog, null],
]

const show = ref(false)
let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}

async function open(dialog: Component, card: DashboardCard | null) {
  show.value = false
  const Host = defineComponent({
    setup: () => () =>
      h(dialog, {
        show: show.value,
        card,
        dashboardId: 'home',
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  // The app's router: a card's preview draws its open link.
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: {} }],
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  show.value = true
  await settle()
}

const title = () => page.getByRole('textbox', { name: 'Title', exact: true })
const question = () =>
  document.querySelector('.ik-confirm[open] .ik-confirm__title')?.textContent?.trim() ?? null

async function backdrop() {
  const dialog = document.querySelector<HTMLDialogElement>('dialog.ik-modal[open]')
  if (!dialog) throw new Error('no dialog open')
  await userEvent.click(page.elementLocator(dialog), { position: { x: 5, y: 5 } })
  await settle()
}

describe('the dashboard card dialogs with something typed', () => {
  for (const [name, dialog, card] of DIALOGS) {
    it(`${name}: Escape asks before dropping the title`, async () => {
      await open(dialog, card)
      await userEvent.fill(title(), 'Graphics cards')
      await settle()
      await userEvent.keyboard('{Escape}')
      await settle()
      expect(question()).toBe('Discard changes?')
      expect(show.value).toBe(true)
      await userEvent.click(page.getByRole('button', { name: 'Keep editing' }))
      await settle()
      expect(show.value).toBe(true)
      expect((title().element() as HTMLInputElement).value).toBe('Graphics cards')
    })

    it(`${name}: a click beside it asks before dropping the title`, async () => {
      await open(dialog, card)
      await userEvent.fill(title(), 'Graphics cards')
      await settle()
      await backdrop()
      expect(question()).toBe('Discard changes?')
      expect(show.value).toBe(true)
    })

    it(`${name}: left as it opened, Escape closes it at once`, async () => {
      await open(dialog, card)
      // From the Title: the focus opens in the search, whose Escape closes its
      // suggestions first.
      ;(title().element() as HTMLElement).focus()
      await userEvent.keyboard('{Escape}')
      await settle()
      expect(question()).toBeNull()
      expect(show.value).toBe(false)
    })
  }

  // Changed and changed back: what Save would send is what it opened with.
  // A field picked for a sum is no edit of a count.
  it('Add card: Sum of RAM, then Count again, closes at once', async () => {
    await open(DashboardCardDialog, null)
    const show = page.getByRole('combobox', { name: 'Show', exact: true })
    await userEvent.selectOptions(show, 'Sum')
    await settle()
    await userEvent.selectOptions(page.getByRole('combobox', { name: 'Field' }), RAM)
    await settle()
    await userEvent.selectOptions(show, 'Count')
    await settle()
    await userEvent.keyboard('{Escape}')
    await settle()
    expect(question()).toBeNull()
  })

  it('Chart: Sum of RAM, then Count again, closes at once', async () => {
    await open(DashboardChartDialog, null)
    await userEvent.click(page.getByRole('radio', { name: 'Sum' }))
    await settle()
    await userEvent.selectOptions(page.getByRole('combobox', { name: 'Field' }), RAM)
    await settle()
    // By its text: the first segment is also named by the field's label.
    const count = [...document.querySelectorAll<HTMLElement>('dialog[open] [role="radio"]')].find(
      (el) => el.textContent?.trim() === 'Count',
    )
    await userEvent.click(page.elementLocator(count!))
    await settle()
    await userEvent.keyboard('{Escape}')
    await settle()
    expect(question()).toBeNull()
  })
})
