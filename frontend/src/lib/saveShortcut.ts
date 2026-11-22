// Ctrl+S (⌘S on a Mac) presses Save where a form has one, in place of the
// browser's "Save page": a Thing being edited or added, a dashboard card, a
// class. The form the focus is in decides: a dialog's Save inside that
// dialog, a page's Save while no dialog has the focus. With nothing to save
// there (no change yet, or a Save running) the key does nothing, not even
// "Save page". In a dialog with no Save it does nothing either: a dialog is
// no page to save. Only a page with no Save keeps the browser's own.
import { computed, onBeforeUnmount, onMounted } from 'vue'

export type SaveShortcut = {
  /** Whether the form and its Save (or Add) button are on screen. */
  active: () => boolean
  /** Whether pressing the button now would do something (for an edit: a change made). */
  ready: () => boolean
  save: () => unknown
  /**
   * The form's Save button. In a dialog the key saves only while the focus is
   * in that dialog; while the button is disabled or busy it does nothing.
   */
  within: () => Element | { $el?: unknown } | null | undefined
}

const forms: SaveShortcut[] = []

const mac = () => {
  const nav = typeof navigator === 'undefined' ? undefined : navigator
  const platform =
    (nav as { userAgentData?: { platform?: string } } | undefined)?.userAgentData?.platform ??
    nav?.platform ??
    ''
  return /mac|iphone|ipad/i.test(platform)
}

/** The shortcut as the Save button's tooltip says it. */
const saveKeyLabel = () => (mac() ? '⌘S' : 'Ctrl+S')

function element(form: SaveShortcut): Element | null {
  const found = form.within()
  if (!found) return null
  if (found instanceof Element) return found
  return found.$el instanceof Element ? found.$el : null
}

function onKeydown(event: KeyboardEvent) {
  if (event.defaultPrevented || event.altKey || event.shiftKey) return
  if (event.ctrlKey === event.metaKey) return
  if (event.code !== 'KeyS' && event.key.toLowerCase() !== 's') return
  // The dialog the focus is in, the innermost; outside every dialog, the page.
  const focused = event.target instanceof Element ? event.target : document.activeElement
  const dialog = focused?.closest('dialog[open]') ?? null
  const form = [...forms].reverse().find((one) => {
    if (!one.active()) return false
    const inside = element(one)
    if (!inside) return false
    return dialog ? inside.closest('dialog[open]') === dialog : !inside.closest('dialog')
  })
  // No Save where the focus is: in a dialog the key does nothing, on a page it stays the browser's.
  if (!form) {
    if (dialog) event.preventDefault()
    return
  }
  event.preventDefault()
  if (event.repeat || !form.ready()) return
  const button = element(form)
  if (button instanceof HTMLButtonElement && button.disabled) return
  void form.save()
}

let listening = false

/**
 * Listens for the key from the app's start, so that a dialog that has no Save
 * keeps it from the browser too. Forms' `useSaveShortcut` starts it as well.
 */
export function listenForSaveShortcut() {
  if (listening || typeof window === 'undefined') return
  window.addEventListener('keydown', onKeydown)
  listening = true
}

/**
 * Lets Ctrl+S / ⌘S press this form's Save while it is shown. Returns the
 * attributes for that Save button: its tooltip names the shortcut
 * ("Save (Ctrl+S)"), `aria-keyshortcuts` tells assistive technology.
 */
export function useSaveShortcut(form: SaveShortcut, label: () => string = () => 'Save') {
  onMounted(() => {
    listenForSaveShortcut()
    forms.push(form)
  })
  onBeforeUnmount(() => {
    const at = forms.indexOf(form)
    if (at >= 0) forms.splice(at, 1)
  })
  return computed(() =>
    form.active()
      ? {
          title: `${label()} (${saveKeyLabel()})`,
          'aria-keyshortcuts': mac() ? 'Meta+S' : 'Control+S',
        }
      : {},
  )
}
