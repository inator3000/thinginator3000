// The user's role in the active workspace, as the session bootstrap gives it:
// a page offers changes to an owner or an editor, and none to a viewer.
import { afterEach, beforeEach } from 'vitest'
import { workspaceStore } from '../../src/api/client'

export type Role = 'owner' | 'editor' | 'viewer'

export function asRole(role: Role) {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

/** Every test of the file in the workspace as `role` (one may switch with `asRole`). */
export function inWorkspaceAs(role: Role = 'owner') {
  beforeEach(() => asRole(role))
  afterEach(() => workspaceStore.clear())
}
