import { Route, Routes, Link, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import { Guard, PublicLayout, Workspace } from './layouts/Shells.jsx'
import { AuthPage } from './pages/Auth.jsx'
import { Home, Catalog, BookDetail } from './pages/Catalog.jsx'
import { MemberDashboard, MemberLoans, Notifications, Profile } from './pages/Member.jsx'
import { AdminBooks, AdminDashboard, AdminLoans, BookEditor, Members } from './pages/Admin.jsx'
import { Empty } from './components/ui.jsx'

function Missing() {
  return <Empty title="Page not found" description="The page may have moved or the address may be incomplete.">
    <Link className="button primary" to="/">Go to the library</Link>
  </Empty>
}

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return <Routes>
    <Route element={<PublicLayout />}>
      <Route index element={<Home />} />
      <Route path="login" element={<AuthPage key="login" />} />
      <Route path="register" element={<AuthPage key="register" registration />} />
      <Route path="books" element={<Catalog />} />
      <Route path="books/:id" element={<BookDetail />} />
      <Route path="*" element={<Missing />} />
    </Route>
    <Route path="member" element={<Guard role="MEMBER" />}>
      <Route element={<Workspace />}>
        <Route index element={<MemberDashboard />} />
        <Route path="dashboard" element={<MemberDashboard />} />
        <Route path="loans" element={<MemberLoans />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="profile" element={<Profile />} />
      </Route>
    </Route>
    <Route path="admin" element={<Guard role="LIBRARIAN" />}>
      <Route element={<Workspace />}>
        <Route index element={<AdminDashboard />} />
        <Route path="dashboard" element={<AdminDashboard />} />
        <Route path="books" element={<AdminBooks />} />
        <Route path="books/new" element={<BookEditor />} />
        <Route path="books/:id/edit" element={<BookEditor />} />
        <Route path="members" element={<Members />} />
        <Route path="loans" element={<AdminLoans key="all" />} />
        <Route path="overdue" element={<AdminLoans key="overdue" overdue />} />
      </Route>
    </Route>
  </Routes>
}
