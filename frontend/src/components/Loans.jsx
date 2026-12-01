import { useState } from 'react'
import { BookOpen, CalendarClock, CircleCheck, Bell, LibraryBig, Users, Layers3 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Confirm, Empty, Feedback, LoanBadge, Loading, formatDate } from './ui.jsx'
import { useAuth } from '../context/Auth.jsx'

const metricStyle = {
  active: [BookOpen, 'sage'], overdue: [CalendarClock, 'rose'], returned: [CircleCheck, 'blue'], unread: [Bell, 'amber'],
  books: [LibraryBig, 'sage'], available: [Layers3, 'blue'], members: [Users, 'amber'],
}

export function Stats({ items }) {
  return <div className="stats-grid">
    {items.map(([name, label, value, path]) => {
      const [Icon, tone] = metricStyle[name]
      return <Link to={path} key={name} className="stat-card">
        <span className={'stat-icon stat-' + tone}><Icon size={20} /></span>
        <span className="stat-value">{value.toLocaleString()}</span><span className="stat-label">{label}</span>
      </Link>
    })}
  </div>
}

export function LoanPanel({ result, admin = false, heading, link, actions = true }) {
  const [selected, setSelected] = useState(null)
  const [message, setMessage] = useState('')
  const { request } = useAuth()
  const rows = result.value?.data || []
  return <section className="panel table-panel">
    {heading && <div className="panel-top"><h2>{heading}</h2>{link && <Link to={link} className="text-button">View all</Link>}</div>}
    <Feedback message={message} />
    <Feedback error={result.error} retry={result.refresh} />
    {result.pending ? <Loading>Loading loans…</Loading> : rows.length ? <>
      <div className="table-scroll">
        <table>
          <thead><tr><th>Book</th>{admin && <th>Member ID</th>}<th>Borrowed</th><th>Due date</th><th>Status</th>{actions && <th><span className="sr-only">Actions</span></th>}</tr></thead>
          <tbody>{rows.map(loan => <tr key={loan.id}>
            <td>{loan.book_title ? <Link className="row-link" to={'/books/' + loan.book_id}>{loan.book_title}</Link> : 'Reservation ' + (loan.status === 'FAILED' ? 'failed' : 'pending')}</td>
            {admin && <td><Link className="row-link member-id" title={loan.user_id} to={'/admin/loans?user_id=' + loan.user_id}>{loan.user_id.slice(0, 8)}</Link></td>}
            <td>{formatDate(loan.borrowed_at)}</td><td>{formatDate(loan.due_at)}</td><td><LoanBadge loan={loan} /></td>
            {actions && <td className="row-actions">{loan.status === 'ACTIVE' &&
              <button className="button secondary small" onClick={() => { setMessage(''); setSelected(loan) }}>Return</button>}</td>}
          </tr>)}</tbody>
        </table>
      </div></> : !result.error && <Empty title="No loans to show" icon={BookOpen}
        description={admin ? 'Loans that match this view will appear here.' : 'Borrow a book to start your loan history.'}>
        {!admin && <Link className="button secondary" to="/books">Browse catalog</Link>}
      </Empty>}
    {selected && <Confirm title="Return this book?" description={'Confirm the return of ' + selected.book_title + '.'}
      confirmLabel="Confirm return" onClose={() => setSelected(null)} onConfirm={async () => {
        const { data } = await request('loans', '/loans/' + selected.id + '/return', { method: 'POST' })
        setMessage(data.status === 'RETURN_PENDING' ? 'Return is pending while inventory is updated.' : 'The book was returned.')
        result.refresh()
      }} />}
  </section>
}
