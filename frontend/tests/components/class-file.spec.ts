// Classes → Export and Import. Export writes the custom classes (all, or the
// ones picked with Select classes…, with the classes they refer to) as a
// .classes.yaml file; Import reads one from a file or pasted, shows
// the server's preview (N will be created, M conflict, each conflict to
// Replace, Keep both or Skip) and imports it in one go. YAML's words stay
// what was written: `no`, `on` and `1.10` are text there and back.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator3000/ui-kit/api'
import { parseData, stringifyData } from '@inator3000/ui-kit/data-format'
import { clearToasts, SegmentedPicker, Toaster } from '@inator3000/ui-kit/v2'
import type { ClassFile } from '../../src/api/contracts'
import { readClassFile, writeClassFile } from '../../src/lib/classFile'
import { codeField, writeCode } from './code-field'
import { asRole, inWorkspaceAs } from './workspace-role'

const { api } = vi.hoisted(() => ({
  api: {
    classes: vi.fn(),
    builtinClasses: vi.fn(),
    exportClasses: vi.fn(),
    previewClassImport: vi.fn(),
    importClasses: vi.fn(),
  },
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})
const runtime = vi.hoisted(() => ({ downloadBlob: vi.fn() }))
vi.mock('@inator3000/ui-kit/runtime', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/runtime')>()),
  ...runtime,
}))

import ClassesView from '../../src/views/classes/ClassesView.vue'

const codec = { parseData, stringifyData }

// A file with every word YAML 1.1 (and js-yaml's default schema) would read
// as something else: booleans, a null, a float, an octal, a date.
const TRAPS: ClassFile = {
  kind: 'classes',
  version: 1,
  classes: [
    {
      key: 'no',
      name: 'no',
      description: 'yes',
      fields: [
        { key: 'on', name: 'on', type: 'text', default: 'off' },
        { key: 'cpu', name: 'CPU', type: 'text', default: '1.10' },
        { key: 'bay', name: 'Bay', type: 'text', default: '012' },
        { key: 'since', name: 'Since', type: 'text', default: '2026-11-25' },
        { key: 'tilde', name: 'Tilde', type: 'text', default: '~' },
        { key: 'size', name: 'Size', type: 'number', unit: 'GB', default: '1.5' },
      ],
    },
  ],
}

describe('a classes file as text', () => {
  it("keeps a choice's options as text through YAML and back", () => {
    const file: ClassFile = {
      kind: 'classes',
      version: 3,
      classes: [
        {
          key: 'lens',
          name: 'Lens',
          fields: [
            {
              key: 'mount',
              name: 'Mount',
              type: 'choice',
              options: ['no', 'yes', '1.10', '012', '2026-11-25', '~', 'EF'],
              default: 'no',
            },
          ],
        },
      ],
    }
    expect(readClassFile(codec, writeClassFile(codec, file))).toEqual({ value: file })
  })

  it('keeps no, on, off, 1.10, 012, a date and ~ as text through YAML and back', () => {
    const text = writeClassFile(codec, TRAPS)
    // YAML 1.2 (UI kit 2.30.2): `no` is a word there, written plain; 1.10 a number, quoted.
    expect(text).toContain('name: no\n')
    expect(text).toContain("default: '1.10'")
    const read = readClassFile(codec, text)
    expect(read).toEqual({ value: TRAPS })
  })

  it('reads hand-written YAML words as text, unquoted', () => {
    const read = readClassFile(
      codec,
      'kind: classes\nversion: 1\nclasses:\n  - name: on\n    fields:\n      - name: no\n        type: text\n        default: 1.10\n',
    )
    expect(read).toEqual({
      value: {
        kind: 'classes',
        version: 1,
        classes: [{ name: 'on', fields: [{ name: 'no', type: 'text', default: '1.10' }] }],
      },
    })
  })

  it('names a file of another version, or of another kind, before asking the server', () => {
    const later = readClassFile(codec, 'kind: classes\nversion: 6\nclasses: []\n')
    expect(later).toEqual({
      problem:
        'The file is version 6 of the classes format; this Thinginator reads versions 1 to 5 only',
    })
    // Version 2 carries the built-in classes' fields, 3 a choice's options,
    // 4 a class it extends, 5 a counted class: read, and the server checks the rest.
    for (const version of [2, 3, 4, 5]) {
      expect(readClassFile(codec, `kind: classes\nversion: ${version}\nclasses: []\n`)).toEqual({
        value: { kind: 'classes', version, classes: [] },
      })
    }
    expect(readClassFile(codec, 'name: Garage\ncards: []\n')).toEqual({
      problem: 'This is not a classes file: it has no “kind: classes”',
    })
    expect(readClassFile(codec, 'kind: dashboard\nversion: 1\n')).toEqual({
      problem: 'This is not a classes file: its kind is “dashboard”',
    })
  })
})

