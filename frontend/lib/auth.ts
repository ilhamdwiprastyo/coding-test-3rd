import { create } from 'zustand'
import { authApi } from './api'

interface User {
  id: number
  email: string
  username: string
  full_name?: string
  is_active: boolean
}

interface AuthStore {
  user: User | null
  token: string | null
  isLoading: boolean
  isAuthenticated: boolean
  login: (username: string, password: string) => Promise<void>
  register: (email: string, username: string, password: string, fullName?: string) => Promise<void>
  logout: () => void
  loadUser: () => Promise<void>
}

export const useAuth = create<AuthStore>((set) => ({
  user: null,
  token: null,
  isLoading: true,
  isAuthenticated: false,

  login: async (username: string, password: string) => {
    try {
      const data = await authApi.login(username, password)
      const token = data.access_token

      localStorage.setItem('token', token)
      document.cookie = `token=${token}; path=/; max-age=${30 * 60}`

      const userData = await authApi.getMe()
      localStorage.setItem('user', JSON.stringify(userData))

      set({
        user: userData,
        token,
        isAuthenticated: true,
        isLoading: false,
      })
    } catch (error) {
      set({ user: null, token: null, isAuthenticated: false, isLoading: false })
      throw error
    }
  },

  register: async (email: string, username: string, password: string, fullName?: string) => {
    try {
      await authApi.register(email, username, password, fullName)
      await useAuth.getState().login(username, password)
    } catch (error) {
      throw error
    }
  },

  logout: () => {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    document.cookie = 'token=; path=/; max-age=0'
    set({ user: null, token: null, isAuthenticated: false })
  },

  loadUser: async () => {
    const token = localStorage.getItem('token')
    const userStr = localStorage.getItem('user')

    if (!token) {
      set({ isLoading: false, isAuthenticated: false })
      return
    }

    try {
      const userData = await authApi.getMe()
      set({
        user: userData,
        token,
        isAuthenticated: true,
        isLoading: false,
      })
    } catch (error) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      set({ user: null, token: null, isAuthenticated: false, isLoading: false })
    }
  },
}))
