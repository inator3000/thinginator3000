// The class pages' leave question as the app's frame shows it: AppScaffold's
// ConfirmHost draws it as the kit's ConfirmDialog. A test mounts a ConfirmHost
// beside the page and answers the dialog the way a user would.
import { vi } from 'vitest'
import { LEAVE_PROMPT } from '../../src/lib/classes'

const observers: MutationObserver[] = []
// A dialog already answered stays open through its leave transition.
const handled = new WeakSet<Element>()

/**
 * Answers every leave question from now on with `leave` (Leave or Keep
 * editing), replacing an earlier answer, and returns the titles asked since.
 * The browser's confirm() fails the test: under the v2 shell it would be the
 * wrong dialog.
 */
export function answerLeave(leave: boolean) {
  stopAnswering()
  vi.stubGlobal('confirm', () => {
    throw new Error('asked with the browser confirm(), not the kit dialog')
  })
  const asked: string[] = []
  const label = leave ? LEAVE_PROMPT.confirmLabel : LEAVE_PROMPT.cancelLabel
  const answer = () => {
    for (const dialog of document.querySelectorAll('dialog.ik-confirm[open]')) {
      if (handled.has(dialog)) continue
      handled.add(dialog)
      asked.push(dialog.querySelector('.ik-confirm__title')?.textContent?.trim() ?? '')
      const button = [...dialog.querySelectorAll('button')].find(
        (node) => node.textContent?.trim() === label,
      )
      button?.click()
    }
  }
  const observer = new MutationObserver(answer)
  observer.observe(document.body, { subtree: true, childList: true, attributes: true })
  observers.push(observer)
  return () => [...asked]
}

/** Stops the answering; call after each test. */
export function stopAnswering() {
  for (const observer of observers.splice(0)) observer.disconnect()
}
