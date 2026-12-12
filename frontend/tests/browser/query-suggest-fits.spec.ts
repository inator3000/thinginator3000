// The search's suggestions on a phone: what a suggestion writes
// (`details.serial_number`, a long class field) shows whole, never cut to
// `details.ser…`; its hint gives way and keeps its whole text as its title.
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

it.each([
  [390, 844],
  [1280, 800],
])('shows every suggestion whole at %ix%i', async (width, height) => {
  await page.viewport(width, height)
  await Promise.all([
    document.fonts.load('12.5px Inter'),
    document.fonts.load('13px "JetBrains Mono"'),
  ])
  host = document.createElement('div')
  // The search box's width on the Things page: beside it, the help and filter buttons.
  host.style.cssText = `position: absolute; top: 200px; left: 24px; width: ${width === 390 ? 300 : 440}px`
  document.body.append(host)
  wrapper = mount(ThingQueryInput, {
    attachTo: host,
    props: {
      modelValue: '',
      vocabulary: {
        classes: [
          {
            name: 'Uninterruptible power supply',
            fields: [{ name: 'Battery replacement interval', type: 'number' }],
          },
        ],
        tags: [],
        places: [],
      },
    },
  })
  const input = host.querySelector('input') as HTMLInputElement
  for (const text of ['details.', 'uninterruptible_power_supply.']) {
    input.focus()
    input.value = text
    input.setSelectionRange(text.length, text.length)
    input.dispatchEvent(new Event('input'))
    await frame()
    await frame()
    const labels = [...document.querySelectorAll<HTMLElement>('.t-query__label')]
    expect(labels.length).toBeGreaterThan(0)
    for (const label of labels) {
      // Its whole text is on screen: nothing hidden past its box, nothing past the panel's.
      expect(label.scrollWidth).toBeLessThanOrEqual(label.clientWidth + 1)
      const panel = label.closest('[role="listbox"]') as HTMLElement
      expect(label.getBoundingClientRect().right).toBeLessThanOrEqual(
        panel.getBoundingClientRect().right + 1,
      )
    }
    const details = [...document.querySelectorAll<HTMLElement>('.t-query__detail')]
    expect(details.every((detail) => detail.title === detail.textContent)).toBe(true)
  }
})
