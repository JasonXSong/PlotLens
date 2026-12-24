import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'library',
      component: () => import('../views/LibraryView.vue'),
    },
    {
      path: '/book/:id',
      name: 'reader',
      component: () => import('../views/ReaderView.vue'),
    },
    {
      path: '/book/:id/ai',
      name: 'ai-panel',
      component: () => import('../views/AIPanelView.vue'),
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('../views/SettingsView.vue'),
    },
  ],
})

export default router
