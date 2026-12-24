import { useState } from 'react'
import { BookOpen, Eye, EyeOff } from 'lucide-react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Feedback } from '../components/ui.jsx'
import { dashboard, useAuth } from '../context/Auth.jsx'

export function AuthPage({ registration = false }) {
  const { user, authenticate } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const next = location.state?.next
  const destination = role => typeof next === 'string' && /^\/(?:books|member|admin)(?:[/?]|$)/.test(next) ? next : dashboard(role)
  const artwork = 'url("' + import.meta.env.BASE_URL + 'library.jpg")'

  if (user) return <Navigate to={destination(user.role)} replace />
  async function submit(event) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError(null)
    try {
      const signedIn = await authenticate(registration ? 'register' : 'login', fields)
      navigate(destination(signedIn.role), { replace: true })
    } catch (problem) {
      setError(problem)
      setBusy(false)
    }
  }

  return <section className="auth-layout">
    <div className="auth-art" style={{ '--auth-photo': artwork }}>
      <div><BookOpen size={28} /><h2>The library is yours to explore.</h2></div>
    </div>
    <div className="auth-card">
      <h1>{registration ? 'Join the library' : 'Welcome back'}</h1>
      <p>{registration ? 'Create an account to borrow books and track your loans.' : 'Sign in to access your library account.'}</p>
      <form className="form-grid" onSubmit={submit}>
        {registration && <label>Full name<input name="full_name" autoComplete="name" required minLength={2} maxLength={120} /></label>}
        <label>Email address<input name="email" autoComplete="email" type="email" required maxLength={254} /></label>
        <label>Password
          <span className="password-field">
            <input name="password" autoComplete={registration ? 'new-password' : 'current-password'} type={show ? 'text' : 'password'}
              required minLength={registration ? 8 : 1} maxLength={72} />
            <button type="button" className="icon-button" onClick={() => setShow(value => !value)} aria-label={show ? 'Hide password' : 'Show password'}>{show ? <EyeOff size={19} /> : <Eye size={19} />}</button>
          </span>
        </label>
        {registration && <p className="field-help">Use at least 8 characters.</p>}
        <Feedback error={error} />
        <button type="submit" className="button primary" disabled={busy}>{busy ? 'Please wait…' : registration ? 'Create account' : 'Sign in'}</button>
      </form>
      <p className="auth-alt">{registration ? 'Already a member? ' : 'New to the library? '}
        <Link to={registration ? '/login' : '/register'} state={location.state}>{registration ? 'Sign in' : 'Join the library'}</Link>
      </p>
    </div>
  </section>
}
