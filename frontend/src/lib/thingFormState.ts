// The Thing form's state: the draft and everything around it (place, classes,
// field values, blocks taken off), what it offers in its pickers, whether it
// holds a change, and the one request Save sends (a new Thing's photos and
// documents follow it).
import { computed, ref, watch, type Ref } from 'vue'
import { isApiError, isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { useToast } from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { BuiltinBlock, Thing, ThingClass, ThingRef } from '../api/contracts'
import {
  hiddenColumns as builtinHiddenColumns,
  purchaseShownOnCreate,
  withoutBlocks,
} from './builtin'
import { currencyChoices as currencyChoicesFor } from './currency'
import { createPayload, draftFrom, emptyDraft, patchPayload, type ThingDraft } from './thingForm'
import {
  appliedStart,
  changedValues,
  classChanges,
  classDefaults,
  classCleared as classClearedText,
  formClasses as formClassesOf,
  formErrors,
  numberErrors,
  openingValues,
  refusedField,
  savedValues,
  storedBuiltinValues,
  type FormClass,
  type BlockField,
} from './thingFormBlocks'
import { fileKey, orderedFiles, savedOrder } from './photoList'
import { uploadEach } from './uploads'
import { useSettingsStore } from '../stores/settings'
import { saveFailureMessage } from './saveFailure'
import { renderName } from './nameTemplates'
import { type FollowSource, useFollowing } from './following'

/** A built-in column's value in the draft, as a field following it takes it. */
function columnText(draft: ThingDraft, column: string): string {
  const value = (draft as Record<string, unknown>)[column]
  return value === null || value === undefined ? '' : String(value).trim()
}

export type ThingFormSource = {
  /** The Thing being edited; none to add one. */
  thing: Thing | null
  /** Where a new Thing goes ("Add inside"); none lets the form pick a place. */
  parent: ThingRef | null
  /** Start values for a new Thing. */
  initial: Partial<ThingDraft>
  /** Where a new Thing starts out, still changeable: the place's path, the place last. */
  initialPlace?: ThingRef[]
  /** The classes a new Thing starts with. */
  initialClasses?: string[]
}

export function useThingFormState(
  source: ThingFormSource,
  show: Ref<boolean>,
  onSaved: (thing: Thing) => void,
  /** "Add and add another" added this one: the form stays open for the next. */
  onAddedAnother: (thing: Thing) => void = () => {},
) {
  const settings = useSettingsStore()
  const draft = ref<ThingDraft>(emptyDraft(settings.defaultCurrency))
  // Set when the user picks a currency: the workspace's default, read late, then leaves it alone.
  const currencyPicked = ref(false)
  const currencyChoices = computed(() => currencyChoicesFor(draft.value.currency))
  const parentId = ref<string | null>(null)
  const saving = ref(false)
  const failure = ref('')
  const touched = ref(false)
  const tagOptions = ref<{ label: string; value: string }[]>([])
  // The chosen place's path from the top, the place last, for the form to show.
  const parentPath = ref<ThingRef[]>([])
  const classes = ref<ThingClass[]>([])
  const classIds = ref<string[]>([])
  const fieldValues = ref<Record<string, string>>({})
  // The label a new Thing gets when the field is left empty.
  const nextAsset = ref('')
  // A new Thing's photos and documents, sent one by one once it exists (an
  // edited Thing's new photos too, once it is saved); how far that got.
  const photos = ref<File[]>([])
  // An edited Thing's photos taken off in the form: Save deletes them.
  const removedPhotos = ref<string[]>([])
  // The photos' order as the user left it (saved ids and picked files'
  // keys, the first the cover); empty, as it was. How each picked photo's
  // upload goes while Save sends it.
  const photoOrder = ref<string[]>([])
  const photoUploads = ref<
    Record<string, { state: 'waiting' | 'busy' | 'done' | 'error'; message?: string }>
  >({})
  const photoProgress = ref('')
  const documents = ref<File[]>([])
  const documentProgress = ref('')
  // The Thing "Add and add another" added last, said above the emptied form.
  const added = ref<Thing | null>(null)
  const toast = useToast()

  const editing = computed(() => !!source.thing)
  // The server refused the currency sent (one saved before only ISO 4217
  // codes were taken): said on the field until another is picked.
  const refusedCurrency = ref('')
  watch(
    () => draft.value.currency,
    () => (refusedCurrency.value = ''),
  )
  const errors = computed(() => {
    const found = touched.value ? formErrors(draft.value, removed.value) : {}
    return refusedCurrency.value && !found.currency
      ? { ...found, currency: refusedCurrency.value }
      : found
  })
  // Only the built-in classes the Thing shows. A new place starts without
  // Purchase & warranty; set as the form opens and as "It is a place" flips,
  // never while a purchase field is being typed in.
  const detailsShown = computed(() => source.thing?.details_shown ?? true)
  const newPurchaseShown = ref(true)
  const purchaseShown = computed(() =>
    source.thing ? source.thing.purchase_shown : newPurchaseShown.value,
  )
  watch(
    () => draft.value.is_place,
    () => {
      newPurchaseShown.value = purchaseShownOnCreate(draft.value)
    },
  )
  const classOptions = computed(() =>
    classes.value.map((cls) => ({ label: cls.name, value: cls.id })),
  )
  // Details or Purchase & warranty taken off with its ×: Save removes it.
  const removed = ref<Record<BuiltinBlock, boolean>>({ details: false, purchase: false })

  // The workspace's custom fields of each built-in class, after its own fields;
  // the values they hold now; the built-in fields its pages leave out.
  const builtinFields = ref<Record<BuiltinBlock, BlockField[]>>({ details: [], purchase: [] })
  // Each block's fields in the workspace's order, built-in and custom mixed.
  const builtinOrder = ref<Record<BuiltinBlock, string[]>>({ details: [], purchase: [] })
  const builtinStored = ref<Record<string, string>>({})
  const hiddenColumns = ref<string[]>([])
  const shows = (column: string) => !hiddenColumns.value.includes(column)
  const blockShown = (block: BuiltinBlock) =>
    (block === 'details' ? detailsShown.value : purchaseShown.value) && !removed.value[block]
  // One block per class: those the Thing carries, in their order, then those
  // picked here. A carried class taken off folds until Save; one picked here just goes.
  // A column's value before this form: the Thing's, none on a new one.
  const columnBefore = (column: string) =>
    source.thing ? columnText(draftFrom(source.thing, settings.defaultCurrency), column) : ''
  // A source's value before this save: what its block holds (a class added
  // here: its default), a built-in block's custom field's, a column's.
  const sourceBefore = (follows: FollowSource, blocks: readonly FormClass[]) => {
    if (follows.column) return columnBefore(follows.column)
    const id = follows.field_id ?? ''
    return (
      builtinStored.value[id] ??
      blocks.find((block) => block.fields.some((field) => field.id === id))?.stored[id] ??
      ''
    )
  }
  const formClasses = computed<FormClass[]>(() => {
    const blocks = formClassesOf(source.thing?.applied_classes ?? [], classIds.value, classes.value)
    // A class added here starts as the server applies it: a field that
    // follows another with the source's value, else its default.
    return blocks.map((block) =>
      block.applied
        ? block
        : {
            ...block,
            stored: appliedStart(block.fields, block.stored, (follows) =>
              sourceBefore(follows, blocks),
            ),
          },
    )
  })
  const kept = (block: FormClass) => classIds.value.includes(block.id)

  /** Defaults into the fields still empty. A form nobody has changed yet
   * stays unchanged: what arrives with it is not the user's edit. */
  function fillDefaults(defaults: Record<string, string>) {
    const entries = Object.entries(defaults).filter(([id]) => !fieldValues.value[id]?.trim())
    if (!entries.length) return
    const untouched = opened.value !== '' && !dirty.value
    fieldValues.value = { ...fieldValues.value, ...Object.fromEntries(entries) }
    if (untouched) opened.value = snapshot()
  }
  // A class the form adds starts with its fields' defaults, as Save applies it.
  watch(
    () =>
      formClasses.value
        .filter((block) => !block.applied)
        .map((block) => block.id)
        .join(),
    (_now, before) => {
      const was = new Set((before ?? '').split(','))
      const fresh = formClasses.value.filter((block) => !block.applied && !was.has(block.id))
      fillDefaults(Object.assign({}, ...fresh.map((block) => block.stored)))
    },
  )
  // The text and number fields the form shows: the built-in blocks' shown, the classes' kept.
  const shownFields = computed<BlockField[]>(() => [
    ...(['details', 'purchase'] as const)
      .filter(blockShown)
      .flatMap((block) => builtinFields.value[block]),
    ...formClasses.value.filter(kept).flatMap((block) => block.fields),
  ])
  // What each field holds before the form changes anything: a carried class's
  // values, an added class's and a built-in block's defaults.
  const storedValue = (id: string) =>
    builtinStored.value[id] ??
    formClasses.value.find((block) => block.fields.some((field) => field.id === id))?.stored[id] ??
    ''
  // A field that follows another shows the value Save leaves in it, as the
  // source is typed; it is not sent while it follows (the server fills it).
  const following = useFollowing({
    fields: () => shownFields.value,
    values: () => fieldValues.value,
    stored: storedValue,
    source: (follows) => {
      // The source as it is now and as it was before this form: Save sends a
      // column that differs from the Thing's, a field that differs from what
      // it holds (`changedValues`); the server copies it into the follower.
      let now: string
      let was: string
      let filled = false
      if (follows.column) {
        now = columnText(draft.value, follows.column)
        was = columnBefore(follows.column)
      } else {
        const id = follows.field_id ?? ''
        if (!shownFields.value.some((field) => field.id === id))
          return { changed: false, value: '' }
        now = (fieldValues.value[id] ?? '').trim()
        was = storedValue(id)
        // A source in a class this Save adds is filled with its default,
        // which the server passes on to every follower the Thing has (one
        // of a class it carries too), as any change of the source.
        filled = formClasses.value.some(
          (block) => !block.applied && block.fields.some((field) => field.id === id),
        )
      }
      return { changed: now !== was || (filled && now !== ''), value: now }
    },
  })
  // The field a Save the server refused named, said at that field until its value changes.
  const refused = ref<{ id: string; message: string; value: string | undefined } | null>(null)
  /** The class fields' errors by field id: a number that is no number (once
   * Save was pressed, then as typed), the field the server refused. */
  const fieldErrors = computed<Record<string, string>>(() => {
    const found = touched.value ? numberErrors(shownFields.value, fieldValues.value) : {}
    const server = refused.value
    if (server && !found[server.id] && fieldValues.value[server.id] === server.value)
      found[server.id] = server.message
    return found
  })
  /** What the notice under the form says of them: each field by its name. */
  const fieldSummary = computed(() => Object.values(fieldErrors.value).join('. '))
  const classCleared = (block: FormClass) => classClearedText(block, fieldValues.value)
  // The name a Thing left unnamed gets, as Save would give it: its first class's
  // template (classes it carries keep their order, those added follow).
  const autoName = computed(() => {
    const carried = (source.thing?.classes ?? []).map((cls) => cls.id)
    const order = [
      ...carried.filter((id) => classIds.value.includes(id)),
      ...classIds.value.filter((id) => !carried.includes(id)),
    ]
    const first = classes.value.find((cls) => cls.id === order[0]) ?? null
    const details = !removed.value.details
    const values = Object.fromEntries(
      (first?.fields ?? []).map((field) => [
        field.name,
        fieldValues.value[field.id]?.trim() || null,
      ]),
    )
    return renderName(
      first?.name_template,
      first?.name ?? null,
      details
        ? {
            manufacturer: draft.value.manufacturer.trim(),
            model: draft.value.model.trim(),
            serial_number: draft.value.serial_number.trim(),
          }
        : {},
      first?.fields ?? [],
      values,
    )
  })

  function removeClassBlock(id: string) {
    classIds.value = classIds.value.filter((item) => item !== id)
  }

  function undoClassBlock(id: string) {
    if (!classIds.value.includes(id)) classIds.value = [...classIds.value, id]
  }

  function pickCurrency(value: string | number | null) {
    if (typeof value !== 'string') return
    draft.value.currency = value
    currencyPicked.value = true
  }

  async function loadNextAsset() {
    try {
      nextAsset.value = (await api.nextAssetId()).asset_label ?? ''
    } catch {
      // Only the placeholder goes; the server still hands out the number.
    }
  }

  async function loadChoices() {
    try {
      const [tags, classList, builtins] = await Promise.all([
        api.tags(),
        api.classes(),
        // An edited Thing brings its own; a new one takes the workspace's, or
        // without them the form offers the built-in fields alone.
        editing.value ? null : api.builtinClasses().catch(() => null),
      ])
      tagOptions.value = tags.map((tag) => ({ label: tag.name, value: tag.name }))
      classes.value = classList.items
      if (builtins) {
        for (const cls of builtins.items) {
          builtinFields.value[cls.key] = cls.custom_fields
          builtinOrder.value[cls.key] = cls.order
        }
        hiddenColumns.value = builtinHiddenColumns(builtins.items)
        // A new Thing's built-in blocks start with their custom fields' defaults,
        // as the server writes them for the blocks it shows.
        const defaults = Object.assign(
          {},
          ...builtins.items.map((cls) => classDefaults({ fields: cls.custom_fields })),
        ) as Record<string, string>
        builtinStored.value = defaults
        // Shown with the new Thing's classes, a following custom field starts
        // with its source's value, as the server fills it (`appliedStart`).
        const custom = builtins.items.flatMap((cls) => cls.custom_fields)
        const start = appliedStart(custom, defaults, (follows) =>
          sourceBefore(follows, formClasses.value),
        )
        builtinStored.value = start
        fillDefaults(start)
      }
    } catch {
      // The pickers stay empty; typing a tag still works.
    }
  }

  // What the user can change, as the form opened: Escape, the mask, a swipe or
  // Cancel ask before throwing a change away (the kit's Modal `dirty`).
  function snapshot() {
    return JSON.stringify([
      draft.value,
      parentId.value,
      classIds.value,
      // As Save sees them: a field typed into and emptied again is no change.
      savedValues(fieldValues.value),
      removed.value,
      photos.value.map((file) => [file.name, file.size]),
      removedPhotos.value,
      photoOrder.value,
      documents.value.map((file) => [file.name, file.size]),
    ])
  }
  const opened = ref('')
  const dirty = computed(() => show.value && opened.value !== '' && snapshot() !== opened.value)

  watch(show, (open) => {
    if (!open) return
    const thing = source.thing
    added.value = null
    failure.value = ''
    touched.value = false
    refusedCurrency.value = ''
    refused.value = null
    draft.value = thing
      ? draftFrom(thing, settings.defaultCurrency)
      : emptyDraft(settings.defaultCurrency, source.initial)
    newPurchaseShown.value = purchaseShownOnCreate(draft.value)
    currencyPicked.value = false
    void settings.load().then(() => {
      // A new Thing starts with the workspace's default classes, unless it
      // opened with classes of its own or as a place.
      if (source.thing || source.initialClasses?.length || draft.value.is_place) return
      if (classIds.value.length || !settings.defaultClassIds.length) return
      const untouched = !dirty.value
      classIds.value = [...settings.defaultClassIds]
      if (untouched) opened.value = snapshot()
    })
    void settings.load().then(() => {
      if (currencyPicked.value || (source.thing && source.thing.currency)) return
      if (!source.thing && source.initial.currency) return
      const untouched = !dirty.value
      draft.value.currency = settings.defaultCurrency
      // The workspace's currency arriving late is not a change of the user's.
      if (untouched) opened.value = snapshot()
    })
    const startPlace = thing || source.parent ? [] : (source.initialPlace ?? [])
    parentId.value = thing
      ? thing.parent_id
      : (source.parent?.id ?? startPlace[startPlace.length - 1]?.id ?? null)
    parentPath.value = [...startPlace]
    classIds.value = thing
      ? thing.applied_classes.map((applied) => applied.id)
      : [...(source.initialClasses ?? [])]
    builtinFields.value = {
      details: thing?.builtin_fields.details ?? [],
      purchase: thing?.builtin_fields.purchase ?? [],
    }
    builtinOrder.value = {
      details: thing?.builtin_order?.details ?? [],
      purchase: thing?.builtin_order?.purchase ?? [],
    }
    builtinStored.value = storedBuiltinValues(thing)
    hiddenColumns.value = thing ? [...thing.hidden_fields] : []
    fieldValues.value = openingValues(thing)
    following.restart()
    removed.value = { details: false, purchase: false }
    photos.value = []
    removedPhotos.value = []
    photoOrder.value = []
    photoUploads.value = {}
    photoProgress.value = ''
    documents.value = []
    documentProgress.value = ''
    opened.value = snapshot()
    nextAsset.value = ''
    void loadChoices()
    if (!thing) void loadNextAsset()
  })

  // The next Thing after one "Add and add another" added: the choices that
  // hold for a run of Things (its place, classes, status, whether it is a
  // place, tags, currency, the blocks taken off) stay; what is the one Thing's
  // own (name, number, notes, photos, documents, details, purchase, the
  // classes' values) starts empty again. Nothing typed yet: no change to lose.
  function startAnother(saved: Thing) {
    const kept = draft.value
    draft.value = {
      ...emptyDraft(kept.currency),
      status: kept.status,
      is_place: kept.is_place,
      tags: [...kept.tags],
    }
    newPurchaseShown.value = purchaseShownOnCreate(draft.value)
    fieldValues.value = {
      ...openingValues(null),
      // The classes and blocks kept start with their defaults again.
      ...builtinStored.value,
      ...Object.assign({}, ...formClasses.value.map((block) => block.stored)),
    }
    following.restart()
    photos.value = []
    photoOrder.value = []
    photoUploads.value = {}
    photoProgress.value = ''
    documents.value = []
    documentProgress.value = ''
    touched.value = false
    added.value = saved
    opened.value = snapshot()
    nextAsset.value = ''
    void loadNextAsset()
  }

  async function save(options: { another?: boolean } = {}) {
    touched.value = true
    if (Object.keys(formErrors(draft.value, removed.value)).length) return
    if (Object.keys(fieldErrors.value).length) return
    saving.value = true
    failure.value = ''
    refused.value = null
    // One request either way: the server saves the whole form in one
    // transaction, the blocks taken off included, or nothing of it.
    try {
      let saved: Thing
      // The class values Save sends: those changed, of the classes the Thing
      // keeps and of the built-in classes it shows; none still following.
      const values = changedValues(
        fieldValues.value,
        [
          ...(['details', 'purchase'] as const)
            .filter(blockShown)
            .map((block) => ({ fields: builtinFields.value[block], stored: builtinStored.value })),
          ...formClasses.value.filter(kept),
        ].map((group) => ({
          ...group,
          fields: group.fields.filter((field) => !following.following(field)),
        })),
      )
      if (source.thing) {
        const applied = source.thing.applied_classes.map((block) => block.id)
        saved = await api.updateThing(source.thing.id, {
          ...withoutBlocks(patchPayload(draft.value, source.thing), removed.value),
          // Only the classes taken off or added: one applied elsewhere meanwhile stays.
          ...classChanges(applied, classIds.value),
          ...(values.length ? { field_values: values } : {}),
        })
        // The Thing is saved: the photos taken off go, then the new ones come
        // in (into the room the removed ones left).
        await removePhotos(saved, removedPhotos.value)
        await addPhotos(saved, 'saved')
      } else {
        saved = await api.createThing({
          ...withoutBlocks(createPayload(draft.value, parentId.value || null), removed.value),
          class_ids: classIds.value,
          // A default emptied in the form is sent as null: the server would write it.
          field_values: values,
        })
        await addPhotos(saved, 'added')
        await addFiles(saved, documents.value, 'document', documentProgress)
      }
      if (options.another && !source.thing) {
        startAnother(saved)
        onAddedAnother(saved)
      } else onSaved(saved)
    } catch (error) {
      const field =
        isApiError(error) && error.status === 422
          ? refusedField(shownFields.value, (error.body as { detail?: unknown } | null)?.detail)
          : null
      // A field the server named is said at that field, and by its name under the form.
      if (field) refused.value = { ...field, value: fieldValues.value[field.id] }
      else failure.value = saveFailureMessage(error, 'The thing could not be saved')
      refusedCurrency.value = currencyRefused(error) ? 'Pick a currency from the list' : ''
    } finally {
      saving.value = false
    }
  }

  // The Thing is saved by now: a photo that does not go is said, never a
  // reason to save it again. One already gone is what was asked.
  async function removePhotos(thing: Thing, ids: readonly string[]) {
    let failed = 0
    for (const id of ids) {
      try {
        await api.deletePhoto(thing.id, id)
      } catch (error) {
        if (!isNotFoundFailure(error)) failed += 1
      }
    }
    if (!failed) return
    toast.warning(
      `${thing.name} was saved, but ${failed === 1 ? 'a photo' : `${failed} photos`} could not be deleted. Delete ${failed === 1 ? 'it' : 'them'} on its page.`,
      { duration: 0 },
    )
  }

  // The picked photos go up in the order the user put them, each row saying
  // how its upload goes; then, if the user moved any, the Thing's photos are
  // put in that order (an upload goes last on the server).
  async function addPhotos(thing: Thing, done: 'added' | 'saved') {
    const files = orderedFiles(photos.value, photoOrder.value)
    if (!files.length && !photoOrder.value.length) return
    const uploaded = new Map<string, string>()
    photoUploads.value = Object.fromEntries(
      files.map((file) => [fileKey(file), { state: 'waiting' as const }]),
    )
    const track = (file: File, state: 'busy' | 'done' | 'error', message?: string) => {
      photoUploads.value = { ...photoUploads.value, [fileKey(file)]: { state, message } }
    }
    await addFiles(thing, files, 'photo', photoProgress, done, async (file) => {
      track(file, 'busy')
      try {
        const photo = await api.uploadPhoto(thing.id, file)
        if (photo?.id) uploaded.set(fileKey(file), photo.id)
        track(file, 'done')
        return photo
      } catch (error) {
        track(file, 'error', requestFailureMessage(error, 'Could not be added'))
        throw error
      }
    })
    if (photoOrder.value.length) await orderPhotos(thing, uploaded)
  }

  // The Thing is saved by now: an order that does not go is said, never a
  // reason to save it again.
  async function orderPhotos(thing: Thing, uploaded: ReadonlyMap<string, string>) {
    try {
      const current = (await api.photos(thing.id)).items.map((photo) => photo.id)
      const next = savedOrder(photoOrder.value, uploaded, removedPhotos.value, current)
      if (next) await api.reorderPhotos(thing.id, next)
    } catch {
      toast.warning(
        `${thing.name} was saved, but its photos could not be put in order. Order them on its page.`,
        { duration: 0 },
      )
    }
  }

  // The Thing exists by now: a file that does not go in is said, never a
  // reason to lose the Thing or to send it again. Its page takes it later.
  async function addFiles(
    thing: Thing,
    files: readonly File[],
    noun: 'photo' | 'document',
    progress: Ref<string>,
    done: 'added' | 'saved' = 'added',
    sendPhoto: (file: File) => Promise<unknown> = (file) => api.uploadPhoto(thing.id, file),
  ) {
    if (!files.length) return
    // As many as the workspace lets a Thing have, as its card counts them: the
    // rest are one "Only 20 more photos fit." rather than a refusal each.
    const listed = noun === 'photo' ? api.photos(thing.id) : api.documents(thing.id)
    const room = await listed.then(
      (loaded) => loaded.limit - loaded.items.length,
      () => files.length,
    )
    const { problems } = await uploadEach(
      files,
      room,
      noun,
      (file) => (noun === 'photo' ? sendPhoto(file) : api.uploadDocument(thing.id, file, {})),
      (text) => (progress.value = text),
    )
    if (!problems.length) return
    const count = problems.length
    toast.warning(
      `${thing.name} was ${done}, but ${count === 1 ? `a ${noun}` : `${count} ${noun}s`} did not go in (${problems.join('; ')}). Add ${count === 1 ? 'it' : 'them'} again on its page.`,
      // Read after the page has moved on to the new Thing: it stays until closed.
      { duration: 0 },
    )
  }

  return {
    autoName,
    photos,
    removedPhotos,
    photoOrder,
    photoUploads,
    photoProgress,
    documents,
    documentProgress,
    draft,
    currencyChoices,
    parentId,
    saving,
    failure,
    tagOptions,
    parentPath,
    classIds,
    fieldValues,
    nextAsset,
    editing,
    errors,
    fieldErrors,
    fieldSummary,
    detailsShown,
    purchaseShown,
    classOptions,
    removed,
    builtinFields,
    builtinOrder,
    shows,
    formClasses,
    kept,
    classCleared,
    removeClassBlock,
    undoClassBlock,
    pickCurrency,
    dirty,
    added,
    save,
  }
}

/** Whether the server's 422 names the currency as what it refused. */
function currencyRefused(error: unknown): boolean {
  if (!isApiError(error) || error.status !== 422) return false
  const detail = (error.body as { detail?: unknown } | null)?.detail
  return (
    Array.isArray(detail) &&
    detail.some((item) => (item as { loc?: unknown[] } | null)?.loc?.at(-1) === 'currency')
  )
}
