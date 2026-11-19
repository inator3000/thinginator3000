// A moment the server stamped (a Thing added, an invite's expiry, an import's
// finish, a document's upload) is shown on the reader's calendar day, the day
// its History names. Pure dates (bought, warranty) stay the day they are.
// vitest.config.ts pins TZ=Europe/Kyiv (UTC+2 in November): 00:30 there on the
// 19th is 22:30Z on the 18th.
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import type { ThingDocument, ThingListItem } from '../../src/api/contracts'
import { cellText } from '../../src/lib/thingTable'
import { agoText, formatDate, whenText } from '../../src/lib/things'

const api = vi.hoisted(() => ({ documents: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingDocuments from '../../src/components/ThingDocuments.vue'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

const justAfterMidnight = '2026-11-18T22:30:00Z'

it("shows a timestamp on the reader's day, as History does", () => {
  expect(whenText(justAfterMidnight, new Date('2026-11-26T12:00:00Z'))).toBe('19 Nov 2026')
  expect(formatDate(justAfterMidnight)).toBe('19 Nov 2026')
  expect(formatDate('2026-11-18T22:30:00+00:00')).toBe('19 Nov 2026')
  expect(cellText({ created_at: justAfterMidnight } as ThingListItem, 'added', new Map())).toBe(
    '19 Nov 2026',
  )
})

it("counts a timestamp's age from the reader's day", () => {
  // Made at 00:30 local today: "today", not "1d ago".
  expect(agoText(justAfterMidnight, new Date(2026, 10, 19, 15, 0))).toBe('today')
  // Made at 00:30 local on 1 Dec: on 31 Dec that is 30 days, not a month.
  expect(agoText('2026-11-30T22:30:00Z', new Date(2026, 11, 31, 15, 0))).toBe('30d ago')
})

it('keeps a pure date the day it names', () => {
  expect(formatDate('2026-11-19')).toBe('19 Nov 2026')
  expect(formatDate('2026-01-01')).toBe('1 Jan 2026')
  expect(cellText({ purchased_at: '2026-11-18' } as ThingListItem, 'bought', new Map())).toBe(
    '18 Nov 2026',
  )
  expect(agoText('2026-11-18', new Date(2026, 10, 19, 1, 0))).toBe('1d ago')
})

it("dates a document by the reader's day of its upload", async () => {
  const LAMP = '019f0000-0000-7000-8000-0000000000b1'
  const manual: ThingDocument = {
    id: '019f0000-0000-7000-8000-0000000000d1',
    thing_id: LAMP,
    name: 'Lamp manual.pdf',
    kind: 'manual',
    content_type: 'application/pdf',
    size_bytes: 120_000,
    download_url: `/api/things/${LAMP}/documents/019f0000-0000-7000-8000-0000000000d1/file`,
    created_at: justAfterMidnight,
  }
  api.documents.mockResolvedValue({ items: [manual], limit: 50 })
  const wrapper = mount(ThingDocuments, { props: { thingId: LAMP } })
  await flushPromises()
  expect(wrapper.text()).toContain('19 Nov 2026')
  expect(wrapper.text()).not.toContain('18 Nov 2026')
  wrapper.unmount()
})
