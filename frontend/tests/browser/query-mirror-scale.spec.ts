// The search field's coloured copy of the query sits on the text the input
// draws, also when the field mounts inside a dialog that is still scaling in
// (Settings → General's default search): measured mid-animation, it stayed
// shifted once the dialog had opened.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { nextTick } from 'vue'
import ThingQueryInput from '../../src/components/ThingQueryInput.vue'

let wrapper: ReturnType<typeof mount> | undefined
let host: HTMLElement | undefined

afterEach(() => {
  wrapper?.unmount()
  host?.remove()
})

const frame = () => new Promise((resolve) => requestAnimationFrame(() => resolve(null)))

it('lines its colours up with the text when it mounts in a dialog still scaling in', async () => {
  host = document.createElement('div')
  host.style.cssText = 'transform: scale(0.7); transform-origin: 0 0; width: 600px; padding: 40px'
  document.body.append(host)
  wrapper = mount(ThingQueryInput, {
    attachTo: host,
    props: { modelValue: 'status:owned', vocabulary: { classes: [], tags: [], places: [] } },
  })
  await nextTick()
  // Its first layout, and the size observer's first answer, come while scaled.
  await frame()
  await frame()
  await frame()
  // The dialog has opened.
  host.style.transform = 'none'
  await frame()

  const input = host.querySelector('input') as HTMLInputElement
  const copy = host.querySelector('[data-testid="query-mirror"]') as HTMLElement
  const style = getComputedStyle(input)
  const textStart =
    input.getBoundingClientRect().left +
    Number.parseFloat(style.paddingLeft) +
    Number.parseFloat(style.borderLeftWidth)
  expect(Math.abs(copy.getBoundingClientRect().left - textStart)).toBeLessThan(1)
  expect(
    Math.abs(copy.getBoundingClientRect().height - input.getBoundingClientRect().height),
  ).toBeLessThan(1)
})

it('fits its colours to the text box exactly when nothing is scaled, at a fractional width', async () => {
  host = document.createElement('div')
  host.style.cssText = 'width: 600.4px; padding: 40px'
  document.body.append(host)
  wrapper = mount(ThingQueryInput, {
    attachTo: host,
    props: { modelValue: 'status:owned', vocabulary: { classes: [], tags: [], places: [] } },
  })
  await nextTick()
  await frame()
  await frame()

  const input = host.querySelector('input') as HTMLInputElement
  const copy = host.querySelector('[data-testid="query-mirror"]') as HTMLElement
  const style = getComputedStyle(input)
  const box = input.getBoundingClientRect()
  const textRight =
    box.right - Number.parseFloat(style.paddingRight) - Number.parseFloat(style.borderRightWidth)
  expect(Math.abs(copy.getBoundingClientRect().right - textRight)).toBeLessThan(0.05)
})
