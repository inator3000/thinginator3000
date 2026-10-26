// Files dragged onto a card from the desktop — never one of the page's own
// photos nudged with the mouse.
import { ref } from 'vue'
import { isOutsideFileDrag, trackInPageDrags } from '@inator/ui-kit'

export function useFileDrop(blocked: () => boolean, onFiles: (files: File[]) => void) {
  trackInPageDrags()
  const dragging = ref(false)
  function onDragOver(event: DragEvent) {
    if (!event.dataTransfer || !isOutsideFileDrag(event) || blocked()) return
    event.preventDefault()
    event.dataTransfer.dropEffect = 'copy'
    dragging.value = true
  }
  function onDragLeave(event: DragEvent) {
    const card = event.currentTarget as HTMLElement | null
    if (!card?.contains(event.relatedTarget as Node | null)) dragging.value = false
  }
  function onDrop(event: DragEvent) {
    dragging.value = false
    if (!isOutsideFileDrag(event)) return
    const files = [...(event.dataTransfer?.files ?? [])]
    if (!files.length || blocked()) return
    event.preventDefault()
    onFiles(files)
  }
  return { dragging, onDragOver, onDragLeave, onDrop }
}
