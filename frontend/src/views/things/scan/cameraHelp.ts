import type { CameraProblem } from '@inator/ui-kit/codes'

// What a camera problem means and what to do about it, in this browser's own
// words: where its camera permission lives. The first browser that matches
// the user agent is the one shown; the others are a disclosure away.

export interface BrowserSteps {
  id: string
  name: string
  steps: string[]
}

export const BROWSERS: BrowserSteps[] = [
  {
    id: 'ios',
    name: 'Safari on iPhone or iPad',
    steps: [
      'Tap aA (or the page icon) in the address bar.',
      'Website Settings → Camera → Allow.',
      'Come back here and tap Try again.',
    ],
  },
  {
    id: 'android',
    name: 'Chrome on Android',
    steps: [
      'Tap the settings icon left of the address.',
      'Permissions → Camera → Allow.',
      'Tap Try again.',
    ],
  },
  {
    id: 'firefox',
    name: 'Firefox',
    steps: [
      'Click the crossed-out camera in the address bar.',
      'Clear “Blocked temporarily” (×) or set Camera to Allow.',
      'Click Try again.',
    ],
  },
  {
    id: 'safari',
    name: 'Safari on a Mac',
    steps: ['Safari menu → Settings for this website…', 'Camera → Allow.', 'Click Try again.'],
  },
  {
    id: 'chrome',
    name: 'Chrome, Edge, Brave',
    steps: [
      'Click the settings icon left of the address.',
      'Turn Camera on (or Site settings → Camera → Allow).',
      'Click Try again.',
    ],
  },
]

export function thisBrowser(agent: string = navigator.userAgent): BrowserSteps {
  const id = /iPhone|iPad|iPod/.test(agent)
    ? 'ios'
    : /Android/.test(agent)
      ? 'android'
      : /Firefox\//.test(agent)
        ? 'firefox'
        : /Safari\//.test(agent) && !/Chrome\/|Chromium\//.test(agent)
          ? 'safari'
          : 'chrome'
  return BROWSERS.find((one) => one.id === id)!
}

export const PROBLEM_TITLE: Record<CameraProblem, string> = {
  denied: 'Camera access is blocked',
  none: 'No camera on this device',
  busy: 'The camera is busy',
  insecure: 'The camera needs a secure page',
  unsupported: 'This browser cannot use a camera here',
  failed: 'The camera did not start',
}

export const PROBLEM_TEXT: Record<CameraProblem, string> = {
  denied: 'This site was not allowed to use the camera. Allow it once and Scan remembers it.',
  none: 'Type the number printed under the code, or open Scan on your phone.',
  busy: 'Another app or tab is using it. Close that, then try again.',
  insecure: 'Open this page over https:// to scan.',
  unsupported: 'Type the label number below instead.',
  failed: 'Try again, or type the label number instead.',
}
