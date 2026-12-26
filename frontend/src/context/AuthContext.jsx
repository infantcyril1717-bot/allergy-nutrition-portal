import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, clearLegacyStoredToken, setCsrfToken, setUnauthorizedHandler } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [profile, setProfile] = useState(null)
  const [initializing, setInitializing] = useState(true)
  const [sessionMessage, setSessionMessage] = useState('')

  const clearLocalSession = useCallback((message = '') => {
    setCsrfToken(null)
    clearLegacyStoredToken()
    setUser(null)
    setProfile(null)
    setSessionMessage(message)
  }, [])

  const logout = useCallback(
    async (message = '') => {
      try {
        await api.logout()
      } catch {
        // Always clear client view state even if network call fails
      }
      clearLocalSession(message)
    },
    [clearLocalSession],
  )

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearLocalSession('Your session expired or became invalid. Please sign in again.')
    })
    return () => setUnauthorizedHandler(null)
  }, [clearLocalSession])

  const refreshProfile = useCallback(async () => {
    const data = await api.getProfile()
    setProfile(data)
    setUser({
      id: data.id,
      name: data.name,
      email: data.email,
      role: data.role,
      is_active: data.is_active,
    })
    return data
  }, [])

  useEffect(() => {
    let active = true
    clearLegacyStoredToken()
    async function restoreSession() {
      try {
        const data = await api.getProfile({ notifyUnauthorized: false })
        if (!active) return
        setProfile(data)
        setUser({
          id: data.id,
          name: data.name,
          email: data.email,
          role: data.role,
          is_active: data.is_active,
        })
        await api.getCsrf().catch(() => {})
      } catch {
        if (active) {
          setCsrfToken(null)
          setUser(null)
          setProfile(null)
        }
      } finally {
        if (active) setInitializing(false)
      }
    }
    restoreSession()
    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (email, password) => {
    setSessionMessage('')
    const res = await api.login(email, password)
    setUser(res.user)
    const full = await api.getProfile()
    setProfile(full)
    return full
  }, [])

  const register = useCallback(async (name, email, password) => {
    setSessionMessage('')
    return api.register({ name, email, password })
  }, [])

  const value = {
    user,
    profile,
    initializing,
    sessionMessage,
    clearSessionMessage: () => setSessionMessage(''),
    login,
    register,
    logout,
    refreshProfile,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
