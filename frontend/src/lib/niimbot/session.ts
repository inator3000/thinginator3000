import { reactive, readonly } from 'vue'
import {
  type Bitmap,
  type ConnectedPrinter,
  D11_H,
  forPrintDirection,
  NO_OFFSET,
  NO_PRINTER,
  offsetLabel,
  type PrintOffset,
  type PrinterGeometry,
} from './label'

// The Niimbot label printer this browser tab talks to over Web Bluetooth
// (niimbluelib, loaded the first time it is wanted: nothing of it in the
// app's own bundle). Connected once, on a click (the browser's picker), it
// stays connected while the tab is open; a print sends every label of the
// batch in one print task, with its progress and a Cancel.

type Lib = typeof import('@mmote/niimbluelib')
type Client = InstanceType<Lib['NiimbotBluetoothClient']>

let libLoad: Promise<Lib> | null = null
function loadLib(): Promise<Lib> {
  libLoad ??= import('@mmote/niimbluelib').catch((error) => {
    libLoad = null
    throw error
  })
  return libLoad
}

export interface NiimbotPrinter extends PrinterGeometry {
  direction: 'left' | 'top'
  densityMin: number
  densityMax: number
}
const D11_H_PRINTER: NiimbotPrinter = { ...D11_H, direction: 'left', densityMin: 1, densityMax: 5 }

const state = reactive({
  connection: 'disconnected' as 'disconnected' | 'connecting' | 'connected',
  /** The name the printer advertises (`D11_H-G613…`), else its model. */
  deviceName: '',
  model: '',
  battery: null as number | null,
  /** What the printer says of its roll and cover, where its model says it (null: not said). */
  paperInserted: null as boolean | null,
  lidClosed: null as boolean | null,
  /** The labels left on the roll and its whole count, from the roll's RFID tag. */
  labelsLeft: null as number | null,
  labelsTotal: null as number | null,
  printer: D11_H_PRINTER as NiimbotPrinter,
  printing: false,
})
export const niimbot = readonly(state)

let client: Client | null = null

/**
 * The printer connected, its own geometry by the name the print card shows
 * (its model, else the name it advertises); null with none connected. A
 * model the app does not know is printed for as a D11_H, and says so.
 */
export function connectedPrinter(): ConnectedPrinter | null {
  if (state.connection !== 'connected') return null
  return {
    name: state.model || state.deviceName,
    dpi: state.printer.dpi,
    printheadPixels: state.printer.printheadPixels,
    ...(state.model ? {} : { unknownModel: true }),
  }
}

/**
 * What labels are drawn for, previews as prints: the printer connected (what
 * it prints is what is shown); with none, the whole label ({@link NO_PRINTER}).
 */
export function drawingPrinter(): PrinterGeometry {
  return state.connection === 'connected' ? state.printer : NO_PRINTER
}

/** Whether this browser has Web Bluetooth: Chrome or Edge, on a desktop or Android. */
export function bluetoothSupported(): boolean {
  return typeof navigator !== 'undefined' && !!(navigator as { bluetooth?: unknown }).bluetooth
}

function forget() {
  client = null
  state.connection = 'disconnected'
  state.deviceName = ''
  state.model = ''
  state.battery = null
  state.paperInserted = null
  state.lidClosed = null
  state.labelsLeft = null
  state.labelsTotal = null
  state.printing = false
}

type Heartbeat = { batteryPercents?: number; paperInserted?: boolean; lidClosed?: boolean }
function heard(data: Heartbeat | undefined) {
  if (!data) return
  state.battery = battery(data.batteryPercents) ?? state.battery
  if (typeof data.paperInserted === 'boolean') state.paperInserted = data.paperInserted
  if (typeof data.lidClosed === 'boolean') state.lidClosed = data.lidClosed
}
type Rfid = { labelRfidInfo?: { tagPresent?: boolean; allPaper?: number; usedPaper?: number } }
function rollRead(info: Rfid | undefined) {
  const tag = info?.labelRfidInfo
  const total = tag?.allPaper
  if (!tag?.tagPresent || typeof total !== 'number' || total <= 0) {
    state.labelsLeft = null
    state.labelsTotal = null
    return
  }
  state.labelsTotal = total
  state.labelsLeft = Math.max(0, total - Math.max(0, tag.usedPaper ?? 0))
}

function battery(value: number | undefined) {
  return typeof value === 'number' && value > 0 ? Math.min(100, value) : null
}

