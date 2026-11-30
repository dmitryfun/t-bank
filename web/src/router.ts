import { createRouter, createWebHistory } from 'vue-router'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    // Мобильный клиент (как в Figma): то, что видит клиент Т-Банка
    {
      path: '/',
      component: () => import('./client/ClientShell.vue'),
      meta: { bare: true },
      children: [
        { path: '', name: 'home', component: () => import('./client/screens/HomeScreen.vue'), meta: { title: 'Главная' } },
        { path: 'city', name: 'city', component: () => import('./client/screens/CityScreen.vue'), meta: { title: 'Город' } },
        { path: 'travel', name: 'travel', component: () => import('./client/screens/TravelScreen.vue'), meta: { title: 'Путешествия' } },
        { path: 'trip/new', name: 'build', component: () => import('./client/screens/BuildScreen.vue'), meta: { title: 'Поездка целиком' } },
        { path: 'trip/cart', name: 'cart', component: () => import('./client/screens/CartScreen.vue'), meta: { title: 'Ваша поездка' } },
        { path: 'trip/:id', name: 'trip', component: () => import('./client/screens/TripScreen.vue'), props: true, meta: { title: 'Оформление' } },
        { path: 'trips', name: 'trips', component: () => import('./client/screens/TripsScreen.vue'), meta: { title: 'Поездки' } },
      ],
    },
    // Панель инженера: внутренности оркестратора
    { path: '/console', name: 'builder', component: () => import('./pages/BuilderPage.vue'), meta: { title: 'Новая поездка' } },
    { path: '/orders/:id', name: 'order', component: () => import('./pages/OrderPage.vue'), props: true, meta: { title: 'Заказ' } },
    { path: '/chaos', name: 'chaos', component: () => import('./pages/ChaosPage.vue'), meta: { title: 'Панель хаоса' } },
    { path: '/ops', name: 'ops', component: () => import('./pages/OpsPage.vue'), meta: { title: 'Оператор' } },
    { path: '/dashboard', name: 'dashboard', component: () => import('./pages/DashboardPage.vue'), meta: { title: 'Заказы и метрики' } },
    { path: '/monitor', name: 'monitor', component: () => import('./pages/MonitorPage.vue'), meta: { title: 'Монитор', bare: true } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = `${(to.meta.title as string) || 'Т-Путешествия'} · Т-Путешествия`
})
