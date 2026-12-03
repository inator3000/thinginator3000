import type { KitInvite } from '@inator/ui-kit/api'
import type { components, paths } from './generated/openapi'

type Component<Name extends keyof components['schemas']> = components['schemas'][Name]
type Operation<Path extends keyof paths, Method extends keyof paths[Path]> = Exclude<
  paths[Path][Method],
  undefined
>

type JsonContent<Response> = Response extends {
  content: {
    'application/json': infer Body
  }
}
  ? Body
  : never

type SuccessJson<Path extends keyof paths, Method extends keyof paths[Path]> =
  Operation<Path, Method> extends {
    responses: infer Responses
  }
    ? Responses extends { 200: infer Response }
      ? JsonContent<Response>
      : Responses extends { 201: infer Response }
        ? JsonContent<Response>
        : never
    : never

type JsonRequest<Path extends keyof paths, Method extends keyof paths[Path]> =
  Operation<Path, Method> extends {
    requestBody: {
      content: {
        'application/json': infer Body
      }
    }
  }
    ? Body
    : never

export type AuthTokens = SuccessJson<'/api/auth/login', 'post'>
export type LoginInput = JsonRequest<'/api/auth/login', 'post'>
export type RegisterInput = JsonRequest<'/api/auth/register', 'post'>

// The generated schema is open (`[key: string]: unknown`), which would let a misspelled
// field compile. Keep the declared fields only.
type DeclaredFields<T> = {
  [Key in keyof T as string extends Key ? never : Key]: T[Key]
}
export type User = DeclaredFields<Component<'AuthMeOut'>>
export type ApiToken = DeclaredFields<Component<'WorkspaceApiTokenOut'>>
/**
 * `createKitRoutes` takes no type argument for invites, so this line is what holds the
 * kit's copy of the invite to this backend's contract. Invites are stored hashed: the
 * list answers `code: null`, which the kit's routes hand on as `''`. Nothing imports
 * it: it only has to compile.
 * @public
 */
export const sameInvite: KitInvite = {} as Omit<Component<'HashedInviteOut'>, 'code'> & {
  code: string
}

export type Thing = Component<'ThingOut'>
// GET /demo: whether this is a public demo (THING_DEMO=1), its next reset and shared account.
export type DemoInfo = Component<'DemoOut'>
export type ThingSummary = Component<'ThingSummaryOut'>
/** A Thing on a path, with its status (a gone one can still hold others). */
export type ThingPathStep = Component<'ThingPathStepOut'>
/** A Thing named by reference: a path's step without its status. */
export type ThingRef = Pick<ThingPathStep, 'id' | 'name' | 'is_place'>
export type ThingStatus = Component<'ThingStatus'>
export type ChildrenPolicy = Component<'ChildrenPolicy'>
export type ThingInput = JsonRequest<'/api/things', 'post'>
export type ThingPatch = JsonRequest<'/api/things/{thing_id}', 'patch'>
export type ThingPage = SuccessJson<'/api/things', 'get'>
/** What several Things directly hold, a page each, in the order asked. */
export type ThingChildren = SuccessJson<'/api/things/children', 'get'>
export type ThingDeleted = SuccessJson<'/api/things/{thing_id}', 'delete'>
export type ThingBulkInput = JsonRequest<'/api/things:bulk', 'post'>
export type BulkResult = Component<'BulkOut'>
export type ThingsInside = Component<'ThingsInsideOut'>
export type ScanSession = Component<'ScanSessionOut'>
export type ScanSessionAdd = Component<'ScanSessionAddOut'>
/** One action over every Thing a search finds, less those let go ("Select all 312"). */
export type ThingSearchBulkInput = JsonRequest<'/api/things:bulk-search', 'post'>
/** The search an action by search goes by: what `GET /things` was asked. */
export type ThingSearch = ThingSearchBulkInput['search']
export type BulkSearchResult = Component<'BulkSearchOut'>
/** Edit N things: the Things picked or found, the edit, and whether only to ask (`dry_run`). */
export type ThingBulkEditInput = JsonRequest<'/api/things:bulk-edit', 'post'>
/** What the edit takes from each Thing: only what it names changes. */
export type BulkEdit = NonNullable<ThingBulkEditInput['edit']>
export type BulkEditResult = Component<'BulkEditOut'>
export type BulkEditSummary = Component<'BulkEditSummaryOut'>
export type BulkEditUndo = Component<'BulkEditUndoOut'>
export type ThingEvent = Component<'ThingEventOut'>
/** History's filter: everything, the maintenance done and planned, or the Thing's own changes. */
export type HistoryKind = NonNullable<
  NonNullable<Operation<'/api/things/{thing_id}/events', 'get'>['parameters']['query']>['kind']
