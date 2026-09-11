import { createRouter, createWebHashHistory } from 'vue-router'

// 单一桌面视图：博客 / 知识库由 UI store 的 mode 切换（对应原型顶栏滑动开关）
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'desktop', component: () => import('@/views/Desktop.vue') },
    { path: '/post/:id', name: 'post', component: () => import('@/views/PostView.vue') },
    { path: '/showcase', name: 'showcase', component: () => import('@/views/ShowcaseView.vue') },
    { path: '/about', name: 'about', component: () => import('@/views/AboutView.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

export default router
