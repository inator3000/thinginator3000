import { createRouter, createWebHistory } from 'vue-router'
import {
  installInatorRouterLifecycle,
  installModalRoutes,
  modalRoute,
  NotFoundPage,
} from '@inator/ui-kit/v2'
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
      // A printed label's link, as Homebox made them: /a/000-001.
      path: '/a/:asset',
      component: () => import('./views/things/AssetView.vue'),
      meta: { title: 'Asset', requiresAuth: true },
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
    {
      path: '/places',
      component: () => import('./views/places/PlacesView.vue'),
      meta: { title: 'Places', requiresAuth: true },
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
    {
      path: '/classes/:id',
      component: () => import('./views/classes/ClassEditorView.vue'),
      meta: { title: 'Class', requiresAuth: true },
    },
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
  appTitle: 'Thinginator3000',
})
