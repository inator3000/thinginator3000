// A Thing's path cut to a narrow line: "Garage › Rack › Top… › eva-02". A
// place gives way down to its first letter and an ellipsis, and the ellipsis
// stays with that letter: the outer places once shrank as one text, cut
// anywhere in it, and a line read "Garage › …    › eva-02", an ellipsis alone
// between two separators with the blank the cut left after it.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import ThingPath from '../../src/components/ThingPath.vue'

const place = (id: string, name: string) => ({ id, name, is_place: true })
const PATH = [
  place('p-garage', 'Garage'),
  place('p-rack', 'Rack'),
  place('p-shelf', 'Top shelf'),
  { id: 't-eva', name: 'eva-02', is_place: false },
]

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** What a box cut with an ellipsis shows before the "…": the longest start
    of its text that fits with the ellipsis, as Chromium lays it out. */
function shownBefore(element: HTMLElement): string {
  const probe = document.createElement('span')
  probe.style.cssText = 'position:absolute;visibility:hidden;white-space:pre'
  element.parentElement!.append(probe)
  const room = element.getBoundingClientRect().width
  const text = element.textContent ?? ''
  let shown = ''
  for (let end = 1; end <= text.length; end++) {
    probe.textContent = `${text.slice(0, end)}…`
    if (probe.getBoundingClientRect().width <= room + 0.01) shown = text.slice(0, end)
  }
  probe.remove()
  return shown
}

/** Which characters of a box's text are of a place's name, not of a separator. */
function inNames(text: string): boolean[] {
  const names = Array<boolean>(text.length).fill(false)
  let from = 0
  for (const { name } of PATH) {
    const at = text.indexOf(name, from)
    if (at < 0) continue
    names.fill(true, at, at + name.length)
    from = at + name.length
  }
  return names
}

/** The text boxes the line cuts with an ellipsis. */
function cutBoxes(line: Element): HTMLElement[] {
  return [...line.querySelectorAll<HTMLElement>('span')].filter(
    (box) => box.children.length === 0 && box.scrollWidth > box.clientWidth,
  )
}

/** The line at `width`px. */
async function lineAt(width: number) {
  const host = document.createElement('div')
  host.style.width = `${width}px`
  document.body.append(host)
  wrapper = mount(ThingPath, { attachTo: host, props: { path: PATH } })
  // A frame to lay it out, one more for what that measured.
  await new Promise((resolve) => requestAnimationFrame(resolve))
  await new Promise((resolve) => requestAnimationFrame(resolve))
  return host.firstElementChild!
}

describe('a Thing path on a narrow line', () => {
  // From the whole path down to every outer place at its first letter.
  const widths = Array.from({ length: 48 }, (_, i) => 120 + i * 2.5)

  it.each(widths)('at %fpx keeps each ellipsis next to a letter', async (width) => {
    const line = await lineAt(width)
    for (const box of cutBoxes(line)) {
      const shown = shownBefore(box)
      const names = inNames(box.textContent!)
      // The last character shown and the first one cut are of one name.
      expect(
        names[shown.length - 1] && names[shown.length],
        `"${box.textContent}" cut to "${shown}…"`,
      ).toBe(true)
    }
  })

  // Too narrow for a letter of each: the line says places are left out, and
  // never reads as if eva-02 stood right in Garage.
  it('folds the places it has no room for into "…"', async () => {
    const line = await lineAt(140)
    const box = line.getBoundingClientRect()
    const read = [...line.querySelectorAll<HTMLElement>('span')]
      .filter((span) => span.children.length === 0)
      .filter((span) => span.getBoundingClientRect().right <= box.right + 0.5)
      .map((span) =>
        span.scrollWidth > span.clientWidth ? `${shownBefore(span)}…` : span.textContent,
      )
      .join('')
      .replace(/ /g, ' ')
    expect(read).toBe('Garage › … › eva-02')
  })

  it('cuts the place nearest the Thing first', async () => {
    const line = await lineAt(200)
    expect(line.textContent!.replace(/ /g, ' ')).toBe('Garage › Rack › Top shelf › eva-02')
    const cut = cutBoxes(line)
    expect(cut.map((box) => box.textContent)).toEqual(['Top shelf'])
    expect(shownBefore(cut[0]!)).not.toBe('')
  })
})
