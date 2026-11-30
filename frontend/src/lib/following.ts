// A field that follows another, in a form that makes or edits a Thing: it
// shows what Save leaves in it. Once the form changes the source, that is the
// source's new value (the server writes it into a field still following);
// until then, the value it holds. Changed by hand in the form, it follows no
// longer: it keeps what was typed, and Save sends that (which stops it
// following on the Thing). A field still following is never sent: the server
// fills it, so sending it would count as a change by hand.
import { reactive, watch } from 'vue'
import type { BlockField } from './thingFormBlocks'

/** What a field follows: another field (`field_id`) or a built-in column. */
export type FollowSource = { field_id?: string | null; column?: string | null }

/** A source as the form holds it: whether Save changes it, and its value then. */
export type SourceState = { changed: boolean; value: string }

export function useFollowing(options: {
  /** The fields the form shows. */
  fields: () => readonly BlockField[]
  /** The form's values by field id, changed in place by its inputs. */
  values: () => Record<string, string>
  /** What a field holds before this form changes anything. */
  stored: (id: string) => string
  /** Where the follower's source stands in the form. */
  source: (follows: FollowSource, follower: BlockField) => SourceState
}) {
  // Changed by hand in this form: it no longer follows here.
  const edited = reactive(new Set<string>())
  const following = (field: BlockField) =>
    !!field.follows && !field.unfollowed && !edited.has(field.id)
  const shown = (field: BlockField) => {
    const source = options.source(field.follows as FollowSource, field)
    return source.changed ? source.value : options.stored(field.id)
  }

  // Only a field already in the form moves: one that comes in (a class added)
  // starts as the form fills it, with its default.
  watch(
    () =>
      options
        .fields()
        .filter(following)
        .map((field) => ({
          id: field.id,
          shown: shown(field),
          value: options.values()[field.id] ?? '',
        })),
    (now, before) => {
      const was = new Map((before ?? []).map((entry) => [entry.id, entry]))
      const values = options.values()
      for (const entry of now) {
        const old = was.get(entry.id)
        if (!old) continue
        if (entry.shown !== old.shown) {
          if (entry.value !== entry.shown) values[entry.id] = entry.shown
        } else if (entry.value !== old.value && entry.value !== entry.shown) {
          edited.add(entry.id)
        }
      }
    },
  )

  return {
    /** It still follows here: Save leaves it to the server. */
    following,
    /** A fresh form: nothing changed by hand yet. */
    restart: () => edited.clear(),
  }
}
