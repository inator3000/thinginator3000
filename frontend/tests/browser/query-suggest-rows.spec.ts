// The search's suggestions keep one shape per open list: on a phone the
// `purchase.` list put only `purchase.warranty_until`'s hint under its key
// and kept the rest beside theirs, cut short. Where one row needs its hint
// under its key, every row has it there; where none does, every hint stays
// beside its key; a key is never cut either way.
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

/** For each suggestion row of each text typed in turn, whether its hint is under its key. */
async function hintsUnder(width: number, height: number, ...texts: string[]): Promise<boolean[][]> {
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
    props: { modelValue: '', vocabulary: { classes: [], tags: [], places: [] } },
  })
  const input = host.querySelector('input') as HTMLInputElement
  const out: boolean[][] = []
  for (const text of texts) {
    input.focus()
    input.value = text
    input.setSelectionRange(text.length, text.length)
    input.dispatchEvent(new Event('input'))
    await frame()
    await frame()
    const rows = [...document.querySelectorAll<HTMLElement>('.t-query__option')]
    expect(rows.length).toBeGreaterThan(3)
    out.push(
      rows.map((row) => {
        const label = row.querySelector('.t-query__label') as HTMLElement
        const detail = row.querySelector('.t-query__detail') as HTMLElement
        // The key is whole whichever way.
        expect(label.scrollWidth).toBeLessThanOrEqual(label.clientWidth + 1)
        return detail.getBoundingClientRect().top >= label.getBoundingClientRect().bottom - 1
      }),
    )
  }
  return out
}

it('puts every hint of the purchase. list under its key on a phone', async () => {
  const [under = []] = await hintsUnder(390, 844, 'purchase.')
  expect(under.every(Boolean)).toBe(true)
})

it('keeps every hint of a list of short keys beside its key on a phone, after a list that had them under', async () => {
  const [before = [], under = []] = await hintsUnder(390, 844, 'purchase.', 'sort:')
  expect(before.every(Boolean)).toBe(true)
  expect(under.some(Boolean)).toBe(false)
})

it('keeps every hint of the purchase. list beside its key on a laptop', async () => {
  const [under = []] = await hintsUnder(1280, 800, 'purchase.')
  expect(under.some(Boolean)).toBe(false)
})
