// Files dragged onto the Thing page from the desktop, and photos pasted into it.
// While files are over the page, the Photos and Documents cards show they take
// them; a drop goes where each file fits. A drag that starts in the page (a
// photo nudged with the mouse) is no upload. Kit-worthy: the drop zone belongs
// in ui-kit next to `isOutsideFileDrag`.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { isOutsideFileDrag, PHOTO_ACCEPT, trackInPageDrags } from '@inator3000/ui-kit/v2'

export type DropTarget = 'photos' | 'documents'

// A drag over the page sends dragover all the time; once they stop, the files
// left the window or the drag was called off.
const DRAG_IDLE_MS = 300

// What Photos takes: the picker's and the server's own list.
const PHOTO_TYPES = PHOTO_ACCEPT.split(',')
const isPhoto = (file: File) => PHOTO_TYPES.includes(file.type)

/** Where dropped files go: all to Documents when dropped there; on Photos or
 * anywhere else on the page, the photos to Photos and the rest to Documents. */
export function routeDrop(
  files: readonly File[],
  target: DropTarget | null,
): { photos: File[]; documents: File[] } {
  if (target === 'documents') return { photos: [], documents: [...files] }
  return { photos: files.filter(isPhoto), documents: files.filter((file) => !isPhoto(file)) }
}

/** What the page says when files meant for Photos went to Documents. */
export function notPhotosText(files: readonly File[]): string {
  return files.length === 1
    ? `${files[0].name} is not a photo: added to Documents.`
    : `${files.length} files are not photos: added to Documents.`
}

/** Whether a dialog or drawer is open over the page: the kit's own, or a native `<dialog>`. */
function modalOpen(): boolean {
  return !!document.querySelector('[aria-modal="true"], dialog[open]')
}

/** Whether focus is where a paste goes into text. */
function typingIn(element: Element | null): boolean {
  return !!element?.closest('input, textarea, [contenteditable]:not([contenteditable="false"])')
}

/** The card under the pointer, by its `data-drop`. */
function dropTargetOf(event: Event): DropTarget | null {
  const zone = (event.target as Element | null)?.closest?.('[data-drop]')
  return (zone?.getAttribute('data-drop') as DropTarget | null | undefined) ?? null
}

/** Files dragged over the page: whether any are, the card under them, and the drop. */
export function usePageFileDrop(
  enabled: () => boolean,
  onDrop: (files: File[], target: DropTarget | null) => void,
) {
  trackInPageDrags()
  const active = ref(false)
  const hovered = ref<DropTarget | null>(null)
  let idle: ReturnType<typeof setTimeout> | undefined

  function stop() {
    active.value = false
  }

  const takes = (event: DragEvent) => enabled() && isOutsideFileDrag(event) && !modalOpen()

  function onDragOver(event: DragEvent) {
    if (!takes(event)) return stop()
    event.preventDefault()
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
    active.value = true
    hovered.value = dropTargetOf(event)
    clearTimeout(idle)
    idle = setTimeout(stop, DRAG_IDLE_MS)
  }

  function onDropEvent(event: DragEvent) {
    stop()
    if (!takes(event)) return
    event.preventDefault()
    const files = [...(event.dataTransfer?.files ?? [])]
    if (files.length) onDrop(files, dropTargetOf(event))
  }

  // Off with the page: another page keeps the browser's own drop.
  const listening = new AbortController()
  onMounted(() => {
    const { signal } = listening
    document.addEventListener('dragover', onDragOver, { signal })
    document.addEventListener('drop', onDropEvent, { signal })
    document.addEventListener('dragend', stop, { signal })
  })
  onBeforeUnmount(() => listening.abort())
  return { active, hovered }
}

/** Photos pasted on the page (Ctrl/Cmd+V), unless typing or a dialog is open. */
export function usePastedImages(enabled: () => boolean, onImages: (files: File[]) => void) {
  function onPaste(event: ClipboardEvent) {
    if (!enabled() || typingIn(document.activeElement) || modalOpen()) return
    const pasted = [...(event.clipboardData?.files ?? [])].filter(isPhoto)
    if (!pasted.length) return
    event.preventDefault()
    onImages(pasted)
  }
  const listening = new AbortController()
  onMounted(() => document.addEventListener('paste', onPaste, { signal: listening.signal }))
  onBeforeUnmount(() => listening.abort())
}
