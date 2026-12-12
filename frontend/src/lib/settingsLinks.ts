import { type SettingsAnchor, settingsLink } from '@inator3000/ui-kit/v2'

// The settings of Settings → General a link can name (its `SettingsRow`'s
// `anchor`), and the dialog's search finds by name. The keys are stable: a
// hint on a page, an error and a message link to them.
export const GENERAL_ANCHORS: readonly SettingsAnchor[] = [
  { key: 'default-currency', label: 'Default currency', keywords: ['money', 'price'] },
  { key: 'warranty-soon', label: 'Warranty ends soon', keywords: ['warranties', 'days'] },
  {
    key: 'warranty-ended',
    label: 'Keep ended warranties on the dashboard',
    keywords: ['warranty', 'days'],
  },
  { key: 'default-search', label: 'Default search', keywords: ['things', 'query', 'filter'] },
  { key: 'default-classes', label: 'Default classes', keywords: ['new things', 'classes'] },
  {
    key: 'label-templates',
    label: 'Label templates',
    keywords: ['labels', 'niimbot', 'print', 'qr'],
  },
  { key: 'contents', label: 'Contents', keywords: ['import', 'export'] },
  { key: 'delete-workspace', label: 'Delete workspace' },
]

/** The Things page's default search, in Settings → General. */
export const DEFAULT_SEARCH_SETTING = settingsLink('general', 'default-search')