const cls = (id: string, name: string, thingsCount = 0) => ({
  id,
  name,
  description: null,
  fields: [],
  things_count: thingsCount,
  created_at: '2026-11-20T10:00:00Z',
  updated_at: '2026-11-20T10:00:00Z',
})
const SERVER = cls('019f0000-0000-7000-8000-0000000000a1', 'Server', 2)
const PHONE = cls('019f0000-0000-7000-8000-0000000000a2', 'Phone')
const LAMP = cls('019f0000-0000-7000-8000-0000000000a3', 'Lamp')

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
const dialog = () => document.querySelector<HTMLElement>('dialog[open]')

function button(label: string, within: ParentNode = document) {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

// The header's ⋮ holds Import and Export; the selection bar has an Export of its own.
function exportButton(where: 'header' | 'bar') {
  if (where === 'header') return button('Import or export classes')
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) => !el.closest('dialog') && el.textContent?.trim() === 'Export',
  )
  if (!found) throw new Error('No bar Export')
  return found
}

async function menuItems(menu: 'header' | 'bar') {
  const trigger = exportButton(menu)
  trigger.click()
  await flushPromises()
  const list = document.getElementById(trigger.getAttribute('aria-controls') ?? '') ?? document
  return [...list.querySelectorAll<HTMLElement>('[role="menuitem"]')]
}

async function pick(menu: 'header' | 'bar', item: string) {
  const found = (await menuItems(menu)).find((el) => text(el) === item)
  if (!found) throw new Error(`No ${item} in ${menu}`)
  found.click()
  await flushPromises()
}

// A class's row: a button holding its name.
const rowNamed = (name: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) => el.querySelector('.t-strong')?.textContent === name,
  )

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function open(
  builtins: { updated_at: string | null }[] = [],
  classes: unknown[] = [LAMP, PHONE, SERVER],
) {
  api.classes.mockResolvedValue({ items: classes })
  api.builtinClasses.mockResolvedValue({ items: builtins })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes', component: ClassesView },
      { path: '/classes/:id', component: { template: '<p>class</p>' } },
    ],
  })
  await router.push('/classes')
  wrapper = mount(
    { components: { Toaster }, template: '<router-view /><Toaster />' },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  return router
}

async function blobText(): Promise<[string, string]> {
  const [blob, name] = runtime.downloadBlob.mock.calls.at(-1) as [Blob, string]
  return [await blob.text(), name]
}

describe('Classes → Export', () => {
  inWorkspaceAs('owner')

  it('exports every class as YAML from the header menu', async () => {
    await open()
    const file: ClassFile = { kind: 'classes', version: 1, classes: TRAPS.classes }
    api.exportClasses.mockResolvedValue(file)
    await pick('header', 'YAML file')
    await vi.waitFor(() => expect(runtime.downloadBlob).toHaveBeenCalled())

    expect(api.exportClasses).toHaveBeenCalledWith([], false)
    const [written, name] = await blobText()
    expect(name).toBe('no.classes.yaml')
    expect(parseData(written, 'yaml')).toEqual({ value: file })
  })

  it('exports the picked classes, and says which classes came along with them', async () => {
    const router = await open()
    await pick('header', 'Select classes to export…')
    rowNamed('Server')?.click()
    await flushPromises()
    // A picked row opens nothing while selecting.
    expect(router.currentRoute.value.path).toBe('/classes')

    api.exportClasses.mockResolvedValue({
      kind: 'classes',
      version: 1,
      classes: [
        { key: 'phone', name: 'Phone', fields: [] },
        { key: 'server', name: 'Server', fields: [] },
      ],
    })
    await pick('bar', 'YAML file')
    await vi.waitFor(() => expect(runtime.downloadBlob).toHaveBeenCalled())

    expect(api.exportClasses).toHaveBeenCalledWith([SERVER.id], false)
    const [written, name] = await blobText()
    expect(name).toBe('classes.classes.yaml')
    const read = parseData(written, 'yaml') as { value: ClassFile }
    expect(read.value.classes.map((one) => one.key)).toEqual(['phone', 'server'])
    expect(text(document.body)).toContain('Also exported Phone: the selected classes refer to it')
  })

  it('offers YAML only, with the built-in classes’ fields and order as a YAML file too', async () => {
    await open([{ updated_at: '2026-11-20T10:00:00Z' }])
    const offered = (await menuItems('header')).map(text)
    expect(offered.filter((one) => /yaml|json/i.test(one))).toEqual([
      'YAML file',
      'YAML file with built-in classes’ fields and order',
    ])

    api.exportClasses.mockResolvedValue({ kind: 'classes', version: 1, classes: TRAPS.classes })
    document.body.click()
    await flushPromises()
    await pick('header', 'YAML file with built-in classes’ fields and order')
    await vi.waitFor(() => expect(runtime.downloadBlob).toHaveBeenCalled())
    expect(api.exportClasses).toHaveBeenCalledWith([], true)
    const [blob, name] = runtime.downloadBlob.mock.calls.at(-1) as [Blob, string]
    expect(name).toBe('no.classes.yaml')
    expect(blob.type).toBe('application/yaml')
  })

  it('offers a viewer Export and no Import', async () => {
    asRole('viewer')
    await open()
    const offered = (await menuItems('header')).map(text)
    expect(offered).toContain('YAML file')
    expect(offered).not.toContain('Import classes…')
  })

  it('with no classes to export, still offers an editor Import and gives a viewer no menu', async () => {
    await open([], [])
    expect(exportButton('header').disabled).toBe(false)
    const offered = await menuItems('header')
    const row = (label: string) =>
      offered.find((el) => text(el) === label) as HTMLButtonElement | undefined
    expect(row('Import classes…')?.disabled).toBe(false)
    expect(row('YAML file')?.disabled).toBe(true)
    expect(row('Select classes to export…')?.disabled).toBe(true)
    wrapper?.unmount()
    document.body.innerHTML = ''

    asRole('viewer')
    await open([], [])
    expect(exportButton('header').disabled).toBe(true)
  })
})

