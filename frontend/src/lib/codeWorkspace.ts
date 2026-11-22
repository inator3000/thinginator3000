import { computed, ref } from 'vue'
import { workspaceStore } from '../api/client'

// Include workspace, for the QR codes made in the open workspace (a Thing's
// QR / label dialog, the label page): whether a code's link names the
// workspace (it then opens there for a member of it) or not (it opens in
// whichever workspace the scanner is in, a smaller code). On by default for
// an account in more than one workspace, where a number alone could open
// another's Thing; the choice is kept for each workspace on this device.
const KEY = 'thinginator.codes.include-workspace.'

export function useCodeWorkspace() {
  const workspaceId = workspaceStore.activeWorkspaceId
  const key = `${KEY}${workspaceId ?? ''}`
  const kept = read(key)
  const on = ref(kept === null ? workspaceStore.workspaces.length > 1 : kept === '1')
  const include = computed({
    get: () => on.value,
    set: (value: boolean) => {
      on.value = value
      try {
        localStorage.setItem(key, value ? '1' : '0')
      } catch {
        // Kept for this visit only.
      }
    },
  })
  /** The workspace a code's link names: the open one, or null with Include workspace off. */
  const codeWorkspace = computed(() => (on.value ? workspaceId : null))
  return { include, codeWorkspace }
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
