// The sidebar's text (the nav, the account, the version and "built by"
// under the workspace switcher) is drawn the same on every page. The tiles'
// badges are frosted (`backdrop-filter: blur() saturate()`), and on a page
// of tiles Chromium used to move the kit's sidebar onto a layer of its own
// that could not draw subpixel text: on a desktop's LCD the footer's version
// and names looked thinner and duller there than on Lists, which has no
// tiles (1.0.0, 2026-12-14). Run by the `chromium-lcd` instance, a Chromium
// that draws text as such a desktop does (subpixel-fonts.conf).
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { AppScaffold, menuItem, navIcons } from '@inator3000/ui-kit/v2'
import ThingTileFace from '../../src/components/ThingTileFace.vue'

// Lists: rows of text. Things in cards: tiles with their frosted badges.
const Lists = defineComponent(
  () => () =>
    h(
      'div',
      { id: 'lists' },
      ['Wishlist', 'Packing'].map((name) => h('p', name)),
    ),
)
const Things = defineComponent(
  () => () =>
    h(
      'div',
      { id: 'things', style: 'display: grid; grid-template-columns: repeat(4, 180px); gap: 12px' },
      Array.from({ length: 8 }, (_, n) =>
        h(ThingTileFace, {
          name: `Fan ${n + 1}`,
          status: 'wanted',
          quantity: 4,
          assetLabel: `A-${n + 1}`,
        }),
      ),
    ),
)

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

async function shell() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists', component: Lists },
      { path: '/things', component: Things },
    ],
  })
  await router.push('/lists')
  wrapper = mount(
    () =>
      h(
        AppScaffold,
        {
          authenticated: true,
          brandName: 'Thing',
          nav: [
            menuItem('Things', '/things', navIcons.inventory),
            menuItem('Lists', '/lists', navIcons.tasks),
          ],
          persistSidebar: false,
        },
        { default: () => h(RouterView) },
      ),
    { attachTo: document.body, global: { plugins: [router] } },
  )
  await router.isReady()
  await document.fonts.load('11px Inter')
  return router
}

/** The footer (the version, "built by" and the names), once the page's fade-in and its chips are done. */
async function footer() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 400))
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  const el = document.querySelector<HTMLElement>('.ik-brand-footer')!
  return page.screenshot({ element: el, save: false })
}

/** How far from grey the footer's grey "built by" is drawn: about 0 when greyscale. */
async function fringes(base64: string) {
  const bitmap = await createImageBitmap(
    await (await fetch(`data:image/png;base64,${base64}`)).blob(),
  )
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height)
  const ctx = canvas.getContext('2d')!
  ctx.drawImage(bitmap, 0, 0)
  const scale =
    bitmap.width / document.querySelector('.ik-brand-footer')!.getBoundingClientRect().width
  // The last line's start: "built by", before the coloured names.
  const { data } = ctx.getImageData(0, bitmap.height - 14 * scale, 40 * scale, 12 * scale)
  let most = 0
  for (let i = 0; i < data.length; i += 4)
    most = Math.max(
      most,
      Math.max(data[i], data[i + 1], data[i + 2]) - Math.min(data[i], data[i + 1], data[i + 2]),
    )
  return most
}

it('draws the footer the same on Lists and on Things with tiles, there and back', async () => {
  await page.viewport(1280, 720)
  const router = await shell()
  const lists = await footer()
  // Greyscale text everywhere would look alike whatever the layers do.
  expect(await fringes(lists), 'this Chromium draws subpixel text').toBeGreaterThan(20)
  await router.push('/things')
  const things = await footer()
  expect(document.querySelectorAll('.t-tile__chip').length).toBeGreaterThan(0)
  expect(things === lists, 'Things with tiles: the footer as on Lists').toBe(true)
  await router.push('/lists')
  expect((await footer()) === lists, 'back on Lists').toBe(true)
})
