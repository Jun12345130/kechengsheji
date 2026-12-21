import { createRouter, createWebHistory } from 'vue-router'

import { useSessionStore } from '@/stores/session'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    children: [
      {
        path: '',
        name: 'dashboard',
        component: () => import('@/views/DashboardView.vue'),
        meta: { title: '总览', perm: 'can_view_dashboard' },
      },
      {
        path: 'data-versions',
        name: 'data-versions',
        component: () => import('@/views/DataVersionsView.vue'),
        meta: { title: '数据版本', perm: 'can_view_versions' },
      },
      {
        path: 'base-data/:entity(high-schools|junior-schools|students|plans|qualifications|choices)',
        name: 'base-data',
        component: () => import('@/views/BaseDataView.vue'),
        meta: { title: '基础数据', perm: 'can_view_basic_data' },
      },
      {
        path: 'imports',
        name: 'imports',
        component: () => import('@/views/ImportView.vue'),
        meta: { title: '数据导入', perm: 'can_view_imports' },
      },
      {
        path: 'generations',
        name: 'generations',
        component: () => import('@/views/GenerationView.vue'),
        meta: { title: '数据生成', perm: 'can_view_imports' },
      },
      {
        path: 'rule-configs',
        name: 'rule-configs',
        component: () => import('@/views/RuleConfigView.vue'),
        meta: { title: '规则参数', perm: 'can_view_rules' },
      },
      {
        path: 'runs',
        name: 'runs',
        component: () => import('@/views/RunsView.vue'),
        meta: { title: '运行记录', perm: 'can_view_runs' },
      },
      {
        path: 'runs/:runId(\\d+)',
        name: 'run-detail',
        component: () => import('@/views/RunDetailView.vue'),
        meta: { title: '运行详情', perm: 'can_view_runs' },
      },
      {
        path: 'runs/:runId(\\d+)/results/students/:studentId(\\d+)?',
        name: 'results-students',
        component: () => import('@/views/ResultsStudentsView.vue'),
        meta: { title: '考生结果', perm: 'can_view_results' },
      },
      {
        path: 'runs/:runId(\\d+)/results/plans/:planId(\\d+)?',
        name: 'results-plans',
        component: () => import('@/views/ResultsPlansView.vue'),
        meta: { title: '计划结果', perm: 'can_view_results' },
      },
      {
        path: 'runs/:runId(\\d+)/results/junior-schools/:juniorSchoolId(\\d+)?',
        name: 'results-junior',
        component: () => import('@/views/ResultsJuniorView.vue'),
        meta: { title: '初中名额', perm: 'can_view_results' },
      },
      {
        path: 'runs/:runId(\\d+)/stats',
        name: 'run-stats',
        component: () => import('@/views/StatsView.vue'),
        meta: { title: '统计', perm: 'can_view_results' },
      },
      {
        path: 'runs/:runId(\\d+)/compare',
        name: 'run-compare',
        component: () => import('@/views/CompareView.vue'),
        meta: { title: '运行对比', perm: 'can_view_results' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { public: true, title: '页面不存在' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const session = useSessionStore()

  if (to.meta.public) {
    if (to.name === 'login' && session.token) {
      const redirect = typeof to.query.redirect === 'string' ? to.query.redirect : '/'
      return redirect
    }
    return true
  }

  if (!session.token) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (!session.user) {
    try {
      await session.fetchMe()
    } catch {
      return { name: 'login', query: { redirect: to.fullPath } }
    }
  }

  const required = to.meta?.perm
  if (required && !session.can(required)) {
    const fallback = session.can('can_view_dashboard')
      ? { name: 'dashboard' }
      : session.can('can_view_runs')
        ? { name: 'runs' }
        : session.can('can_view_rules')
          ? { name: 'rule-configs' }
          : { name: 'data-versions' }
    if (fallback.name !== to.name) return fallback
    return true
  }

  return true
})

router.afterEach((to) => {
  document.title = to.meta?.title ? `${to.meta.title} - 广州中考录取模拟系统` : '广州中考录取模拟系统'
})

export default router
