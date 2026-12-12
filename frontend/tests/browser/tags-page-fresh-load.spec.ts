// The Tags page opened at its address (a reload, a link): only the entry's
// stylesheets and the page's own are loaded, none another page brings. Each
// row still shows its chip and its count on one line, the count in the quiet
// meta text, and the search stands apart from the list. And the same once
// another page has loaded the Things pages' shared styles (an in-app visit
// from Things first), so the page looks one way however it was reached.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/modals.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Tag } from '../../src/api/contracts'

const tags: Tag[] = [
  {
    id: 't1',
    name: 'Electronics',
    things_count: 0,
    parent_id: null,
    icon: 'laptop',
    color: 'blue',
  },
  { id: 't2', name: 'Cables', things_count: 3, parent_id: 't1', icon: null, color: 'green' },
  { id: 't3', name: 'homebox', things_count: 12, parent_id: null, icon: null, color: null },
]
const api = vi.hoisted(() => ({ tags: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import WorkspaceTags from '../../src/views/tags/WorkspaceTags.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  api.tags.mockResolvedValue(tags)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  await router.push('/tags')
  wrapper = mount(WorkspaceTags, {
    props: { id: 'w1', canEdit: true },
    attachTo: document.body,
    global: { plugins: [router] },
  })
  await flushPromises()
  await new Promise((done) => setTimeout(done, 100))
}

/** The element whose own text is `text`, inside `within`. */
function holding(within: Element, text: string): HTMLElement {
  const walker = document.createTreeWalker(within, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.textContent?.trim() === text && node.parentElement) return node.parentElement
  }
  throw new Error(`no “${text}”`)
}

/** The colour `--color-text-muted` resolves to here. */
function muted(): string {
  const probe = document.createElement('span')
  probe.style.color = 'var(--color-text-muted)'
  document.body.append(probe)
  const color = getComputedStyle(probe).color
  probe.remove()
  return color
}

const middle = (box: DOMRect) => (box.top + box.bottom) / 2

function expectOneLineRows() {
  const counts: Record<string, string> = {
    Electronics: 'No things of its own',
    Cables: '3 things',
    homebox: '12 things',
  }
  const rows = [...document.querySelectorAll<HTMLElement>('.t-tag-row')]
  expect(rows).toHaveLength(3)
  for (const row of rows) {
    const chip = row.querySelector<HTMLElement>('.ik-chip')!
    const name = chip.textContent!.trim()
    const count = holding(row, counts[name]!)
    const chipBox = chip.getBoundingClientRect()
    const countBox = count.getBoundingClientRect()
    // Side by side: the count after the chip, both centred on one line.
    expect(Math.abs(middle(chipBox) - middle(countBox)), name).toBeLessThanOrEqual(2)
    expect(countBox.left, name).toBeGreaterThan(chipBox.right)
    expect(getComputedStyle(count).color, name).toBe(muted())
  }
  // The search's card and the list's stand apart, not touching.
  const search = document.querySelector('input[aria-label="Search tags"]')!.closest('.ik-card')!
  const list = rows[0]!.closest('.ik-card')!
  expect(list.getBoundingClientRect().top - search.getBoundingClientRect().bottom).toBeGreaterThan(
    4,
  )
}

describe('Tags opened at their address', () => {
  it('shows each chip and its count on one line with only its own styles', async () => {
    await page.viewport(1280, 800)
    await open()
    expectOneLineRows()
  })

  it('looks the same once another page loaded the Things styles', async () => {
    await import('../../src/styles/things.css')
    await page.viewport(1280, 800)
    await open()
    expectOneLineRows()
  })
})
