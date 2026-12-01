import { useState } from 'react'
import { LibraryBig, Plus, Users } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Badge, Confirm, Empty, Feedback, Header, Loading, Pager, SearchForm, formatDate, statusOptions } from '../components/ui.jsx'
import { LoanPanel, Stats } from '../components/Loans.jsx'
import { useAuth } from '../context/Auth.jsx'
import { useQuery } from '../hooks/useQuery.js'

function useFilters(initial = {}) {
  const [params, update] = useSearchParams()
  const values = { ...initial }
  for (const key of Object.keys(initial)) if (params.has(key)) values[key] = params.get(key)
  values.page = Number(params.get('page')) || 1
  function change(fields) {
    const next = new URLSearchParams(params)
    if (!('page' in fields)) next.delete('page')
    for (const [key, value] of Object.entries(fields)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    update(next)
  }
  return [values, change]
}

export function AdminDashboard() {
  const result = useQuery(async (request, signal) => {
    const [books, members, loans] = await Promise.all([
      request('books', '/books/summary', { signal }),
      request('users', '/users', { signal, query: { limit: 1 } }),
      request('loans', '/loans/summary', { signal }),
    ])
    return { books: books.data, members: members.pagination.total, loans: loans.data }
  }, 'admin-summary', 20000)
  const recent = useQuery((request, signal) => request('loans', '/loans', { signal, query: { limit: 6 } }), 'admin-recent', 20000)
  const data = result.value
  return <>
    <Header title="Library overview" description="Monitor the collection, membership, and circulation.">
      <Link className="button primary" to="/admin/books/new"><Plus size={19} /> Add a book</Link>
    </Header>
    <Feedback error={result.error} retry={result.refresh} />
    {result.pending ? <Loading>Loading library totals…</Loading> : data && <Stats items={[
      ['books', 'Catalog titles', data.books.total_books, '/admin/books'],
      ['available', 'Available copies', data.books.available_copies, '/admin/books?available=true'],
      ['members', 'Members', data.members, '/admin/members'],
      ['active', 'Active loans', data.loans.active, '/admin/loans?status=ACTIVE'],
      ['overdue', 'Overdue loans', data.loans.overdue, '/admin/overdue'],
    ]} />}
    <LoanPanel result={recent} admin heading="Recent activity" link="/admin/loans" actions={false} />
  </>
}

export function AdminBooks() {
  const [filters, change] = useFilters({ search: '', available: '', category: '' })
  const [selected, setSelected] = useState(null)
  const [message, setMessage] = useState('')
  const { request } = useAuth()
  const result = useQuery((call, signal) => call('books', '/books', { signal, query: {
    ...filters, include_inactive: 'true',
  } }), JSON.stringify(filters))
  const categories = useQuery((call, signal) => call('books', '/books/categories', { signal, public: true }), 'categories')
  const rows = result.value?.data || []
  return <>
    <Header title="Books" description="Manage library titles and the number of copies available.">
      <Link className="button primary" to="/admin/books/new"><Plus size={19} /> Add a book</Link>
    </Header>
    <div className="toolbar">
      <SearchForm value={filters.search} onSearch={value => change({ search: value })} placeholder="Search title, author, or ISBN" label="Search books" />
      <label className="inline-field"><span className="sr-only">Availability</span>
        <select value={filters.available} onChange={event => change({ available: event.target.value })}>
          <option value="">All availability</option><option value="true">Available now</option><option value="false">Unavailable</option>
        </select></label>
      {categories.value && <label className="inline-field"><span className="sr-only">Book category</span>
        <select value={filters.category} onChange={event => change({ category: event.target.value })}>
          <option value="">All categories</option>{categories.value.data.map(category => <option key={category}>{category}</option>)}
        </select></label>}
    </div>
    <Feedback error={result.error} retry={result.refresh} /><Feedback message={message} />
    <div className="panel table-panel">
      {result.pending ? <Loading>Loading books…</Loading> : rows.length ? <div className="table-scroll"><table>
        <thead><tr><th>Title</th><th>Category</th><th>Copies</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{rows.map(book => <tr key={book.id}>
          <td><Link className="row-link" to={'/books/' + book.id}>{book.title}</Link><small>{book.authors.join(', ')} · {book.isbn}</small></td>
          <td>{book.category}</td><td>{book.available_copies} / {book.total_copies}</td>
          <td><Badge tone={book.is_active ? 'green' : 'neutral'}>{book.is_active ? 'Active' : 'Inactive'}</Badge></td>
          <td><div className="row-actions">{book.is_active && <>
            <Link className="button secondary small" to={'/admin/books/' + book.id + '/edit'}>Edit</Link>
            <button className="text-button danger-text" onClick={() => { setMessage(''); setSelected(book) }}>Deactivate</button>
          </>}</div></td>
        </tr>)}</tbody>
      </table></div> : !result.error && <Empty title="No books to show" description="Add a title or try changing the filters." icon={LibraryBig} />}
    </div>
    <Pager pagination={result.value?.pagination} change={value => change({ page: value })} />
    {selected && <Confirm title="Deactivate this book?" description={selected.title + ' will be removed from the public catalog.'}
      danger confirmLabel="Deactivate book" onClose={() => setSelected(null)} onConfirm={async () => {
        await request('books', '/books/' + selected.id, { method: 'DELETE' })
        setMessage('The book was deactivated.')
        result.refresh()
      }} />}
  </>
}

export function BookEditor() {
  const { id } = useParams()
  const result = useQuery((request, signal) => id ? request('books', '/books/' + id, { signal }) : Promise.resolve(null), id || 'new')
  return <>
    <Header title={id ? 'Edit book' : 'Add a book'} description={id ? 'Update catalog information and available stock.' : 'Add a title and its inventory to the catalog.'} />
    <Link className="text-button breadcrumb" to="/admin/books">All books</Link>
    {id ? result.pending ? <Loading /> : result.error ? <Feedback error={result.error} retry={result.refresh} />
      : result.value.data.is_active ? <BookForm key={id} book={result.value.data} />
        : <Empty title="This book is inactive" description="Its catalog record is available for viewing." />
      : <BookForm key="new" />}
  </>
}

function BookForm({ book }) {
  const { request } = useAuth()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const checkedOut = book ? book.total_copies - book.available_copies : 0
  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    const body = {
      ...fields, authors: fields.authors.split(/\r?\n/).map(author => author.trim()).filter(Boolean),
      total_copies: Number(fields.total_copies), publication_year: fields.publication_year ? Number(fields.publication_year) : null,
      cover_url: fields.cover_url.trim() || null,
    }
    try {
      await request('books', '/books' + (book ? '/' + book.id : ''), { method: book ? 'PATCH' : 'POST', body })
      navigate('/admin/books', { replace: true })
    } catch (problem) { setError(problem); setBusy(false) }
  }
  return <form className="panel form-panel form-grid" onSubmit={save}>
    <div className="fields-two">
      <label>Title<input name="title" required maxLength={200} defaultValue={book?.title} /></label>
      <label>Authors<textarea name="authors" rows="2" required maxLength={1820} placeholder="One author per line" defaultValue={book?.authors.join('\n')} /></label>
      <label>ISBN<input name="isbn" required maxLength={32} defaultValue={book?.isbn} /></label>
      <label>Category<input name="category" required maxLength={80} defaultValue={book?.category} /></label>
      <label>Publisher<input name="publisher" maxLength={120} defaultValue={book?.publisher} /></label>
      <label>Publication year<input name="publication_year" type="number" min="1" max="9999" defaultValue={book?.publication_year ?? ''} /></label>
      <label>Cover image URL<input name="cover_url" type="url" maxLength={1000} placeholder="https://" defaultValue={book?.cover_url ?? ''} /></label>
      <label>Total copies<input name="total_copies" required type="number" min={checkedOut} max="100000" defaultValue={book?.total_copies ?? 1} /></label>
    </div>
    {checkedOut > 0 && <p className="field-help">{checkedOut} {checkedOut === 1 ? 'copy is' : 'copies are'} on loan.</p>}
    <label>Description<textarea name="description" rows="4" maxLength={5000} defaultValue={book?.description} /></label>
    <Feedback error={error} />
    <div className="button-row"><button className="button primary" type="submit" disabled={busy}>{busy ? 'Saving…' : book ? 'Save changes' : 'Add book'}</button>
      <Link className="button secondary" to="/admin/books">Cancel</Link></div>
  </form>
}

