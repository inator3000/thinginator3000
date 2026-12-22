import {
  createInatorApiContext,
  createKitRoutes,
  type ApiRequestOptions,
} from '@inator3000/ui-kit/api'
import { createSsoRoutes } from '@inator3000/ui-kit/v2'
import { todayKey } from '@inator3000/ui-kit/v2'
import type {
  LabelTemplate,
  LabelTemplates,
  ApiToken,
  AuthTokens,
  DemoInfo,
  BuiltinBlock,
  BuiltinClass,
  BuiltinClassInput,
  BuiltinFieldChoice,
  ClassResolution,
  ClassFile,
  ClassImported,
  ClassImportPreview,
  BulkResult,
  BulkSearchResult,
  ChildrenPolicy,
  ClassDeleted,
  HistoryKind,
  ClassInput,
  ClassUpdateInput,
  Dashboard,
  DashboardCard,
  DashboardCardInput,
  DashboardCardPatch,
  DashboardCardPreview,
  DashboardCards,
  DashboardGroupContent,
  DashboardGroupInput,
  DashboardChartContent,
  DashboardChartInput,
  DashboardChartPreview,
  DashboardDefinition,
  DashboardGroupPreview,
  DashboardImportInput,
  DashboardsDefinition,
  DashboardsImportInput,
  DashboardLayout,
  DashboardPage,
  DashboardPageInput,
  DashboardPagePatch,
  Dashboards,
  DocumentKind,
  DocumentList,
  DocumentPatch,
  LoginInput,
  MaintenanceEntry,
  Purchase,
  PurchaseInput,
  PurchaseList,
  PurchasePatch,
  PurchaseSaved,
  MaintenanceInput,
  MaintenanceList,
  MaintenancePatch,
  MaintenanceDone,
  MaintenanceDoneInput,
  MaintenanceSeries,
  MaintenanceSeriesPatch,
  MaintenanceSkipped,
  MaintenanceSummary,
  MaintenanceRule,
  MaintenanceRuleInput,
  MaintenanceRulePatch,
  MaintenanceRuleShow,
  MaintenanceRuleThingInput,
  MaintenanceRuleThingState,
  MaintenanceRuleThings,
  MaintenanceRules,
  WorkspaceMaintenancePage,
  Photo,
  PhotoList,
  PlaceNode,
  PlaceSummary,
  FieldValueInput,
  ImportList,
  ImportStart,
  RegisterInput,
  ScanSession,
  ScanSessionAdd,
  SlotCandidates,
  ListInput,
  ListItem,
  ListItems,
  ListPatch,
  ListReservations,
  ListShare,
  PublicList,
  PublicReservation,
  ReserveInput,
  ThingList,
  ThingListRef,
  Tag,
  TagDeleted,
  TagCreate,
  TagPatch,
  Thing,
  ThingClass,
  ThingDeleted,
  ThingDocument,
  ThingBulkInput,
  ThingSearch,
  ThingSearchBulkInput,
  ThingBulkEditInput,
  BulkEditResult,
  BulkEditUndo,
  ThingEventPage,
  ThingImport,
  ThingInput,
  ThingListQuery,
  ThingChildren,
  ThingChildrenQuery,
  WorkspaceMaintenanceQuery,
  FreeAssetIds,
  NextAssetId,
  ShopSuggestion,
  ThingPage,
  ThingPatch,
  ThingsInside,
  ThingStatus,
  User,
  WorkspaceDetail,
  WorkspaceHolding,
  WorkspaceItemKind,
  WorkspaceInviteCreated,
  WorkspaceInviteInput,
  WorkspaceInvitePreview,
  WorkspaceOk,
  WorkspaceMember,
  WorkspacePatch,
  DefaultClasses,
  DefaultSearch,
  WorkspaceRole,
  WorkspaceSettings,
  WorkspaceSummary,
} from './contracts'

export type * from './contracts'

// Browser refresh sessions are host-only cookies, so the application API is
// intentionally same-origin in production and through Vite's development proxy.
const BASE = '/api'

const apiContext = createInatorApiContext({
  baseUrl: BASE,
  storageNamespace: 'thinginator',
  session: {
    timeoutMs: 15_000,
    paths: ['/auth/me', '/auth/logout', '/auth/revoke-all'],
  },
  // A list's public link is read and reserved on without an account: a visitor
  // is the list's key in a header, never the member's session in the same tab.
  requestScope: { publicPaths: ['/public/*'] },
})
export const {
  transport,
  workspaceStore,
  hasCredentials,
  restoreSession,
  setTokensFromResponse,
  logoutSession,
  revokeAllSessions,
} = apiContext

export function clearTokens() {
  apiContext.clearTokens()
}

/**
 * A request path whose every `${…}` is one path segment, encoded: an id read
 * from the address (`../settings`) cannot step into another route.
 */
function path(strings: TemplateStringsArray, ...segments: (string | number)[]): string {
  return strings.reduce(
    (out, text, index) => out + encodeURIComponent(String(segments[index - 1])) + text,
  )
}

async function request<T>(route: string, init: ApiRequestOptions = {}): Promise<T> {
  // `.` and `..` survive encoding and the URL parser resolves them, so a
  // request with such a segment, or an empty one, is refused unsent.
  const segments = route.split('?')[0]?.split('/').slice(1) ?? []
  if (segments.some((segment) => segment === '' || segment === '.' || segment === '..'))
    throw new Error(`Not a request path: ${route}`)
  return transport.request<T>(route, init)
}

/** The shell's global search asks through the same client (session, workspace). */
export const searchRequest = <T>(route: string, init: ApiRequestOptions): Promise<T> =>
  request<T>(route, init)

