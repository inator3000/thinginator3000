// Print labels: the Things page's selection bar opens the label page for the
// Things picked, in the order they were picked, and leaves them picked.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ThingsSelectionBar from '../../src/components/ThingsSelectionBar.vue'
import { thing } from './lists-support'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

it('opens the label page for the picked Things', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  await router.push('/things')
  const picked = [thing('Drill'), thing('Box'), thing('Saw')]
  wrapper = mount(ThingsSelectionBar, {
    props: {
      picked: picked as never,
      allPicked: false,
      count: picked.length,
      allCount: picked.length,
      scope: { kind: 'ids', ids: picked.map((one) => one.id) },
      search: null,
      columns: [],
    },
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
  const button = [...document.querySelectorAll('button')].find(
    (one) => one.textContent?.trim() === 'Print labels',
  )!
  button.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/labels')
  expect(router.currentRoute.value.query.ids).toBe(picked.map((one) => one.id).join(','))
  expect(wrapper.emitted('finish')).toBeUndefined()
  expect(wrapper.emitted('done')).toBeUndefined()
})
