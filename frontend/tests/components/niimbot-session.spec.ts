// Printing to a Niimbot, over a fake printer in place of niimbluelib's
// Bluetooth client (the browser's Bluetooth cannot run here): connecting
// keeps the printer, its name and battery; a batch goes out as one print task
// with every label's copies, each label turned for the printer's "left"
// direction as the library's encoder packs it; Cancel stops between labels or
// while it prints, and the task is always ended; the printer's errors come
// back as words to act on.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Listener = (event: unknown) => void
interface Sent {
  kind: 'connect' | 'disconnect' | 'init' | 'page' | 'end'
  options?: Record<string, unknown>
  quantity?: number
  image?: {
    cols: number
    rows: number
    rowsData: {
      blackPixelsCount: number
      rowDataBlack?: Uint8Array
      rowNumber: number
      repeat: number
    }[]
  }
}

const fake = vi.hoisted(() => {
  const state = {
    sent: [] as Sent[],
    connectError: null as Error | null,
    initError: null as Error | null,
    finishError: null as Error | null,
    /** waitForFinished fails after the printer said this many pages were out. */
    finishErrorAfter: 0,
    /** printPage fails on this page (1-based); 0 never. */
    pageErrorOn: 0,
    pageError: null as Error | null,
    /** The roll's RFID tag and the heartbeat, as the printer reports them on connecting. */
    rfid: undefined as unknown,
    heartbeat: undefined as unknown,
    /** waitForFinished never settles: a print that goes on until cancelled. */
    hang: false,
    /** waitForFinished fails once the task is ended: its status poll timing out. */
    failAfterEnd: false,
    rejectWait: null as null | ((error: Error) => void),
    densityMax: 5,
    afterPage: null as null | (() => void),
    client: null as null | { emit: (name: string, event: unknown) => void },
  }
  class FakeTask {
    constructor(
      private client: FakeClient,
      private options: Record<string, unknown>,
    ) {}
    async printInit() {
      state.sent.push({ kind: 'init', options: this.options })
      if (state.initError) throw state.initError
    }
    async printPage(image: Sent['image'], quantity: number) {
      state.sent.push({ kind: 'page', image, quantity })
      if (
        state.pageErrorOn &&
        state.sent.filter((one) => one.kind === 'page').length === state.pageErrorOn
      )
        throw state.pageError
      state.afterPage?.()
    }
    async waitForPageFinished() {}
    async waitForFinished() {
      if (state.failAfterEnd) {
        return new Promise<void>((_, reject) => {
          state.rejectWait = reject
        })
      }
      if (state.hang) return new Promise<void>(() => {})
      const total = this.options.totalPages as number
      if (state.finishError && state.finishErrorAfter) {
        for (let page = 1; page <= state.finishErrorAfter; page++)
          this.client.emit('printprogress', { page, pagesTotal: total })
        throw state.finishError
      }
      for (let page = 1; page <= total; page++) {
        this.client.emit('printprogress', { page, pagesTotal: total })
      }
      if (state.finishError) throw state.finishError
    }
    async printEnd() {
      state.sent.push({ kind: 'end' })
      state.rejectWait?.(new Error('Timeout waiting print status'))
      return true
    }
  }
  class FakeClient {
    private listeners = new Map<string, Set<Listener>>()
    protocol = {
      newPrintTask: (_name: string, options: Record<string, unknown>) =>
        new FakeTask(this, options),
    }
    constructor() {
      state.client = this
    }
    on(name: string, listener: Listener) {
      if (!this.listeners.has(name)) this.listeners.set(name, new Set())
      this.listeners.get(name)!.add(listener)
    }
    off(name: string, listener: Listener) {
      this.listeners.get(name)?.delete(listener)
    }
    emit(name: string, event: unknown) {
      for (const listener of this.listeners.get(name) ?? []) listener(event)
    }
    async connect() {
      state.sent.push({ kind: 'connect' })
      if (state.connectError) throw state.connectError
      return { deviceName: 'D11_H-G613000000', result: 1 }
    }
    async disconnect() {
      state.sent.push({ kind: 'disconnect' })
      this.emit('disconnect', {})
    }
    getModelMetadata() {
      return {
        model: 'D11_H',
        dpi: 300,
        printheadPixels: 142,
        printDirection: 'left',
        densityMin: 1,
        densityMax: state.densityMax,
      }
    }
    getPrinterInfo() {
      return { batteryPercents: 75 }
    }
    getPrintTaskType() {
      return 'D110M_V4'
    }
    getRfidInfo() {
      return state.rfid
    }
    getHeartbeatData() {
      return state.heartbeat
    }
  }
  return { state, FakeClient }
})