/**
 * Loads the library ahead (as the dialog opens), so that Connect reaches the
 * browser's picker while the click still counts as the user's.
 */
export function preloadNiimbot() {
  void loadLib().catch(() => undefined)
}

/** Asks for a printer (the browser's picker) and connects to it. */
export async function connectNiimbot(): Promise<void> {
  if (state.connection !== 'disconnected') return
  state.connection = 'connecting'
  try {
    const lib = await loadLib()
    const next = new lib.NiimbotBluetoothClient()
    next.on('disconnect', () => {
      if (client === next) forget()
    })
    next.on('heartbeat', (event) => {
      if (client === next) heard(event.data)
    })
    next.on('rfidinfofetched', (event) => {
      if (client === next) rollRead(event.info)
    })
    const info = await next.connect()
    client = next
    const meta = next.getModelMetadata()
    state.model = meta?.model ?? ''
    state.deviceName = info.deviceName || meta?.model || 'Niimbot'
    state.battery = battery(next.getPrinterInfo().batteryPercents)
    heard(next.getHeartbeatData?.())
    rollRead(next.getRfidInfo?.())
    state.printer = meta
      ? {
          dpi: meta.dpi,
          printheadPixels: meta.printheadPixels,
          direction: meta.printDirection,
          densityMin: meta.densityMin ?? 1,
          densityMax: meta.densityMax ?? 5,
        }
      : D11_H_PRINTER
    state.connection = 'connected'
  } catch (error) {
    forget()
    throw error
  }
}

export async function disconnectNiimbot(): Promise<void> {
  const was = client
  forget()
  await was?.disconnect().catch(() => undefined)
}

export interface PrintProgress {
  /** Sending the labels to the printer, then the printer printing them. */
  phase: 'sending' | 'printing'
  done: number
  total: number
}

export interface PrintRequest {
  /** Each label's dots as it reads ({@link renderLabel}). */
  labels: readonly Bitmap[]
  copies: number
  density: number
  /** Each label moved on its label by this many dots ({@link offsetLabel}); none if not said. */
  offset?: PrintOffset
}

/**
 * A print that failed part way: `printed` of its labels (each with all its
 * copies) came out first, the rest did not; `cause` is what the printer or
 * the connection said.
 */
export class NiimbotPrintError extends Error {
  override readonly cause: unknown
  readonly printed: number
  constructor(cause: unknown, printed: number) {
    super(cause instanceof Error ? cause.message : String(cause))
    this.name = 'NiimbotPrintError'
    this.cause = cause
    this.printed = printed
  }
}

/**
 * Prints the labels, `copies` of each, in one print task. Resolves `done`, or
 * `cancelled` once `signal` aborts (the labels already sent may still come
 * out). A failure part way rejects with a {@link NiimbotPrintError} saying how
 * many of the labels printed before it.
 */
export async function printOnNiimbot(
  request: PrintRequest,
  {
    onProgress,
    signal,
  }: { onProgress?: (progress: PrintProgress) => void; signal?: AbortSignal } = {},
): Promise<'done' | 'cancelled'> {
  const printer = client
  if (!printer || state.connection !== 'connected') throw new Error('Connect the printer first')
  if (state.printing) throw new Error('The printer is still printing')
  const lib = await loadLib()
  const copies = Math.max(1, Math.round(request.copies))
  const total = request.labels.length * copies
  const task = printer.protocol.newPrintTask(printer.getPrintTaskType() ?? 'D110M_V4', {
    totalPages: total,
    density: Math.min(
      state.printer.densityMax,
      Math.max(state.printer.densityMin, request.density),
    ),
    labelType: lib.LabelType.WithGaps,
    statusPollIntervalMs: 250,
    statusTimeoutMs: 10_000,
  })
  // The pages the printer says it printed (its status, polled once every
  // label is sent): a label printed once its last copy is out. Nothing is
  // said while the labels are being sent, so a failure then printed none.
  let pagesOut = 0
  const printed = () => Math.floor(pagesOut / copies)
  const progress = (event: { page: number; pagesTotal: number }) => {
    pagesOut = Math.max(pagesOut, Math.min(event.page, total))
    onProgress?.({ phase: 'printing', done: Math.min(event.page, total), total })
  }
  const aborted = new Promise<'cancelled'>((resolve) => {
    if (signal?.aborted) resolve('cancelled')
    signal?.addEventListener('abort', () => resolve('cancelled'), { once: true })
  })
  state.printing = true
  printer.on('printprogress', progress)
  try {
    await task.printInit()
    for (let at = 0; at < request.labels.length; at++) {
      if (signal?.aborted) return 'cancelled'
      onProgress?.({ phase: 'sending', done: at * copies, total })
      // Moved as the label reads, then turned: the offset means the same whichever way the printer takes it.
      const moved = offsetLabel(request.labels[at]!, request.offset ?? NO_OFFSET)
      const dots = forPrintDirection(moved, state.printer.direction)
      const image = lib.ImageEncoder.encode(dotSource(dots), lib.PageColorType.SingleColor, 'top')
      await task.printPage(image, copies)
      await task.waitForPageFinished()
    }
    onProgress?.({ phase: 'printing', done: pagesOut, total })
    const finished = await Promise.race([
      task.waitForFinished().then(() => 'done' as const),
      aborted,
    ])
    if (finished === 'done') onProgress?.({ phase: 'printing', done: total, total })
    return finished
  } catch (error) {
    throw new NiimbotPrintError(error, Math.min(request.labels.length, printed()))
  } finally {
    printer.off('printprogress', progress)
    await task.printEnd().catch(() => undefined)
    state.printing = false
  }
}

