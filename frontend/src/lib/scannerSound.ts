// Scanner sound (the speaker switch on the Scan page): whether Scan beeps
// as a code is read. On until it is turned off; kept on this device, as a phone
// that scans and a computer may well want it differently. Read afresh each
// time, so a change shows on the next scan.

const KEY = 'thinginator.scan.sound'

export function scannerSoundOn(): boolean {
  try {
    return localStorage.getItem(KEY) !== 'off'
  } catch {
    return true
  }
}

export function setScannerSound(on: boolean) {
  try {
    if (on) localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, 'off')
  } catch {
    // Kept for this visit only: the switch shows it, the next scan does not.
  }
}