>
export type ThingEventPage = SuccessJson<'/api/things/{thing_id}/events', 'get'>
export type Tag = Component<'TagOut'>
export type TagColor = Component<'TagColor'>
export type TagCreate = JsonRequest<'/api/things/tags', 'post'>
export type TagPatch = JsonRequest<'/api/things/tags/{tag_id}', 'patch'>
export type TagDeleted = Component<'TagDeletedOut'>
export type PlaceSummary = Component<'PlaceSummaryOut'>
export type PlaceNode = Component<'PlaceNodeOut'>
export type ContentsValue = Component<'ContentsValueOut'>
export type CurrencyTotal = Component<'CurrencyTotalOut'>
export type Dashboard = SuccessJson<'/api/dashboard', 'get'>
export type Dashboards = Component<'DashboardsOut'>
export type DashboardPage = Component<'DashboardPageOut'>
export type DashboardPageInput = JsonRequest<'/api/dashboards', 'post'>
export type DashboardPagePatch = JsonRequest<'/api/dashboards/{dashboard_id}', 'patch'>
export type DashboardCard = Component<'DashboardCardOut'>
export type DashboardTile = Component<'TileOut'>
export type DashboardCards = Component<'DashboardCardsOut'>
export type DashboardDefinition = Component<'DashboardDefinition'>
export type DashboardImportInput = JsonRequest<'/api/dashboards/import', 'post'>
export type DashboardsDefinition = Component<'DashboardsDefinition'>
export type DashboardsImportInput = JsonRequest<'/api/dashboards/import-pages', 'post'>
export type DashboardCardInput = JsonRequest<'/api/dashboards/{dashboard_id}/cards', 'post'>
export type DashboardCardPatch = JsonRequest<'/api/dashboard-cards/{card_id}', 'patch'>
export type DashboardCardPreview = Component<'DashboardCardPreviewOut'>
export type DashboardCardResult = Component<'CardResultOut'>
export type DashboardLayout = JsonRequest<'/api/dashboards/{dashboard_id}/layout', 'put'>
export type DashboardGroupInput = JsonRequest<'/api/dashboards/{dashboard_id}/groups', 'post'>
export type DashboardGroupContent = JsonRequest<'/api/dashboard-cards/{card_id}/group', 'put'>
export type DashboardTileInput = Component<'TileIn'>
export type DashboardGroupPreview = Component<'GroupPreviewOut'>
export type DashboardChartInput = JsonRequest<'/api/dashboards/{dashboard_id}/charts', 'post'>
export type DashboardChartContent = JsonRequest<'/api/dashboard-cards/{card_id}/chart', 'put'>
export type DashboardChartPreview = Component<'ChartPreviewOut'>
export type DashboardChartResult = Component<'ChartResultOut'>
export type NextAssetId = Component<'NextAssetIdOut'>
export type FreeAssetIds = Component<'FreeAssetIdsOut'>
export type ShopSuggestion = Component<'ShopSuggestionOut'>
export type ThingListQuery = NonNullable<Operation<'/api/things', 'get'>['parameters']['query']>
export type ThingChildrenQuery = Operation<'/api/things/children', 'get'>['parameters']['query']
export type WorkspaceMaintenanceQuery = NonNullable<
  Operation<'/api/maintenance', 'get'>['parameters']['query']
