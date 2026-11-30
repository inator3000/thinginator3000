import { api } from '../api/client'
import { builtinSections, type QueryVocabulary } from './thingQuery'

/** What a search box suggests: the workspace's classes with their fields,
 * its tags and its places' names. Keys are suggested without it; a failure
 * leaves names out until the next look. */
export async function loadQueryVocabulary(): Promise<QueryVocabulary> {
  try {
    const [classes, tags, tree, builtins] = await Promise.all([
      api.classes(),
      api.tags(),
      api.placeTree(),
      api.builtinClasses().catch(() => null),
    ])
    return {
      classes: classes.items.map((item) => ({ name: item.name, fields: item.fields })),
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
      sections: builtins ? builtinSections(builtins.items) : {},
    }
  } catch {
    return { classes: [], tags: [], places: [] }
  }
}
