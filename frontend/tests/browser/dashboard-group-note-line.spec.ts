// A group of tiles: each tile's Note and "Counted for {n}" stand side by side
// on a wide screen. Note's hint takes two lines and the other field has none,
// yet the two inputs stand level, as one row of a form. In Chromium, laid out.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  placeTree: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  previewDashboardGroup: vi.fn(async () => ({ title: null, tiles: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardGroupDialog from '../../src/components/dashboard/DashboardGroupDialog.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

it("stands a tile's Note and Counted for inputs level at 1280", async () => {
  await page.viewport(1280, 900)
  const show = ref(true)
  const Host = defineComponent({
    setup: () => () =>
      h(DashboardGroupDialog, {
        show: show.value,
        card: null,
        dashboardId: 'home',
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))

  const note = document.querySelector('input[aria-label="Note"]')
  const counted = document.querySelector('input[aria-label="Counted for {n}"]')
  expect(note && counted, 'both fields are there').toBeTruthy()
  const top = (input: Element) => Math.round(input.getBoundingClientRect().top)
  const left = (input: Element) => input.getBoundingClientRect().left
  expect(left(counted as Element)).toBeGreaterThan(left(note as Element))
  expect(top(counted as Element)).toBe(top(note as Element))
})
