// The kit's code field (CodeMirror) in a spec: found by its label, read and
// written through CodeMirror's own view, as typing would change it.
import { EditorView } from '@codemirror/view'
import { vi } from 'vitest'

/** The field labelled `label` within `root`, once its lazy chunk has loaded. */
export async function codeField(label: string, root: ParentNode = document): Promise<EditorView> {
  return vi.waitFor(() => {
    const content = root.querySelector<HTMLElement>(`[aria-label="${label}"].cm-content`)
    const view = content ? EditorView.findFromDOM(content) : null
    if (!view) throw new Error(`No code field ${label}`)
    return view
  })
}

export const codeText = (view: EditorView) => view.state.doc.toString()

/** Replace the whole text, as a paste over a select-all would. */
export function writeCode(view: EditorView, text: string) {
  view.dispatch({
    changes: { from: 0, to: view.state.doc.length, insert: text },
    userEvent: 'input.paste',
  })
}
