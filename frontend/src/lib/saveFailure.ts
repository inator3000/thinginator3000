// A save the server refused: said in words the user can act on, and shown
// where they are looking rather than somewhere below the fold.
// App-local until the kit has both: ui-kit#252
// (https://gitea.misaka.ai/inator3000/ui-kit/issues/252); then this file goes.
import { nextTick } from 'vue'
import { ApiError, requestFailureMessage } from '@inator/ui-kit/api'

/** What a viewer of the workspace is told when a change is refused for their role. */
export const READ_ONLY_TEXT = 'You can view this workspace but not edit it.'

/** The server's answer to a change the user's workspace role does not allow. */
function isReadOnlyFailure(error: unknown): boolean {
  if (!(error instanceof ApiError) || error.status !== 403) return false
  const detail = (error.body as { detail?: unknown } | null)?.detail
  return (
    typeof detail === 'object' &&
    detail !== null &&
    (detail as { code?: unknown }).code === 'workspace_read_only'
  )
}

/** Why a change failed: the role's refusal in plain words, else the kit's message. */
export function saveFailureMessage(error: unknown, fallback: string): string {
  return isReadOnlyFailure(error) ? READ_ONLY_TEXT : requestFailureMessage(error, fallback)
}

/** A failure notice just rendered: brought into view and focused, so a screen
 * reader reads it and the user sees what happened to the Save they pressed. */
export async function revealNotice(element: () => HTMLElement | null | undefined) {
  // It renders on the next tick of the failure that asked for it.
  await nextTick()
  const notice = element()
  if (!notice) return
  notice.scrollIntoView({ block: 'center', behavior: 'smooth' })
  notice.focus({ preventScroll: true })
}
