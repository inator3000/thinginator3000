// The password change offers to end every API token too (audit A-P2-1): a token
// minted with a stolen password must die with the password when the user asks.
// Ticking the option has to reach the backend as revoke_api_tokens: true.
import { flushPromises, type mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// The real API client runs; only the network under it is replaced, so the
// test sees the request the app's own transport sends.
const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, success: vi.fn(), error: vi.fn(), warning: vi.fn() }
})

vi.mock('@inator/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: mocks.error, warning: mocks.warning }),
}))

import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import { openSettings } from './settings-support'

const misaka: User = {
  id: '019f71aa-0000-7000-8000-000000000001',
  username: 'misaka',
  email: 'misaka@example.test',
  avatar_url: null,
  locale: 'en',
  is_admin: false,
  workspaces: [],
  default_workspace_id: null,
}

function endpoint(input: unknown): string {
  const url = input instanceof Request ? input.url : String(input)
  return url.replace(/^.*\/api/, '')
}

function passwordRequests(): Request[] {
  return mocks.fetcher.mock.calls
    .map(
      ([input, init]) =>
        new Request(
          new URL(
            String(input instanceof Request ? input.url : input),
            'https://thing.example.test',
          ),
          init,
        ),
    )
    .filter((request) => endpoint(request.url) === '/auth/password')
}

/** The open dialog, if any: the kit's v2 modal is a native `<dialog>` on the top layer. */
// The password dialog, over Settings → Account (the dialog opened last).
function dialog(): HTMLElement | null {
  const open = [...document.body.querySelectorAll<HTMLElement>('dialog[open]')]
  return open.length > 1 ? (open.at(-1) ?? null) : null
}

/** The dialog's switch labelled `label`, found the way a user finds it: by its words. */
function switchLabelled(label: string): HTMLInputElement | null {
  const words = [...(dialog()?.querySelectorAll('label') ?? [])].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
  const control = words?.htmlFor ? document.getElementById(words.htmlFor) : null
  return control instanceof HTMLInputElement && control.getAttribute('role') === 'switch'
    ? control
    : null
}

function button(label: string, scope: ParentNode = document.body): HTMLButtonElement {
  const found = [...scope.querySelectorAll('button')].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no ${label} button`)
  return found
}

/** Settings → Account's Sign-in group, where the password is changed. */
function accountCard(): HTMLElement {
  const group = [...document.body.querySelectorAll<HTMLElement>('section')].find(
    (section) => section.querySelector('h2, h3, h4')?.textContent?.trim() === 'Sign-in',
  )
  if (!group) throw new Error('the account screen has no Sign-in group')
  return group
}

async function type(name: string, value: string) {
  const field = dialog()?.querySelector<HTMLInputElement>(`input[name="${name}"]`)
  if (!field) throw new Error(`the password dialog has no ${name} field`)
  field.value = value
  field.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('Settings password change ending API tokens', () => {
  let wrapper: ReturnType<typeof mount> | null = null

  beforeEach(() => {
    document.body.innerHTML = ''
    mocks.fetcher.mockReset()
    mocks.success.mockReset()
    mocks.fetcher.mockImplementation(async (input: unknown) =>
      endpoint(input) === '/auth/password'
        ? new Response(null, { status: 204 })
        : Response.json([]),
    )
    setActivePinia(createPinia())
    useAuthStore().applyUser(misaka)
    setTokensFromResponse({ access_token: 'this-tab-access-token' })
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
  })

  it('sends revoke_api_tokens when the user ticks the option and says so', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))

    button('Change password', accountCard()).click()
    await flushPromises()
    const option = switchLabelled('Also revoke all API tokens')
    if (!option) throw new Error('the password dialog offers no API token revocation')
    option.click()
    await flushPromises()
    await type('current-password', 'old-password')
    await type('new-password', 'new-password-1')
    await type('confirm-password', 'new-password-1')
    button('Change password', dialog() ?? undefined).click()
    await flushPromises()

    const [sent, ...more] = passwordRequests()
    expect(more).toEqual([])
    expect(await sent?.json()).toEqual({
      current_password: 'old-password',
      new_password: 'new-password-1',
      revoke_api_tokens: true,
    })
    expect(mocks.success).toHaveBeenCalledWith(
      'Password changed. Other devices were signed out and API tokens revoked.',
    )
  })
})
