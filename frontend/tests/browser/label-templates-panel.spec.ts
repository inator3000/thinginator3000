// The label templates (the Labels page's Templates) in Chromium with the kit's styles, over a fake
// API: the built-in templates and the workspace's own listed; New template's
// text drawn beside it as it prints (the print's own renderer, its dots one
// canvas pixel each) with the line under it saying it fits, or the line of
// the first problem as it is typed, or of the server's refusal on Save; a
// template saved joins the list; Duplicate of a built-in one is its YAML for
// the size in use, its y plain; each row shows its label drawn (the same
// renderer), a saved change redrawn; what a print starts with is not chosen
// here; a template's changes are not lost to Back without asking, and Back
// from one not typed in does not ask; a viewer changes nothing. "3 per
// label" shows three slots in its row and its editor, and a repeat out of
// range is named at its line.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ApiError } from '@inator3000/ui-kit/api'
import { CodeEditor } from '@inator3000/ui-kit/code-editor'
import { clearToasts, ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h } from 'vue'
import jsQR from 'jsqr'

const api = vi.hoisted(() => ({
  labelTemplates: vi.fn(),
  createLabelTemplate: vi.fn(),
  updateLabelTemplate: vi.fn(),
  deleteLabelTemplate: vi.fn(),
  setLabelTemplateDefault: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import LabelTemplatesPanel from '../../src/components/LabelTemplatesPanel.vue'
import type { ConnectedPrinter } from '../../src/lib/niimbot/label'
import { fieldProblem } from '../../src/lib/niimbot/templates'

const SHELF = {
  id: '019f0000-0000-7000-8000-000000000001',
  name: 'Shelf label',
  size: '12x40',
  definition: {
    name: 'Shelf label',
    size: '12x40',
    items: [{ qrcode: { x: 0, y: 0, size: 12 } }, { text: '{name}', x: 13, y: 1, font: 9 }],
  },
  created_at: '2026-11-26T19:00:00Z',
  updated_at: '2026-11-26T19:00:00Z',
}
let wrapper: VueWrapper | undefined
let workspace = 10

async function openDialog({
  canEdit = true,
  width = 1440,
  connected = null as ConnectedPrinter | null,
} = {}) {
  await page.viewport(width, 900)
  // A workspace of its own for each test: the templates are read anew.
  workspace++
  workspaceStore.sync({
    workspaces: [{ id: String(workspace), name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: String(workspace),
  } as never)
  api.labelTemplates.mockResolvedValue({ items: [SHELF], defaults: {} })
  const Host = defineComponent(() => () => [
    h(LabelTemplatesPanel, { canEdit, size: { across: 12, along: 40 }, connected }),
    h(ConfirmHost),
  ])
  wrapper = mount(Host, { global: { plugins: [createPinia()] }, attachTo: document.body })
  await vi.waitFor(() => expect(text('.t-templates')).toContain('Shelf label'))
}

const text = (selector: string) => document.querySelector(selector)?.textContent ?? ''
const status = () => text('[data-testid="template-status"]').replace(/\s+/g, ' ').trim()
const buttons = (label: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].filter(
    (one) => one.textContent?.trim() === label,
  )
const button = (label: string) => buttons(label)[0]

/** Each row's name and the dark dots of the label drawn in it (0: none drawn). */
function rowLabels() {
  return [...document.querySelectorAll('.t-templates__copy')].map((row) => {
    const canvas = row.querySelector('canvas')
    let dark = 0
    if (canvas) {
      const { data } = canvas.getContext('2d')!.getImageData(0, 0, canvas.width, canvas.height)
      for (let at = 0; at < data.length; at += 4) if (data[at]! < 128) dark++
    }
    return { name: row.querySelector('strong')!.textContent, dark, canvas }
  })
}

/** What the editor holds, as typing it would leave it. */
async function type(yaml: string) {
  await vi.waitFor(() => expect(wrapper!.findComponent(CodeEditor).exists()).toBe(true))
  const editor = wrapper!.findComponent(CodeEditor)
  editor.vm.$emit('update:modelValue', yaml)
  await flushPromises()
}
/** What the editor holds, once it has loaded. */
async function editorText() {
  await vi.waitFor(() => expect(wrapper!.findComponent(CodeEditor).exists()).toBe(true))
  return wrapper!.findComponent(CodeEditor).props('modelValue') as string
}

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  clearToasts()
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

describe('the label templates', () => {
  it('lists the built-in ones and the workspace’s own', async () => {
    await openDialog()
    const rows = [...document.querySelectorAll('.t-templates__copy strong')].map(
      (one) => one.textContent,
    )
    expect(rows).toEqual([
      'QR + code',
      'QR + name + code',
      'QR + name + place',
      'Big code',
      'Name only',
      '3 per label · QR + code',
      'Shelf label',
    ])
  })

  it('shows a saved template each item kind first, whatever order its keys come back in', async () => {
    // PostgreSQL's jsonb hands keys back shortest first: x, y, font, text.
    api.labelTemplates.mockResolvedValueOnce({
      items: [
        {
          ...SHELF,
          definition: {
            name: 'Shelf label',
            size: '12x40',
            items: [
              { qrcode: { x: 0, y: 0, size: 12 } },
              { x: 13, y: 1, font: 9, text: '{name}', shrink: true },
            ],
          },
        },
      ],
      defaults: {},
    })
    await openDialog()
    buttons('Edit').at(-1)!.click()
    const yaml = await editorText()
    expect(yaml).toMatch(
      /- text: '?\{name\}'?\n\s+x: 13\n\s+'?y'?: 1\n\s+font: 9\n\s+shrink: true\n/,
    )
  })

  it('names in its help only fields a template may hold, as they are written', async () => {
    await openDialog()
    button('New template')!.click()
    await editorText()
    const help = text('.t-template-edit__help')
    const fields = [...help.matchAll(/\{[^}]*\}/g)].map((one) => one[0])
    expect(fields).toEqual([
      '{code}',
      '{name}',
      '{place}',
      '{path}',
      '{class}',
      '{bought}',
      '{field:Name}',
    ])
    for (const one of fields) expect(fieldProblem(one)).toBeNull()
  })

  it('draws a new template as it prints and says it fits, then where it does not', async () => {
    await openDialog()
    button('New template')!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    const canvas = document.querySelector<HTMLCanvasElement>('.t-template-edit__preview canvas')!
    expect([canvas.width, canvas.height]).toEqual([472, 142])
    expect(button('Save')!.disabled).toBe(false)

    await type((await editorText()).replace('x: 13\n    y: 8', 'x: 41\n    y: 8'))
    expect(status()).toBe('Line 14: x 41 mm is outside a 40 mm label')
    expect(button('Save')!.disabled).toBe(true)

    await type(
      (await editorText()).replace('    size: 12\n', '    size: 4\n').replace('x: 41', 'x: 13'),
    )
    expect(status()).toMatch(
      /^Line 7: a QR code this small does not scan: give it \d+(\.5)? mm or more$/,
    )

    await type((await editorText()).replace('    size: 4\n', '    size: 12\n'))
    expect(status()).toBe('fits · 12 × 40 mm')

    // Its keys written level with `qrcode:` instead: named at `size:` all the same.
    await type(
      (await editorText()).replace(
        '  - qrcode:\n      x: 0\n      y: 0\n      size: 12\n',
        '  - qrcode:\n    x: 0\n    y: 0\n    size: 4\n',
      ),
    )
    expect(status()).toMatch(
      /^Line 7: a QR code this small does not scan: give it \d+(\.5)? mm or more$/,
    )
  })

  it('shows the server’s refusal at its line, and a saved template in the list', async () => {
    await openDialog()
    button('New template')!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    api.createLabelTemplate.mockRejectedValueOnce(
      new ApiError(
        new Response(null, { status: 422 }),
        'No',
        {
          detail: [
            {
              type: 'value_error',
              loc: ['body', 'definition', 'items', 2, 'text'],
              msg: 'unknown field {shelf}',
            },
          ],
        },
        'POST',
      ),
    )
    button('Save')!.click()
    await vi.waitFor(() => expect(status()).toBe('Line 13: unknown field {shelf}'))

    api.createLabelTemplate.mockImplementationOnce(async (definition: { name: string }) => ({
      ...SHELF,
      id: '019f0000-0000-7000-8000-000000000002',
      name: 'Box label',
      definition: { ...definition, name: 'Box label' },
    }))
    await type((await editorText()).replace('name: Shelf label', 'name: Box label'))
    expect(status()).toBe('fits · 12 × 40 mm')
    button('Save')!.click()
    await vi.waitFor(() => expect(text('.t-templates')).toContain('Box label'))
    expect(api.createLabelTemplate.mock.lastCall![0]).toMatchObject({
      name: 'Box label',
      size: '12x40',
    })
  })

  it('duplicates a built-in one as its YAML for the size in use', async () => {
    await openDialog()
    buttons('Duplicate')[3]!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    const yaml = await editorText()
    expect(yaml).toContain('name: Big code copy')
    expect(yaml).toContain('size: 12x40')
    expect(yaml).toContain("text: '{code}'")
    // y is a key like x, not YAML 1.1's "yes", and is written as plainly.
    expect(yaml).toMatch(/^ {4}y: [\d.]+$/m)
    expect(yaml).not.toContain("'y'")
  })

  it('asks before Back leaves a template with changes not saved', async () => {
    await openDialog()
    button('New template')!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    await type('name: Box\nsize: 12x40\nitems:\n  - qrcode: {x: 0, y: 0, size: 12}\n')
    button('Back')!.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain('Discard changes?'))
    button('Keep editing')!.click()
    // The question gone (its leave too): the text is still there.
    await vi.waitFor(() => expect(button('Discard')).toBeUndefined())
    expect(await editorText()).toContain('name: Box')
    button('Back')!.click()
    await vi.waitFor(() => expect(button('Discard')).toBeDefined())
    button('Discard')!.click()
    await vi.waitFor(() => expect(text('.t-templates')).toContain('Shelf label'))
  })

  it('leaves a new template or a built-in one’s duplicate not typed in without asking', async () => {
    await openDialog()
    for (const start of [() => button('New template')!, () => buttons('Duplicate')[3]!]) {
      start().click()
      await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
      button('Back')!.click()
      await vi.waitFor(() => expect(button('New template')).toBeDefined())
      expect(document.body.textContent).not.toContain('Discard changes?')
    }

    buttons('Duplicate')[3]!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    await type((await editorText()).replace('name: Big code copy', 'name: Bin code'))
    button('Back')!.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain('Discard changes?'))
  })

  it('does not choose what a print starts with: that is the template last picked', async () => {
    await openDialog()
    expect(document.body.textContent).not.toContain('The print starts with')
    expect(document.querySelector('[aria-label^="Default template"]')).toBeNull()
  })

  it('shows each row’s label drawn, and a saved change drawn anew', async () => {
    await openDialog()
    await vi.waitFor(() => expect(rowLabels().every((one) => one.dark > 0)).toBe(true))
    expect(rowLabels().map((one) => one.name)).toHaveLength(7)
    for (const { canvas } of rowLabels()) {
      // A thumbnail, its sides as the label's.
      const box = canvas!.getBoundingClientRect()
      expect(box.height).toBeGreaterThanOrEqual(30)
      expect(box.height).toBeLessThanOrEqual(56)
      expect(box.width / box.height).toBeCloseTo(canvas!.width / canvas!.height, 1)
    }
    const before = rowLabels().at(-1)!.dark

    api.updateLabelTemplate.mockImplementationOnce(async (id: string, definition: object) => ({
      ...SHELF,
      id,
      definition,
      updated_at: '2026-11-27T18:00:00Z',
    }))
    buttons('Edit').at(-1)!.click()
    await editorText()
    await type(
      'name: Shelf label\nsize: 12x40\nitems:\n  - text: "{name}"\n    x: 1\n    y: 1\n    font: 9\n',
    )
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    button('Save')!.click()
    await vi.waitFor(() => expect(button('New template')).toBeDefined())
    await vi.waitFor(() => expect(rowLabels().at(-1)!.dark).toBeGreaterThan(0))
    // Its QR code gone, far fewer dark dots: the name alone.
    expect(rowLabels().at(-1)!.dark).toBeLessThan(before / 2)
  })

  it('lets a viewer look and change nothing', async () => {
    await openDialog({ canEdit: false })
    expect(button('New template')).toBeUndefined()
    expect(buttons('Duplicate')).toEqual([])
    expect(buttons('Delete')).toEqual([])
    buttons('View').at(-1)!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    expect(button('Save')).toBeUndefined()
  })

  it('shows “3 per label” as three slots, in its row and in its editor, each the made-up Thing’s code', async () => {
    await openDialog()
    /** The QR codes read back from a canvas's thirds along the label. */
    const thirds = (canvas: HTMLCanvasElement) =>
      [0, 1, 2].map((at) => {
        const from = Math.round((at * canvas.width) / 3)
        const to = Math.round(((at + 1) * canvas.width) / 3)
        const { data } = canvas.getContext('2d')!.getImageData(from, 0, to - from, canvas.height)
        return jsQR(data, to - from, canvas.height)?.data ?? null
      })
    const link = `${window.location.origin}/A/000-244`.toUpperCase()
    await vi.waitFor(() => expect(rowLabels().every((one) => one.dark > 0)).toBe(true))
    const row = rowLabels().find((one) => one.name === '3 per label · QR + code')!
    expect([row.canvas!.width, row.canvas!.height]).toEqual([472, 142])
    expect(thirds(row.canvas!)).toEqual([link, link, link])

    buttons('Duplicate')[5]!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm · 3 per label'))
    expect(await editorText()).toMatch(/^repeat: 3$/m)
    const canvas = document.querySelector<HTMLCanvasElement>('.t-template-edit__preview canvas')!
    expect(thirds(canvas)).toEqual([link, link, link])
  })

  it('names a repeat out of range at its line, and saves nothing', async () => {
    await openDialog()
    button('New template')!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    const yaml =
      'name: Tiny\nsize: 12x40\nrepeat: 5\nitems:\n  - text: "{code}"\n    x: 1\n    y: 1\n'
    await type(yaml)
    expect(status()).toBe(
      'Line 3: repeat is how many Things one label holds, side by side along it: a whole number, 1 to 4',
    )
    expect(button('Save')!.disabled).toBe(true)
    await type(yaml.replace('repeat: 5', 'repeat: 4'))
    expect(status()).toBe('fits · 12 × 40 mm · 4 per label')
  })

  it('keeps a 390 phone’s templates their width, the label under the text', async () => {
    await openDialog({ width: 390 })
    await vi.waitFor(() => expect(rowLabels().every((one) => one.dark > 0)).toBe(true))
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
    for (const { canvas } of rowLabels())
      expect(canvas!.getBoundingClientRect().right).toBeLessThanOrEqual(390)
    button('New template')!.click()
    await vi.waitFor(() => expect(status()).toBe('fits · 12 × 40 mm'))
    const canvas = document
      .querySelector('.t-template-edit__preview canvas')!
      .getBoundingClientRect()
    const editor = document.querySelector('.t-template-edit__editor')!.getBoundingClientRect()
    expect(canvas.top).toBeGreaterThanOrEqual(editor.bottom)
    expect(canvas.right).toBeLessThanOrEqual(390)
  })
})

describe('a label wider than the printer prints', () => {
  const B21: ConnectedPrinter = { name: 'B21', dpi: 203, printheadPixels: 384 }
  const wide = (across: number) =>
    `name: Wide\nsize: ${across}x40\nitems:\n  - text: "{name}"\n    x: 1\n    y: 1\n`

  it('keeps a 60 × 40 mm template, saying nothing of a printer with none connected', async () => {
    await openDialog()
    button('New template')!.click()
    await type(wide(60))
    await vi.waitFor(() => expect(status()).toBe('fits · 60 × 40 mm'))
  })

  it('draws a 60 × 40 mm template whole with no printer connected: 709 dots across at 300 dpi', async () => {
    await openDialog()
    button('New template')!.click()
    await type(wide(60))
    await vi.waitFor(() => expect(status()).toBe('fits · 60 × 40 mm'))
    const canvas = document.querySelector<HTMLCanvasElement>('.t-template-edit__preview canvas')!
    await vi.waitFor(() => expect([canvas.width, canvas.height]).toEqual([472, 709]))
  })

  it('says of a connected printer whose model the app does not know that it prints for a D11_H', async () => {
    await openDialog({
      connected: { name: 'N9-4021', dpi: 300, printheadPixels: 142, unknownModel: true },
    })
    button('New template')!.click()
    await type(wide(20))
    await vi.waitFor(() =>
      expect(status()).toBe(
        'Line 2: This app does not know N9-4021’s model and prints for a D11_H, 12 mm across: the outer 8 mm of this 20 mm label are not printed.',
      ),
    )
  })

  it('says at the size what the connected printer leaves blank, by its own printhead', async () => {
    await openDialog({ connected: B21 })
    button('New template')!.click()
    await type(wide(60))
    await vi.waitFor(() =>
      expect(status()).toBe(
        'Line 2: B21 prints 48 mm across: the outer 12 mm of this 60 mm label are not printed.',
      ),
    )
    await type(wide(40))
    await vi.waitFor(() => expect(status()).toBe('fits · 40 × 40 mm'))
  })

  it('names an item past the connected printer’s head, and none with no printer connected', async () => {
    const past = 'name: Low\nsize: 20x40\nitems:\n  - text: "{name}"\n    x: 1\n    y: 15\n'
    await openDialog()
    button('New template')!.click()
    await type(past)
    await vi.waitFor(() => expect(status()).toBe('fits · 20 × 40 mm'))
    wrapper?.unmount()
    await openDialog({ connected: { name: 'D11_H', dpi: 300, printheadPixels: 142 } })
    button('New template')!.click()
    await type(past)
    await vi.waitFor(() =>
      expect(status()).toMatch(/^Line 4: reaches .* mm across; the printer prints 12.02 mm/),
    )
  })
})