const PASTED = `kind: classes
version: 1
classes:
  - name: Server
    fields:
      - name: CPU
        type: text
        default: no
  - name: Watcher
    fields: []
`

describe('Classes → Import', () => {
  inWorkspaceAs('owner')

  async function paste(value: string) {
    await pick('header', 'Import classes…')
    writeCode(await codeField('Classes as YAML', dialog() ?? document), value)
    await flushPromises()
  }

  async function choose(group: string, value: string) {
    const picker = wrapper
      ?.findAllComponents(SegmentedPicker)
      .find((one) => one.props('ariaLabel') === group)
    if (!picker) throw new Error(`No picker ${group}`)
    picker.vm.$emit('update:modelValue', value)
    await flushPromises()
  }

  it('previews the file, takes a choice for each conflict and imports it in one go', async () => {
    await open()
    await paste(PASTED)
    api.previewClassImport.mockResolvedValue({
      create: [{ key: 'watcher', name: 'Watcher' }],
      conflicts: [
        {
          key: 'server',
          name: 'Server',
          existing_id: SERVER.id,
          existing_name: 'Server',
          things_count: 2,
          keep_both_name: 'Server 2',
          replace_drops: ['Old'],
          updated_at: '2026-11-20T10:00:00Z',
        },
      ],
      builtin: [],
    })
    button('Preview', dialog() ?? document).click()
    await flushPromises()

    const sent = api.previewClassImport.mock.calls[0]?.[0]
    expect(sent.classes[0].fields[0].default).toBe('no')
    expect(text(dialog())).toContain('1 will be created, 1 conflict')
    expect(text(dialog())).toContain('Yours: Server · 2 things')

    await choose('Server: what to do', 'replace')
    expect(text(dialog())).toContain('Replace deletes Old and the values things hold in it')
    await choose('Server: what to do', 'keep_both')
    expect(text(dialog())).toContain('Added as “Server 2”')

    api.importClasses.mockResolvedValue({
      created: [
        { key: 'server_2', name: 'Server 2' },
        { key: 'watcher', name: 'Watcher' },
      ],
      replaced: [],
      skipped: [],
      builtin: [],
      added_fields: [],
    })
    api.classes.mockClear()
    button('Import', dialog() ?? document).click()
    await flushPromises()

    // The choice goes with the class as the preview showed it.
    expect(api.importClasses).toHaveBeenCalledWith(
      sent,
      { server: { choice: 'keep_both', updated_at: '2026-11-20T10:00:00Z' } },
      true,
      {},
    )
    expect(dialog()).toBeNull()
    expect(text(document.body)).toContain('Classes imported: 2 created')
    expect(api.classes).toHaveBeenCalled()
  })

  it('looks again when a class changed after the preview, keeping the choices made', async () => {
    await open()
    await paste(PASTED)
    const conflict = (updatedAt: string, drops: string[]) => ({
      create: [],
      conflicts: [
        {
          key: 'server',
          name: 'Server',
          existing_id: SERVER.id,
          existing_name: 'Server',
          things_count: 2,
          keep_both_name: 'Server 2',
          replace_drops: drops,
          updated_at: updatedAt,
        },
      ],
      builtin: [],
    })
    api.previewClassImport.mockResolvedValueOnce(conflict('2026-11-20T10:00:00Z', ['Old']))
    button('Preview', dialog() ?? document).click()
    await flushPromises()
    await choose('Server: what to do', 'replace')

    api.importClasses.mockRejectedValueOnce(
      new ApiError(
        new Response(null, { status: 409 }),
        'Conflict',
        {
          detail: {
            code: 'class.stale',
            message: 'These classes changed after the preview: look at the preview again',
            params: { classes: 'Server' },
          },
        },
        'POST',
      ),
    )
    api.previewClassImport.mockResolvedValueOnce(
      conflict('2026-11-25T12:00:00Z', ['Old', 'Serial']),
    )
    button('Import', dialog() ?? document).click()
    await flushPromises()

    expect(text(dialog())).toContain('These classes changed after the preview')
    expect(text(dialog())).toContain('Replace deletes Old, Serial')
    api.importClasses.mockResolvedValueOnce({
      created: [],
      replaced: [],
      skipped: [],
      builtin: [],
      added_fields: [],
    })
    button('Import', dialog() ?? document).click()
    await flushPromises()
    expect(api.importClasses).toHaveBeenLastCalledWith(
      expect.anything(),
      { server: { choice: 'replace', updated_at: '2026-11-25T12:00:00Z' } },
      true,
      {},
    )
  })

  it('asks Add or Skip for each new field of a built-in class, and sends the choices', async () => {
    await open()
    await paste(PASTED)
    const field = (key: string, name: string, state: string, reason: string | null = null) => ({
      key,
      name,
      type: 'text',
      state,
      reason,
    })
    api.previewClassImport.mockResolvedValue({
      create: [],
      conflicts: [],
      builtin: [
        {
          block: 'details',
          name: 'Details',
          fields: [
            field('colour', 'Colour', 'here'),
            field('weight', 'Weight', 'new'),
            field('tag', 'Tag', 'new'),
          ],
          unknown: [],
        },
        {
          block: 'purchase',
          name: 'Purchase & warranty',
          fields: [
            field('receipt', 'Receipt', 'clash', 'Purchase & warranty has a number field Receipt'),
          ],
          unknown: [],
        },
      ],
    })
    button('Preview', dialog() ?? document).click()
    await flushPromises()

    const details = dialog()?.querySelector('[aria-label="Details: fields"]')
    expect(text(details as Element)).toContain('Colour')
    expect(text(details as Element)).toContain('Already here')
    expect(text(dialog())).toContain('Skipped: Purchase & warranty has a number field Receipt')
    // Only a new field is asked about, Add first.
    const asked = (wrapper?.findAllComponents(SegmentedPicker) ?? []).map((one) => [
      String(one.props('ariaLabel')),
      one.props('modelValue'),
      (one.props('options') as { label: string }[]).map((option) => option.label),
    ])
    expect(asked).toEqual([
      ['Details → Weight: add or skip', 'add', ['Add', 'Skip']],
      ['Details → Tag: add or skip', 'add', ['Add', 'Skip']],
    ])
    await choose('Details → Tag: add or skip', 'skip')

    api.importClasses.mockResolvedValue({
      created: [],
      replaced: [],
      skipped: [],
      builtin: ['details', 'purchase'],
      added_fields: [{ block: 'details', key: 'weight', name: 'Weight' }],
    })
    button('Import', dialog() ?? document).click()
    await flushPromises()

    expect(api.importClasses).toHaveBeenCalledWith(expect.anything(), {}, true, {
      details: { weight: 'add', tag: 'skip' },
      purchase: {},
    })
    expect(text(document.body)).toContain('Classes imported: 1 built-in field added')
  })

  it('takes YAML only: the field has no YAML ⇄ JSON switch', async () => {
    await open()
    await paste(PASTED)
    const pickers = (wrapper?.findAllComponents(SegmentedPicker) ?? []).map((one) =>
      String(one.props('ariaLabel')),
    )
    expect(pickers).not.toContain('Text format')
    expect(text(dialog())).not.toMatch(/json/i)
  })

  it('shows a file of another version as the problem, and asks the server nothing', async () => {
    await open()
    await paste('kind: classes\nversion: 6\nclasses: []\n')
    expect(text(dialog())).toContain('The file is version 6 of the classes format')
    expect(button('Preview', dialog() ?? document).disabled).toBe(true)
    expect(api.previewClassImport).not.toHaveBeenCalled()
  })

  it('names the server’s refusal of the file', async () => {
    await open()
    await paste(PASTED)
    api.previewClassImport.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 422 }),
        'Unprocessable',
        {
          detail: {
            code: 'class.file_reference_outside',
            message:
              'Server → CPU follows phone.price, which is not in the file: export the classes it refers to together with it',
            params: {},
          },
        },
        'POST',
      ),
    )
    button('Preview', dialog() ?? document).click()
    await flushPromises()
    expect(text(dialog())).toContain('follows phone.price, which is not in the file')
    expect(api.importClasses).not.toHaveBeenCalled()
  })
})