export function Members() {
  const [filters, change] = useFilters({ search: '', is_active: '' })
  const [selected, setSelected] = useState(null)
  const [notice, setNotice] = useState('')
  const { request } = useAuth()
  const result = useQuery((call, signal) => call('users', '/users', { signal, query: filters }), JSON.stringify(filters))
  const rows = result.value?.data || []
  return <>
    <Header title="Members" description="Find library members and manage account access." />
    <div className="toolbar">
      <SearchForm value={filters.search} label="Search members" placeholder="Search name or email" onSearch={value => change({ search: value })} />
      <label className="inline-field"><span className="sr-only">Account status</span>
        <select value={filters.is_active} onChange={event => change({ is_active: event.target.value })}>
          <option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option>
        </select></label>
    </div>
    <Feedback error={result.error} retry={result.refresh} /><Feedback message={notice} />
    <div className="panel table-panel">
      {result.pending ? <Loading>Loading members…</Loading> : rows.length ? <div className="table-scroll"><table>
        <thead><tr><th>Member</th><th>Joined</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{rows.map(member => <tr key={member.id}>
          <td><strong>{member.full_name}</strong><small>{member.email}</small></td><td>{formatDate(member.created_at)}</td>
          <td><Badge tone={member.is_active ? 'green' : 'neutral'}>{member.is_active ? 'Active' : 'Inactive'}</Badge></td>
          <td><div className="row-actions"><Link className="button secondary small" to={'/admin/loans?user_id=' + member.id}>View loans</Link>
            <button className={'text-button' + (member.is_active ? ' danger-text' : '')} onClick={() => { setNotice(''); setSelected(member) }}>{member.is_active ? 'Deactivate' : 'Activate'}</button></div></td>
        </tr>)}</tbody>
      </table></div> : !result.error && <Empty title="No members found" icon={Users} description="Try another name, email, or account status." />}
    </div>
    <Pager pagination={result.value?.pagination} change={value => change({ page: value })} />
    {selected && <Confirm title={(selected.is_active ? 'Deactivate' : 'Activate') + ' this account?'}
      description={selected.is_active ? selected.full_name + ' will be unable to sign in or start new loans.' : selected.full_name + ' will be able to sign in and borrow again.'}
      danger={selected.is_active} confirmLabel={selected.is_active ? 'Deactivate account' : 'Activate account'} onClose={() => setSelected(null)}
      onConfirm={async () => {
        await request('users', '/users/' + selected.id + '/status', { method: 'PATCH', body: { is_active: !selected.is_active } })
        setNotice(selected.is_active ? 'The account was deactivated.' : 'The account was activated.')
        result.refresh()
      }} />}
  </>
}

