// The Thing page's Edit mode switch says what it switches: on a wide screen
// "Edit mode" beside it, on a phone, where the title's row has no room for the
// words, a glyph of its own. It once stood there alone on a phone, a bare
// switch among the buttons, and then beside a pencil that was also the Edit
// button's. Its name for a screen reader is "Edit mode" either way.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { icons } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h } from 'vue'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'
import { workspaceStore } from '../../src/api/client'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { thing } from '../components/lists-support'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function header(width: number) {
  await page.viewport(width, 800)
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(ThingHeader, {
    props: { thing: { ...thing('eva-02'), status: 'owned', path: [] } as never },
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
  await flushPromises()
  return page.getByRole('switch', { name: 'Edit mode' }).element() as HTMLInputElement
}

/** What is shown right before the switch, on its line: its label. */
function labelOf(toggle: HTMLElement): Element | null {
  const box = toggle.getBoundingClientRect()
  const row = toggle.parentElement!
  const shown = [...row.querySelectorAll('*')].filter((one) => {
    if (one === toggle || one.contains(toggle)) return false
    const at = one.getBoundingClientRect()
    return (
      at.width > 0 &&
      at.height > 0 &&
      at.right <= box.left &&
      box.left - at.right <= 12 &&
      at.bottom > box.top &&
      at.top < box.bottom
    )
  })
  return shown[0] ?? null
}

/** The shapes a kit glyph draws, as the browser serialises them. */
function drawing(glyph: object): string {
  const host = document.createElement('div')
  const app = createApp({ render: () => h(glyph as never) })
  app.mount(host)
  const shapes = host.querySelector('svg')?.innerHTML ?? ''
  app.unmount()
  return shapes
}

describe('the Edit mode switch', () => {
  it('reads "Edit mode" beside it at 1280', async () => {
    const toggle = await header(1280)
    expect(labelOf(toggle)?.textContent?.trim()).toBe('Edit mode')
  })

  it.each([390, 360])(
    'at %ipx has a glyph beside it that is not the Edit pencil',
    async (width) => {
      const toggle = await header(width)
      const label = labelOf(toggle)
      expect(label, 'something shown before the switch').not.toBeNull()
      const glyph = label!.closest('.t-head__mode-label')?.querySelector('svg')
      expect(glyph, 'a glyph').toBeTruthy()
      expect(glyph!.getBoundingClientRect().width).toBeGreaterThan(10)
      expect(glyph!.innerHTML).not.toBe(drawing(icons.edit))
    },
  )

  it.each([1280, 390, 360])('at %ipx switches on and off from its label as well', async (width) => {
    const toggle = await header(width)
    expect(toggle.checked).toBe(false)
    ;(labelOf(toggle) as HTMLElement).click()
    await flushPromises()
    expect(toggle.checked).toBe(true)
  })
})
