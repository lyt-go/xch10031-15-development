import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import FireControlDashboard from '@/views/FireControlDashboard.vue'
import ReissueDeskView from '@/views/ReissueDeskView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: FireControlDashboard },
    { path: '/reissue-desk', name: 'reissue-desk', component: ReissueDeskView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
