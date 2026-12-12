// "What it cost" with three currencies in a card as wide as the dashboard's
// narrow column (340) or a phone's (362): the amounts wrap between them and
// each stays whole inside the card. They once ran past its edge, the last
// digit cut off, because nothing between the amounts could break. Measured in
// Chromium with the kit's stylesheet and the card's own.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import DashboardQueryCard from '../../src/components/dashboard/DashboardQueryCard.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function card(width: number) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(
    {
      render: () =>
        h('div', { style: { width: `${width}px` } }, [
          h(DashboardQueryCard, {
            title: 'What it cost',
            query: 'status:owned',
            aggregate: 'sum',
            field: 'price',
            clickThrough: true,
            result: {
              things: 46,
              valued: 40,
              lines: [
                { currency: 'EUR', amount: '6401.99', things: 30 },
                { currency: 'USD', amount: '141', things: 4 },
                { currency: 'UAH', amount: '148148146.8', things: 6 },
              ],
            },
          }),
        ]),
    },
    { attachTo: document.body, global: { plugins: [router] } },
  )
  await flushPromises()
}

describe('What it cost with three currencies', () => {
  for (const width of [340, 362]) {
    it(`keeps every amount whole inside a ${width}px card`, async () => {
      await card(width)
      const big = document.querySelector<HTMLElement>('.t-dash-list__big')
      if (!big) throw new Error('no amounts')
      const edge = big.getBoundingClientRect().right
      const items = [...big.querySelectorAll<HTMLElement>('.t-dash-list__item')]
      expect(items.map((item) => item.textContent?.replace(/[^\d.,]/g, ''))).toEqual([
        '6,401.99',
        '141',
        '148,148,146.80',
      ])
      for (const item of items) {
        // The amount's own text: on one line, and inside the card.
        const range = document.createRange()
        range.selectNodeContents(item)
        const rects = [...range.getClientRects()].filter((rect) => rect.width > 0)
        const text = item.textContent ?? ''
        expect(new Set(rects.map((rect) => Math.round(rect.top))).size, text).toBe(1)
        for (const rect of rects) expect(rect.right, text).toBeLessThanOrEqual(edge + 0.5)
      }
      expect(big.scrollWidth).toBeLessThanOrEqual(big.clientWidth)
    })
  }
})
