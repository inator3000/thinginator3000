// The two public pages ask this backend what to show and where to send it:
// /register follows GET /api/auth/registration (open, the first account's
// setup code, closed), and /reset-password sends the code from the admin's
// link with the new password to POST /api/auth/password-reset. In Chromium,
// with the kit's stylesheet; the API is answered here.
import '@inator3000/ui-kit/style/core.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { type Component, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import RegisterView from '../../src/views/auth/RegisterView.vue'
import ResetPasswordView from '../../src/views/auth/ResetPasswordView.vue'

type Sent = { method: string; path: string; body: unknown }

let wrapper: ReturnType<typeof mount> | null = null
let sent: Sent[] = []

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
})

async function openAt(view: Component, path: string, mode = 'invite') {
  sent = []
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : null
    const url = new URL(request ? request.url : String(input), location.href)
    const method = (request?.method ?? init?.method ?? 'GET').toUpperCase()
    const text = request ? await request.clone().text() : (init?.body as string | undefined)
    sent.push({ method, path: url.pathname, body: text ? JSON.parse(text) : undefined })
    if (url.pathname === '/api/auth/registration') {
      return Response.json({ mode, invite_code_prefix: 'THING' })
    }
    if (url.pathname === '/api/auth/password-reset') return new Response(null, { status: 204 })
    return new Response(null, { status: 404 })
  })
  setActivePinia(createPinia())
  const other = { render: () => h('p', 'another page') }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/register', component: view },
      { path: '/reset-password', component: view },
      { path: '/:rest(.*)*', component: other },
    ],
  })
  await router.push(path)
  wrapper = mount(RouterView, { attachTo: document.body, global: { plugins: [router] } })
  await settle()
  return router
}

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 200))
  await flushPromises()
}
// A floating label carries its caption twice (the resting and the raised one).
const captions = () =>
  [...document.querySelectorAll('label')].map((one) => one.textContent?.trim() ?? '')
const hasField = (caption: string) => captions().some((text) => text.startsWith(caption))
function field(caption: string) {
  const label = [...document.querySelectorAll('label')].find((one) =>
    one.textContent?.trim().startsWith(caption),
  )
  expect(label, `the ${caption} field in ${captions().join(', ')}`).toBeTruthy()
  return (document.getElementById(label!.htmlFor) ??
    label!.querySelector('input')) as HTMLInputElement
}
function type(input: HTMLInputElement, value: string) {
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
}

describe('/register', () => {
  it('asks for no invite when this instance is open', async () => {
    await page.viewport(390, 844)
    await openAt(RegisterView, '/register', 'open')

    expect(sent.map((one) => one.path)).toContain('/api/auth/registration')
    expect(hasField('Username')).toBe(true)
    expect(hasField('Invite code')).toBe(false)
  })

  it('asks for the setup code while this instance has no account yet', async () => {
    await page.viewport(1280, 800)
    await openAt(RegisterView, '/register', 'bootstrap')

    expect(hasField('Setup code')).toBe(true)
    expect(hasField('Invite code')).toBe(false)
    expect(document.body.textContent).toMatch(/becomes the admin/)
  })

  it('shows why instead of a form when registration is closed', async () => {
    await page.viewport(1280, 800)
    await openAt(RegisterView, '/register', 'closed')

    expect(document.querySelector('form')).toBeNull()
    expect(document.body.textContent).toMatch(/Registration is closed/)
  })
})

describe('/reset-password', () => {
  it('sends the code from the link with the new password, then goes to sign in', async () => {
    await page.viewport(390, 844)
    const router = await openAt(ResetPasswordView, '/reset-password?code=RESET-CODE-1')

    expect(router.currentRoute.value.query.code).toBeUndefined()
    type(field('New password'), 'a-long-enough-password')
    await settle()
    document.querySelector('form')!.requestSubmit()
    await settle()

    expect(sent.filter((one) => one.method === 'POST')).toEqual([
      {
        method: 'POST',
        path: '/api/auth/password-reset',
        body: { code: 'RESET-CODE-1', new_password: 'a-long-enough-password' },
      },
    ])
    expect(router.currentRoute.value.path).toBe('/login')
  })
})
