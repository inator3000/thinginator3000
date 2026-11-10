import { createRouter, createWebHistory } from 'vue-router'
import { installInatorRouterLifecycle, NotFoundPage } from '@inator/ui-kit/v2'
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
      path: '/places',
      component: () => import('./views/places/PlacesView.vue'),
      meta: { title: 'Places', requiresAuth: true },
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
    {
      path: '/settings',
      component: () => import('./views/settings/SettingsView.vue'),
      meta: { title: 'Settings', requiresAuth: true },
    },
    {
      path: '/:pathMatch(.*)*',
      component: NotFoundPage,
      meta: { title: 'Not found', requiresAuth: true },
    },
  ],
})

installInatorRouterLifecycle({
  router,
  bootstrap: () => useAuthStore().bootstrap(),
  isAuthenticated: () => useAuthStore().isAuthenticated,
  appTitle: 'Thinginator3000',
})
