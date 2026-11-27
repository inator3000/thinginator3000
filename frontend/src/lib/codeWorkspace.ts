import { computed, reactive } from 'vue'
import { workspaceStore } from '../api/client'

// Include workspace, for the QR codes made in the open workspace (a Thing's
// QR / label dialog, the label page and its Niimbot printer settings): whether
// a code's link names the workspace (it then opens there for a member of it)
// or not (it opens in whichever workspace the scanner is in: a smaller code,
// coarser squares, easier on a small label). Off by default; the choice is
// kept for each workspace on this device and shared by every place showing
// the switch, so turning it in one changes the codes in all.
const KEY = 'thinginator.codes.include-workspace.'
const chosen = reactive(new Map<string, boolean>())

export function useCodeWorkspace() {
  const workspaceId = workspaceStore.activeWorkspaceId
  const key = `${KEY}${workspaceId ?? ''}`
  // Read again on each use: what this device keeps is the truth.
  chosen.set(key, read(key) === '1')
  const include = computed({
    get: () => chosen.get(key) ?? false,
    set: (value: boolean) => {
      chosen.set(key, value)
      try {
        localStorage.setItem(key, value ? '1' : '0')
      } catch {
        // Kept for this visit only.
      }
    },
  })
  /** The workspace a code's link names: the open one, or null with Include workspace off. */
  const codeWorkspace = computed(() => (include.value ? workspaceId : null))
  return { include, codeWorkspace }
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
