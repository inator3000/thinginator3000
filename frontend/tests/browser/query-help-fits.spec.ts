// The search syntax help (?) beside the query box shows whole where the
// Things page puts the box: on a phone and on a laptop's screen its last
// line (sort:) was below the tip's bottom, reachable only by scrolling a
// tip that gave no sign it scrolls, so it read as cut off.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import ThingQueryInput from '../../src/components/ThingQueryInput.vue'

let wrapper: ReturnType<typeof mount> | undefined
let host: HTMLElement | undefined

afterEach(() => {
  wrapper?.unmount()
  host?.remove()
})

const frame = () => new Promise((resolve) => requestAnimationFrame(() => resolve(null)))

// Where the deployed Things page puts the box under the app bar, the title
// and its toolbar: the tip opens 252px down on the phone it was reported
// on, 201px on a laptop.
it.each([
  [390, 844, 225],
  [1280, 800, 174],
])('shows all of itself at %ix%i, nothing left to scroll', async (width, height, top) => {
  await page.viewport(width, height)
  // Measured in the app's own type, loaded before the tip opens.
  await Promise.all([
    document.fonts.load('12.5px Inter'),
    document.fonts.load('12.5px "JetBrains Mono"'),
  ])
  host = document.createElement('div')
  host.style.cssText = `position: absolute; top: ${top}px; left: 24px; right: 24px`
  document.body.append(host)
  wrapper = mount(ThingQueryInput, {
    attachTo: host,
    props: {
      modelValue: 'sort:server.ram:desc',
      vocabulary: { classes: [], tags: [], places: [] },
    },
  })
  ;(host.querySelector('button[aria-label="Search syntax"]') as HTMLButtonElement).click()
  await frame()
  await frame()

  const help = document.querySelector('[data-testid="query-help"]') as HTMLElement
  const tip = help.parentElement as HTMLElement
  expect(tip.matches(':popover-open')).toBe(true)
  const box = tip.getBoundingClientRect()
  const last = [...help.querySelectorAll('dd')].at(-1)?.getBoundingClientRect()
  expect(last?.bottom).toBeLessThanOrEqual(box.bottom)
  expect(box.bottom).toBeLessThanOrEqual(window.innerHeight)
  expect(box.left).toBeGreaterThanOrEqual(0)
  expect(box.right).toBeLessThanOrEqual(window.innerWidth)
  expect(tip.scrollHeight).toBeLessThanOrEqual(tip.clientHeight + 1)
})
