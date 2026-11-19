import { createInatorApiContext, createKitRoutes, type ApiRequestOptions } from '@inator/ui-kit/api'
import type {
  ApiToken,
  AuthTokens,
  BuiltinBlock,
  BuiltinClass,
  BuiltinClassInput,
  BulkResult,
  ChildrenPolicy,
  ClassDeleted,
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
  MaintenanceInput,
  MaintenanceList,
  MaintenancePatch,
  MaintenanceDone,
  MaintenanceDoneInput,
  MaintenanceSeries,
  MaintenanceSeriesPatch,
  MaintenanceSkipped,
  MaintenanceSummary,
  MaintenanceDigest,
  MaintenanceDigestIn,
  WorkspaceMaintenancePage,
  Photo,
  PhotoList,
  PlaceNode,
  PlaceSummary,
  FieldValueInput,
  ImportList,
  ImportStart,
  RegisterInput,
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
  Thing,
  ThingClass,
  ThingDeleted,
  ThingDocument,
  ThingBulkInput,
  ThingEventPage,
  ThingImport,
  ThingInput,
  ThingListQuery,
  WorkspaceMaintenanceQuery,
  NextAssetId,
  ShopSuggestion,
  ThingPage,
  ThingPatch,
  User,
  WorkspaceDetail,
  WorkspaceInviteCreated,
  WorkspaceInviteInput,
  WorkspaceInvitePreview,
  WorkspaceMember,
  WorkspacePatch,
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

async function request<T>(path: string, init: ApiRequestOptions = {}): Promise<T> {
  return transport.request<T>(path, init)
}

// backend-kit's own routes come typed from ui-kit: `/auth/me` and `/invites` without
// workspace context, `/tokens` bound to the active workspace. The type arguments hold the
// kit's copy of both models to this backend's contract.
export const kit = createKitRoutes<User, ApiToken>(transport)

export const api = {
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
  getThing: (id: string, init: ApiRequestOptions = {}) => request<Thing>(`/things/${id}`, init),
  thingByAsset: (asset: string, init: ApiRequestOptions = {}) =>
    request<Thing>(`/things/by-asset/${encodeURIComponent(asset)}`, init),
  nextAssetId: (init: ApiRequestOptions = {}) =>
    request<NextAssetId>('/things/asset-ids/next', init),
  /** The Shop the workspace's Things with a Link on `domain` (aliexpress.com) name most often. */
  shopSuggestion: (domain: string, init: ApiRequestOptions = {}) =>
    request<ShopSuggestion>('/things/shop-suggestion', { ...init, query: { domain } }),
  createThing: (data: ThingInput) => request<Thing>('/things', { method: 'POST', json: data }),
  updateThing: (id: string, data: ThingPatch) =>
    request<Thing>(`/things/${id}`, { method: 'PATCH', json: data }),
  moveThing: (id: string, parentId: string | null, slotFieldId: string | null = null) =>
    request<Thing>(`/things/${id}/move`, {
      method: 'POST',
      json: { parent_id: parentId, slot_field_id: slotFieldId },
    }),
  duplicateThing: (id: string) => request<Thing>(`/things/${id}/duplicate`, { method: 'POST' }),
  deleteThing: (id: string, children?: ChildrenPolicy) =>
    request<ThingDeleted>(`/things/${id}`, { method: 'DELETE', query: { children } }),
  /** One action over many Things; a result per Thing, in the order named. */
  bulkThings: (data: ThingBulkInput) =>
    request<BulkResult>('/things:bulk', { method: 'POST', json: data }),
  thingEvents: (
    id: string,
    query: { cursor?: string | null; limit?: number },
    init: ApiRequestOptions = {},
  ) => request<ThingEventPage>(`/things/${id}/events`, { ...init, query }),
  deleteThingEvent: (thingId: string, eventId: string) =>
    request<void>(`/things/${thingId}/events/${eventId}`, { method: 'DELETE' }),
  tags: (init: ApiRequestOptions = {}) => request<Tag[]>('/things/tags', init),
  places: (init: ApiRequestOptions = {}) => request<{ items: PlaceSummary[] }>('/places', init),
  placeTree: (init: ApiRequestOptions = {}) =>
    request<{ items: PlaceNode[] }>('/places/tree', init),
  /** The dashboard as of `today`, the browser's calendar day (`YYYY-MM-DD`). */
  dashboard: (today: string | null, init: ApiRequestOptions = {}) =>
    request<Dashboard>('/dashboard', { ...init, query: { today } }),
  /** The dashboards the member sees: the shared ones, then their own; the one opened last. */
  dashboards: (init: ApiRequestOptions = {}) => request<Dashboards>('/dashboards', init),
  /** A new dashboard without cards, last of the shared ones or of the member's own. */
  createDashboard: (data: DashboardPageInput) =>
    request<DashboardPage>('/dashboards', { method: 'POST', json: data }),
  /** Its name, or `scope: 'shared'` to make an owner's or editor's own the workspace's. */
  updateDashboard: (id: string, data: DashboardPagePatch) =>
    request<DashboardPage>(`/dashboards/${id}`, { method: 'PATCH', json: data }),
  deleteDashboard: (id: string) => request<void>(`/dashboards/${id}`, { method: 'DELETE' }),
  /** The shared dashboards, or the member's own, in a new order; 409 when they changed meanwhile. */
  orderDashboards: (ids: string[]) =>
    request<Dashboards>('/dashboards/order', { method: 'PUT', json: { ids } }),
  /** The dashboard opened last, opened first next time. */
  rememberDashboard: (id: string) =>
    request<void>('/dashboards/last', { method: 'PUT', json: { id } }),
  /** A dashboard as JSON: its name and cards, as Export writes and Edit JSON shows them. */
  dashboardDefinition: (dashboardId: string) =>
    request<DashboardDefinition>(`/dashboards/${dashboardId}/definition`),
  /**
   * Edit JSON's Save: the name and every card at once, as written (the server
   * checks it); a 422 names each problem's place and nothing is saved. `read`
   * is the definition the editor was given: a page changed since is a 409
   * (`dashboard.definition_stale`) and is not overwritten.
   */
  saveDashboardDefinition: (dashboardId: string, read: DashboardDefinition, definition: unknown) =>
    request<DashboardCards>(`/dashboards/${dashboardId}/definition`, {
      method: 'PUT',
      json: { read, definition },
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
  /**
   * Edit all pages' Save: the pages the member may change, at once, as
   * written; `remove` the ids of the pages of `read` left out, as confirmed.
   * A 422 names each problem's place (page, card) and nothing is saved; pages
   * changed since `read` are a 409 (`dashboard.definition_stale`).
   */
  saveDashboardsDefinition: (read: DashboardsDefinition, definition: unknown, remove: string[]) =>
    request<Dashboards>('/dashboards/definition', {
      method: 'PUT',
      json: { read, definition, delete: remove },
    }),
  /** New pages of a file of all pages as written; never one that is there. */
  importDashboards: (data: Omit<DashboardsImportInput, 'definition'> & { definition: unknown }) =>
    request<Dashboards>('/dashboards/import-pages', { method: 'POST', json: data }),
  /** A dashboard's cards in order, hidden ones too, each with what it shows. */
  dashboardCards: (dashboardId: string, init: ApiRequestOptions = {}) =>
    request<DashboardCards>(`/dashboards/${dashboardId}/cards`, init),
  previewDashboardCard: (data: DashboardCardInput, init: ApiRequestOptions = {}) =>
    request<DashboardCardPreview>('/dashboard-cards/preview', {
      ...init,
      method: 'POST',
      json: data,
    }),
  createDashboardCard: (dashboardId: string, data: DashboardCardInput) =>
    request<DashboardCard>(`/dashboards/${dashboardId}/cards`, { method: 'POST', json: data }),
  updateDashboardCard: (id: string, data: DashboardCardPatch) =>
    request<DashboardCard>(`/dashboard-cards/${id}`, { method: 'PATCH', json: data }),
  previewDashboardGroup: (data: DashboardGroupInput, init: ApiRequestOptions = {}) =>
    request<DashboardGroupPreview>('/dashboard-groups/preview', {
      ...init,
      method: 'POST',
      json: data,
    }),
  createDashboardGroup: (dashboardId: string, data: DashboardGroupInput) =>
    request<DashboardCard>(`/dashboards/${dashboardId}/groups`, { method: 'POST', json: data }),
  /** A group's title, click-through and tiles at once; its tiles are replaced by the ones sent. */
  saveDashboardGroup: (id: string, data: DashboardGroupContent) =>
    request<DashboardCard>(`/dashboard-cards/${id}/group`, { method: 'PUT', json: data }),
  previewDashboardChart: (data: DashboardChartContent, init: ApiRequestOptions = {}) =>
    request<DashboardChartPreview>('/dashboard-charts/preview', {
      ...init,
      method: 'POST',
      json: data,
    }),
  createDashboardChart: (dashboardId: string, data: DashboardChartInput) =>
    request<DashboardCard>(`/dashboards/${dashboardId}/charts`, { method: 'POST', json: data }),
  /** A chart's search, measure, periods, title and click-through at once. */
  saveDashboardChart: (id: string, data: DashboardChartContent) =>
    request<DashboardCard>(`/dashboard-cards/${id}/chart`, { method: 'PUT', json: data }),
  deleteDashboardCard: (id: string) =>
    request<void>(`/dashboard-cards/${id}`, { method: 'DELETE' }),
  /** A copy of the card right after it, or at the end of `dashboard_id`. */
  duplicateDashboardCard: (id: string, dashboardId: string | null = null) =>
    request<DashboardCard>(`/dashboard-cards/${id}/duplicate`, {
      method: 'POST',
      json: { dashboard_id: dashboardId },
    }),
  /** Every card in a new order, each in its column and span, hidden or not; 409 when the cards changed meanwhile. */
  saveDashboardLayout: (dashboardId: string, data: DashboardLayout) =>
    request<DashboardCards>(`/dashboards/${dashboardId}/layout`, { method: 'PUT', json: data }),
  lists: (init: ApiRequestOptions = {}) => request<{ items: ThingList[] }>('/lists', init),
  getList: (id: string, init: ApiRequestOptions = {}) => request<ThingList>(`/lists/${id}`, init),
  createList: (data: ListInput) => request<ThingList>('/lists', { method: 'POST', json: data }),
  updateList: (id: string, data: ListPatch) =>
    request<ThingList>(`/lists/${id}`, { method: 'PATCH', json: data }),
  deleteList: (id: string) => request<{ id: string }>(`/lists/${id}`, { method: 'DELETE' }),
  // A list's public link: its owners and editors read and change it (a viewer gets a 403).
  listShare: (id: string, init: ApiRequestOptions = {}) =>
    request<ListShare>(`/lists/${id}/share`, init),
  shareList: (id: string) => request<ListShare>(`/lists/${id}/share`, { method: 'PUT' }),
  regenerateListShare: (id: string) =>
    request<ListShare>(`/lists/${id}/share/regenerate`, { method: 'POST' }),
  unshareList: (id: string) => request<void>(`/lists/${id}/share`, { method: 'DELETE' }),
  /** What a public link opens, read without an account; a link that opens nothing is a 404. */
  publicList: (token: string, init: ApiRequestOptions = {}) =>
    request<PublicList>(`/public/lists/${encodeURIComponent(token)}`, {
      ...init,
      workspace: false,
    }),
  // A visitor's reservations on a public link, by the list's key in a header
  // (never a cookie): reserve, take back, and restore a recovery code's page.
  reserve: (token: string, ref: string, key: string, data: ReserveInput) =>
    request<PublicReservation>(
      `/public/lists/${encodeURIComponent(token)}/reservations/${encodeURIComponent(ref)}`,
      { method: 'PUT', json: data, headers: visitor(key), workspace: false },
    ),
  unreserve: (token: string, ref: string, key: string) =>
    request<void>(
      `/public/lists/${encodeURIComponent(token)}/reservations/${encodeURIComponent(ref)}`,
      { method: 'DELETE', headers: visitor(key), workspace: false },
    ),
  restoreReservations: (token: string, key: string) =>
    request<PublicList>(`/public/lists/${encodeURIComponent(token)}/restore`, {
      method: 'POST',
      headers: visitor(key),
      workspace: false,
    }),
  /** What visitors reserved on a list: every one in `shown` mode, only how many otherwise. */
  listReservations: (id: string, init: ApiRequestOptions = {}) =>
    request<ListReservations>(`/lists/${id}/reservations`, init),
  removeReservation: (id: string, reservationId: string) =>
    request<void>(`/lists/${id}/reservations/${reservationId}`, { method: 'DELETE' }),
  clearReservations: (id: string) =>
    request<void>(`/lists/${id}/reservations`, { method: 'DELETE' }),
  /**
   * A static list's Things, in its sort or the one `sort` asks for this once,
   * with the class fields `fields` names.
   */
  listItems: (
    id: string,
    query: { fields?: string[]; sort?: string; sort_field?: string; direction?: string } = {},
    init: ApiRequestOptions = {},
  ) => request<ListItems>(`/lists/${id}/items`, { ...init, query }),
  addListItem: (id: string, thingId: string, note: string | null = null) =>
    request<ListItem>(`/lists/${id}/items`, {
      method: 'POST',
      json: { thing_id: thingId, note },
    }),
  addListItems: (id: string, thingIds: string[], note: string | null = null) =>
    request<BulkResult>(`/lists/${id}/items:bulk`, {
      method: 'POST',
      json: { thing_ids: thingIds, note },
    }),
  updateListItem: (id: string, thingId: string, note: string | null) =>
    request<ListItem>(`/lists/${id}/items/${thingId}`, { method: 'PATCH', json: { note } }),
  removeListItem: (id: string, thingId: string) =>
    request<{ list_id: string; thing_id: string }>(`/lists/${id}/items/${thingId}`, {
      method: 'DELETE',
    }),
  reorderList: (id: string, thingIds: string[]) =>
    request<{ thing_ids: string[] }>(`/lists/${id}/order`, {
      method: 'PUT',
      json: { thing_ids: thingIds },
    }),
  thingLists: (thingId: string, init: ApiRequestOptions = {}) =>
    request<{ items: ThingListRef[] }>(`/things/${thingId}/lists`, init),
  classes: (init: ApiRequestOptions = {}) => request<{ items: ThingClass[] }>('/classes', init),
  builtinClasses: (init: ApiRequestOptions = {}) =>
    request<{ items: BuiltinClass[] }>('/classes/builtin', init),
  /** Like `updateClass`: 409 `class.stale` when the block changed since `updated_at`. */
  updateBuiltinClass: (block: BuiltinBlock, data: BuiltinClassInput) =>
    request<BuiltinClass>(`/classes/builtin/${block}`, { method: 'PUT', json: data }),
  getClass: (id: string, init: ApiRequestOptions = {}) =>
    request<ThingClass>(`/classes/${id}`, init),
  createClass: (data: ClassInput) =>
    request<ThingClass>('/classes', { method: 'POST', json: data }),
  /** The whole class, from the editor that read `updated_at`; 409 `class.stale` when it was saved meanwhile. */
  updateClass: (id: string, data: ClassUpdateInput) =>
    request<ThingClass>(`/classes/${id}`, { method: 'PUT', json: data }),
  deleteClass: (id: string, detach = false) =>
    request<ClassDeleted>(`/classes/${id}`, {
      method: 'DELETE',
      query: detach ? { detach: true } : undefined,
    }),
  applyClass: (thingId: string, classId: string) =>
    request<Thing>(`/things/${thingId}/classes`, { method: 'POST', json: { class_id: classId } }),
  removeClass: (thingId: string, classId: string) =>
    request<Thing>(`/things/${thingId}/classes/${classId}`, { method: 'DELETE' }),
  showBuiltin: (thingId: string, block: BuiltinBlock) =>
    request<Thing>(`/things/${thingId}/builtin/${block}`, { method: 'POST' }),
  removeBuiltin: (thingId: string, block: BuiltinBlock) =>
    request<Thing>(`/things/${thingId}/builtin/${block}`, { method: 'DELETE' }),
  setFieldValues: (thingId: string, values: FieldValueInput[]) =>
    request<Thing>(`/things/${thingId}/fields`, { method: 'PUT', json: { values } }),
  setSlot: (thingId: string, slotFieldId: string | null) =>
    request<Thing>(`/things/${thingId}/slot`, {
      method: 'PUT',
      json: { slot_field_id: slotFieldId },
    }),
  setSlotLimits: (thingId: string, fieldId: string, limits: { min: number; max: number | null }) =>
    request<Thing>(`/things/${thingId}/slots/${fieldId}`, { method: 'PUT', json: limits }),
  clearSlotLimits: (thingId: string, fieldId: string) =>
    request<Thing>(`/things/${thingId}/slots/${fieldId}`, { method: 'DELETE' }),
  slotCandidates: (
    thingId: string,
    fieldId: string,
    query: { q?: string },
    init: ApiRequestOptions = {},
  ) =>
    request<SlotCandidates>(`/things/${thingId}/slots/${fieldId}/candidates`, { ...init, query }),
  photos: (id: string, init: ApiRequestOptions = {}) =>
    request<PhotoList>(`/things/${id}/photos`, init),
  uploadPhoto: (id: string, file: File) =>
    request<Photo>(`/things/${id}/photos`, { method: 'POST', body: fileForm(file) }),
  deletePhoto: (id: string, photoId: string) =>
    request<{ ok: boolean }>(`/things/${id}/photos/${photoId}`, { method: 'DELETE' }),
  setCover: (id: string, photoId: string) =>
    request<PhotoList>(`/things/${id}/photos/${photoId}/cover`, { method: 'POST' }),
  reorderPhotos: (id: string, photoIds: string[]) =>
    request<PhotoList>(`/things/${id}/photos/order`, {
      method: 'PUT',
      json: { photo_ids: photoIds },
    }),
  documents: (id: string, init: ApiRequestOptions = {}) =>
    request<DocumentList>(`/things/${id}/documents`, init),
  uploadDocument: (id: string, file: File, fields: { name?: string; kind?: DocumentKind | null }) =>
    request<ThingDocument>(`/things/${id}/documents`, {
      method: 'POST',
      body: fileForm(file, fields),
    }),
  updateDocument: (id: string, documentId: string, data: DocumentPatch) =>
    request<ThingDocument>(`/things/${id}/documents/${documentId}`, {
      method: 'PATCH',
      json: data,
    }),
  deleteDocument: (id: string, documentId: string) =>
    request<{ ok: boolean }>(`/things/${id}/documents/${documentId}`, { method: 'DELETE' }),
  maintenance: (id: string, init: ApiRequestOptions = {}) =>
    request<MaintenanceList>(`/things/${id}/maintenance`, init),
  addMaintenance: (id: string, data: MaintenanceInput) =>
    request<MaintenanceEntry>(`/things/${id}/maintenance`, { method: 'POST', json: data }),
  updateMaintenance: (id: string, entryId: string, data: MaintenancePatch) =>
    request<MaintenanceEntry>(`/things/${id}/maintenance/${entryId}`, {
      method: 'PATCH',
      json: data,
    }),
  deleteMaintenance: (id: string, entryId: string) =>
    request<{ ok: boolean }>(`/things/${id}/maintenance/${entryId}`, { method: 'DELETE' }),
  markMaintenanceDone: (id: string, entryId: string, data: MaintenanceDoneInput) =>
    request<MaintenanceDone>(`/things/${id}/maintenance/${entryId}/done`, {
      method: 'POST',
      json: data,
    }),
  skipMaintenance: (id: string, entryId: string, on: string) =>
    request<MaintenanceSkipped>(`/things/${id}/maintenance/${entryId}/skip`, {
      method: 'POST',
      json: { on },
    }),
  updateMaintenanceSeries: (id: string, seriesId: string, data: MaintenanceSeriesPatch) =>
    request<MaintenanceSeries>(`/things/${id}/maintenance-series/${seriesId}`, {
      method: 'PATCH',
      json: data,
    }),
  /** The workspace's maintenance: what is coming, or what was done and skipped. */
  workspaceMaintenance: (query: WorkspaceMaintenanceQuery, init: ApiRequestOptions = {}) =>
    request<WorkspaceMaintenancePage>('/maintenance', { ...init, query }),
  /** The nav badge: how many are overdue on the reader's day. */
  maintenanceSummary: (today: string, init: ApiRequestOptions = {}) =>
    request<MaintenanceSummary>('/maintenance/summary', { ...init, query: { today } }),
  /** This account's daily maintenance digest (Settings → Account). */
  maintenanceDigest: (init: ApiRequestOptions = {}) =>
    request<MaintenanceDigest>('/account/maintenance-digest', init),
  saveMaintenanceDigest: (data: MaintenanceDigestIn) =>
    request<MaintenanceDigest>('/account/maintenance-digest', { method: 'PUT', json: data }),
  deleteMaintenanceSeries: (id: string, seriesId: string) =>
    request<{ ok: boolean }>(`/things/${id}/maintenance-series/${seriesId}`, { method: 'DELETE' }),
  imports: (init: ApiRequestOptions = {}) => request<ImportList>('/imports', init),
  importStatus: (id: string, init: ApiRequestOptions = {}) =>
    request<ThingImport>(`/imports/${id}`, init),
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
    request<ThingImport>(`/imports/${id}/start`, { method: 'POST', json: data }),
  deleteImport: (id: string) => request<{ ok: boolean }>(`/imports/${id}`, { method: 'DELETE' }),
  /** The ZIP's response as it arrives: its headers name the file. */
  /** The active workspace as a ZIP, or with `id` that one, whichever is active. */
  exportWorkspace: (id?: string) =>
    request<Response>('/export', {
      responseType: 'response',
      ...(id ? { workspace: false, headers: { 'X-Workspace-ID': id } } : {}),
    }),
  /** `hideOutsideNames`: its history names no Thing the ZIP does not hold. */
  exportThing: (id: string, contents: boolean, hideOutsideNames: boolean) =>
    request<Response>(`/things/${id}/export`, {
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
  settings: (init: ApiRequestOptions = {}) => request<WorkspaceSettings>('/settings', init),
  // The workspaces themselves: the one in the path, not the active one (no X-Workspace-ID).
  createWorkspace: (name: string) =>
    request<WorkspaceSummary>('/workspaces', {
      method: 'POST',
      json: { name },
      workspace: false,
    }),
  workspace: (id: string, init: ApiRequestOptions = {}) =>
    request<WorkspaceDetail>(`/workspaces/${id}`, { ...init, workspace: false }),
  updateWorkspace: (id: string, data: WorkspacePatch) =>
    request<WorkspaceSummary>(`/workspaces/${id}`, {
      method: 'PATCH',
      json: data,
      workspace: false,
    }),
  /** Its owners and editors; a query it cannot search by is a 422 `thing.query_invalid`. */
  setDefaultSearch: (id: string, defaultSearch: string) =>
    request<DefaultSearch>(`/workspaces/${id}/default-search`, {
      method: 'PUT',
      json: { default_search: defaultSearch },
      workspace: false,
    }),
  /** `confirmName`: the workspace's name as the user typed it; the server compares. */
  deleteWorkspace: (id: string, confirmName: string) =>
    request<void>(`/workspaces/${id}`, {
      method: 'DELETE',
      json: { confirm_name: confirmName },
      workspace: false,
    }),
  setMemberRole: (id: string, userId: string, role: WorkspaceRole) =>
    request<WorkspaceMember>(`/workspaces/${id}/members/${userId}`, {
      method: 'PATCH',
      json: { role },
      workspace: false,
    }),
  /** The user's own id leaves the workspace. */
  removeMember: (id: string, userId: string) =>
    request<void>(`/workspaces/${id}/members/${userId}`, {
      method: 'DELETE',
      workspace: false,
    }),
  createWorkspaceInvite: (id: string, data: WorkspaceInviteInput) =>
    request<WorkspaceInviteCreated>(`/workspaces/${id}/invites`, {
      method: 'POST',
      json: data,
      workspace: false,
    }),
  revokeWorkspaceInvite: (id: string, inviteId: string) =>
    request<void>(`/workspaces/${id}/invites/${inviteId}`, {
      method: 'DELETE',
      workspace: false,
    }),
  workspaceInvite: (code: string, init: ApiRequestOptions = {}) =>
    request<WorkspaceInvitePreview>(`/workspace-invites/${encodeURIComponent(code)}`, {
      ...init,
      workspace: false,
    }),
  acceptWorkspaceInvite: (code: string) =>
    request<WorkspaceSummary>(`/workspace-invites/${encodeURIComponent(code)}/accept`, {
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
