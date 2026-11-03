import { inject, type InjectionKey, type Ref, provide, ref } from 'vue'
import type { Thing } from '../api/contracts'

// The Thing page reads most of the time and is edited now and then: in view
// mode a card shows what is recorded and nothing else (no pencil, no empty
// fields, no empty cards); the header's "Edit mode" switch opens it all up.
const KEY: InjectionKey<Ref<boolean>> = Symbol('thing-edit-mode')

export function provideEditMode(edit: Ref<boolean>) {
  provide(KEY, edit)
}

/** Whether the page is in edit mode. A card on its own (a test, a preview) is always editable. */
export function useEditMode(): Ref<boolean> {
  return inject(KEY, null) ?? ref(true)
}

/** A Thing with nothing recorded but its name: a view mode would show an empty page, so it opens in edit mode. */
export function isBare(thing: Thing): boolean {
  const fields = [...thing.builtin_fields.details, ...thing.builtin_fields.purchase]
  return (
    !thing.manufacturer &&
    !thing.model &&
    !thing.serial_number &&
    thing.quantity <= 1 &&
    !thing.purchased_at &&
    !thing.price &&
    !thing.vendor &&
    !thing.warranty_until &&
    !thing.notes &&
    !thing.tags.length &&
    fields.every((field) => field.value === null) &&
    !thing.applied_classes.length &&
    !(thing.photos_count ?? 0) &&
    !(thing.documents_count ?? 0)
  )
}
