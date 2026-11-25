import { mount, type MountingOptions } from '@vue/test-utils'
import type { Component } from 'vue'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

export async function createTestRouter(initialPath = '/campaigns'): Promise<Router> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', redirect: '/campaigns' },
      {
        path: '/campaigns',
        name: 'campaigns',
        component: { template: '<div />' },
      },
      {
        path: '/campaigns/:campaignId',
        name: 'campaign',
        component: { template: '<div />' },
      },
    ],
  })
  await router.push(initialPath)
  await router.isReady()
  return router
}

export interface MountedWithRouter {
  wrapper: ReturnType<typeof mount>
  router: Router
}

export async function mountWithRouter(
  component: Component,
  options: MountingOptions<Record<string, unknown>> = {},
  initialPath = '/campaigns',
): Promise<MountedWithRouter> {
  const router = await createTestRouter(initialPath)
  const wrapper = mount(component, {
    ...options,
    global: {
      ...options.global,
      plugins: [router, ...(options.global?.plugins ?? [])],
    },
  })
  return { wrapper, router }
}
