// A card's own icon, in Chromium: Edit card's Icon opens the kit's picker,
// whose Escape closes the picker and leaves the dialog open; a pick shows in
// the preview's header and is saved with the card; the header draws an emoji
// as big to the eye as the icons (14px in its 17px box) and a name the app
// does not have as the card's usual icon. On a phone the picker stays on
// the screen. Icon and Title stand on one line, the picker as tall as the
// field, at 1280 and 390.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { DashboardCard } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  placeTree: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  previewDashboardCard: vi.fn(async () => ({
    title: 'Bikes',
    field_label: null,
    unit: null,
    result: { things: 3 },
  })),
  updateDashboardCard: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardCardDialog from '../../src/components/dashboard/DashboardCardDialog.vue'
import DashboardQueryCard from '../../src/components/dashboard/DashboardQueryCard.vue'

const bikes = {
  key: 'c1',
  id: 'c1',
  kind: 'query',
  title: 'Bikes',
  icon: '🔧',
  query: 'tag:bike',
  aggregate: 'count',
  field: null,
  top_n: null,
  column: 'narrow',
  span: 'column',
  click_through: true,
  hidden: false,
  result: { things: 3 },
} as DashboardCard

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}
const router = () =>
  createRouter({ history: createMemoryHistory(), routes: [{ path: '/:rest(.*)*', component: {} }] })
const modal = () => document.querySelector('dialog.ik-modal[open]')
const iconButton = () => document.querySelector<HTMLButtonElement>('.ik-icon-picker__button')
const panel = () => document.querySelector<HTMLElement>('.ik-icon-picker__panel')

async function editCard(show = ref(true)) {
  const Host = defineComponent({
    setup: () => () =>
      h(DashboardCardDialog, {
        card: bikes,
        dashboardId: 'home',
        show: show.value,
        'onUpdate:show': (v: boolean) => (show.value = v),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router()] } })
  await settle()
  return show
}

describe("Edit card's Icon", () => {
  it("shows the card's icon; Escape closes the picker and not the dialog, the next Escape the dialog", async () => {
    await page.viewport(1280, 900)
    const show = await editCard()
    expect(iconButton()?.getAttribute('aria-label')).toBe('Icon: Emoji')
    expect(iconButton()?.textContent).toContain('🔧')
    iconButton()?.click()
    await settle()
    expect(panel()?.matches(':popover-open')).toBe(true)
    await userEvent.keyboard('{Escape}')
    await settle()
    expect(panel()).toBeNull()
    expect(modal()).not.toBeNull()
    expect(show.value).toBe(true)
    await userEvent.keyboard('{Escape}')
    await settle()
    expect(show.value).toBe(false)
  })

  it('a pick shows in the preview and is saved with the card; Default saves none', async () => {
    await page.viewport(1280, 900)
    api.updateDashboardCard.mockImplementation(
      async (_id: string, body: { icon?: string | null }) => ({
        ...bikes,
        icon: body.icon ?? null,
      }),
    )
    await editCard()
    iconButton()?.click()
    await settle()
    document.querySelector<HTMLButtonElement>('.ik-icon-picker__cell[data-name="car"]')?.click()
    await settle()
    expect(iconButton()?.getAttribute('aria-label')).toBe('Icon: Car')
    const preview = document.querySelector('.t-card-dialog__preview .ik-card__icon')
    expect(preview?.querySelector('svg')).not.toBeNull()
    expect(preview?.querySelector('.ik-icon-emoji')).toBeNull()
    ;[...document.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
      .find((one) => one.textContent?.trim() === 'Save')
      ?.click()
    await settle()
    expect(api.updateDashboardCard).toHaveBeenLastCalledWith(
      'c1',
      expect.objectContaining({ icon: 'car', title: 'Bikes' }),
    )

    wrapper?.unmount()
    await editCard()
    iconButton()?.click()
    await settle()
    ;[...(panel()?.querySelectorAll<HTMLButtonElement>('button') ?? [])]
      .find((one) => one.textContent?.trim() === 'Default')
      ?.click()
    await settle()
    expect(iconButton()?.getAttribute('aria-label')).toBe('Icon: Default')
    ;[...document.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
      .find((one) => one.textContent?.trim() === 'Save')
      ?.click()
    await settle()
    expect(api.updateDashboardCard).toHaveBeenLastCalledWith(
      'c1',
      expect.objectContaining({ icon: null }),
    )
  })

  it('on a phone the picker opens inside the screen', async () => {
    await page.viewport(390, 844)
    await editCard()
    iconButton()?.click()
    await settle()
    const box = panel()?.getBoundingClientRect()
    expect(box && box.left >= 0 && box.right <= 390 && box.top >= 0 && box.bottom <= 844).toBe(true)
    expect(document.documentElement.scrollWidth - window.innerWidth).toBe(0)
  })
})

describe("a card's header", () => {
  function header(icon: string | null) {
    const host = document.createElement('div')
    host.style.width = '360px'
    document.body.append(host)
    const app = mount(DashboardQueryCard, {
      attachTo: host,
      props: { title: 'Bikes', query: 'tag:bike', aggregate: 'count', icon, result: { things: 3 } },
      global: { plugins: [router()] },
    })
    const box = host.querySelector<HTMLElement>('.ik-card__icon')
    return { app, box }
  }

  it('Icon and Title line up: the picker as tall as the field, both captions on one line, laptop and phone', async () => {
    for (const [width, height] of [
      [1280, 900],
      [390, 844],
    ]) {
      await page.viewport(width, height)
      await editCard()
      const line = document.querySelector('.t-card-dialog__line--title')
      const [icon, title] = [...(line?.querySelectorAll<HTMLElement>(':scope > .ik-field') ?? [])]
      const box = (el: Element | null | undefined) => {
        const rect = el?.getBoundingClientRect()
        return rect ? [Math.round(rect.top * 10) / 10, Math.round(rect.height * 10) / 10] : null
      }
      const field = box(title?.querySelector('.ik-control'))
      expect(field?.[1], `${width}: the Title field`).toBe(36)
      expect(box(icon?.querySelector('.ik-icon-picker__button')), `${width}: the picker`).toEqual(
        field,
      )
      expect(box(icon?.querySelector('.ik-field__label')), `${width}: the captions`).toEqual(
        box(title?.querySelector('.ik-field__label')),
      )
      wrapper?.unmount()
      wrapper = undefined
    }
  })

  it('draws an emoji 14px in the 17px icon box, as big as the icons', async () => {
    await page.viewport(1280, 900)
    const { app, box } = header('🔧')
    await flushPromises()
    const char = box?.querySelector<HTMLElement>('.ik-icon-emoji__char')
    expect(char?.textContent).toBe('🔧')
    const { width, height } = box?.getBoundingClientRect() ?? { width: 0, height: 0 }
    expect([width, height]).toEqual([17, 17])
    expect(Number.parseFloat(getComputedStyle(char as Element).fontSize)).toBeCloseTo(14, 0)
    app.unmount()
  })

  it("draws a name the app does not have as the card's usual icon", async () => {
    const usual = header(null)
    const lost = header('hoverboard')
    const own = header('car')
    await flushPromises()
    const drawing = (one: { box: HTMLElement | null }) => one.box?.querySelector('svg')?.innerHTML
    expect(drawing(lost)).toBeTruthy()
    expect(drawing(lost)).toBe(drawing(usual))
    expect(drawing(own)).not.toBe(drawing(usual))
    for (const one of [usual, lost, own]) one.app.unmount()
  })
})
