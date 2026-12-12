// The kit's data-format (YAML and JSON text, on js-yaml), loaded where a
// dashboard is edited, exported or imported as text, never with the page.
type DataFormatModule = typeof import('@inator3000/ui-kit/data-format')

let loading: Promise<DataFormatModule> | null = null

/** The module, loaded once; a failed load is tried again next time. */
export function loadDataFormat(): Promise<DataFormatModule> {
  loading ??= import('@inator3000/ui-kit/data-format').catch((error: unknown) => {
    loading = null
    throw error
  })
  return loading
}
