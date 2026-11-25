import { createRouter, createWebHistory } from 'vue-router'

import CampaignListView from '../views/CampaignListView.vue'
import CampaignView from '../views/CampaignView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/campaigns' },
    {
      path: '/campaigns',
      name: 'campaigns',
      component: CampaignListView,
    },
    {
      path: '/campaigns/:campaignId',
      name: 'campaign',
      component: CampaignView,
      props: true,
    },
    { path: '/:pathMatch(.*)*', redirect: '/campaigns' },
  ],
})

export default router
