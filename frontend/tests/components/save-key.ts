// Ctrl+S (⌘S with `meta`) on an element, as the browser sends it: whether the
// page kept the browser from its own "Save page".
import { flushPromises } from '@vue/test-utils'

export async function pressSaveKey(on: Element | null | undefined, meta = false) {
  const event = new KeyboardEvent('keydown', {
    key: 's',
    code: 'KeyS',
    bubbles: true,
    cancelable: true,
    ctrlKey: !meta,
    metaKey: meta,
  })
  ;(on ?? document.body).dispatchEvent(event)
  await flushPromises()
  return event.defaultPrevented
}
