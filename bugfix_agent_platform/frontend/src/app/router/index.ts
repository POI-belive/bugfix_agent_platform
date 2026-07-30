import { createRouter, createWebHistory } from 'vue-router'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      redirect: '/runs',
    },
    {
      path: '/runs',
      name: 'runs',
      component: () => import('../../pages/runs/RunsPage.vue'),
      meta: { title: '运行记录' },
    },
    {
      path: '/runs/new',
      name: 'run-create',
      component: () => import('../../pages/run-create/RunCreatePage.vue'),
      meta: { title: '发起 Bug 修复' },
    },
    {
      path: '/runs/:threadId',
      name: 'run-detail',
      component: () => import('../../pages/run-detail/RunDetailPage.vue'),
      meta: { title: '运行工作台' },
    },
    {
      path: '/health',
      name: 'health',
      component: () => import('../../pages/platform-health/PlatformHealthPage.vue'),
      meta: { title: '平台状态' },
    },
    {
      path: '/settings/model',
      name: 'model-settings',
      component: () => import('../../pages/model-settings/ModelSettingsPage.vue'),
      meta: { title: '模型配置' },
    },
  ],
})