/** A dashboard definition as Edit as text and Edit all pages read it. */
export interface DefinitionRead<T> {
  definition: T
  /** What their Save names it by (`read_digest`): a page changed since is a 409. */
  digest: string
  /** The longest body their Save takes, in bytes. */
  maxBytes: number
}

/** A Save longer than the server takes, refused before it is sent. */
export class DefinitionTooLarge extends Error {
  readonly bytes: number
  readonly maxBytes: number

  constructor(bytes: number, maxBytes: number) {
    super(`The save is ${bytes} bytes, more than the ${maxBytes} the server takes`)
    this.name = 'DefinitionTooLarge'
    this.bytes = bytes
    this.maxBytes = maxBytes
  }
}

async function readDefinition<T>(route: string): Promise<DefinitionRead<T>> {
  const response = await request<Response>(route, { responseType: 'response' })
  return {
    definition: (await response.json()) as T,
    digest: response.headers.get('Definition-Digest') ?? '',
    maxBytes: Number(response.headers.get('Definition-Max-Bytes')) || Number.POSITIVE_INFINITY,
  }
}

/** A definition's Save, unless its body is longer than `read` says the server takes. */
function saveDefinition<T>(route: string, read: DefinitionRead<unknown>, json: object) {
  const body = { read_digest: read.digest, ...json }
  const bytes = new TextEncoder().encode(JSON.stringify(body)).length
  if (bytes > read.maxBytes) return Promise.reject(new DefinitionTooLarge(bytes, read.maxBytes))
  return request<T>(route, { method: 'PUT', json: body })
}

// backend-kit's own routes come typed from ui-kit: `/auth/me` and `/invites` without
// workspace context, `/tokens` bound to the active workspace. The type arguments hold the
// kit's copy of both models to this backend's contract.
export const kit = createKitRoutes<User, ApiToken>(transport)

// Single sign-on (backend-kit's oidc routes): the login button, Settings → Account's
// linked identities and Settings → Registration's provider. Instance-wide, no workspace.
export const sso = createSsoRoutes(transport)

