// A quiet button with a label (Unlink, Remove beside a row's main action)
// reads as a button at rest: a thin frame that stands out from the
// card, not bold text on it. The frame stays under the pointer, so the
// button keeps its size, and an icon-only one (a row's ⋮) has none.
// Measured in Chromium with the kit's stylesheet and the app's, where
// Tailwind's preflight also styles every button's border.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { Button } from '@inator3000/ui-kit/v2'
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { userEvent } from 'vitest/browser'
import { h } from 'vue'

type Rgba = [number, number, number, number]

function parse(value: string): Rgba {
  const rgb = value.match(/^rgba?\(([^)]+)\)$/)
  if (rgb) {
    const [r, g, b, a = 1] = rgb[1]
      .split(/[\s,/]+/)
      .filter(Boolean)
      .map(Number)
    return [r / 255, g / 255, b / 255, a]
  }
  const srgb = value.match(/^color\(srgb ([^)]+)\)$/)
  if (srgb) {
    const [r, g, b, a = 1] = srgb[1]
      .split(/[\s/]+/)
      .filter(Boolean)
      .map(Number)
    return [r, g, b, a]
  }
  throw new Error(`a colour this test cannot read: ${value}`)
}

const over = (top: Rgba, under: Rgba): Rgba =>
  [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1) as Rgba
const luminance = (c: Rgba) =>
  c
    .slice(0, 3)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0)
const ratio = (a: Rgba, b: Rgba) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

function look(id: string) {
  const button = document.getElementById(id) as HTMLElement
  const style = getComputedStyle(button)
  const card = parse(getComputedStyle(button.closest('[data-card]') as HTMLElement).backgroundColor)
  const fill = over(parse(style.backgroundColor), card)
  const box = button.getBoundingClientRect()
  return {
    frame: ratio(over(parse(style.borderTopColor), fill), card),
    paint: `${style.borderTopColor} ${style.backgroundColor}`,
    box: [box.width, box.height],
  }
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

const settle = () => new Promise((resolve) => setTimeout(resolve, 250))

function row() {
  wrapper = mount(
    () =>
      h(
        'div',
        {
          'data-card': '',
          style:
            'display: flex; gap: 8px; padding: 16px; background: var(--inator-page-card-background, var(--color-surface-1))',
        },
        [
          h(
            Button,
            { id: 'unlink', variant: 'quiet', tone: 'danger', size: 'small' },
            () => 'Unlink',
          ),
          h(
            Button,
            { id: 'remove', variant: 'quiet', tone: 'danger', size: 'small' },
            () => 'Remove',
          ),
          h(
            Button,
            { id: 'more', variant: 'quiet', size: 'small', iconOnly: true, ariaLabel: 'More' },
            { icon: () => h('svg', { viewBox: '0 0 16 16' }) },
          ),
        ],
      ),
    { attachTo: document.body },
  )
}

describe('a quiet button on a card', () => {
  it('has a frame at rest that stands out from the card (1.5:1 or more); an icon-only one has none', async () => {
    row()
    await settle()
    expect(look('unlink').frame).toBeGreaterThanOrEqual(1.5)
    expect(look('remove').frame).toBeGreaterThanOrEqual(1.5)
    expect(look('more').frame).toBeLessThan(1.05)
  })

  it('changes under the pointer and keeps its size', async () => {
    row()
    await settle()
    const rest = look('remove')
    await userEvent.hover(document.getElementById('remove') as HTMLElement)
    await settle()
    const hovered = look('remove')
    expect(hovered.paint).not.toBe(rest.paint)
    expect(hovered.box).toEqual(rest.box)
    expect(hovered.frame).toBeGreaterThanOrEqual(1.5)
  })
})
