// A Thing's path cut to a narrow line: "Garage › Rack › Top… › eva-02". A
// place gives way down to its first letter and an ellipsis, and the ellipsis
// stays with that letter: the outer places once shrank as one text, cut
// anywhere in it, and a line read "Garage › …    › eva-02", an ellipsis alone
// between two separators with the blank the cut left after it.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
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

const frames = async () => {
  // A frame to lay it out, one more for what that measured.
  await new Promise((resolve) => requestAnimationFrame(resolve))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

/** The line at `width`px, in a box `resize` makes wider or narrower. */
async function lineAt(width: number, path: readonly unknown[] = PATH) {
  const host = document.createElement('div')
  host.style.width = `${width}px`
  document.body.append(host)
  wrapper = mount(ThingPath, { attachTo: host, props: { path } as never })
  await frames()
  return host.firstElementChild!
}

async function resize(line: Element, width: number) {
  ;(line.parentElement as HTMLElement).style.width = `${width}px`
  await frames()
}

/** What the line reads: the boxes it shows, each as far as it is shown. */
function read(line: Element): string {
  const box = line.getBoundingClientRect()
  return [...line.querySelectorAll<HTMLElement>('span')]
    .filter((span) => span.children.length === 0)
    .filter((span) => span.getBoundingClientRect().right <= box.right + 0.5)
    .map((span) =>
      span.scrollWidth > span.clientWidth ? `${shownBefore(span)}\u2026` : span.textContent,
    )
    .join('')
    .replace(/\u00a0/g, ' ')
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
    expect(read(line)).toBe('Garage › … › eva-02')
  })

  it('unfolds them when the line grows wide again', async () => {
    const line = await lineAt(140)
    await resize(line, 400)
    expect(read(line)).toBe('Garage › Rack › Top shelf › eva-02')
  })

  // A place picker keeps its path line as the pick changes: picked first at
  // the top level, then inside Top shelf.
  it('folds a path that grew from one place', async () => {
    const line = await lineAt(400, [PATH[0]])
    await wrapper!.setProps({ path: PATH })
    await frames()
    await resize(line, 140)
    expect(read(line)).toBe('Garage › … › eva-02')
  })

  // A row's meta line (`.t-meta`, as ThingRow's) keeps its width as a chip
  // appears beside the path ("will move"): the path's own room is what
  // shrinks, and comes back as the chip goes.
  it('folds when a chip beside it takes its room, and unfolds when it goes', async () => {
    const metaRow = async (chipped: boolean) => {
      const mounted = await lineAt(400)
      const path = mounted.matches('.t-path') ? mounted : mounted.querySelector('.t-path')!
      const row = document.createElement('div')
      row.className = 't-meta'
      row.style.width = '260px'
      document.body.append(row)
      row.append(path)
      const chip = document.createElement('span')
      chip.style.cssText = 'flex:none;width:150px'
      if (chipped) row.append(chip)
      await frames()
      return { path, row, chip }
    }
    const { path, row, chip } = await metaRow(false)
    const whole = read(path)
    expect(whole).toBe('Garage \u203a Rack \u203a Top shelf \u203a eva-02')
    row.append(chip)
    await frames()
    const folded = read(path)
    expect(folded).toContain('\u203a \u2026 \u203a eva-02')
    chip.remove()
    await frames()
    expect(read(path)).toBe(whole)
    // Folded as far as a line given that room from the start.
    wrapper!.unmount()
    wrapper = undefined
    expect(read((await metaRow(true)).path)).toBe(folded)
  })

  it('cuts the place nearest the Thing first', async () => {
    const line = await lineAt(200)
    expect(line.textContent!.replace(/\u00a0/g, ' ')).toBe('Garage › Rack › Top shelf › eva-02')
    const cut = cutBoxes(line)
    expect(cut.map((box) => box.textContent)).toEqual(['Top shelf'])
    expect(shownBefore(cut[0]!)).not.toBe('')
  })
})