vi.mock('@mmote/niimbluelib', async (original) => ({
  ...(await original<typeof import('@mmote/niimbluelib')>()),
  NiimbotBluetoothClient: fake.FakeClient,
}))

import { LabelType, PrintError } from '@mmote/niimbluelib'
import type { Bitmap } from '../../src/lib/niimbot/label'
import { effectScope } from 'vue'
import {
  connectNiimbot,
  disconnectNiimbot,
  niimbot,
  niimbotErrorMessage,
  NiimbotPrintError,
  type PrintProgress,
  printOnNiimbot,
} from '../../src/lib/niimbot/session'
import { readSettings, useNiimbotSettings } from '../../src/lib/niimbot/settings'

/** A 12 × 40 label's dots, blank but for the dots named. */
function label(...dots: [number, number][]): Bitmap {
  const bitmap = { width: 472, height: 142, data: new Uint8Array(472 * 142) }
  for (const [x, y] of dots) bitmap.data[y * bitmap.width + x] = 1
  return bitmap
}
const kinds = () => fake.state.sent.map((one) => one.kind)
const pages = () => fake.state.sent.filter((one) => one.kind === 'page')

beforeEach(() => {
  Object.assign(fake.state, {
    sent: [],
    connectError: null,
    initError: null,
    finishError: null,
    finishErrorAfter: 0,
    pageErrorOn: 0,
    pageError: null,
    rfid: undefined,
    heartbeat: undefined,
    hang: false,
    failAfterEnd: false,
    rejectWait: null,
    densityMax: 5,
    afterPage: null,
  })
})
afterEach(async () => {
  await disconnectNiimbot()
})

describe('connecting', () => {
  it('keeps the printer with its name, model and battery, and follows its battery', async () => {
    await connectNiimbot()
    expect(niimbot.connection).toBe('connected')
    expect(niimbot.model).toBe('D11_H')
    expect(niimbot.deviceName).toBe('D11_H-G613000000')
    expect(niimbot.battery).toBe(75)
    fake.state.client!.emit('heartbeat', { data: { batteryPercents: 50 } })
    expect(niimbot.battery).toBe(50)
  })

  it('says how many labels are left on the roll, and whether a roll is in and the cover shut', async () => {
    fake.state.rfid = { labelRfidInfo: { tagPresent: true, allPaper: 155, usedPaper: 35 } }
    fake.state.heartbeat = { paperInserted: true, lidClosed: true }
    await connectNiimbot()
    expect([niimbot.labelsLeft, niimbot.labelsTotal]).toEqual([120, 155])
    expect([niimbot.paperInserted, niimbot.lidClosed]).toEqual([true, true])
    fake.state.client!.emit('heartbeat', { data: { lidClosed: false, paperInserted: false } })
    expect([niimbot.paperInserted, niimbot.lidClosed]).toEqual([false, false])
    fake.state.client!.emit('rfidinfofetched', {
      info: { labelRfidInfo: { tagPresent: true, allPaper: 155, usedPaper: 40 } },
    })
    expect(niimbot.labelsLeft).toBe(115)
    await disconnectNiimbot()
    expect([niimbot.labelsLeft, niimbot.paperInserted, niimbot.lidClosed]).toEqual([
      null,
      null,
      null,
    ])
  })

  it('says nothing of the roll a printer does not report', async () => {
    fake.state.rfid = { labelRfidInfo: { tagPresent: false, allPaper: 0, usedPaper: 0 } }
    await connectNiimbot()
    expect([niimbot.labelsLeft, niimbot.paperInserted, niimbot.lidClosed]).toEqual([
      null,
      null,
      null,
    ])
  })

  it('connects once: a second Connect while connected asks for no other printer', async () => {
    await connectNiimbot()
    await connectNiimbot()
    expect(kinds().filter((one) => one === 'connect')).toHaveLength(1)
  })

  it('is disconnected again when connecting fails, with the reason in words', async () => {
    fake.state.connectError = Object.assign(new Error('GATT Server is disconnected.'), {
      name: 'NetworkError',
    })
    const failure = await connectNiimbot().catch((error: unknown) => error)
    expect(niimbot.connection).toBe('disconnected')
    expect(niimbotErrorMessage(failure)).toMatch(/close the NIIMBOT app/)
  })

  it('forgets the printer when it disconnects, and a print then asks to connect', async () => {
    await connectNiimbot()
    fake.state.client!.emit('disconnect', {})
    expect(niimbot.connection).toBe('disconnected')
    await expect(printOnNiimbot({ labels: [label()], copies: 1, density: 3 })).rejects.toThrow(
      'Connect the printer first',
    )
  })

  it('disconnects on Disconnect', async () => {
    await connectNiimbot()
    await disconnectNiimbot()
    expect(niimbot.connection).toBe('disconnected')
    expect(kinds()).toContain('disconnect')
  })
})

