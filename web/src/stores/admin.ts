// Вход администратора стенда. Смотреть монитор и журналы может любой, управлять — только после входа.
// Локально (ADMIN_TOKEN не задан) все считаются администраторами.
import { defineStore } from 'pinia'

export const ADMIN_KEY = 't-trips:admin-token'

export const useAdmin = defineStore('admin', {
  state: () => ({ required: true, admin: false, checked: false }),
  getters: { locked: (s) => s.checked && !s.admin },
  actions: {
    async check() {
      const t = localStorage.getItem(ADMIN_KEY)
      try {
        const r = await fetch('/api/admin/status', { headers: t ? { 'X-Admin-Token': t } : {} })
        const d = (await r.json()) as { required: boolean; admin: boolean }
        this.required = d.required
        this.admin = d.admin
        if (t && !d.admin) localStorage.removeItem(ADMIN_KEY)
      } catch { this.admin = false }
      this.checked = true
      return this.admin
    },
    async login(): Promise<boolean> {
      const t = window.prompt('Вход администратора стенда. Токен:')
      if (!t) return false
      localStorage.setItem(ADMIN_KEY, t.trim())
      const ok = await this.check()
      if (!ok) window.alert('Токен не подошёл')
      return ok
    },
    logout() {
      localStorage.removeItem(ADMIN_KEY)
      this.admin = !this.required
    },
  },
})
