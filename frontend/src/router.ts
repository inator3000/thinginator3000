import { createRouter, createWebHistory } from 'vue-router'
import {
  firstQueryValue,
  installInatorRouterLifecycle,
  installModalRoutes,
  modalRoute,
  NotFoundPage,
  useToast,
} from '@inator3000/ui-kit/v2'
import { APP_TITLE, pageTitle } from './lib/pageTitle'
import { EVERY_HOLDER } from './lib/thingQuery'
import { useAuthStore } from './stores/auth'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      component: () => import('./views/auth/LoginView.vue'),
      meta: { title: 'Sign in', public: true },
    },
    {
      path: '/register',
      component: () => import('./views/auth/RegisterView.vue'),
      meta: { title: 'Create account', public: true },
    },
    {
      path: '/reset-password',
      component: () => import('./views/auth/ResetPasswordView.vue'),
      meta: { title: 'Reset password', public: true },
    },
    {
      // A list's public link: no account, no app frame (App.vue's public slot).
      path: '/l/:token',
      component: () => import('./views/lists/PublicListView.vue'),
      meta: { title: 'Shared list', public: true },
    },
    {
      path: '/',
      component: () => import('./views/dashboard/DashboardView.vue'),
      meta: { title: 'Dashboard', requiresAuth: true },
    },
    {
      path: '/things',
      component: () => import('./views/things/ThingsView.vue'),
      meta: { title: 'Things', requiresAuth: true },
    },
    {
      path: '/things/:id',
      component: () => import('./views/things/ThingView.vue'),
      meta: { title: 'Thing', requiresAuth: true },
    },
    {
      // A QR code's label link with its workspace, in capitals as the code
      // holds it (lib/thingCodes.ts): /A/<WORKSPACE>/000-001 is the label
      // page in that workspace, as /a/000-001?workspace=<id> always was.
      path: '/a/:workspace/:asset',
      redirect: (to) => ({
        path: `/a/${String(to.params.asset)}`,
        query: { ...to.query, workspace: String(to.params.workspace).toLowerCase() },
        hash: to.hash,
      }),
    },
    {
      // A printed label's link, as Homebox made them: /a/000-001 (/A/… too:
      // routes match in any case).
      path: '/a/:asset',
      component: () => import('./views/things/AssetView.vue'),
      meta: { title: 'Asset', requiresAuth: true },
    },
    {
      // Labels to print: `ids=a,b` or a place and all in it, `within=<id>`.
      path: '/labels',
      component: () => import('./views/things/LabelsView.vue'),
      meta: { title: 'Labels', requiresAuth: true },
    },
    {
      path: '/scan',
      component: () => import('./views/things/ScanView.vue'),
      meta: { title: 'Scan', requiresAuth: true },
    },
    {
      path: '/lists',
      component: () => import('./views/lists/ListsView.vue'),
      meta: { title: 'Lists', requiresAuth: true },
    },
    {
      path: '/lists/:id',
      component: () => import('./views/lists/ListView.vue'),
      meta: { title: 'List', requiresAuth: true },
    },
    // The places: the Things page's tree of every Thing that holds Things,
    // the wanted and gone ones too.
    {
      path: '/places',
      redirect: { path: '/things', query: { q: EVERY_HOLDER } },
    },
    {
      path: '/maintenance',
      component: () => import('./views/maintenance/MaintenanceView.vue'),
      meta: { title: 'Maintenance', requiresAuth: true },
    },
    {
      path: '/classes',
      component: () => import('./views/classes/ClassesView.vue'),
      meta: { title: 'Classes', requiresAuth: true },
    },
    {
      path: '/classes/built-in/:block',
      component: () => import('./views/classes/BuiltinClassView.vue'),
      meta: { title: 'Class', requiresAuth: true },
    },
    // The example classes had pages of their own: an old address opens Classes.
    { path: '/classes/examples/:slug', redirect: '/classes' },
    {
      path: '/classes/:id',
      component: () => import('./views/classes/ClassEditorView.vue'),
      meta: { title: 'Class', requiresAuth: true },
    },
    {
      path: '/tags',
      component: () => import('./views/tags/TagsView.vue'),
      meta: { title: 'Tags', requiresAuth: true },
    },
    // Tags were a section of Settings: the old address opens their page.
    { path: '/settings/tags', redirect: '/tags' },
    // Preferences were a page of their own: the old address opens their
    // section of Settings.
    { path: '/preferences', redirect: '/settings/preferences' },
    // Settings is a dialog over the page the user is on (App.vue's AppSettings);
    // opened from no page (a link, a reload, the old /settings) it stands over
    // the Dashboard.
    modalRoute('/settings/:rest(.*)*', {
      fallback: '/',
      meta: { title: 'Settings', requiresAuth: true },
    }),
    // A workspace invite's link: a dialog over the page (App.vue's
    // JoinWorkspace); opened from no page it stands over the Dashboard.
    modalRoute('/join/:code', {
      name: 'join',
      fallback: '/',
      meta: { title: 'Join a workspace', requiresAuth: true },
    }),
    {
      path: '/:pathMatch(.*)*',
      component: NotFoundPage,
      meta: { title: 'Not found', requiresAuth: true },
    },
  ],
})

// Before the app mounts, so a reload on /settings/... is seen as the dialog's.
installModalRoutes(router)

installInatorRouterLifecycle({
  router,
  bootstrap: () => useAuthStore().bootstrap(),
  isAuthenticated: () => useAuthStore().isAuthenticated,
  appTitle: APP_TITLE,
  // A list's page names the list once it has read it (lib/pageTitle.ts).
  pageTitle,
})

// A link that names a workspace (`?workspace=<id>`, as a maintenance digest's
// notification does: one per workspace) opens in it, whichever workspace the
// tab was in. Only once the navigation is confirmed, as switchWorkspace does:
// the open page's leave question is asked once, and kept edits keep both the
// page and its workspace. The page then mounts in the new workspace, and a
// query-only replace leaves the address with only the page.
router.afterEach((to, _from, failure) => {
  if (failure || !('workspace' in to.query)) return
  const id = firstQueryValue(to.query.workspace)
  const auth = useAuthStore()
  if (id && auth.user?.workspaces.some((one) => String(one.id) === id)) {
    auth.setActiveWorkspace(id)
  } else if (id && auth.user) {
    // Not in it: the page opens in the workspace the tab is in, and says so,
    // as a label's number may be another Thing's here.
    const here = auth.user.workspaces.find(
      (one) => String(one.id) === String(auth.activeWorkspaceId),
    )
    useToast().warning(
      `This link is for a workspace you are not in: opened in ${here ? `“${here.name}”` : 'yours'}`,
    )
  }
  const { workspace: _named, ...query } = to.query
  void router.replace({ path: to.path, query, hash: to.hash })
})
