// Import on a phone (390px) and a desktop: nothing in the sheet reaches past
// its edge, on the file step or on Review, and the page never scrolls
// sideways. On a phone each page's Add / Replace / Skip and Shared / Just me
// sit under its name; on a desktop beside it. The editor's own text may be
// wider than the field: CodeMirror scrolls it inside its own scroller.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import { codeField, writeCode } from '../components/code-field'

const api = vi.hoisted(() => ({
  dashboardsDefinition: vi.fn(async () => ({
    pages: [{ id: 'k', name: 'Kitchen', scope: 'personal', cards: [] }],
  })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardImportDialog from '../../src/components/dashboard/DashboardImportDialog.vue'

const card = (title: string) =>
  `      - kind: query\n        query: list:"${title}"\n        title: ${title}\n`
const FILE = `pages:
  - name: Garage and the long workshop shelf by the door
    scope: shared
    cards:
${card('Tools')}${card('Parts')}  - name: Kitchen
    scope: personal
    cards:
${card('Pans')}`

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

const sheet = () => {
  const found = document.querySelector<HTMLElement>('dialog.ik-modal[open]')
  if (!found) throw new Error('No open dialog')
  return found
}

/** The controls and text in the sheet that reach past its right edge (CodeMirror's own text aside). */
function overflowing(): string[] {
  const edge = sheet().getBoundingClientRect().right + 0.5
  return [...sheet().querySelectorAll<HTMLElement>('button, [role="radiogroup"], p, strong, li')]
    .filter((el) => !el.closest('.cm-editor') && el.getBoundingClientRect().right > edge)
    .map((el) => `${el.tagName} ${el.textContent?.trim().slice(0, 30)}`)
}

function button(label: string) {
  const found = [...sheet().querySelectorAll<HTMLButtonElement>('button')].find(
    (el) => el.textContent?.trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

async function openAt(width: number) {
  await page.viewport(width, 844)
  const show = ref(true)
  wrapper = mount(
    defineComponent({
      setup: () => () =>
        h(DashboardImportDialog, {
          canAddShared: true,
          show: show.value,
          'onUpdate:show': (v: boolean) => (show.value = v),
        }),
    }),
    { attachTo: document.body },
  )
  await settle()
}

describe('Import’s layout', () => {
  for (const width of [390, 1440]) {
    it(`at ${width}px: nothing past the sheet’s edge, and no sideways scroll`, async () => {
      await openAt(width)
      expect(overflowing(), 'empty').toEqual([])
      writeCode(await codeField('Page or pages as YAML', sheet()), FILE)
      await settle()
      expect(overflowing(), 'filled').toEqual([])
      button('Review 2 pages').click()
      await settle()
      expect(overflowing(), 'review').toEqual([])
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)

      const row = sheet().querySelector<HTMLElement>('.t-import__page')
      const copy = row?.querySelector<HTMLElement>('.t-import__copy')?.getBoundingClientRect()
      const controls = row
        ?.querySelector<HTMLElement>('.t-import__controls')
        ?.getBoundingClientRect()
      if (!copy || !controls) throw new Error('No page row')
      if (width < 768) expect(controls.top).toBeGreaterThanOrEqual(copy.bottom - 0.5)
      else expect(controls.left).toBeGreaterThanOrEqual(copy.right - 0.5)
    })
  }
})