/** A bitmap as the encoder reads it: black or white, white past its edges. */
function dotSource(bitmap: Bitmap) {
  return {
    width: bitmap.width,
    height: bitmap.height,
    getPixelColor(x: number, y: number) {
      if (x < 0 || y < 0 || x >= bitmap.width || y >= bitmap.height) return 0xffffff
      return bitmap.data[y * bitmap.width + x] ? 0x000000 : 0xffffff
    },
  }
}

// The printer's error codes (niimbluelib's PrinterErrorCode), as what to do.
const PRINTER_ERRORS: Record<number, string> = {
  1: 'The printer’s cover is open. Close it and try again.',
  2: 'The printer is out of labels. Put in a new roll.',
  3: 'The printer’s battery is low. Charge it and try again.',
  4: 'The printer reports a battery fault.',
  5: 'Printing was stopped on the printer.',
  6: 'The printer did not accept the label. Check the label size.',
  7: 'The printer is too hot. Let it cool down for a few minutes.',
  8: 'The printer is out of labels. Put in a new roll.',
  9: 'The printer is busy. Close the NIIMBOT app (or whatever else is printing) and try again.',
  10: 'The printer cannot find its printhead.',
  11: 'The printer is too cold to print.',
  12: 'The printer’s printhead is loose.',
  16: 'The printer does not recognize these labels. Check the roll.',
  22: 'The connection to the printer broke off. Move closer and try again.',
  23: 'The printer disconnected. Connect it again.',
  24: 'The printer did not accept the label. Check the label size.',
  28: 'The printer cannot find the labels. Check the roll is seated.',
  32: 'The printer does not recognize these labels. Check the roll.',
  50: 'The printer did not accept the label. Check the label size.',
  52: 'The printer stopped receiving the label. Move closer and try again.',
}

/**
 * What went wrong, in words for a toast; null when there is nothing to say
 * (the picker closed without a printer chosen).
 */
export function niimbotErrorMessage(error: unknown): string | null {
  if (error instanceof NiimbotPrintError) return niimbotErrorMessage(error.cause)
  const name = error instanceof Error ? error.name : ''
  const message = error instanceof Error ? error.message : String(error)
  const reason = (error as { reasonId?: unknown } | null)?.reasonId
  if (typeof reason === 'number') {
    if (reason === 0) return 'The printer does not support this.'
    return PRINTER_ERRORS[reason] ?? `The printer reported error ${reason}.`
  }
  if (name === 'NotFoundError' && /cancel/i.test(message)) return null
  if (name === 'NotFoundError') return 'No printer found. Switch it on and keep it close by.'
  if (name === 'SecurityError' || name === 'NotAllowedError') {
    return 'The browser did not allow Bluetooth. The page needs https and Bluetooth permission.'
  }
  if (/adapter|not available|not enabled|NotSupportedError/i.test(`${name} ${message}`)) {
    return 'Bluetooth is off or missing on this device.'
  }
  if (
    /timeout|GATT|NetworkError|negotiate|printer info|characteristic/i.test(`${name} ${message}`)
  ) {
    return 'The printer does not answer. Switch it on, close the NIIMBOT app (it holds the connection), and try again.'
  }
  if (
    /Failed to fetch dynamically imported module|Importing a module script failed/i.test(message)
  ) {
    return 'The printer support could not load. Check the connection and try again.'
  }
  return `Printing failed: ${message}`
}
