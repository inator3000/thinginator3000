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

vi.mock('@inator3000/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: mocks.error, warning: mocks.warning }),
}))

import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import { openSettings } from './settings-support'

const jordan: User = {
  id: '019f71aa-0000-7000-8000-000000000001',
  username: 'jordan',
  email: 'jordan@example.test',
  avatar_url: null,
  locale: 'en',
  is_admin: false,
  workspaces: [],
  default_workspace_id: null,
}

let passwordReply: () => Response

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

async function changePassword(current: string, next: string, confirm = next) {
  button('Change password', accountCard()).click()
  await flushPromises()
  if (!dialog()) throw new Error('Change password did not open a dialog')
  await type('current-password', current)
  await type('new-password', next)
  await type('confirm-password', confirm)
  button('Change password', dialog() ?? undefined).click()
  await flushPromises()
}

describe('Settings password change', () => {
  let wrapper: ReturnType<typeof mount> | null = null

  beforeEach(() => {
    document.body.innerHTML = ''
    mocks.fetcher.mockReset()
    mocks.success.mockReset()
    passwordReply = () => new Response(null, { status: 204 })
    mocks.fetcher.mockImplementation(async (input: unknown) =>
      endpoint(input) === '/auth/password' ? passwordReply() : Response.json([]),
    )
    setActivePinia(createPinia())
    useAuthStore().applyUser(jordan)
    setTokensFromResponse({ access_token: 'this-tab-access-token' })
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
  })

  it('changes the password from the account card through the app’s API client', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))

    // Nothing asks for a password until the user opens the dialog.
    expect(dialog()).toBeNull()
    await changePassword('old-password', 'new-password-1')

    const [sent, ...more] = passwordRequests()
    expect(more).toEqual([])
    expect(sent?.method).toBe('POST')
    expect(new URL(sent!.url).pathname).toBe('/api/auth/password')
    expect(sent?.headers.get('authorization')).toBe('Bearer this-tab-access-token')
    expect(await sent?.json()).toEqual({
      current_password: 'old-password',
      new_password: 'new-password-1',
    })
    // The dialog is gone once its leave transition is over.
    await vi.waitFor(() => expect(dialog()).toBeNull())
    expect(mocks.success).toHaveBeenCalledWith('Password changed. Other devices were signed out.')
  })

  // The date and time preferences are a page of their own (/preferences).
  it('leaves the date and time preferences to their own page', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))
    accountCard()
    const headings = [...document.body.querySelectorAll('section h2, section h3, section h4')].map(
      (heading) => heading.textContent?.trim(),
    )
    expect(headings).not.toContain('Preferences')
    expect(document.body.textContent).not.toContain('Time zone')
  })

  it('shows the server refusal in the dialog and keeps what was typed', async () => {
    passwordReply = () =>
      Response.json(
        {
          detail: {
            code: 'current_password_invalid',
            message: 'The current password is incorrect',
          },
        },
        { status: 400 },
      )
    ;({ wrapper } = await openSettings('/settings/account'))

    await changePassword('wrong-password', 'new-password-1')

    expect(passwordRequests()).toHaveLength(1)
    expect(dialog()?.textContent).toContain('The current password is incorrect')
    expect(dialog()?.querySelector<HTMLInputElement>('input[name="current-password"]')?.value).toBe(
      'wrong-password',
    )
    expect(mocks.success).not.toHaveBeenCalled()
  })
})
