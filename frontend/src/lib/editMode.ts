import { computed, inject, type InjectionKey, type Ref, provide, ref } from 'vue'
import { useStoredChoice } from '@inator3000/ui-kit/v2'

// The Thing page reads most of the time and is edited now and then: in view
// mode a card shows what is recorded and nothing else (no pencil, no empty
// fields, no empty cards); the header's "Edit mode" switch opens it all up.
const KEY: InjectionKey<Ref<boolean>> = Symbol('thing-edit-mode')
// Whether the user may change anything here at all: a viewer of the
// workspace reads the page and is offered nothing that writes.
const CAN_EDIT: InjectionKey<boolean> = Symbol('thing-can-edit')

export function provideCanEdit(canEdit: boolean) {
  provide(CAN_EDIT, canEdit)
}

/** Whether the user may edit. A card on its own (a test, a preview) may. */
export function useCanEdit(): boolean {
  return inject(CAN_EDIT, true)
}

export function provideEditMode(edit: Ref<boolean>) {
  provide(KEY, edit)
}

/** Whether the page is in edit mode. A card on its own (a test, a preview) is always editable. */
export function useEditMode(): Ref<boolean> {
  return inject(KEY, null) ?? ref(true)
}

/** The "Edit mode" switch as the user left it: one choice for every page that
 * has the switch, kept by this browser across pages and visits. Off at first. */
export function useEditModeChoice(): Ref<boolean> {
  const choice = useStoredChoice('thinginator.editMode', ['off', 'on'], 'off')
  return computed({
    get: () => choice.value === 'on',
    set: (on: boolean) => {
      choice.value = on ? 'on' : 'off'
    },
  })
}