describe('printing', () => {
  beforeEach(async () => {
    await connectNiimbot()
    fake.state.sent = []
  })

  it('sends a batch as one task: every label with its copies, at the density, on labels with gaps', async () => {
    const seen: PrintProgress[] = []
    const result = await printOnNiimbot(
      { labels: [label(), label(), label()], copies: 2, density: 4 },
      { onProgress: (progress) => seen.push({ ...progress }) },
    )
    expect(result).toBe('done')
    expect(kinds()).toEqual(['init', 'page', 'page', 'page', 'end'])
    expect(fake.state.sent[0]!.options).toMatchObject({
      totalPages: 6,
      density: 4,
      labelType: LabelType.WithGaps,
    })
    expect(pages().map((one) => one.quantity)).toEqual([2, 2, 2])
    expect(seen.filter((one) => one.phase === 'sending').map((one) => one.done)).toEqual([0, 2, 4])
    expect(seen.at(-1)).toEqual({ phase: 'printing', done: 6, total: 6 })
    expect(niimbot.printing).toBe(false)
  })

  it('turns each label for the printhead: 472 rows of 142 dots, the top-left dot at the first row’s far end', async () => {
    await printOnNiimbot({ labels: [label([0, 0])], copies: 1, density: 3 })
    const image = pages()[0]!.image!
    expect(image.rows).toBe(472)
    // 142 dots, packed eight to a byte.
    expect(image.cols).toBe(144)
    const black = image.rowsData.filter((row) => row.blackPixelsCount > 0)
    expect(black).toHaveLength(1)
    expect(black[0]!.rowNumber).toBe(0)
    // Dot 141 of the row: byte 17, bit 5 from the left.
    expect(Array.from(black[0]!.rowDataBlack!).findIndex((byte) => byte !== 0)).toBe(17)
    expect(black[0]!.rowDataBlack![17]).toBe(0b0000_0100)
  })

  it('moves each label by the offset as it reads before turning it: Across + down the label, Along + to its right', async () => {
    // The label's top-left dot, two dots down and three to the right, turned:
    // row 3 of the feed, dot 139 of the printhead (two in from dot 141).
    await printOnNiimbot({
      labels: [label([0, 0], [471, 141])],
      copies: 1,
      density: 3,
      offset: { across: 2, along: 3 },
    })
    const black = pages()[0]!.image!.rowsData.filter((row) => row.blackPixelsCount > 0)
    // The bottom-right dot is moved off the label: cut off, nothing printed for it.
    expect(black.map((row) => row.rowNumber)).toEqual([3])
    // Dot 139: byte 17, bit 3 from the left.
    expect(black[0]!.rowDataBlack![17]).toBe(0b0001_0000)
    fake.state.sent = []
    // The other way: up and to the left.
    await printOnNiimbot({
      labels: [label([5, 5])],
      copies: 1,
      density: 3,
      offset: { across: -2, along: -1 },
    })
    const back = pages()[0]!.image!.rowsData.filter((row) => row.blackPixelsCount > 0)
    expect(back.map((row) => row.rowNumber)).toEqual([4])
    // Label row 3: dot 138, byte 17, bit 2 from the left.
    expect(back[0]!.rowDataBlack![17]).toBe(0b0010_0000)
  })

  it('prints no darker than the printer allows', async () => {
    await disconnectNiimbot()
    fake.state.densityMax = 3
    await connectNiimbot()
    fake.state.sent = []
    await printOnNiimbot({ labels: [label()], copies: 1, density: 5 })
    expect(fake.state.sent[0]!.options).toMatchObject({ density: 3 })
  })

  it('stops between labels on Cancel, and still ends the task', async () => {
    const controller = new AbortController()
    fake.state.afterPage = () => controller.abort()
    const result = await printOnNiimbot(
      { labels: [label(), label(), label()], copies: 1, density: 3 },
      { signal: controller.signal },
    )
    expect(result).toBe('cancelled')
    expect(kinds()).toEqual(['init', 'page', 'end'])
  })

  it('stops waiting on Cancel while the printer prints, and ends the task', async () => {
    fake.state.hang = true
    const controller = new AbortController()
    const printing = printOnNiimbot(
      { labels: [label()], copies: 1, density: 3 },
      { signal: controller.signal },
    )
    await vi.waitFor(() => expect(pages()).toHaveLength(1))
    controller.abort()
    await expect(printing).resolves.toBe('cancelled')
    expect(kinds().at(-1)).toBe('end')
    expect(niimbot.printing).toBe(false)
  })

  it('leaves no rejection unhandled when the print it stopped waiting for fails afterwards', async () => {
    fake.state.failAfterEnd = true
    const unhandled: unknown[] = []
    const record = (reason: unknown) => unhandled.push(reason)
    process.on('unhandledRejection', record)
    try {
      const controller = new AbortController()
      const printing = printOnNiimbot(
        { labels: [label()], copies: 1, density: 3 },
        { signal: controller.signal },
      )
      await vi.waitFor(() => expect(pages()).toHaveLength(1))
      controller.abort()
      await expect(printing).resolves.toBe('cancelled')
      await new Promise((resolve) => setTimeout(resolve, 20))
      expect(unhandled).toEqual([])
    } finally {
      process.off('unhandledRejection', record)
    }
  })

  it('reports a busy printer (the NIIMBOT app holding it) and ends the task', async () => {
    fake.state.initError = new PrintError('Print error 9: PrinterBusy', 9)
    const failure = await printOnNiimbot({ labels: [label()], copies: 1, density: 3 }).catch(
      (error) => error,
    )
    expect(niimbotErrorMessage(failure)).toBe(
      'The printer is busy. Close the NIIMBOT app (or whatever else is printing) and try again.',
    )
    expect(kinds()).toEqual(['init', 'end'])
    expect(niimbot.printing).toBe(false)
    expect(niimbot.connection).toBe('connected')
  })

  it('says how many labels printed before it ran out: those whose every copy came out', async () => {
    // 3 labels × 2 copies; the printer said 3 pages were out, then ran out of labels.
    fake.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    fake.state.finishErrorAfter = 3
    const failure = await printOnNiimbot({
      labels: [label(), label(), label()],
      copies: 2,
      density: 3,
    }).catch((error) => error)
    expect(failure).toBeInstanceOf(NiimbotPrintError)
    expect(failure.printed).toBe(1)
    expect(niimbotErrorMessage(failure)).toBe('The printer is out of labels. Put in a new roll.')
    expect(kinds().at(-1)).toBe('end')
  })

  it('counts none printed when sending a label fails, before the printer says any is out', async () => {
    fake.state.pageErrorOn = 2
    fake.state.pageError = new Error('Timeout waiting response (waited for 0x85)')
    const failure = await printOnNiimbot({
      labels: [label(), label(), label()],
      copies: 1,
      density: 3,
    }).catch((error) => error)
    expect(failure).toBeInstanceOf(NiimbotPrintError)
    expect(failure.printed).toBe(0)
    expect(niimbotErrorMessage(failure)).toMatch(/does not answer/)
    expect(niimbot.printing).toBe(false)
  })

  it('reports running out of labels part way', async () => {
    fake.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    const failure = await printOnNiimbot({
      labels: [label(), label()],
      copies: 1,
      density: 3,
    }).catch((error) => error)
    expect(niimbotErrorMessage(failure)).toBe('The printer is out of labels. Put in a new roll.')
    expect(kinds().at(-1)).toBe('end')
  })
})

