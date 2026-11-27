import { ref } from 'vue'
import { loadLabelFonts } from './label'

// Whether the labels' fonts are loaded, for labels drawn on the page: their
// words are measured again once they are (a fallback font's are not theirs).
// Loaded once a visit, when the first label is drawn.

const ready = ref(false)
let started = false

export function useLabelFonts() {
  if (!started) {
    started = true
    void loadLabelFonts().finally(() => {
      ready.value = true
    })
  }
  return ready
}
