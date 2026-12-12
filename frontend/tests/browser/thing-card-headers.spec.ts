// The Thing page's headings when edit mode is switched on, in Chromium with
// the kit's stylesheet and the page's own, at 1280 and 390: the "+" that
// appears beside "Parts & slots" and the pencils that appear in the cards'
// headers move nothing under them, and a class card whose header carries the
// slots' sort and view toggles is as tall as a card's header without them.
// (Each pencil's size and look: thing-card-pencil-size.spec.ts.)
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, type mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { LAMP, openThingPage, thing } from '../components/thing-page-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  purchases: vi.fn(async () => ({ items: [], stats: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const id = (n: number) => `019f0000-0000-7000-8000-0000000001${String(n).padStart(2, '0')}`
const RAM = id(80)
// Two sticks in the RAM slot: the Computer card's header shows the view
// toggle and, with more than one Thing to order, the sort.
const stick = (n: number, name: string) =>
  thing({ id: id(n), parent_id: LAMP, name, slot_field_id: RAM })
const COMPUTER = {
  id: id(70),
  name: 'Computer',
  description: null,
  fields: [
    {
      id: id(81),
      name: 'CPU',
      type: 'text',
      unit: null,
      required: false,
      value: 'Ryzen 7',
      missing: false,
      slot: null,
    },
    {
      id: RAM,
      name: 'RAM',
      type: 'item',
      unit: null,
      required: false,
      value: null,
      missing: false,
      slot: {
        min: 0,
        max: 4,
        class_min: 0,
        class_max: 4,
        overridden: false,
        count: 2,
        missing: 0,
        free: 2,
        accepts_classes: [],
        children: [stick(10, 'Kingston 8GB'), stick(11, 'Crucial 8GB')],
        off_class_ids: [],
      },
    },
  ],
}
const DESK_PC = thing({
  name: 'Desk PC',
  model: 'M70q',
  notes: 'On the desk',
  tags: ['homebox'],
  children_count: 2,
  descendants_count: 2,
  applied_classes: [COMPUTER],
  classes: [{ id: COMPUTER.id, name: 'Computer' }],
})

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
const height = (element: Element) => element.getBoundingClientRect().height
const partsHeading = () => document.querySelector('.t-parts .ik-section-header')!
/** Each shown card header's title and height, in page order. */
const cardHeaders = () =>
  new Map(
    [...document.querySelectorAll('.ik-card__header')]
      .filter((header) => height(header) > 0)
      .map((header) => [
        header.querySelector('.ik-card__title')?.textContent?.trim() ?? '',
        height(header),
      ]),
  )

describe('the Thing page in edit mode', () => {
  for (const [width, viewHeight] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`at ${width} moves no heading, and the toggles grow no card header`, async () => {
      await page.viewport(width, viewHeight)
      asRole('owner')
      // The page in view mode, as the user left it.
      localStorage.setItem('thinginator.editMode', 'off')
      wrapper = await openThingPage(api, () => DESK_PC)
      await settle()
      expect(partsHeading().querySelector('.ik-action'), 'no "+" in view mode').toBeNull()
      const partsBefore = height(partsHeading())
      const before = cardHeaders()
      expect([...before.keys()]).toEqual(expect.arrayContaining(['Details', 'Computer']))

      const computer = [...document.querySelectorAll('.ik-card__header')].find(
        (header) => header.querySelector('.ik-card__title')?.textContent?.trim() === 'Computer',
      )!
      if (width === 1280) {
        expect(
          computer.querySelector('.ik-card__actions'),
          "the toggles in Computer's header",
        ).not.toBeNull()
      }
      expect(
        Math.abs(before.get('Computer')! - before.get('Details')!),
        `Computer ${before.get('Computer')}px, Details ${before.get('Details')}px`,
      ).toBeLessThanOrEqual(0.5)

      document.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')!.click()
      await flushPromises()
      await settle()
      expect(
        partsHeading().querySelector('.ik-action[aria-label="Add class"]'),
        'the "+"',
      ).not.toBeNull()
      expect(
        Math.abs(height(partsHeading()) - partsBefore),
        `Parts & slots: ${partsBefore}px, then ${height(partsHeading())}px`,
      ).toBeLessThanOrEqual(0.5)
      const after = cardHeaders()
      for (const [title, tall] of before)
        expect(
          Math.abs(after.get(title)! - tall),
          `${title}: ${tall}px, then ${after.get(title)}px`,
        ).toBeLessThanOrEqual(0.5)
    })
  }
})
