import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import BorrowCenter from '@/views/BorrowCenter.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/borrow_center', name: 'borrow-center', component: BorrowCenter },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
