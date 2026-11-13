// A Thing at the start of a row or a picker: its cover photo's thumbnail
// when it has one, else its initials. Photos answer only with the API's
// credentials, which an <img src> cannot send: the thumbnail is fetched
// through the API's transport, and the initials stand in until it has arrived,
// and for good when the browser cannot show it.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const THING = '019f0000-0000-7000-8000-0000000000c1'
const PHOTO = '019f0000-0000-7000-8000-000000000100'

const transport = vi.hoisted(() => ({
  request: vi.fn(async () => new Blob(['webp bytes'], { type: 'image/webp' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, transport }
})

import ThingThumb from '../../src/components/ThingThumb.vue'
import { clearImageCache } from '../../src/lib/files'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.spyOn(URL, 'createObjectURL').mockImplementation(() => 'blob:cover')
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearImageCache()
  vi.clearAllMocks()
})

const cover = {
  id: PHOTO,
  thumbnail_url: `/api/things/${THING}/photos/${PHOTO}/thumbnail`,
  width: 1200,
  height: 900,
}

describe("a Thing's thumbnail", () => {
  it('is the initials of a Thing without a cover, named by the Thing', () => {
    wrapper = mount(ThingThumb, { props: { name: 'Server Shelf' } })
    const avatar = wrapper.get('[role="img"]')
    expect(avatar.attributes('aria-label')).toBe('Server Shelf')
    expect(avatar.text()).toBe('SS')
    expect(avatar.find('img').exists()).toBe(false)
  })

  it('shows the initials until the cover has come through the API, then the photo', async () => {
    let land: (blob: Blob) => void = () => {}
    transport.request.mockReturnValueOnce(new Promise((resolve) => (land = resolve)))
    wrapper = mount(ThingThumb, { props: { name: 'Server Shelf', cover } })
    await flushPromises()
    expect(transport.request).toHaveBeenCalledExactlyOnceWith(
      `/things/${THING}/photos/${PHOTO}/thumbnail`,
      expect.objectContaining({ responseType: 'blob' }),
    )
    expect(wrapper.text()).toBe('SS')
    expect(wrapper.find('img').exists()).toBe(false)

    land(new Blob(['webp bytes'], { type: 'image/webp' }))
    await flushPromises()
    const image = wrapper.get('img')
    expect(image.attributes('src')).toBe('blob:cover')
    expect(image.attributes('alt')).toBe('')
    expect(wrapper.text()).toBe('')
  })

  it('goes back to the initials, named by the Thing, when the browser cannot show the photo', async () => {
    wrapper = mount(ThingThumb, { props: { name: 'Server Shelf', cover } })
    await flushPromises()
    await wrapper.get('img').trigger('error')
    expect(wrapper.find('img').exists()).toBe(false)
    const avatar = wrapper.get('[role="img"]')
    expect(avatar.attributes('aria-label')).toBe('Server Shelf')
    expect(avatar.text()).toBe('SS')
  })
})
