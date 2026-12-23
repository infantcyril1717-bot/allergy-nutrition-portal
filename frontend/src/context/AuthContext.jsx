import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getStoredToken, setStoredToken, setUnauthorizedHandler } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [profile, setProfile] = useState(null)
  const [initializing, setInitializing] = useState(true)
  const [sessionMessage, setSessionMessage] = useState('')

  const logout = useCallback((message = '') => {
    setStoredToken(null)
    setUser(null)
    setProfile(null)
    setSessionMessage(message)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      logout('Your session expired or became invalid. Please sign in again.')
    })
    return () => setUnauthorizedHandler(null)
  }, [logout])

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
    async function restoreSession() {
      const token = getStoredToken()
      if (!token) {
        if (active) setInitializing(false)
        return
      }
      try {
        const data = await api.getProfile()
        if (active) {
          setProfile(data)
          setUser({
            id: data.id,
            name: data.name,
            email: data.email,
            role: data.role,
            is_active: data.is_active,
          })
        }
      } catch {
        if (active) {
          setStoredToken(null)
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

  const login = useCallback(
    async (email, password) => {
      setSessionMessage('')
      const res = await api.login(email, password)
      setStoredToken(res.access_token)
      setUser(res.user)
      const full = await api.getProfile()
      setProfile(full)
      return full
    },
    [],
  )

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
