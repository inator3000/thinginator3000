import { onBeforeUnmount, onMounted, ref } from 'vue'
import { scannerSoundOn } from '../../../lib/scannerSound'

// What a Thing joining Scan several's selection feels like: a short buzz
// (where the device vibrates: a phone, not a computer), a short beep (an
// oscillator, no sound file; unless Scanner sound is off) and its row lit for
// about a second. A Thing that is in already plays a lower tone, buzzes
// twice and lights its row. The same Thing again within 2 s of its last
// signal (a code that wobbled out of the camera's view and back, or typed
// twice) stays quiet: the page still says what came of it.

/** How long a Thing scanned is not signalled again. */
const REPEAT_MS = 2000
/** How long its row stays lit. */
const LIT_MS = 1000

export type Heard = 'added' | 'already'

const TONES: Record<Heard, { hz: number; seconds: number }> = {
  added: { hz: 1320, seconds: 0.09 },
  already: { hz: 440, seconds: 0.14 },
}
const BUZZES: Record<Heard, number | number[]> = { added: 40, already: [25, 60, 25] }

type AudioContextClass = typeof AudioContext
let audio: AudioContext | null = null

function context(): AudioContext | null {
  const Kind =
    globalThis.AudioContext ??
    (globalThis as unknown as { webkitAudioContext?: AudioContextClass }).webkitAudioContext
  if (!Kind) return null
  if (audio instanceof Kind) return audio
  try {
    audio = new Kind()
  } catch {
    return null
  }
  return audio
}

/** A browser lets a page play sound only once a person has acted on it, and
 * Safari only from inside that act: a tap, a click or a key on the Scan page
 * readies it, so the first scan's beep is heard. A finger's tap counts as it
 * lifts (pointerup, touchend), a mouse's as it presses. */
function ready() {
  if (!scannerSoundOn()) return
  const now = context()
  if (now?.state === 'suspended') void now.resume().catch(() => {})
}

function beep(heard: Heard) {
  if (!scannerSoundOn()) return
  const now = context()
  if (!now) return
  // Not readied by a tap yet: a tone queued now would play late, at the next one.
  if (now.state !== 'running') {
    void now.resume().catch(() => {})
    return
  }
  try {
    const { hz, seconds } = TONES[heard]
    const at = now.currentTime
    const tone = now.createOscillator()
    const volume = now.createGain()
    tone.type = 'sine'
    tone.frequency.setValueAtTime(hz, at)
    // In and out quickly, so it neither clicks nor drones.
    volume.gain.setValueAtTime(0.0001, at)
    volume.gain.exponentialRampToValueAtTime(0.2, at + 0.01)
    volume.gain.exponentialRampToValueAtTime(0.0001, at + seconds)
    tone.connect(volume).connect(now.destination)
    tone.start(at)
    tone.stop(at + seconds + 0.02)
  } catch {
    // No sound this time; the buzz and the row still tell it.
  }
}

function buzz(heard: Heard) {
  try {
    navigator.vibrate?.(BUZZES[heard])
  } catch {
    // A browser that refuses (no recent tap, say): the beep and the row tell it.
  }
}

/** The acts that let a page start its sound (the HTML spec's activation-triggering events). */
const ACTS = ['pointerdown', 'pointerup', 'touchend', 'keydown'] as const

export function useScanFeedback() {
  /** The id of the Thing whose row is lit, while it is. */
  const lit = ref<string | null>(null)
  let unlight: ReturnType<typeof setTimeout> | undefined
  const last = new Map<string, number>()

  /** A Thing joined the selection (`added`) or was in it (`already`). */
  function heard(thingId: string, what: Heard) {
    const now = Date.now()
    const before = last.get(thingId)
    if (before !== undefined && now - before < REPEAT_MS) return
    last.set(thingId, now)
    buzz(what)
    beep(what)
    lit.value = thingId
    clearTimeout(unlight)
    unlight = setTimeout(() => {
      lit.value = null
    }, LIT_MS)
  }

  onMounted(() => {
    for (const kind of ACTS)
      document.addEventListener(kind, ready, { capture: true, passive: true })
  })
  onBeforeUnmount(() => {
    for (const kind of ACTS) document.removeEventListener(kind, ready, { capture: true })
    clearTimeout(unlight)
  })

  return { lit, heard }
}
