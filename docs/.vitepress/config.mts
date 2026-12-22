import { defineConfig } from 'vitepress'

// The docs site: `npm run docs:build` writes static files to .vitepress/dist.
// It is served from the root of its own host (base "/").
export default defineConfig({
  title: 'Thinginator 3000',
  description: 'A self-hosted household inventory: the things you own, where they are, and what needs doing to them.',
  lang: 'en-US',
  base: '/',
  appearance: 'dark',
  lastUpdated: false,
  srcExclude: ['README.md', 'history/**', '**/node_modules/**'],
  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: '/logo.svg' }],
    ['meta', { name: 'theme-color', content: '#1c1d20' }],
  ],
  themeConfig: {
    logo: { src: '/logo.svg', alt: '' },
    siteTitle: 'Thinginator 3000',
    search: { provider: 'local' },
    outline: { level: [2, 3] },
    nav: [
      { text: 'Install', link: '/install/quick-start', activeMatch: '^/install/' },
      { text: 'Guides', link: '/guides/things-and-places', activeMatch: '^/guides/' },
      { text: 'Administration', link: '/administration/accounts', activeMatch: '^/administration/' },
      { text: 'Reference', link: '/reference/query-language', activeMatch: '^/reference/' },
      { text: 'Demo', link: 'https://demo.thing.inator3000.app' },
    ],
    sidebar: [
      {
        text: 'Overview',
        items: [
          { text: 'What it is', link: '/overview' },
          { text: 'Try the demo', link: '/demo' },
          { text: 'FAQ', link: '/faq' },
        ],
      },
      {
        text: 'Install',
        items: [
          { text: 'Quick start (setup script)', link: '/install/quick-start' },
          { text: 'Requirements', link: '/install/requirements' },
          { text: 'Docker Compose', link: '/install/docker-compose' },
          { text: 'Configuration', link: '/install/configuration' },
          { text: 'Reverse proxy', link: '/install/reverse-proxy' },
          { text: 'Backup and restore', link: '/install/backup-and-restore' },
          { text: 'Upgrading', link: '/install/upgrading' },
          { text: 'Uninstall or start over', link: '/install/uninstall' },
        ],
      },
      {
        text: 'Guides',
        items: [
          { text: 'Things and places', link: '/guides/things-and-places' },
          { text: 'Search', link: '/guides/search' },
          { text: 'Classes', link: '/guides/classes' },
          { text: 'Tags', link: '/guides/tags' },
          { text: 'Lists and wishlists', link: '/guides/lists' },
          { text: 'Dashboard', link: '/guides/dashboard' },
          { text: 'Maintenance and rules', link: '/guides/maintenance' },
          { text: 'Notifications', link: '/guides/notifications' },
          { text: 'Labels and blank labels', link: '/guides/labels' },
          { text: 'Printing on a Niimbot', link: '/guides/niimbot' },
          { text: 'Import from Homebox', link: '/guides/import-homebox' },
          { text: 'Export and move', link: '/guides/export' },
        ],
      },
      {
        text: 'Administration',
        items: [
          { text: 'Accounts and workspaces', link: '/administration/accounts' },
          { text: 'Single sign-on (OIDC)', link: '/administration/sso' },
          { text: 'API and tokens', link: '/administration/api' },
        ],
      },
      {
        text: 'Reference',
        collapsed: true,
        items: [
          { text: 'Query language', link: '/reference/query-language' },
          { text: 'Name templates', link: '/reference/name-templates' },
          { text: 'Dashboard pages as YAML', link: '/reference/dashboard-yaml' },
          { text: 'Import and export format', link: '/reference/import-export' },
          { text: 'Development', link: '/reference/development' },
        ],
      },
    ],
    socialLinks: [{ icon: 'github', link: 'https://github.com/inator3000/thinginator3000' }],
    footer: {
      message:
        'Released under the AGPL-3.0 licence. Source, releases and changelog on <a href="https://github.com/inator3000/thinginator3000">GitHub</a>.',
      copyright:
        'Device pictures in the screenshots: <a href="https://www.zigbee2mqtt.io/supported-devices/">zigbee2mqtt.io</a> (GPL-3.0).',
    },
  },
})
