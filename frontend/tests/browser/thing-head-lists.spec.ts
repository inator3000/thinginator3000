// The Thing page's header names the static lists the Thing is in as chips in
// its chips row, beside its status, each a link to its list, and not as a
// line of its own under the chips. A long list name is cut inside its chip,
// the whole of it in the chip's title, and on a phone the chips wrap within
// the header. In Chromium with the kit's and the app's styles.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { thing } from '../components/lists-support'

const LONG = 'Things to take to the summer house before the end of August'
let wrapper: ReturnType<typeof mount> | undefined

async function header(width: number) {
  await page.viewport(width, 800)
  // A page's column: the shell's 16px either side.
  const column = document.createElement('div')
  column.style.cssText = 'padding: 0 16px'
  document.body.append(column)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(ThingHeader, {
    props: {
      thing: { ...thing('Lens'), status: 'owned', details_shown: false } as never,
      lists: [
        { id: 'l-wish', name: 'Wishlist' },
        { id: 'l-long', name: LONG },
      ],
    },
    global: { plugins: [router, createPinia()] },
    attachTo: column,
  })
  await flushPromises()
}

const box = (el: Element) => el.getBoundingClientRect()
const listLinks = () => [
  ...document.querySelectorAll<HTMLAnchorElement>('a[aria-label^="In list "]'),
]
const statusChip = () =>
  [...document.querySelectorAll('.ik-chip')].find((one) => one.textContent?.trim() === 'Owned')!

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

describe('the lists a Thing is in, in its header', () => {
  it('are chips beside its status, each a link to its list', async () => {
    await header(1280)
    const links = listLinks()
    expect(links.map((one) => [one.getAttribute('aria-label'), one.getAttribute('href')])).toEqual([
      ['In list Wishlist', '/lists/l-wish'],
      [`In list ${LONG}`, '/lists/l-long'],
    ])
    // On the status chip's line: no row of their own under the chips.
    const status = box(statusChip())
    for (const link of links) {
      const chip = box(link.querySelector('.ik-chip')!)
      expect(Math.abs(chip.top - status.top)).toBeLessThanOrEqual(1)
      expect(chip.height).toBeCloseTo(status.height, 0)
    }
    expect(document.body.textContent).not.toMatch(/\bIn\s*Wishlist/)
  })

  it('cut a long name inside the chip and keep it whole in the title', async () => {
    await header(1280)
    const long = listLinks()[1]!
    expect(long.title).toContain(LONG)
    expect(box(long).width).toBeLessThanOrEqual(220)
    const label = long.querySelector<HTMLElement>('.ik-chip__label')!
    expect(label.scrollWidth).toBeGreaterThan(label.clientWidth)
    expect(getComputedStyle(label).textOverflow).toBe('ellipsis')
  })

  it('stay on the chips row within the header on a phone, each scrolled to whole', async () => {
    await header(390)
    const row = document.querySelector<HTMLElement>('.t-head__chips')!
    const view = box(row)
    // The row bleeds 4px past the header for the chips' focus rings.
    expect(view.right).toBeLessThanOrEqual(
      box(document.querySelector('.t-head__meta')!).right + 4.5,
    )
    for (const link of listLinks()) {
      link.scrollIntoView({ inline: 'nearest', block: 'nearest' })
      expect(box(link).left).toBeGreaterThanOrEqual(view.left - 0.5)
      expect(box(link).right).toBeLessThanOrEqual(view.right + 0.5)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
  })
})
