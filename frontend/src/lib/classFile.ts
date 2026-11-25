// Classes → Export and Import as a file (`kind: classes`, `version: 1`):
// written and read as YAML or JSON by the kit's data-format (loaded with the
// action, never with the page), sent to the server as JSON.
import { isApiError } from '@inator/ui-kit/api'
import type { ClassFile } from '../api/contracts'
import type { loadDataFormat } from './dataFormat'

export type ClassFileFormat = 'yaml' | 'json'
type DataFormat = Awaited<ReturnType<typeof loadDataFormat>>

const CLASS_FILE_KIND = 'classes'
const CLASS_FILE_VERSION = 1
export const CLASS_FILE_MIME: Record<ClassFileFormat, string> = {
  yaml: 'application/yaml',
  json: 'application/json',
}
export const CLASS_FILE_ACCEPT =
  '.yaml,.yml,.json,application/yaml,application/x-yaml,text/yaml,text/x-yaml,application/json,text/plain'

/** `<name>.classes.yaml`: one class's key, or `classes` for several. */
export function classFileName(file: Pick<ClassFile, 'classes'>, format: ClassFileFormat): string {
  const [only] = file.classes
  const stem = file.classes.length === 1 && only ? only.key : 'classes'
  return `${stem}.classes.${format}`
}

export function writeClassFile(
  codec: Pick<DataFormat, 'stringifyData'>,
  file: ClassFile,
  format: ClassFileFormat,
): string {
  return codec.stringifyData(file, format)
}

export type ClassFileRead = { value: unknown } | { problem: string; line?: number }

/**
 * The text as a classes file, or what is wrong with it before the server is
 * asked: text that does not read, or a file of another kind or version
 * (named, as the server would; the server checks the rest).
 */
export function readClassFile(
  codec: Pick<DataFormat, 'parseData'>,
  text: string,
  format: ClassFileFormat,
): ClassFileRead {
  const parsed = codec.parseData(text, format)
  if (!('value' in parsed)) return { problem: parsed.problem, line: parsed.line }
  const value = parsed.value
  if (!value || typeof value !== 'object' || Array.isArray(value))
    return { problem: 'A classes file is a mapping with kind, version and classes' }
  const { kind, version } = value as { kind?: unknown; version?: unknown }
  if (kind !== CLASS_FILE_KIND)
    return {
      problem:
        kind === undefined
          ? 'This is not a classes file: it has no “kind: classes”'
          : `This is not a classes file: its kind is “${String(kind)}”`,
    }
  if (version !== CLASS_FILE_VERSION)
    return {
      problem:
        version === undefined
          ? `The file has no version: version ${CLASS_FILE_VERSION} is the one this Thinginator reads`
          : `The file is version ${String(version)} of the classes format; this Thinginator reads version ${CLASS_FILE_VERSION} only`,
    }
  return { value }
}

type Locate = Pick<DataFormat, 'locateKey' | 'lineAt'>

/**
 * A refusal of the file as the person can act on it: the server's words,
 * and the line in the text where a 422 points (`loc` inside `file`).
 */
export function importProblem(
  error: unknown,
  text: string,
  codec: Locate | null,
  fallback: string,
): { message: string; line?: number } {
  if (!isApiError(error)) return { message: fallback }
  const detail = (error.body as { detail?: unknown } | null | undefined)?.detail
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    const loc = Array.isArray(first.loc) ? first.loc : []
    const at = loc.indexOf('file')
    const path = at >= 0 ? (loc.slice(at + 1) as (string | number)[]) : []
    // pydantic names a union's branch or a validator in the path: no key of the file.
    const keys = path.filter((part) => typeof part === 'number' || !/[[(]/.test(part))
    const message = (first.msg ?? fallback).replace(/^Value error, /, '')
    const offset = codec && keys.length ? codec.locateKey(text, keys) : null
    return offset === null || !codec
      ? { message: capital(message) }
      : { message: capital(message), line: codec.lineAt(text, offset) }
  }
  if (detail && typeof detail === 'object' && 'message' in detail)
    return { message: String((detail as { message: unknown }).message) }
  return { message: error.message || fallback }
}

function capital(text: string): string {
  return text ? text[0]!.toUpperCase() + text.slice(1) : text
}
