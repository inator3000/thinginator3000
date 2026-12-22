import { ref } from 'vue'
import { isNavigationFailure, NavigationFailureType, type Router } from 'vue-router'
import { workspaceStore } from '../api/client'
import type { WorkspaceContents, WorkspaceRole } from '../api/contracts'
import { sizeText } from './files'

export const ROLE_LABELS: Record<WorkspaceRole, string> = {
  owner: 'Owner',
  editor: 'Editor',
  viewer: 'Viewer',
}

/** What each role may do, for the role pickers' hints. */
export const ROLE_HINTS: Record<WorkspaceRole, string> = {
  owner: 'Everything, members and deletion too',
  editor: 'Adds and changes things, places and classes',
  viewer: 'Only looks',
}

const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as WorkspaceRole[]).map((role) => ({
  label: ROLE_LABELS[role],
  value: role,
}))

/** An invite brings an editor or a viewer; owners are made from members. */
export const INVITE_ROLE_OPTIONS = ROLE_OPTIONS.filter((option) => option.value !== 'owner')

export const INVITE_DAYS_OPTIONS = [1, 7, 30].map((days) => ({
  label: days === 1 ? '1 day' : `${days} days`,
  value: days,
}))

function count(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

/** "214 things · 9 classes · 1.3 GB of photos and documents". */
export function contentsSummary(contents: WorkspaceContents): string {
  const parts = [count(contents.things, 'thing'), count(contents.classes, 'class', 'classes')]
  if (contents.file_bytes > 0) {
    parts.push(`${sizeText(contents.file_bytes)} of photos and documents`)
  }
  return parts.join(' · ')
}

/** The link an invite's code makes: open it signed in to join. */
export function workspaceInviteLink(code: string, origin = window.location.origin): string {
  return `${origin}/join/${encodeURIComponent(code)}`
}

/**
 * The request options that keep a request in the workspace that is active
 * now, for one sent later: a toast's Undo stands while the user goes on to
 * another workspace.
 */
export function inThisWorkspace(): { workspace?: false; headers?: Record<string, string> } {
  const id = workspaceStore.activeWorkspaceId
  return id ? { workspace: false, headers: { 'X-Workspace-ID': String(id) } } : {}
}

/**
 * Work in workspace `id`, in place: the open page's leave question comes first
 * (kept edits stay in the workspace they belong to), then the app is on the
 * Dashboard (or at `to`: Settings switched from its header opens again on the
 * same page) in the new workspace. The kit's AppScaffold mounts the page and
 * Settings' screen again, so they load its data; nothing reloads, and a dialog
 * closing over it keeps its animation.
 */
export async function switchWorkspace(
  router: Router,
  setActive: (id: string) => void,
  id: string,
  to = '/',
): Promise<boolean> {
  const failure = await router.push('/')
  if (failure && !isNavigationFailure(failure, NavigationFailureType.duplicated)) return false
  setActive(id)
  if (to !== '/') await router.replace(to).catch(() => undefined)
  return true
}

/** The "New workspace" dialog, opened from the Settings switcher. */
export const newWorkspaceOpen = ref(false)