>
export type ThingListItem = Component<'ThingListItemOut'>
export type ThingSortKey = Component<'ThingSort'>
export type ThingList = Component<'ListOut'>
export type ListInput = JsonRequest<'/api/lists', 'post'>
export type ListPatch = JsonRequest<'/api/lists/{list_id}', 'patch'>
export type ListItem = Component<'ListItemOut'>
export type ListItems = Component<'ListItemsOut'>
export type ListShare = Component<'ListShareOut'>
export type PublicList = Component<'PublicListOut'>
export type PublicThing = Component<'PublicThingOut'>
export type PublicReservation = Component<'PublicReservationOut'>
export type ReserveInput = Component<'ReserveIn'>
export type ReservationMode = Component<'ReservationMode'>
export type ListReservation = Component<'ListReservationOut'>
export type ListReservations = Component<'ListReservationsOut'>
export type ThingListRef = Component<'ThingListRefOut'>

export type ThingClass = Component<'ClassOut'>
export type ClassInput = JsonRequest<'/api/classes', 'post'>
export type ClassUpdateInput = JsonRequest<'/api/classes/{class_id}', 'put'>
export type ClassFieldInput = Component<'ClassFieldIn'>
export type FieldType = Component<'FieldType'>
export type ClassDeleted = SuccessJson<'/api/classes/{class_id}', 'delete'>
export type AppliedClass = Component<'AppliedClassOut'>
/** A value the Thing kept from a field it lost (its class removed, the field deleted, its type changed). */
export type ArchivedValue = Component<'ArchivedValueOut'>
export type BuiltinBlock = Component<'BuiltinBlock'>
export type BuiltinClass = Component<'BuiltinClassOut'>
/** A classes file as Export writes it (`kind: classes`, `version` 1, or 2 with the built-in classes' fields), by key, no ids. */
export type ClassFile = Component<'ClassFileOut'>
export type ClassFileInput = Component<'ClassFileIn'>
export type ClassImportPreview = Component<'ClassImportPreviewOut'>
export type ClassImportConflict = Component<'ClassImportConflictOut'>
export type ClassConflictChoice = Component<'ClassConflict'>
export type ClassImportBuiltinField = Component<'ClassImportBuiltinFieldOut'>
export type BuiltinFieldChoice = Component<'BuiltinFieldChoice'>
export type ClassResolution = Component<'ClassResolutionIn'>
export type ClassImported = Component<'ClassImportedOut'>
export type BuiltinClassInput = Component<'BuiltinClassIn'>
export type BuiltinFieldInput = Component<'BuiltinFieldIn'>
export type ThingField = Component<'ThingFieldOut'>
export type SlotState = Component<'SlotStateOut'>
export type FieldValueInput = Component<'FieldValueIn'>
export type SlotCandidates = SuccessJson<
  '/api/things/{thing_id}/slots/{field_id}/candidates',
  'get'
