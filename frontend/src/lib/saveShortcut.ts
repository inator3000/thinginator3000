// Ctrl+S (⌘S on a Mac) presses Save where a form has one, in place of the
// browser's "Save page": a Thing being edited, a dashboard card, a class.
// The form the focus is in decides: a dialog's Save inside that dialog, a
// page's Save while no dialog has the focus. With nothing to save there (no
// change yet, or a Save running) the key does nothing, not even "Save page";
// where no form has a Save, the browser's own Save page stays.
import { computed, onBeforeUnmount, onMounted } from 'vue'

export type SaveShortcut = {
  /** Whether the form and its Save are on screen (a dialog open, in edit mode). */
  active: () => boolean
  /** Whether Save would save anything now: a change made. */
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
  // No Save where the focus is: the key stays the browser's.
  if (!form) return
  event.preventDefault()
  if (event.repeat || !form.ready()) return
  const button = element(form)
  if (button instanceof HTMLButtonElement && button.disabled) return
  void form.save()
}

/**
 * Lets Ctrl+S / ⌘S press this form's Save while it is shown. Returns the
 * attributes for that Save button: its tooltip names the shortcut
 * ("Save (Ctrl+S)"), `aria-keyshortcuts` tells assistive technology.
 */
export function useSaveShortcut(form: SaveShortcut, label: () => string = () => 'Save') {
  onMounted(() => {
    if (!forms.length) window.addEventListener('keydown', onKeydown)
    forms.push(form)
  })
  onBeforeUnmount(() => {
    const at = forms.indexOf(form)
    if (at >= 0) forms.splice(at, 1)
    if (!forms.length) window.removeEventListener('keydown', onKeydown)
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
