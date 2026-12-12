// A save the server refused, said in words the user can act on. Showing it
// where the user is looking is the kit's `InlineNotice reveal` (1.68.0); the
// kit reads a workspace role's refusal (1.70.0) in words that name no role,
// since backend-kit sends the same code to an editor at an owner-only route.
// Here the only such refusal is a viewer's change (owner-only actions answer
// `workspace.owner_required`), so a viewer is told that.
import { requestFailureMessage } from '@inator3000/ui-kit/api'

/** What a viewer of the workspace is told when a change is refused for their role. */
export const READ_ONLY_TEXT = 'You can view this workspace but not edit it.'

/** Why a change failed: a viewer's refusal in plain words, else the kit's message. */
export function saveFailureMessage(error: unknown, fallback: string): string {
  return requestFailureMessage(error, fallback, { roleRefusal: READ_ONLY_TEXT })
}
