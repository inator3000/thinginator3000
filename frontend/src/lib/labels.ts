// The label stock the label page prints on: a label maker's roll, a label
// to a page of its own size, or an A4 sheet of labels in rows and columns,
// each as the maker measures it (in millimetres). Named what tells them
// apart first: the picker shows a name's start on a phone.

interface LabelSheet {
  cols: number
  rows: number
  /** The sheet's margins to the first label, and the gaps between labels. */
  top: number
  left: number
  gapX: number
  gapY: number
  /** Plain paper cut by hand: thin grey lines printed along every cut. */
  cutGuides?: boolean
}

export interface LabelFormat {
  id: string
  name: string
  /** One label's size. */
  width: number
  height: number
  /** Labels on an A4 sheet; a roll's label is its own page. */
  sheet?: LabelSheet
}

const A4 = { width: 210, height: 297 }

/** Plain A4 paper or a sticker sheet that is cut by hand, the labels at a size typed in. */
export const CUT_FORMAT = 'a4-cut'
/** The sizes a hand-cut label may take, in mm: A4 inside its {@link CUT_MARGIN}, at most. */
export const CUT_LIMITS = { width: { min: 15, max: 190 }, height: { min: 10, max: 280 } } as const
export const CUT_DEFAULT = { width: 50, height: 25 } as const
/** The blank round a hand-cut sheet's labels, at least, in mm (a printer prints few to the edge). */
export const CUT_MARGIN = 8

const within = (value: number, limits: { min: number; max: number }, fallback: number) =>
  Number.isFinite(value) ? Math.min(limits.max, Math.max(limits.min, value)) : fallback

/**
 * The hand-cut stock for labels of `width` × `height` mm: as many as fit on
 * A4 inside its margin, edge to edge (a cut between two labels makes both),
 * the block in the page's middle.
 */
export function cutFormat(width: number, height: number): LabelFormat {
  const w = within(width, CUT_LIMITS.width, CUT_DEFAULT.width)
  const h = within(height, CUT_LIMITS.height, CUT_DEFAULT.height)
  const cols = Math.max(1, Math.floor((A4.width - 2 * CUT_MARGIN + 1e-9) / w))
  const rows = Math.max(1, Math.floor((A4.height - 2 * CUT_MARGIN + 1e-9) / h))
  return {
    id: CUT_FORMAT,
    name: 'A4 sheet, cut yourself · any size',
    width: w,
    height: h,
    sheet: {
      cols,
      rows,
      top: (A4.height - rows * h) / 2,
      left: (A4.width - cols * w) / 2,
      gapX: 0,
      gapY: 0,
      cutGuides: true,
    },
  }
}

export const LABEL_FORMATS: readonly LabelFormat[] = [
  { id: '62x29', name: 'Label maker 62 × 29 mm · Brother DK-11209', width: 62, height: 29 },
  { id: '29x90', name: 'Label maker 29 × 90 mm · Brother DK-11201', width: 90, height: 29 },
  { id: '50x25', name: 'Label maker 50 × 25 mm', width: 50, height: 25 },
  {
    id: 'a4-3x8',
    name: 'A4 3 × 8 · Avery L7159 · 63.5 × 33.9 mm',
    width: 63.5,
    height: 33.9,
    sheet: { cols: 3, rows: 8, top: 12.9, left: 7.25, gapX: 2.5, gapY: 0 },
  },
  {
    id: 'a4-4x10',
    name: 'A4 4 × 10 · Avery L7654 · 45.7 × 25.4 mm',
    width: 45.7,
    height: 25.4,
    sheet: { cols: 4, rows: 10, top: 21.5, left: 9.85, gapX: 2.5, gapY: 0 },
  },
  cutFormat(CUT_DEFAULT.width, CUT_DEFAULT.height),
]

export const DEFAULT_FORMAT = 'a4-3x8'
export const SINGLE_FORMAT = '62x29'

export function labelFormat(id: string | null | undefined): LabelFormat {
  return (
    LABEL_FORMATS.find((one) => one.id === id) ??
    LABEL_FORMATS.find((one) => one.id === DEFAULT_FORMAT)!
  )
}

/** The page a format prints on, in millimetres: A4 for a sheet, the label itself for a roll. */
export function pageSize(format: LabelFormat) {
  return format.sheet ? A4 : { width: format.width, height: format.height }
}

/** The labels a page at a time: a sheet's worth each, or one for a roll. */
export function paginate<T>(items: readonly T[], format: LabelFormat): T[][] {
  const per = format.sheet ? format.sheet.cols * format.sheet.rows : 1
  const pages: T[][] = []
  for (let at = 0; at < items.length; at += per) pages.push(items.slice(at, at + per))
  return pages
}

/** The blank kept inside a label's edge, in millimetres, where a sheet's cut may fall a little off. */
export const LABEL_INSET = 1

/**
 * What a label's template is drawn on, in millimetres as a template measures
 * it: `along` its width and `across` its height, inside its blank edge.
 */
export function labelArea(format: LabelFormat) {
  return { along: format.width - 2 * LABEL_INSET, across: format.height - 2 * LABEL_INSET }
}
