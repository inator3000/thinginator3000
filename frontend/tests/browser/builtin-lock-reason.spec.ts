// A built-in field that cannot hide (Price, Quantity) says why under its name:
// "Always shown: totals use it". That reason must read as text, at 4.5:1 on
// its row, though the row itself is shown as one that cannot change.
// Measured in Chromium with the kit's and the app's styles.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the custom classes' fields.
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  builtinClasses: vi.fn(async () => ({
    items: [
      {
        key: 'purchase',
        name: 'Purchase & warranty',
        things_count: 9,
        fields: [
          { key: 'purchased_at', name: 'Bought on', type: 'date', hideable: true, hidden: false },
          { key: 'price', name: 'Price', type: 'money', hideable: false, hidden: false },
        ],
        custom_fields: [],
      },
    ],
  })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import BuiltinClassView from '../../src/views/classes/BuiltinClassView.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  workspaceStore.clear()
  document.body.innerHTML = ''
})

type Rgba = [number, number, number, number]
const parse = (color: string): Rgba => {
  const [r = 0, g = 0, b = 0, a = 1] = (color.match(/[\d.]+/g) ?? []).map(Number)
  return [r, g, b, a]
}
const over = (top: Rgba, under: Rgba): Rgba => [
  top[0] * top[3] + under[0] * (1 - top[3]),
  top[1] * top[3] + under[1] * (1 - top[3]),
  top[2] * top[3] + under[2] * (1 - top[3]),
  1,
]
const luminance = ([r, g, b]: Rgba) => {
  const c = [r, g, b].map((v) => {
    const s = v / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * (c[0] ?? 0) + 0.7152 * (c[1] ?? 0) + 0.0722 * (c[2] ?? 0)
}

/** The text's contrast as painted: its colour and every ancestor's opacity over the backgrounds behind it. */
function paintedContrast(element: Element): number {
  const chain: Element[] = []
  for (let node: Element | null = element; node; node = node.parentElement) chain.unshift(node)
  let behind: Rgba = [0, 0, 0, 1]
  let opacity = 1
  for (const node of chain) {
    const style = getComputedStyle(node)
    opacity *= Number(style.opacity)
    const bg = parse(style.backgroundColor)
    if (bg[3] > 0) behind = over([bg[0], bg[1], bg[2], bg[3] * opacity], behind)
  }
  const fg = parse(getComputedStyle(element).color)
  const text = over([fg[0], fg[1], fg[2], fg[3] * opacity], behind)
  const [hi, lo] = [luminance(text), luminance(behind)].sort((a, b) => b - a) as [number, number]
  return (hi + 0.05) / (lo + 0.05)
}

it("reads a locked field's reason at 4.5:1 or more", async () => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  document.documentElement.classList.add('dark')
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/classes/built-in/:block', component: BuiltinClassView }],
  })
  await router.push('/classes/built-in/purchase')
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  // Measured as painted once the page has arrived: its fade in (PageShell) has run.
  await Promise.all(document.getAnimations().map((animation) => animation.finished))
  const reason = [...document.querySelectorAll('.ik-toggle-field__description span')].find((node) =>
    node.textContent?.includes('totals use it'),
  )
  expect(reason, 'the reason is shown').toBeTruthy()
  expect(paintedContrast(reason as Element)).toBeGreaterThanOrEqual(4.5)
})
