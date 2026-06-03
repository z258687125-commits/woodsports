import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('@/views/login/LoginView.vue'),
      meta: { title: '登录' },
    },
    {
      path: '/',
      component: () => import('@/layouts/MainLayout.vue'),
      redirect: '/dashboard',
      children: [
        {
          path: 'dashboard',
          name: 'Dashboard',
          component: () => import('@/views/dashboard/DashboardView.vue'),
          meta: { title: '数据看板', icon: 'Odometer' },
        },
        {
          path: 'venues',
          name: 'Venues',
          component: () => import('@/views/venue/VenueList.vue'),
          meta: { title: '场馆管理', icon: 'OfficeBuilding' },
        },
        {
          path: 'venues/:id/courts',
          name: 'Courts',
          component: () => import('@/views/court/CourtList.vue'),
          meta: { title: '场地管理', icon: 'Basketball' },
        },
        {
          path: 'bookings',
          name: 'Bookings',
          component: () => import('@/views/booking/BookingList.vue'),
          meta: { title: '订单管理', icon: 'Document' },
        },
        {
          path: 'users',
          name: 'Users',
          component: () => import('@/views/user/UserList.vue'),
          meta: { title: '用户管理', icon: 'User' },
        },
      ],
    },
  ],
})

// 导航守卫
router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('token')
  if (to.path !== '/login' && !token) {
    next('/login')
  } else if (to.path === '/login' && token) {
    next('/dashboard')
  } else {
    next()
  }
})

export default router