export const api = {
  // Public, before sign-in: the demo's notice and its filled-in sign-in form.
  demo: () => request<DemoInfo>('/demo', { auth: false, workspace: false }),
  register: (data: RegisterInput) =>
    request<AuthTokens>('/auth/register', {
      method: 'POST',
      json: data,
      auth: false,
      workspace: false,
    }),
  login: (data: LoginInput) =>
    request<AuthTokens>('/auth/login', {
      method: 'POST',
      json: data,
      auth: false,
      workspace: false,
    }),
  listThings: (query: ThingListQuery, init: ApiRequestOptions = {}) =>
    request<ThingPage>('/things', { ...init, query }),
  /** What each of `query.parent_id` holds (at most 100 of them), in one request. */
  listChildren: (query: ThingChildrenQuery, init: ApiRequestOptions = {}) =>
    request<ThingChildren>('/things/children', { ...init, query }),
  getThing: (id: string, init: ApiRequestOptions = {}) => request<Thing>(path`/things/${id}`, init),
  thingByAsset: (asset: string, init: ApiRequestOptions = {}) =>
    request<Thing>(path`/things/by-asset/${asset}`, init),
  nextAssetId: (init: ApiRequestOptions = {}) =>
    request<NextAssetId>('/things/asset-ids/next', init),
  /** The first `count` codes from `start` up that no Thing has: the codes blank labels print with. */
  freeAssetIds: (start: number, count: number, init: ApiRequestOptions = {}) =>
    request<FreeAssetIds>('/things/asset-ids/free', { ...init, query: { start, count } }),
  /** The first code Add blank offers: past every Thing's and every blank label printed. */
  blankNextAssetId: () => request<NextAssetId>('/things/asset-ids/blank-next'),
  /** Blank labels printed up to `through`: the next Add blank, on any device, starts past it. */
  blanksPrinted: (through: number) =>
    request<NextAssetId>('/things/asset-ids/blanks-printed', { method: 'POST', json: { through } }),
  /** The Shop the workspace's Things with a Link on `domain` (aliexpress.com) name most often. */
  shopSuggestion: (domain: string, init: ApiRequestOptions = {}) =>
    request<ShopSuggestion>('/things/shop-suggestion', { ...init, query: { domain } }),
  createThing: (data: ThingInput) => request<Thing>('/things', { method: 'POST', json: data }),
  updateThing: (id: string, data: ThingPatch) =>
    request<Thing>(path`/things/${id}`, { method: 'PATCH', json: data }),
  /**
   * `quantity`: how many of it go, when fewer than all; the server splits
   * that many off into a new Thing there and answers with it. Left out, the
   * Thing itself moves.
   */
  moveThing: (
    id: string,
    parentId: string | null,
    slotFieldId: string | null = null,
    quantity?: number,
  ) =>
    request<Thing>(path`/things/${id}/move`, {
      method: 'POST',
      json: { parent_id: parentId, slot_field_id: slotFieldId, quantity },
    }),
  duplicateThing: (id: string) => request<Thing>(path`/things/${id}/duplicate`, { method: 'POST' }),
  /** `expectedDescendants`: how many Things the confirm said go with it; another number now is a 409. */
  deleteThing: (id: string, children?: ChildrenPolicy, expectedDescendants?: number) =>
    request<ThingDeleted>(path`/things/${id}`, {
      method: 'DELETE',
      query: {
        children,
        expected_descendants: children === 'delete_subtree' ? expectedDescendants : undefined,
      },
    }),
  /** One action over many Things; a result per Thing, in the order named. */
  bulkThings: (data: ThingBulkInput) =>
    request<BulkResult>('/things:bulk', { method: 'POST', json: data }),
  /** How many Things inside `ids` (any depth, not named) are not `status` yet. */
  insideCount: (ids: string[], status: ThingStatus) =>
    request<ThingsInside>('/things:inside', { method: 'POST', json: { ids, status } }),
  /** The account's Scan several in this workspace, as all of its devices see it. */
  scanSession: (init: ApiRequestOptions = {}) => request<ScanSession>('/scan-session', init),
  /** `added: false`: it was in it already. */
  addToScanSession: (thingId: string) =>
    request<ScanSessionAdd>('/scan-session/items', { method: 'POST', json: { thing_id: thingId } }),
  removeFromScanSession: (thingId: string) =>
    request<ScanSession>(path`/scan-session/items/${thingId}`, { method: 'DELETE' }),
  /** Takes out the Things an action was done to; nothing left ends the session. */
  removeManyFromScanSession: (thingIds: string[]) =>
    request<ScanSession>('/scan-session/items:remove', {
      method: 'POST',
      json: { thing_ids: thingIds },
    }),
  clearScanSession: () => request<void>('/scan-session', { method: 'DELETE' }),
  /** The same count over what a search finds less `exclude_ids` (an action by search). */
  insideCountBySearch: (search: ThingSearch, excludeIds: string[], status: ThingStatus) =>
    request<ThingsInside>('/things:inside', {
      method: 'POST',
      json: { search, exclude_ids: excludeIds, status },
    }),
  /**
   * One action over every Thing the search finds but `exclude_ids`, all
   * together; 409 thing.bulk_count_changed (`params.count`) when it finds
   * another `count` now, and nothing is changed.
   */
  bulkThingsBySearch: (data: ThingSearchBulkInput) =>
    request<BulkSearchResult>('/things:bulk-search', { method: 'POST', json: data }),
  bulkEditThings: (data: ThingBulkEditInput) =>
    request<BulkEditResult>('/things:bulk-edit', { method: 'POST', json: data }),
  undoBulkEdit: (editId: string, init: ApiRequestOptions = {}) =>
    request<BulkEditUndo>(path`/things:bulk-edit/${editId}/undo`, { ...init, method: 'POST' }),
  thingEvents: (
    id: string,
    query: { cursor?: string | null; limit?: number; kind?: HistoryKind },
    init: ApiRequestOptions = {},
  ) => request<ThingEventPage>(path`/things/${id}/events`, { ...init, query }),
  deleteThingEvent: (thingId: string, eventId: string) =>
    request<void>(path`/things/${thingId}/events/${eventId}`, { method: 'DELETE' }),
  tags: (init: ApiRequestOptions = {}) => request<Tag[]>('/things/tags', init),
  createTag: (data: TagCreate, init: ApiRequestOptions = {}) =>
    request<Tag>('/things/tags', { ...init, method: 'POST', json: data }),
  updateTag: (id: string, data: TagPatch, init: ApiRequestOptions = {}) =>
    request<Tag>(path`/things/tags/${id}`, { ...init, method: 'PATCH', json: data }),
  /** `expectedThings`: how many things the confirm said have the tag; another number now is a 409. */
  deleteTag: (id: string, expectedThings: number, init: ApiRequestOptions = {}) =>
    request<TagDeleted>(path`/things/tags/${id}`, {
      ...init,
      method: 'DELETE',
      query: { expected_things: expectedThings },
    }),
  places: (init: ApiRequestOptions = {}) => request<{ items: PlaceSummary[] }>('/places', init),
  placeTree: (init: ApiRequestOptions = {}) =>
    request<{ items: PlaceNode[] }>('/places/tree', init),
  /** The dashboard as of `today`, the page's day (`todayKey()`: the account's zone, else the browser's; `YYYY-MM-DD`). */
  dashboard: (today: string | null, init: ApiRequestOptions = {}) =>
    request<Dashboard>('/dashboard', { ...init, query: { today } }),
  /** The dashboards the member sees: the shared ones, then their own; the one opened last. */
  dashboards: (init: ApiRequestOptions = {}) => request<Dashboards>('/dashboards', init),
  /** A new dashboard without cards, last of the shared ones or of the member's own. */
  createDashboard: (data: DashboardPageInput) =>
    request<DashboardPage>('/dashboards', { method: 'POST', json: data }),
  /** Its name, or `scope: 'shared'` to make an owner's or editor's own the workspace's. */
  updateDashboard: (id: string, data: DashboardPagePatch) =>
    request<DashboardPage>(path`/dashboards/${id}`, { method: 'PATCH', json: data }),
  deleteDashboard: (id: string) => request<void>(path`/dashboards/${id}`, { method: 'DELETE' }),
  /** The shared dashboards, or the member's own, in a new order; 409 when they changed meanwhile. */
  orderDashboards: (ids: string[]) =>
    request<Dashboards>('/dashboards/order', { method: 'PUT', json: { ids } }),
  /** The dashboard opened last, opened first next time. */
  rememberDashboard: (id: string) =>
    request<void>('/dashboards/last', { method: 'PUT', json: { id } }),
  /** A dashboard's definition: its name and cards, as Export writes them in YAML. */
  dashboardDefinition: (dashboardId: string) =>
    request<DashboardDefinition>(path`/dashboards/${dashboardId}/definition`),
  /** The same, as Edit as text reads it for its Save. */
  editDashboardDefinition: (dashboardId: string) =>
    readDefinition<DashboardDefinition>(path`/dashboards/${dashboardId}/definition`),
  /**
   * Edit as text's Save: the name and every card at once, as written (the server
   * checks it); a 422 names each problem's place and nothing is saved. `read`
   * is what the editor was given: a page changed since is a 409
   * (`dashboard.definition_stale`) and is not overwritten. A body longer than
   * the server takes is a `DefinitionTooLarge`, unsent.
   */
  saveDashboardDefinition: (
    dashboardId: string,
    read: DefinitionRead<DashboardDefinition>,
    definition: unknown,
  ) =>
    saveDefinition<DashboardCards>(path`/dashboards/${dashboardId}/definition`, read, {
      definition,
    }),
  /** A new dashboard of a definition as written; never one that is there. */
  importDashboard: (data: Omit<DashboardImportInput, 'definition'> & { definition: unknown }) =>
    request<DashboardPage>('/dashboards/import', { method: 'POST', json: data }),
  /**
   * All the member's pages as one JSON, each with its id and scope: every page
   * they see (Export all pages), or `editable` only those they may change
   * (Edit all pages: a viewer's own).
   */
  dashboardsDefinition: (editable = false) =>
    request<DashboardsDefinition>(`/dashboards/definition${editable ? '?editable=true' : ''}`),
  /** The pages the member may change, as Edit all pages reads them for its Save. */
  editDashboardsDefinition: () =>
    readDefinition<DashboardsDefinition>('/dashboards/definition?editable=true'),
  /**
   * Edit all pages' Save: the pages the member may change, at once, as
   * written; `remove` the ids of the pages of `read` left out, as confirmed.
   * A 422 names each problem's place (page, card) and nothing is saved; pages
   * changed since `read` are a 409 (`dashboard.definition_stale`). A body
   * longer than the server takes is a `DefinitionTooLarge`, unsent.
   */
  saveDashboardsDefinition: (
    read: DefinitionRead<DashboardsDefinition>,
    definition: unknown,
    remove: string[],
  ) => saveDefinition<Dashboards>('/dashboards/definition', read, { definition, delete: remove }),
  /** A file of pages as written, each page as its plan says (add, replace or skip), all or none. */
  importDashboards: (data: Omit<DashboardsImportInput, 'definition'> & { definition: unknown }) =>
    request<Dashboards>('/dashboards/import-pages', { method: 'POST', json: data }),
  /** The workspace's own label templates, by name, and each label size's default. */
  labelTemplates: (init: ApiRequestOptions = {}) =>
    request<LabelTemplates>('/label-templates', init),
  /** A template as written; a 422 names each problem's place in it (`loc`). */
  createLabelTemplate: (definition: unknown) =>
    request<LabelTemplate>('/label-templates', { method: 'POST', json: { definition } }),
  updateLabelTemplate: (id: string, definition: unknown) =>
    request<LabelTemplate>(path`/label-templates/${id}`, { method: 'PUT', json: { definition } }),
  deleteLabelTemplate: (id: string) =>
    request<void>(path`/label-templates/${id}`, { method: 'DELETE' }),
  /** What the print dialog starts with for `size` (`12x40`): `builtin:<id>`, a template's id, or null. */
  setLabelTemplateDefault: (size: string, template: string | null) =>
    request<LabelTemplates>('/label-template-defaults', {
      method: 'PUT',
      json: { size, template },
    }),
  /** A dashboard's cards in order, hidden ones too, each with what it shows. */
  dashboardCards: (dashboardId: string, init: ApiRequestOptions = {}) =>
    request<DashboardCards>(path`/dashboards/${dashboardId}/cards`, init),
  previewDashboardCard: (data: DashboardCardInput, init: ApiRequestOptions = {}) =>
    request<DashboardCardPreview>('/dashboard-cards/preview', {
      ...init,
      method: 'POST',
      json: data,
    }),
  /** The writes that answer with cards count their maintenance from the page's day, as the read does. */
  createDashboardCard: (dashboardId: string, data: DashboardCardInput) =>
    request<DashboardCard>(path`/dashboards/${dashboardId}/cards`, {
      method: 'POST',
      json: data,
      query: { today: todayKey() },
    }),
  updateDashboardCard: (id: string, data: DashboardCardPatch) =>
    request<DashboardCard>(path`/dashboard-cards/${id}`, {
      method: 'PATCH',
      json: data,
      query: { today: todayKey() },
    }),
  previewDashboardGroup: (data: DashboardGroupInput, init: ApiRequestOptions = {}) =>
    request<DashboardGroupPreview>('/dashboard-groups/preview', {
      ...init,
      method: 'POST',
      json: data,
    }),
  createDashboardGroup: (dashboardId: string, data: DashboardGroupInput) =>
    request<DashboardCard>(path`/dashboards/${dashboardId}/groups`, { method: 'POST', json: data }),
  /** A group's title, click-through and tiles at once; its tiles are replaced by the ones sent. */
  saveDashboardGroup: (id: string, data: DashboardGroupContent) =>
    request<DashboardCard>(path`/dashboard-cards/${id}/group`, { method: 'PUT', json: data }),
  previewDashboardChart: (data: DashboardChartContent, init: ApiRequestOptions = {}) =>
    request<DashboardChartPreview>('/dashboard-charts/preview', {
      ...init,
      method: 'POST',
      json: data,
    }),
  createDashboardChart: (dashboardId: string, data: DashboardChartInput) =>
    request<DashboardCard>(path`/dashboards/${dashboardId}/charts`, { method: 'POST', json: data }),
  /** A chart's search, measure, periods, title and click-through at once. */
  saveDashboardChart: (id: string, data: DashboardChartContent) =>
    request<DashboardCard>(path`/dashboard-cards/${id}/chart`, { method: 'PUT', json: data }),
  deleteDashboardCard: (id: string) =>
    request<void>(path`/dashboard-cards/${id}`, { method: 'DELETE' }),
  /** A copy of the card right after it, or at the end of `dashboard_id`. */
  duplicateDashboardCard: (id: string, dashboardId: string | null = null) =>
    request<DashboardCard>(path`/dashboard-cards/${id}/duplicate`, {
      method: 'POST',
      json: { dashboard_id: dashboardId },
      query: { today: todayKey() },
    }),
  /** Every card in a new order, each in its column and span, hidden or not; 409 when the cards changed meanwhile. */
  saveDashboardLayout: (dashboardId: string, data: DashboardLayout) =>
    request<DashboardCards>(path`/dashboards/${dashboardId}/layout`, {
      method: 'PUT',
      json: data,
      query: { today: todayKey() },
    }),
  lists: (init: ApiRequestOptions = {}) => request<{ items: ThingList[] }>('/lists', init),
  getList: (id: string, init: ApiRequestOptions = {}) =>
    request<ThingList>(path`/lists/${id}`, init),
  createList: (data: ListInput) => request<ThingList>('/lists', { method: 'POST', json: data }),
  updateList: (id: string, data: ListPatch) =>
    request<ThingList>(path`/lists/${id}`, { method: 'PATCH', json: data }),
  deleteList: (id: string) => request<{ id: string }>(path`/lists/${id}`, { method: 'DELETE' }),
  // A list's public link: its owners and editors read and change it (a viewer gets a 403).
  listShare: (id: string, init: ApiRequestOptions = {}) =>
    request<ListShare>(path`/lists/${id}/share`, init),
  shareList: (id: string) => request<ListShare>(path`/lists/${id}/share`, { method: 'PUT' }),
  regenerateListShare: (id: string) =>
    request<ListShare>(path`/lists/${id}/share/regenerate`, { method: 'POST' }),
  unshareList: (id: string) => request<void>(path`/lists/${id}/share`, { method: 'DELETE' }),
  /** What a public link opens, read without an account; a link that opens nothing is a 404. */
  publicList: (token: string, init: ApiRequestOptions = {}) =>
    request<PublicList>(path`/public/lists/${token}`, init),
  // A visitor's reservations on a public link, by the list's key in a header
  // (never a cookie): reserve, take back, and restore a recovery code's page.
  reserve: (token: string, ref: string, key: string, data: ReserveInput) =>
    request<PublicReservation>(path`/public/lists/${token}/reservations/${ref}`, {
      method: 'PUT',
      json: data,
      headers: visitor(key),
    }),
  unreserve: (token: string, ref: string, key: string) =>
    request<void>(path`/public/lists/${token}/reservations/${ref}`, {
      method: 'DELETE',
      headers: visitor(key),
    }),
  restoreReservations: (token: string, key: string) =>
    request<PublicList>(path`/public/lists/${token}/restore`, {
      method: 'POST',
      headers: visitor(key),
    }),
  /** What visitors reserved on a list: every one in `shown` mode, only how many otherwise. */
  listReservations: (id: string, init: ApiRequestOptions = {}) =>
    request<ListReservations>(path`/lists/${id}/reservations`, init),
  removeReservation: (id: string, reservationId: string) =>
    request<void>(path`/lists/${id}/reservations/${reservationId}`, { method: 'DELETE' }),
  clearReservations: (id: string) =>
    request<void>(path`/lists/${id}/reservations`, { method: 'DELETE' }),
  /**
   * A static list's Things, in its sort or the one `sort` asks for this once,
   * with the class fields `fields` names.
   */
  listItems: (
    id: string,
    query: { fields?: string[]; sort?: string; sort_field?: string; direction?: string } = {},
    init: ApiRequestOptions = {},
  ) => request<ListItems>(path`/lists/${id}/items`, { ...init, query }),
  addListItem: (id: string, thingId: string, note: string | null = null) =>
    request<ListItem>(path`/lists/${id}/items`, {
      method: 'POST',
      json: { thing_id: thingId, note },
    }),
  addListItems: (id: string, thingIds: string[], note: string | null = null) =>
    request<BulkResult>(path`/lists/${id}/items:bulk`, {
      method: 'POST',
      json: { thing_ids: thingIds, note },
    }),
  updateListItem: (id: string, thingId: string, note: string | null) =>
    request<ListItem>(path`/lists/${id}/items/${thingId}`, { method: 'PATCH', json: { note } }),
  removeListItem: (id: string, thingId: string) =>
    request<{ list_id: string; thing_id: string }>(path`/lists/${id}/items/${thingId}`, {
      method: 'DELETE',
    }),
  reorderList: (id: string, thingIds: string[]) =>
    request<{ thing_ids: string[] }>(path`/lists/${id}/order`, {
      method: 'PUT',
      json: { thing_ids: thingIds },
    }),
  thingLists: (thingId: string, init: ApiRequestOptions = {}) =>
    request<{ items: ThingListRef[] }>(path`/things/${thingId}/lists`, init),
  classes: (init: ApiRequestOptions = {}) => request<{ items: ThingClass[] }>('/classes', init),
  builtinClasses: (init: ApiRequestOptions = {}) =>
    request<{ items: BuiltinClass[] }>('/classes/builtin', init),
  /** Like `updateClass`: 409 `class.stale` when the block changed since `updated_at`. */
  updateBuiltinClass: (block: BuiltinBlock, data: BuiltinClassInput) =>
    request<BuiltinClass>(path`/classes/builtin/${block}`, { method: 'PUT', json: data }),
  /** Classes as a file: `classIds` (none: all) and the classes they refer to. */
  exportClasses: (classIds: string[], builtinOrder: boolean) =>
    request<ClassFile>('/classes/export', {
      query: { class_id: classIds, builtin_order: builtinOrder || undefined },
    }),
  /** What importing `file` would do, saving nothing. */
  previewClassImport: (file: unknown) =>
    request<ClassImportPreview>('/classes/import/preview', {
      method: 'POST',
      json: { file },
    }),
  /**
   * One transaction; 409 `class.import_unresolved` when a conflict has no
   * choice, `class.stale` when its class changed since the preview (or a
   * built-in class's field chosen to Add cannot be added now).
   * `builtinFields`: Add or Skip for the built-in classes' new fields, by
   * block and key (one left out is added).
   */
  importClasses: (
    file: unknown,
    resolutions: Record<string, ClassResolution>,
    builtinOrder: boolean,
    builtinFields: Partial<Record<BuiltinBlock, Record<string, BuiltinFieldChoice>>> = {},
  ) =>
    request<ClassImported>('/classes/import', {
      method: 'POST',
      json: {
        file,
        resolutions,
        builtin_order: builtinOrder,
        builtin_fields: builtinFields,
      },
    }),
  getClass: (id: string, init: ApiRequestOptions = {}) =>
    request<ThingClass>(path`/classes/${id}`, init),
  createClass: (data: ClassInput) =>
    request<ThingClass>('/classes', { method: 'POST', json: data }),
  /** The whole class, from the editor that read `updated_at`; 409 `class.stale` when it was saved meanwhile. */
  updateClass: (id: string, data: ClassUpdateInput) =>
    request<ThingClass>(path`/classes/${id}`, { method: 'PUT', json: data }),
  /** Detached from `thingsCount` Things, as the confirm said, or none: another number now is a 409. */
  /** `discardValues`: the values go for good (and those archived from it before), not archived. */
  deleteClass: (id: string, thingsCount = 0, discardValues = false) =>
    request<ClassDeleted>(path`/classes/${id}`, {
      method: 'DELETE',
      query: {
        ...(thingsCount > 0 ? { detach: true, expected_things: thingsCount } : {}),
        ...(discardValues ? { discard_values: true } : {}),
      },
    }),
  applyClass: (thingId: string, classId: string) =>
    request<Thing>(path`/things/${thingId}/classes`, {
      method: 'POST',
      json: { class_id: classId },
    }),
  removeClass: (thingId: string, classId: string) =>
    request<Thing>(path`/things/${thingId}/classes/${classId}`, { method: 'DELETE' }),
  /** Back into the Thing's field of its name (409 `thing.archived_value_no_field` without one). */
  restoreArchivedValue: (thingId: string, archivedId: string) =>
    request<Thing>(path`/things/${thingId}/archived-values/${archivedId}/restore`, {
      method: 'POST',
    }),
  deleteArchivedValue: (thingId: string, archivedId: string) =>
    request<Thing>(path`/things/${thingId}/archived-values/${archivedId}`, { method: 'DELETE' }),
  showBuiltin: (thingId: string, block: BuiltinBlock) =>
    request<Thing>(path`/things/${thingId}/builtin/${block}`, { method: 'POST' }),
  removeBuiltin: (thingId: string, block: BuiltinBlock) =>
    request<Thing>(path`/things/${thingId}/builtin/${block}`, { method: 'DELETE' }),
  setFieldValues: (thingId: string, values: FieldValueInput[]) =>
    request<Thing>(path`/things/${thingId}/fields`, { method: 'PUT', json: { values } }),
  setSlot: (thingId: string, slotFieldId: string | null) =>
    request<Thing>(path`/things/${thingId}/slot`, {
      method: 'PUT',
      json: { slot_field_id: slotFieldId },
    }),
  setSlotLimits: (thingId: string, fieldId: string, limits: { min: number; max: number | null }) =>
    request<Thing>(path`/things/${thingId}/slots/${fieldId}`, { method: 'PUT', json: limits }),
  clearSlotLimits: (thingId: string, fieldId: string) =>
    request<Thing>(path`/things/${thingId}/slots/${fieldId}`, { method: 'DELETE' }),
  slotCandidates: (
    thingId: string,
    fieldId: string,
    query: { q?: string },
    init: ApiRequestOptions = {},
  ) =>
    request<SlotCandidates>(path`/things/${thingId}/slots/${fieldId}/candidates`, {
      ...init,
      query,
    }),
  photos: (id: string, init: ApiRequestOptions = {}) =>
    request<PhotoList>(path`/things/${id}/photos`, init),
  uploadPhoto: (id: string, file: File) =>
    request<Photo>(path`/things/${id}/photos`, { method: 'POST', body: fileForm(file) }),
  deletePhoto: (id: string, photoId: string) =>
    request<{ ok: boolean }>(path`/things/${id}/photos/${photoId}`, { method: 'DELETE' }),
  setCover: (id: string, photoId: string) =>
    request<PhotoList>(path`/things/${id}/photos/${photoId}/cover`, { method: 'POST' }),
  reorderPhotos: (id: string, photoIds: string[]) =>
    request<PhotoList>(path`/things/${id}/photos/order`, {
      method: 'PUT',
      json: { photo_ids: photoIds },
    }),
  documents: (id: string, init: ApiRequestOptions = {}) =>
    request<DocumentList>(path`/things/${id}/documents`, init),
  uploadDocument: (id: string, file: File, fields: { name?: string; kind?: DocumentKind | null }) =>
    request<ThingDocument>(path`/things/${id}/documents`, {
      method: 'POST',
      body: fileForm(file, fields),
    }),
  updateDocument: (id: string, documentId: string, data: DocumentPatch) =>
    request<ThingDocument>(path`/things/${id}/documents/${documentId}`, {
      method: 'PATCH',
      json: data,
    }),
  deleteDocument: (id: string, documentId: string) =>
    request<{ ok: boolean }>(path`/things/${id}/documents/${documentId}`, { method: 'DELETE' }),
  /** Each time the Thing was bought, the latest first, and the price of one per currency. */
  purchases: (id: string, init: ApiRequestOptions = {}) =>
    request<PurchaseList>(path`/things/${id}/purchases`, init),
  addPurchase: (id: string, data: PurchaseInput) =>
    request<PurchaseSaved>(path`/things/${id}/purchases`, { method: 'POST', json: data }),
  updatePurchase: (id: string, purchaseId: string, data: PurchasePatch) =>
    request<PurchaseSaved>(path`/things/${id}/purchases/${purchaseId}`, {
      method: 'PATCH',
      json: data,
    }),
  deletePurchase: (id: string, purchaseId: string) =>
    request<Pick<Purchase, 'id'>>(path`/things/${id}/purchases/${purchaseId}`, {
      method: 'DELETE',
    }),
  maintenance: (id: string, init: ApiRequestOptions = {}) =>
    request<MaintenanceList>(path`/things/${id}/maintenance`, init),
  addMaintenance: (id: string, data: MaintenanceInput) =>
    request<MaintenanceEntry>(path`/things/${id}/maintenance`, { method: 'POST', json: data }),
  updateMaintenance: (id: string, entryId: string, data: MaintenancePatch) =>
    request<MaintenanceEntry>(path`/things/${id}/maintenance/${entryId}`, {
      method: 'PATCH',
      json: data,
    }),
  deleteMaintenance: (id: string, entryId: string) =>
    request<{ ok: boolean }>(path`/things/${id}/maintenance/${entryId}`, { method: 'DELETE' }),
  markMaintenanceDone: (id: string, entryId: string, data: MaintenanceDoneInput) =>
    request<MaintenanceDone>(path`/things/${id}/maintenance/${entryId}/done`, {
      method: 'POST',
      json: data,
    }),
  skipMaintenance: (id: string, entryId: string, on: string) =>
    request<MaintenanceSkipped>(path`/things/${id}/maintenance/${entryId}/skip`, {
      method: 'POST',
      json: { on },
    }),
  updateMaintenanceSeries: (id: string, seriesId: string, data: MaintenanceSeriesPatch) =>
    request<MaintenanceSeries>(path`/things/${id}/maintenance-series/${seriesId}`, {
      method: 'PATCH',
      json: data,
    }),
  /** The workspace's maintenance: what is coming, or what was done and skipped. */
  workspaceMaintenance: (query: WorkspaceMaintenanceQuery, init: ApiRequestOptions = {}) =>
    request<WorkspaceMaintenancePage>('/maintenance', { ...init, query }),
  /** The nav badge: what is overdue, and what the unmuted rules find, on the reader's day. */
  maintenanceSummary: (today: string, init: ApiRequestOptions = {}) =>
    request<MaintenanceSummary>('/maintenance/summary', { ...init, query: { today } }),
  /** The workspace's maintenance rules, each with what its search finds now. */
  maintenanceRules: (init: ApiRequestOptions = {}) =>
    request<MaintenanceRules>('/maintenance/rules', init),
  createMaintenanceRule: (data: MaintenanceRuleInput) =>
    request<MaintenanceRule>('/maintenance/rules', { method: 'POST', json: data }),
  updateMaintenanceRule: (id: string, data: MaintenanceRulePatch) =>
    request<MaintenanceRule>(path`/maintenance/rules/${id}`, { method: 'PATCH', json: data }),
  deleteMaintenanceRule: (id: string) =>
    request<void>(path`/maintenance/rules/${id}`, { method: 'DELETE' }),
  /** The Things under a rule: what it finds now, or its snoozed or ignored ones. */
  maintenanceRuleThings: (id: string, show: MaintenanceRuleShow, init: ApiRequestOptions = {}) =>
    request<MaintenanceRuleThings>(path`/maintenance/rules/${id}/things`, {
      ...init,
      query: { show },
    }),
  /** One Thing under a rule: snoozed until a day, ignored, or neither. */
  setMaintenanceRuleThing: (
    id: string,
    thingId: string,
    data: MaintenanceRuleThingInput,
    init: ApiRequestOptions = {},
  ) =>
    request<MaintenanceRuleThingState>(path`/maintenance/rules/${id}/things/${thingId}`, {
      ...init,
      method: 'PUT',
      json: data,
    }),
  deleteMaintenanceSeries: (id: string, seriesId: string) =>
    request<{ ok: boolean }>(path`/things/${id}/maintenance-series/${seriesId}`, {
      method: 'DELETE',
    }),
  imports: (init: ApiRequestOptions = {}) => request<ImportList>('/imports', init),
  importStatus: (id: string, init: ApiRequestOptions = {}) =>
    request<ThingImport>(path`/imports/${id}`, init),
  /** Homebox's collection export: the ZIP itself is the body, streamed to the server's disk. */
  uploadHomeboxExport: (file: File, init: ApiRequestOptions = {}) =>
    request<ThingImport>('/imports/homebox', {
      ...init,
      method: 'POST',
      query: { name: file.name },
      headers: { 'Content-Type': 'application/zip' },
      body: file,
    }),
  uploadThinginatorExport: (file: File, init: ApiRequestOptions = {}) =>
    request<ThingImport>('/imports/thinginator', {
      ...init,
      method: 'POST',
      query: { name: file.name },
      headers: { 'Content-Type': 'application/zip' },
      body: file,
    }),
  startImport: (id: string, data: ImportStart) =>
    request<ThingImport>(path`/imports/${id}/start`, { method: 'POST', json: data }),
  deleteImport: (id: string) =>
    request<{ ok: boolean }>(path`/imports/${id}`, { method: 'DELETE' }),
  /** The ZIP's response as it arrives: its headers name the file. */
  /** The active workspace as a ZIP, or with `id` that one, whichever is active. */
  exportWorkspace: (id?: string) =>
    request<Response>('/export', {
      responseType: 'response',
      ...(id ? { workspace: false, headers: { 'X-Workspace-ID': id } } : {}),
    }),
  /** `hideOutsideNames`: its history names no Thing the ZIP does not hold. */
  exportThing: (id: string, contents: boolean, hideOutsideNames: boolean) =>
    request<Response>(path`/things/${id}/export`, {
      query: { contents, hide_outside_names: hideOutsideNames },
      responseType: 'response',
    }),
  /** Things picked together in one ZIP, each as `exportThing` gives it. */
  exportThings: (ids: string[], contents: boolean, hideOutsideNames: boolean) =>
    request<Response>('/things:export', {
      method: 'POST',
      json: { ids, contents, hide_outside_names: hideOutsideNames },
      responseType: 'response',
    }),
  /** What the Things page lists (its search, place and order), every page of it, as a CSV of the
   * table's `columns`; `totals`: a last row per currency with what the owned ones cost. */
  exportThingsCsv: (query: { q?: string; within?: string; columns: string[]; totals?: boolean }) =>
    request<Response>('/things.csv', { query, responseType: 'response' }),
  /** The Things picked, in their order, as `exportThingsCsv` writes them. */
  exportPickedCsv: (ids: string[], columns?: string[]) =>
    request<Response>('/things.csv', {
      method: 'POST',
      json: { ids, columns },
      responseType: 'response',
    }),
  settings: (init: ApiRequestOptions = {}) => request<WorkspaceSettings>('/settings', init),
  // The workspaces themselves: the one in the path, not the active one (no X-Workspace-ID).
  createWorkspace: (name: string) =>
    request<WorkspaceSummary>('/workspaces', {
      method: 'POST',
      json: { name },
      workspace: false,
    }),
  workspace: (id: string, init: ApiRequestOptions = {}) =>
    request<WorkspaceDetail>(path`/workspaces/${id}`, { ...init, workspace: false }),
  /** Which of the reader's workspaces has it; a 404: none of theirs does. */
  holdingWorkspace: (kind: WorkspaceItemKind, id: string) =>
    request<WorkspaceHolding>(path`/workspaces/holding/${kind}/${id}`, { workspace: false }),
  updateWorkspace: (id: string, data: WorkspacePatch) =>
    request<WorkspaceSummary>(path`/workspaces/${id}`, {
      method: 'PATCH',
      json: data,
      workspace: false,
    }),
  /** Its owners and editors; a query it cannot search by is a 422 `thing.query_invalid`. */
  setDefaultSearch: (id: string, defaultSearch: string) =>
    request<DefaultSearch>(path`/workspaces/${id}/default-search`, {
      method: 'PUT',
      json: { default_search: defaultSearch },
      workspace: false,
    }),
  /** Its owners and editors; a class that is not one of the workspace's own is a 422. */
  setDefaultClasses: (id: string, classIds: string[]) =>
    request<DefaultClasses>(path`/workspaces/${id}/default-classes`, {
      method: 'PUT',
      json: { class_ids: classIds },
      workspace: false,
    }),
  /** `confirmName`: the workspace's name as the user typed it; the server compares. */
  deleteWorkspace: (id: string, confirmName: string) =>
    request<WorkspaceOk>(path`/workspaces/${id}`, {
      method: 'DELETE',
      json: { confirm_name: confirmName },
      workspace: false,
    }),
  setMemberRole: (id: string, userId: string, role: WorkspaceRole) =>
    request<WorkspaceMember>(path`/workspaces/${id}/members/${userId}`, {
      method: 'PATCH',
      json: { role },
      workspace: false,
    }),
  /** The user's own id leaves the workspace. */
  removeMember: (id: string, userId: string) =>
    request<WorkspaceOk>(path`/workspaces/${id}/members/${userId}`, {
      method: 'DELETE',
      workspace: false,
    }),
  createWorkspaceInvite: (id: string, data: WorkspaceInviteInput) =>
    request<WorkspaceInviteCreated>(path`/workspaces/${id}/invites`, {
      method: 'POST',
      json: data,
      workspace: false,
    }),
  revokeWorkspaceInvite: (id: string, inviteId: string) =>
    request<WorkspaceOk>(path`/workspaces/${id}/invites/${inviteId}`, {
      method: 'DELETE',
      workspace: false,
    }),
  workspaceInvite: (code: string, init: ApiRequestOptions = {}) =>
    request<WorkspaceInvitePreview>(path`/workspace-invites/${code}`, {
      ...init,
      workspace: false,
    }),
  acceptWorkspaceInvite: (code: string) =>
    request<WorkspaceSummary>(path`/workspace-invites/${code}/accept`, {
      method: 'POST',
      workspace: false,
    }),
  /** A file URL the API handed out (`/api/things/…`), fetched with the API's credentials. */
  fileBlob: (url: string, init: ApiRequestOptions = {}) =>
    request<Blob>(url.startsWith(`${BASE}/`) ? url.slice(BASE.length) : url, {
      ...init,
      responseType: 'blob',
    }),
}

function fileForm(file: File, fields: Record<string, string | null | undefined> = {}): FormData {
  const form = new FormData()
  for (const [key, value] of Object.entries(fields)) {
    if (value) form.append(key, value)
  }
  form.append('file', file, file.name)
  return form
}

/** A visitor's key for a public list, as the server reads it. */
function visitor(key: string): Record<string, string> {
  return { 'X-Visitor-Key': key }
}
