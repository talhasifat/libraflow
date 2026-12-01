import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from '../services/api.js'

const AuthContext = createContext(null)
export const dashboard = role => role === 'LIBRARIAN' ? '/admin/dashboard' : '/member/dashboard'

export function AuthProvider({ children }) {
  const [session, setSession] = useState(null)
  const signOut = useCallback(() => setSession(null), [])
  const token = session?.token
  const expires = session?.expires

  useEffect(() => {
    if (!expires) return undefined
    const timer = setTimeout(signOut, Math.max(0, expires - Date.now()))
    return () => clearTimeout(timer)
  }, [expires, signOut])

  const authenticate = useCallback(async (mode, form) => {
    const { data } = await api('users', '/auth/' + mode, { method: 'POST', body: form })
    setSession({ user: data.user, token: data.access_token, expires: Date.now() + data.expires_in * 1000 })
    return data.user
  }, [])
  const request = useCallback(async (service, path, options = {}) => {
    try {
      return await api(service, path, { ...options, token: options.public ? null : token })
    } catch (error) {
      if (error.status === 401 && token && !options.public) {
        setSession(current => current?.token === token ? null : current)
      }
      throw error
    }
  }, [token])
  const updateUser = useCallback(user => setSession(current => current && { ...current, user }), [])
  const value = useMemo(() => ({
    user: session?.user, request, authenticate, signOut, updateUser,
  }), [session, request, authenticate, signOut, updateUser])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)
