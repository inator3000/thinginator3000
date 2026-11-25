// An import as the API answers it: a Thinginator export's, ready to start.
import type { ThingImport } from '../../src/api/contracts'

export const ID = '019a0000-0000-7000-8000-000000000001'

export const emptyResult = {
  places: 0,
  things: 0,
  photos: 0,
  documents: 0,
  maintenance: 0,
  history: 0,
  classes_created: 0,
  classes_matched: 0,
  tags_created: 0,
  already_imported: 0,
  renumbered: 0,
  skipped_conflicts: 0,
  files_skipped: 0,
  stored_bytes: 0,
  warnings: [],
}

export function job(overrides: Partial<ThingImport> = {}): ThingImport {
  return {
    id: ID,
    source: 'thinginator',
    status: 'ready',
    file_name: 'Сервер.zip',
    size_bytes: 1024 * 1024,
    conflict_policy: 'renumber',
    currency: null,
    tags: [],
    destination_id: null,
    preview: {
      counts: {
        places: 1,
        things: 3,
        photos: 2,
        documents: 1,
        tags: 2,
        maintenance: 0,
        history: 9,
      },
      new_tags: 1,
      already_imported: 0,
      asset_id_conflicts: 2,
      known_things: 0,
      custom_fields: 0,
      skipped_thumbnails: 0,
      exported_at: '2026-11-01T10:00:00+00:00',
      warnings: [],
      classes: [
        { exported_name: 'Сервер', name: 'Сервер (2)', matched: false },
        { exported_name: 'Лампа', name: 'Лампа', matched: false },
        { exported_name: 'Пам’ять', name: 'Пам’ять', matched: true },
      ],
      builtin: [],
      app_version: '0.1.0+1.gabc',
    },
    result: { ...emptyResult },
    done: 0,
    total: 4,
    error: null,
    created_at: '2026-11-01T11:00:00Z',
    finished_at: null,
    ...overrides,
  }
}
