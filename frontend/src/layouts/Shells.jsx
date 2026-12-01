import { useState } from 'react'
import { Bell, BookCopy, BookOpen, CalendarClock, LibraryBig, LayoutDashboard, LogOut, Menu, UserRound, Users, X } from 'lucide-react'
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Brand } from '../components/ui.jsx'
import { dashboard, useAuth } from '../context/Auth.jsx'

export function PublicLayout() {
  const { user } = useAuth()
  return <div className="site-shell">
    <a className="skip" href="#main">Skip to content</a>
    <header className="site-header">
      <div className="site-container topbar">
        <Brand />
        <nav className="main-nav" aria-label="Main navigation">
          <NavLink to="/" end>Discover</NavLink><NavLink to="/books">Catalog</NavLink>
        </nav>
        <div className="site-auth">
          {user
            ? <Link className="button primary" to={dashboard(user.role)}>My workspace</Link>
            : <><Link className="button ghost" to="/login">Sign in</Link><Link className="button primary" to="/register">Join the library</Link></>}
        </div>
      </div>
    </header>
    <main id="main" className="site-container site-main"><Outlet /></main>
    <footer className="site-footer">
      <div className="site-container footer-inner">
        <Brand />
        <div><Link to="/books">Browse catalog</Link><Link to={user ? dashboard(user.role) : '/login'}>{user ? 'My workspace' : 'Member sign in'}</Link></div>
      </div>
    </footer>
  </div>
}

export function Guard({ role }) {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" replace state={{ next: location.pathname + location.search }} />
  if (user.role !== role) return <Navigate to={dashboard(user.role)} replace />
  return <Outlet />
}

const member = [
  ['Overview', '/member/dashboard', LayoutDashboard],
  ['Browse catalog', '/books', LibraryBig],
  ['My loans', '/member/loans', BookOpen],
  ['Notifications', '/member/notifications', Bell],
  ['My profile', '/member/profile', UserRound],
]
const librarian = [
  ['Overview', '/admin/dashboard', LayoutDashboard],
  ['Books', '/admin/books', LibraryBig],
  ['Members', '/admin/members', Users],
  ['Loans', '/admin/loans', BookCopy],
  ['Overdue', '/admin/overdue', CalendarClock],
]

export function Workspace() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const routes = user.role === 'LIBRARIAN' ? librarian : member
  const initials = user.full_name.trim().split(/\s+/).slice(0, 2).map(name => name[0]).join('').toUpperCase()
  return <div className="workspace">
    <a className="skip" href="#main">Skip to content</a>
    <aside className="sidebar">
      <div className="sidebar-top">
        <Brand />
        <button className="icon-button menu-trigger" aria-label={open ? 'Close navigation' : 'Open navigation'}
          aria-expanded={open} aria-controls="workspace-menu" onClick={() => setOpen(value => !value)}>
          {open ? <X size={22} /> : <Menu size={22} />}
        </button>
      </div>
      <div className={'sidebar-body' + (open ? ' is-open' : '')} id="workspace-menu">
        <p className="sidebar-label">{user.role === 'LIBRARIAN' ? 'Librarian workspace' : 'Member workspace'}</p>
        <nav className="sidebar-nav" aria-label="Workspace">
          {routes.map(([label, path, Icon]) =>
            <NavLink to={path} key={path} onClick={() => setOpen(false)}><Icon size={19} /> {label}</NavLink>)}
        </nav>
        <div className="sidebar-account">
          <div className="account-info"><span className="avatar">{initials}</span><span>{user.full_name}</span></div>
          <button className="icon-button" onClick={() => { signOut(); navigate('/') }} aria-label="Sign out"><LogOut size={19} /></button>
        </div>
      </div>
    </aside>
    <main className="workspace-main" id="main"><Outlet /></main>
  </div>
}
