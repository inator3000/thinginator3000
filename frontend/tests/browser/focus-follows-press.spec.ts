// A button that goes, or is off while the server answers, lets go of the
// focus: it then belongs on what took the button's place, not on the page's
// body, where a keyboard starts again from the top. Pressed from the
// keyboard, in Chromium: happy-dom keeps the focus on a disabled button.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { type Component, defineComponent, h, ref } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import type { PublicThing } from '../../src/api/contracts'
import ReserveBox from '../../src/components/ReserveBox.vue'
import LoginView from '../../src/views/auth/LoginView.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** Long enough for Chromium to take the focus off a button gone or turned off. */
const answered = () => new Promise((resolve) => setTimeout(resolve, 120))
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 60))
}
const button = (name: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === name,
  )
async function press(name: string) {
  button(name)?.focus()
  await userEvent.keyboard('{Enter}')
  await answered()
  await settle()
}

function show(component: Component) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(component, { attachTo: document.body, global: { plugins: [router, pinia] } })
}

describe('Reserve on a public list', () => {
  const free = { ref: 'r1', reservable: true, wanted: 1, reserved: 0, mine: 0 }
  /** The list's page round the box: it answers a press after a moment. */
  function box(refuse = false) {
    const thing = ref({ ...free })
    const busy = ref(false)
    const failure = ref('')
    const answer = async (mine: number) => {
      busy.value = true
      failure.value = ''
      await new Promise((resolve) => setTimeout(resolve, 60))
      if (refuse) failure.value = 'That did not work. Try again in a moment.'
      else thing.value = { ...free, mine, reserved: mine }
      busy.value = false
    }
    return defineComponent({
      setup: () => () =>
        h(ReserveBox, {
          thing: thing.value as unknown as PublicThing,
          mode: 'surprise',
          busy: busy.value,
          failure: failure.value,
          code: 'ABCDEFGHJK',
          codeOpen: true,
          pageUrl: 'https://thing.example.test/l/x',
          onReserve: () => void answer(1),
          onUndo: () => void answer(0),
        }),
    })
  }
  const said = () =>
    [...document.querySelectorAll('[role="status"]')].map((one) => one.textContent).join(' ')

  it('puts the focus on the reservation and says the code to keep; Undo gives Reserve back', async () => {
    show(box())
    await press('Reserve')
    expect(document.activeElement?.textContent).toContain('Reserved by you')
    expect(said()).toContain('ABCD-EFGH-JK')

    await press('Undo')
    expect(document.activeElement).toBe(button('Reserve'))
    expect(said()).not.toContain('ABCD-EFGH-JK')
  })

  it('stays on Reserve when it was refused', async () => {
    show(box(true))
    await press('Reserve')
    expect(document.activeElement).toBe(button('Reserve'))
    expect(document.querySelector('[role="alert"]')?.textContent).toContain('did not work')
  })
})

describe('Sign in with a wrong password', () => {
  async function open() {
    mocks.fetcher.mockImplementation(async (input: unknown) => {
      const url = input instanceof Request ? input.url : String(input)
      if (!url.endsWith('/auth/login')) return new Response(null, { status: 404 })
      await new Promise((resolve) => setTimeout(resolve, 60))
      return Response.json({ detail: 'Invalid username or password' }, { status: 401 })
    })
    show(LoginView)
    await settle()
    await userEvent.fill(field('username'), 'jordan')
    await userEvent.fill(field('password'), 'not-this-one')
  }
  const field = (name: string) =>
    document.querySelector<HTMLInputElement>(`input[name="${name}"]`) as HTMLInputElement

  it('goes from the button to the password, to type it again', async () => {
    await open()
    await press('Sign in')
    expect(document.activeElement).toBe(field('password'))
  })

  it('stays in the field Enter was pressed in', async () => {
    await open()
    field('username').focus()
    await userEvent.keyboard('{Enter}')
    await answered()
    await settle()
    expect(document.activeElement).toBe(field('username'))
  })
})
