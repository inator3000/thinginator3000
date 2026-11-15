// A save the server refused, said in words the user can act on. Showing it
// where the user is looking is the kit's `InlineNotice reveal` (1.68.0); the
// role refusal's words stay app-local until the kit has them: ui-kit#252
// (https://gitea.misaka.ai/inator3000/ui-kit/issues/252), then this file goes.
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
