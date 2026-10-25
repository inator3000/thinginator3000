// Where a Thing lives, in lists. When the line is narrow the outer places
// give way first (measured in the browser shots, not here: no layout in
// happy-dom); the whole path shows on hover (audit C6).
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ThingPath from '../../src/components/ThingPath.vue'

const step = (n: number, name: string) => ({
  id: `019f0000-0000-7000-8000-0000000000b${n}`,
  name,
  is_place: true,
})
const path = [step(1, 'Квартира'), step(2, 'Кабінет'), step(3, 'Шафа'), step(4, 'Коробка 3')]

function render(props: Record<string, unknown>) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: {} }],
  })
  return mount(ThingPath, { props, global: { plugins: [router] } })
}

describe('a Thing path', () => {
  it('reads root first and shows the whole path on hover', () => {
    const line = render({ path })
    expect(line.text().replace(/\u00a0/g, ' ')).toBe('Квартира › Кабінет › Шафа › Коробка 3')
    expect(line.attributes('title')).toBe('Квартира › Кабінет › Шафа › Коробка 3')
  })

  it('shows a single place alone, with words before it', () => {
    const line = render({ path: [step(1, 'Garage')], prefix: 'in' })
    expect(line.text().replace(/ /g, ' ')).toBe('in Garage')
    expect(line.attributes('title')).toBe('in Garage')
  })
})
