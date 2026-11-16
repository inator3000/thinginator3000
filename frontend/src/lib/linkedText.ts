import { linkParts } from './links'

// A list's description as the page shows it: plain text, its http(s)
// addresses made links. Each part is rendered as text or as an <a> by the
// template itself, never as HTML, so nothing in the text can become markup.

/** A run of the text: an address the page may open (`href`), or text as it is. */
export type TextPart = { text: string; href?: string }

const ADDRESS = /https?:\/\/[^\s<>"]+/gi
// What ends a sentence after an address is not part of it: "see https://a.b/c."
// A closing parenthesis is, while the address opens as many: ".../Mercury_(planet)".
const TRAILING = /[.,;:!?'")\]]$/

function trimmed(address: string): string {
  let out = address
  while (TRAILING.test(out)) {
    const last = out.at(-1)
    if (last === ')' && out.split('(').length > out.split(')').length - 1) break
    out = out.slice(0, -1)
  }
  return out
}

/** `text` in parts, its http(s) addresses each a part of its own with an `href`. */
export function linkedText(text: string): TextPart[] {
  const parts: TextPart[] = []
  let from = 0
  const push = (piece: string) => {
    if (!piece) return
    const last = parts.at(-1)
    if (last && !last.href) last.text += piece
    else parts.push({ text: piece })
  }
  for (const match of text.matchAll(ADDRESS)) {
    const start = match.index
    const address = trimmed(match[0])
    const link = linkParts(address)
    push(text.slice(from, start))
    if (link) parts.push({ text: address, href: link.href })
    else push(address)
    from = start + address.length
  }
  push(text.slice(from))
  return parts
}
