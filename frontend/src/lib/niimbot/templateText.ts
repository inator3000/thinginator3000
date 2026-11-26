import type { loadDataFormat } from '../dataFormat'
import {
  checkTemplate,
  type LabelTemplateSpec,
  LINE_HEIGHT,
  type Location,
  MM_PER_PT,
  mm,
  type TemplateProblem,
} from './templates'

// A label template as the editor's YAML: read (the kit's data-format), checked
// as the server checks it, and each problem named by its line, for the line
// under the editor ("⚠ Line 5: x 41 mm is outside a 40 mm label").

type DataFormat = Awaited<ReturnType<typeof loadDataFormat>>

export type TemplateRead =
  | { state: 'empty' }
  | { state: 'error'; line: number | null; problem: string; more: number }
  | { state: 'ok'; definition: Record<string, unknown>; spec: LabelTemplateSpec }

/** What is at `at` in `value`, or undefined. */
function valueAt(value: unknown, at: Location): unknown {
  let here = value
  for (const step of at) {
    if (typeof here !== 'object' || here === null) return undefined
    here = (here as Record<string | number, unknown>)[step]
  }
  return here
}

/**
 * The 1-based line of `at` in `text` (whose data is `value`), or null where
 * the text does not name it. A list's item is on the line of its first key;
 * a key not written (a missing `y`) is named at the nearest one that is.
 */
export function lineOf(
  text: string,
  at: Location,
  codec: DataFormat,
  value?: unknown,
): number | null {
  for (let length = at.length; length > 0; length--) {
    let path = at.slice(0, length)
    const item = typeof path[path.length - 1] === 'number' ? valueAt(value, path) : undefined
    const first = item && typeof item === 'object' ? Object.keys(item)[0] : undefined
    if (first !== undefined) path = [...path, Array.isArray(item) ? Number(first) : first]
    const offset = codec.locateKey(text, path)
    if (offset !== null) return codec.lineAt(text, offset)
  }
  return null
}

/** The first problem, by its line, and how many more there are. */
export function firstProblem(
  text: string,
  problems: readonly TemplateProblem[],
  codec: DataFormat,
  value?: unknown,
) {
  const lined = problems.map((one) => ({
    line: lineOf(text, one.at, codec, value),
    problem: one.message,
  }))
  lined.sort((a, b) => (a.line ?? 0) - (b.line ?? 0))
  const [first] = lined
  return {
    state: 'error' as const,
    line: first?.line ?? null,
    problem: first?.problem ?? '',
    more: lined.length - 1,
  }
}

export function readTemplateText(text: string, codec: DataFormat): TemplateRead {
  const parsed = codec.parseData(text, 'yaml')
  if (!('value' in parsed)) {
    if (!parsed.problem) return { state: 'empty' }
    return {
      state: 'error',
      line: parsed.line ?? null,
      // The line is said apart: "Line 4, column 3: bad indentation" → "bad indentation".
      problem: parsed.problem.replace(/^Line \d+(, column \d+)?: /, ''),
      more: 0,
    }
  }
  const checked = checkTemplate(parsed.value)
  if (!checked.ok) return firstProblem(text, checked.problems, codec, parsed.value)
  return {
    state: 'ok',
    definition: parsed.value as Record<string, unknown>,
    spec: checked.spec,
  }
}

/**
 * The items that reach further across the tape than the printer prints
 * (`printable` mm): what is past it stays blank. Where each is, and how far.
 */
export function pastThePrinter(spec: LabelTemplateSpec, printable: number) {
  const past: { at: Location; message: string }[] = []
  spec.items.forEach((item, index) => {
    const reach =
      item.kind === 'qrcode'
        ? item.y + item.size
        : item.kind === 'text'
          ? item.y + item.lines * item.font * MM_PER_PT * LINE_HEIGHT
          : item.kind === 'line'
            ? Math.max(item.y1, item.y2)
            : item.y + item.h
    if (reach > printable + 0.05)
      past.push({
        at: spec.where[index] ?? ['items', index],
        message: `reaches ${mm(reach)} mm across; the printer prints ${mm(printable)} mm, the rest stays blank`,
      })
  })
  return past
}