describe('the printer’s errors in words', () => {
  it('says nothing when the picker closes without a printer', () => {
    const cancelled = Object.assign(new Error('User cancelled the requestDevice() chooser.'), {
      name: 'NotFoundError',
    })
    expect(niimbotErrorMessage(cancelled)).toBeNull()
  })

  it('says what to do for the printer’s states', () => {
    expect(niimbotErrorMessage(new PrintError('Print error 1: CoverOpen', 1))).toMatch(
      /cover is open/,
    )
    expect(niimbotErrorMessage(new PrintError('Print error 7: Overheat', 7))).toMatch(/too hot/)
    expect(niimbotErrorMessage(new PrintError('Print error 99: unknown', 99))).toBe(
      'The printer reported error 99.',
    )
    expect(niimbotErrorMessage(new Error('Timeout waiting response (waited for 0xa3)'))).toMatch(
      /does not answer/,
    )
    expect(niimbotErrorMessage(Object.assign(new Error('x'), { name: 'SecurityError' }))).toMatch(
      /https/,
    )
  })
})

describe('the print settings kept on the device', () => {
  it('are one set for everything open: a density set on the Printer tab is the print dialog’s', () => {
    localStorage.clear()
    const page = effectScope()
    const dialog = effectScope()
    const onPage = page.run(() => useNiimbotSettings())!
    const inDialog = dialog.run(() => useNiimbotSettings())!
    onPage.settings.density = 5
    onPage.settings.sizeId = '12x30'
    expect(inDialog.settings.density).toBe(5)
    expect(inDialog.size.value.id).toBe('12x30')
    page.stop()
    dialog.stop()
  })

  it('are read again from the device when the next print opens after all closed', async () => {
    localStorage.clear()
    const first = effectScope()
    first.run(() => useNiimbotSettings())!.settings.density = 4
    await Promise.resolve()
    first.stop()
    localStorage.setItem('thinginator.niimbot.settings', JSON.stringify({ density: 2 }))
    const next = effectScope()
    expect(next.run(() => useNiimbotSettings())!.settings.density).toBe(2)
    next.stop()
  })

  it('start at 12 × 40 mm labels, density 3, no offset, one copy', () => {
    expect(readSettings(null)).toMatchObject({
      sizeId: '12x40',
      density: 3,
      offset: { across: 0, along: 0 },
      copies: 1,
    })
  })

  it('keep the print offset in whole dots, ten at the most either way', async () => {
    localStorage.clear()
    const first = effectScope()
    first.run(() => useNiimbotSettings())!.settings.offset.across = -3
    await Promise.resolve()
    first.stop()
    const next = effectScope()
    expect(next.run(() => useNiimbotSettings())!.settings.offset).toEqual({ across: -3, along: 0 })
    next.stop()
    expect(readSettings('{"offset":{"across":25,"along":-2.6}}').offset).toEqual({
      across: 10,
      along: -3,
    })
    expect(readSettings('{"offset":"x"}').offset).toEqual({ across: 0, along: 0 })
  })

  it('keep a custom size wider and longer than one printer takes, up to 1000 mm a side', () => {
    expect(readSettings('{"sizeId":"custom","customAcross":100,"customAlong":1000}')).toMatchObject(
      { customAcross: 100, customAlong: 1000 },
    )
    expect(readSettings('{"sizeId":"custom","customAcross":2000,"customAlong":5}')).toMatchObject({
      customAcross: 1000,
      customAlong: 10,
    })
  })

  it('read back what was kept, anything unreadable or out of range at its default or bound', () => {
    expect(readSettings('{"sizeId":"12x30","density":5,"copies":4}')).toMatchObject({
      sizeId: '12x30',
      density: 5,
      copies: 4,
    })
    expect(
      readSettings('{"sizeId":"nope","density":9,"copies":0,"customAlong":"x"}'),
    ).toMatchObject({
      sizeId: '12x40',
      density: 5,
      copies: 1,
      customAlong: 40,
    })
    expect(readSettings('not json')).toMatchObject({ sizeId: '12x40' })
    expect(readSettings('{"sizeId":"custom","customAcross":12,"customAlong":30}')).toMatchObject({
      sizeId: 'custom',
      customAcross: 12,
      customAlong: 30,
    })
  })
})
