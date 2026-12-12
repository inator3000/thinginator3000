// Tags are a page of the main menu (/tags), no longer a section of Settings:
// the menu's Tags opens it, the old address /settings/tags lands on it, and
// "/" finds it there. Everyone in the workspace sees its tags; owners and
// editors change them (Edit), a viewer does not, as in Settings before. The
// app's own routes run, in memory; only the API is answered here.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  // The shell's version footer and the maintenance badge ask the server too.
  globalThis.fetch = async () => new Response(null, { status: 404 })
  return { tags: vi.fn() }
})
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, tags: mocks.tags } }
})

import { AppScaffold, type GlobalSearchSource } from '@inator3000/ui-kit/v2'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../../src/App.vue'
import type { User } from '../../src/api/client'
import type { Tag } from '../../src/api/contracts'
import { router as app } from '../../src/router'
import { useAuthStore } from '../../src/stores/auth'

const workspace = '019f0000-0000-7000-8000-0000000000a1'
const garden: Tag = {
  id: '019f0000-0000-7000-8000-000000000004',
  name: 'Garden',
  things_count: 2,
  parent_id: null,
  icon: null,
  color: null,
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openAt(path: string, role = 'owner') {
  setActivePinia(createPinia())
  useAuthStore().applyUser({
    id: '019f0000-0000-7000-8000-00000000000a',
    username: 'x',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [{ id: workspace, name: 'Home', kind: 'shared', role }],
    default_workspace_id: workspace,
  } as unknown as User)
  mocks.tags.mockResolvedValue([garden])
  const router = createRouter({ history: createMemoryHistory(), routes: app.options.routes })
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return router
}

const heading = () => document.body.querySelector('h1')?.textContent?.trim()
const shownTags = () =>
  [...document.body.querySelectorAll('.t-tag-row .ik-chip')].map((chip) => chip.textContent?.trim())
// A tag's ⋯, with Edit and Delete: only for those who change tags.
const editButton = () =>
  [...document.body.querySelectorAll('button')].find(
    (button) => button.getAttribute('aria-label') === 'Garden actions',
  )

describe('the Tags page', () => {
  it("is the main menu's Tags, which opens it", async () => {
    const router = await openAt('/')
    const tags = [...document.body.querySelectorAll<HTMLAnchorElement>('nav a[href]')].find(
      (link) => link.textContent?.trim() === 'Tags',
    )
    expect(tags?.getAttribute('href')).toBe('/tags')
    tags!.click()
    // The page is a chunk of its own: the move waits for it.
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/tags'))
    await flushPromises()
    expect(heading()).toBe('Tags')
    expect(shownTags()).toEqual(['Garden'])
  })

  it('opens from the old address, /settings/tags, with no Settings over it', async () => {
    const router = await openAt('/settings/tags')
    expect(router.currentRoute.value.path).toBe('/tags')
    expect(document.body.querySelector('dialog[open]')).toBeNull()
    expect(heading()).toBe('Tags')
    expect(shownTags()).toEqual(['Garden'])
  })

  it('is what "/" finds for Tags', async () => {
    await openAt('/')
    const sources = wrapper!.findComponent(AppScaffold).props('search') as GlobalSearchSource[]
    const signal = new AbortController().signal
    const hits = (
      await Promise.allSettled(
        sources.map((source) => source.search('tags', { signal, scope: null })),
      )
    ).flatMap((one) => (one.status === 'fulfilled' ? one.value.flatMap((group) => group.hits) : []))
    expect(hits.map((hit) => [hit.title, hit.url])).toContainEqual(['Tags', '/tags'])
  })

  it.each(['owner', 'editor'])('lets an %s change a tag', async (role) => {
    await openAt('/tags', role)
    expect(shownTags()).toEqual(['Garden'])
    expect(editButton()).toBeInstanceOf(HTMLButtonElement)
  })

  it('shows a viewer the tags without a way to change them', async () => {
    await openAt('/tags', 'viewer')
    expect(shownTags()).toEqual(['Garden'])
    expect(editButton()).toBeUndefined()
  })
})