export function AdminLoans({ overdue = false }) {
  const [filters, change] = useFilters(overdue ? { user_id: '', book_id: '' } : { user_id: '', book_id: '', status: '', search: '' })
  const result = useQuery((request, signal) => request('loans', overdue ? '/loans/overdue' : '/loans', {
    signal, query: filters,
  }), overdue + ':' + JSON.stringify(filters), 12000)
  return <>
    <Header title={overdue ? 'Overdue loans' : 'Loans'} description={overdue ? 'Review active loans past their due dates.' : 'Search circulation records and register returns.'} />
    <div className="toolbar">
      {!overdue && <>
        <SearchForm label="Search by book title" placeholder="Search book title" value={filters.search} onSearch={value => change({ search: value })} />
        <label className="inline-field"><span className="sr-only">Loan status</span>
          <select value={filters.status} onChange={event => change({ status: event.target.value })}>
            <option value="">All statuses</option>{statusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
      </>}
      <form className="toolbar loan-filters" key={filters.user_id + filters.book_id} onSubmit={event => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        change({ user_id: form.get('user_id').trim(), book_id: form.get('book_id').trim() })
      }}>
        <input aria-label="Member ID" name="user_id" placeholder="Member ID" defaultValue={filters.user_id} maxLength={36} pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}" />
        <input aria-label="Book ID" name="book_id" placeholder="Book ID" defaultValue={filters.book_id} maxLength={24} pattern="[0-9a-fA-F]{24}" />
        <button className="button secondary" type="submit">Apply filters</button>
        {(filters.user_id || filters.book_id) && <button className="text-button" type="button" onClick={() => change({ user_id: '', book_id: '' })}>Clear IDs</button>}
      </form>
    </div>
    <LoanPanel result={result} admin />
    <Pager pagination={result.value?.pagination} change={value => change({ page: value })} />
  </>
}