>
export type SlotCandidate = Component<'SlotCandidateOut'>
export type ThingCover = Component<'ThingCoverOut'>
export type Photo = Component<'PhotoOut'>
export type PhotoList = Component<'PhotoListOut'>
export type ThingDocument = Component<'DocumentOut'>
export type DocumentList = Component<'DocumentListOut'>
export type DocumentKind = Component<'DocumentKind'>
export type DocumentPatch = JsonRequest<'/api/things/{thing_id}/documents/{document_id}', 'patch'>
export type Purchase = Component<'PurchaseOut'>
export type PurchaseList = Component<'PurchaseListOut'>
export type PurchaseStats = Component<'PurchaseStatsOut'>
export type PurchaseSaved = Component<'PurchaseSavedOut'>
export type PurchaseInput = JsonRequest<'/api/things/{thing_id}/purchases', 'post'>
export type PurchasePatch = JsonRequest<'/api/things/{thing_id}/purchases/{purchase_id}', 'patch'>
export type MaintenanceEntry = Component<'MaintenanceOut'>
export type MaintenanceList = Component<'MaintenanceListOut'>
export type MaintenanceSpent = Component<'MaintenanceSpentOut'>
export type MaintenanceScheduled = Component<'MaintenanceScheduledOut'>
export type MaintenanceInput = JsonRequest<'/api/things/{thing_id}/maintenance', 'post'>
export type MaintenancePatch = JsonRequest<'/api/things/{thing_id}/maintenance/{entry_id}', 'patch'>
export type MaintenanceSeries = Component<'MaintenanceSeriesOut'>
export type MaintenanceDoneInput = Component<'MaintenanceDoneIn'>
export type MaintenanceDone = Component<'MaintenanceDoneOut'>
export type MaintenanceSkipped = Component<'MaintenanceSkippedOut'>
export type MaintenanceSeriesPatch = Component<'MaintenanceSeriesPatch'>
export type WorkspaceMaintenance = Component<'WorkspaceMaintenanceOut'>
export type WorkspaceMaintenancePage = Component<'WorkspaceMaintenancePageOut'>
export type MaintenanceSummary = Component<'MaintenanceSummaryOut'>
export type MaintenanceDigest = Component<'MaintenanceDigestOut'>
export type MaintenanceDigestIn = Component<'MaintenanceDigestIn'>
export type MaintenanceRule = Component<'MaintenanceRuleOut'>
export type MaintenanceRules = Component<'MaintenanceRulesOut'>
export type MaintenanceRuleInput = Component<'MaintenanceRuleIn'>
export type MaintenanceRulePatch = Component<'MaintenanceRulePatch'>
export type MaintenanceRuleThing = Component<'MaintenanceRuleThingOut'>
export type MaintenanceRuleThings = Component<'MaintenanceRuleThingsOut'>
export type MaintenanceRuleThingInput = Component<'MaintenanceRuleThingIn'>
export type MaintenanceRuleThingState = Component<'MaintenanceRuleThingStateOut'>
export type MaintenanceRuleShow = 'matching' | 'snoozed' | 'ignored'

export type ThingImport = Component<'ImportOut'>
export type ImportList = Component<'ImportListOut'>
export type ConflictPolicy = Component<'ConflictPolicy'>
export type ImportStart = JsonRequest<'/api/imports/{import_id}/start', 'post'>
export type ImportAddition = Component<'ImportAdditionOut'>
export type ImportChoice = Component<'ImportChoice'>
export type WorkspaceSettings = Component<'WorkspaceSettingsOut'>

export type WorkspaceSummary = Component<'WorkspaceSummaryOut'>
export type WorkspaceDetail = Component<'WorkspaceDetailOut'>
export type DefaultSearch = Component<'DefaultSearchOut'>
export type DefaultClasses = Component<'DefaultClassesOut'>
export type WorkspaceMember = Component<'WorkspaceMemberOut'>
export type WorkspaceRole = Component<'WorkspaceRoleName'>
export type WorkspaceInvite = Component<'WorkspaceInviteOut'>
export type WorkspaceInviteCreated = Component<'WorkspaceInviteCreatedOut'>
export type WorkspaceInviteInput = JsonRequest<'/api/workspaces/{workspace_id}/invites', 'post'>
export type WorkspaceInvitePreview = Component<'WorkspaceInvitePreviewOut'>
export type WorkspacePatch = JsonRequest<'/api/workspaces/{workspace_id}', 'patch'>
export type WorkspaceContents = Component<'WorkspaceContentsOut'>
/** What deleting a workspace, removing a member or revoking an invite answers. */
export type WorkspaceOk = Component<'WorkspaceOkOut'>
export type LabelTemplate = Component<'LabelTemplateOut'>
export type LabelTemplates = Component<'LabelTemplatesOut'>
