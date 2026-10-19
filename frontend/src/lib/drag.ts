// A drag that starts inside the page — an image nudged with the mouse, say —
// can carry that image as a file too (Chrome does), so a drop zone that only
// looked for files took a photo of the page for a new upload (Misaka 17830).
// Drop zones take files dragged in from outside the page only.

let inPage = false
let tracking = false

/** Starts noting drags that begin in the page; call it in every drop zone's setup. */
export function trackInPageDrags() {
  if (tracking || typeof document === 'undefined') return
  tracking = true
  document.addEventListener('dragstart', () => (inPage = true), true)
  document.addEventListener('dragend', () => (inPage = false), true)
  // A drag whose source left the page ends with no dragend reaching us; the
  // next press of the pointer is a new gesture either way.
  document.addEventListener('pointerdown', () => (inPage = false), true)
}

/** Whether this drag brings files from outside the page. */
export function isOutsideFileDrag(event: DragEvent) {
  return !inPage && !!event.dataTransfer?.types.includes('Files')
}
