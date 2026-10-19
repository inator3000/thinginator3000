import { createInatorApiContext, createKitRoutes, type ApiRequestOptions } from '@inator/ui-kit/api'
import type {
  ApiToken,
  AuthTokens,
  ChildrenPolicy,
  Dashboard,
  LoginInput,
  PlaceNode,
  PlaceSummary,
  RegisterInput,
  Tag,
  Thing,
  ThingDeleted,
  ThingEventPage,
  ThingInput,
  ThingListQuery,
  ThingPage,
  ThingPatch,
  User,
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
  createThing: (data: ThingInput) => request<Thing>('/things', { method: 'POST', json: data }),
  updateThing: (id: string, data: ThingPatch) =>
    request<Thing>(`/things/${id}`, { method: 'PATCH', json: data }),
  moveThing: (id: string, parentId: string | null) =>
    request<Thing>(`/things/${id}/move`, { method: 'POST', json: { parent_id: parentId } }),
  deleteThing: (id: string, children?: ChildrenPolicy) =>
    request<ThingDeleted>(`/things/${id}`, { method: 'DELETE', query: { children } }),
  thingEvents: (
    id: string,
    query: { cursor?: string | null; limit?: number },
    init: ApiRequestOptions = {},
  ) => request<ThingEventPage>(`/things/${id}/events`, { ...init, query }),
  tags: (init: ApiRequestOptions = {}) => request<Tag[]>('/things/tags', init),
  places: (init: ApiRequestOptions = {}) => request<{ items: PlaceSummary[] }>('/places', init),
  placeTree: (init: ApiRequestOptions = {}) =>
    request<{ items: PlaceNode[] }>('/places/tree', init),
  dashboard: (init: ApiRequestOptions = {}) => request<Dashboard>('/dashboard', init),
}
