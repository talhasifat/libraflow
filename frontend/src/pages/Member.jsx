import { useState } from 'react'
import { Bell, BookOpen, CalendarClock, CircleCheck } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { Badge, Empty, Feedback, Header, Loading, Pager, formatDate, statusOptions } from '../components/ui.jsx'
import { LoanPanel, Stats } from '../components/Loans.jsx'
import { useAuth } from '../context/Auth.jsx'
import { useQuery } from '../hooks/useQuery.js'

export function MemberDashboard() {
  const { user } = useAuth()
  const summary = useQuery((request, signal) => request('loans', '/loans/me/summary', { signal }), 'mine-summary', 15000)
  const unread = useQuery((request, signal) => request('notifications', '/notifications/unread-count', { signal }), 'mine-unread', 15000)
  const recent = useQuery((request, signal) => request('loans', '/loans/me', { signal, query: { limit: 5 } }), 'recent', 15000)
  const stats = summary.value?.data
  const counters = [
    ...(stats ? [
      ['active', 'Active loans', stats.active, '/member/loans?status=ACTIVE'],
      ['overdue', 'Overdue loans', stats.overdue, '/member/loans?status=OVERDUE'],
      ['returned', 'Returned books', stats.returned, '/member/loans?status=RETURNED'],
    ] : []),
    ...(unread.value ? [['unread', 'Unread notifications', unread.value.data.count, '/member/notifications?unread=true']] : []),
  ]
  return <>
    <Header title={'Welcome, ' + user.full_name.split(/\s+/)[0]} description="See what you’re borrowing and what’s due next.">
      <Link className="button primary" to="/books"><BookOpen size={18} /> Browse catalog</Link>
    </Header>
    <Feedback error={summary.error || unread.error} retry={() => { summary.refresh(); unread.refresh() }} />
    {(summary.pending || unread.pending) && <Loading>Loading your overview…</Loading>}
    <Stats items={counters} />
    <LoanPanel result={recent} heading="Recently borrowed" link="/member/loans" actions={false} />
  </>
}

export function MemberLoans() {
  const [params, update] = useSearchParams()
  const status = params.get('status') || ''
  const page = Number(params.get('page')) || 1
  const result = useQuery((request, signal) => request('loans', '/loans/me', {
    signal, query: { status: status === 'OVERDUE' ? '' : status, overdue: status === 'OVERDUE', page },
  }), status + ':' + page, 12000)
  return <>
    <Header title="My loans" description="Track due dates and see your borrowing history.">
      <Link className="button primary" to="/books"><BookOpen size={18} /> Browse catalog</Link>
    </Header>
    <div className="toolbar"><label className="inline-field"><span className="sr-only">Loan status</span>
      <select value={status} onChange={event => update(event.target.value ? { status: event.target.value } : {})}>
        <option value="">All statuses</option><option value="OVERDUE">Overdue</option>
        {statusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label></div>
    <LoanPanel result={result} />
    <Pager pagination={result.value?.pagination} change={value => update(status ? { status, page: value } : { page: value })} />
  </>
}

const notificationIcons = { BOOK_BORROWED: BookOpen, BOOK_RETURNED: CircleCheck, LOAN_OVERDUE: CalendarClock }

export function Notifications() {
  const { request } = useAuth()
  const [params, update] = useSearchParams()
  const unread = params.get('unread') === 'true'
  const page = Number(params.get('page')) || 1
  const result = useQuery(async (call, signal) => {
    const [rows, count] = await Promise.all([
      call('notifications', '/notifications', { signal, query: { unread, page } }),
      call('notifications', '/notifications/unread-count', { signal }),
    ])
    return { ...rows, count: count.data.count }
  }, unread + ':' + page, 12000)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  async function mark(id) {
    setBusy(true)
    setError(null)
    try {
      await request('notifications', '/notifications/' + (id ? id + '/read' : 'read-all'), { method: 'PATCH' })
      if (unread && page > 1) update({ unread: 'true' })
      result.refresh()
    } catch (problem) { setError(problem) }
    finally { setBusy(false) }
  }
  return <>
    <Header title="Notifications" description="Updates about your borrowing, returns, and due dates.">
      <button className="button secondary" disabled={busy || !result.value?.count} onClick={() => mark()}><CircleCheck size={18} /> Mark all as read</button>
    </Header>
    <div className="toolbar">
      <button className={'chip' + (!unread ? ' active' : '')} aria-pressed={!unread} onClick={() => update({})}>All</button>
      <button className={'chip' + (unread ? ' active' : '')} aria-pressed={unread} onClick={() => update({ unread: 'true' })}>Unread{result.value ? ' (' + result.value.count + ')' : ''}</button>
    </div>
    <Feedback error={error || result.error} retry={!error && result.error ? result.refresh : undefined} />
    <div className="panel notification-panel">
      {result.pending ? <Loading>Loading notifications…</Loading> : result.value?.data.length ? <ul className="notifications">
        {result.value.data.map(item => {
          const Icon = notificationIcons[item.type] || Bell
          return <li className={item.is_read ? '' : 'unread'} key={item.id}>
            <span className={'stat-icon ' + (item.type === 'LOAN_OVERDUE' ? 'stat-rose' : 'stat-sage')}><Icon size={20} /></span>
            <div className="notification-content"><h3>{item.title} {!item.is_read && <Badge tone="green">Unread</Badge>}</h3>
              <p>{item.message}</p><time dateTime={item.created_at}>{formatDate(item.created_at)}</time></div>
            {!item.is_read && <button className="text-button" disabled={busy} onClick={() => mark(item.id)}>Mark as read</button>}
          </li>
        })}
      </ul> : !result.error && <Empty icon={Bell} title={unread ? 'You’re all caught up' : 'No notifications yet'} description="Updates about your loans will appear here." />}
    </div>
    <Pager pagination={result.value?.pagination} change={value => update(unread ? { unread: 'true', page: value } : { page: value })} />
  </>
}

export function Profile() {
  const { request, updateUser } = useAuth()
  const result = useQuery((call, signal) => call('users', '/users/me', { signal }), 'profile')
  const [status, setStatus] = useState({})
  const [busy, setBusy] = useState(false)
  const user = result.value?.data
  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setStatus({})
    const full_name = new FormData(event.currentTarget).get('full_name')
    try {
      const { data } = await request('users', '/users/me', { method: 'PATCH', body: { full_name } })
      updateUser(data)
      result.refresh()
      setStatus({ message: 'Your profile was updated.' })
    } catch (error) { setStatus({ error }) }
    finally { setBusy(false) }
  }
  return <>
    <Header title="My profile" description="View your membership details and update your display name." />
    <Feedback error={result.error} retry={result.refresh} />
    {result.pending ? <Loading /> : user && <section className="panel form-panel">
      <h2>Account details</h2>
      <form className="form-grid" onSubmit={save}>
        <label>Display name<input key={user.full_name} name="full_name" defaultValue={user.full_name} minLength={2} maxLength={120} required /></label>
        <label>Email address<input value={user.email} readOnly type="email" /></label>
        <dl className="detail-fields">
          <div><dt>Role</dt><dd>Member</dd></div><div><dt>Status</dt><dd><Badge tone={user.is_active ? 'green' : 'red'}>{user.is_active ? 'Active' : 'Inactive'}</Badge></dd></div>
          <div><dt>Member since</dt><dd>{formatDate(user.created_at)}</dd></div>
        </dl>
        <Feedback {...status} />
        <div><button type="submit" className="button primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></div>
      </form>
    </section>}
  </>
}
