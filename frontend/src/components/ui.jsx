import { useEffect, useRef, useState } from 'react'
import { AlertCircle, BookOpen, ChevronLeft, ChevronRight, CircleCheck, Inbox, LoaderCircle, Search, X } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Brand() {
  return <Link className="brand" to="/" aria-label="LibraFlow home">
    <span className="brand-icon"><BookOpen size={21} strokeWidth={1.8} /></span>
    <span>Libra<span className="brand-accent">Flow</span></span>
  </Link>
}

export function Header({ title, description, children }) {
  return <div className="section-heading">
    <div><h1>{title}</h1>{description && <p>{description}</p>}</div>
    {children && <div className="heading-action">{children}</div>}
  </div>
}

export function Feedback({ error, message, retry }) {
  const content = error?.message || message
  if (!content) return null
  return <div className={'feedback ' + (error ? 'feedback-error' : 'feedback-ok')} role={error ? 'alert' : 'status'}>
    {error ? <AlertCircle size={19} /> : <CircleCheck size={19} />}
    <span>{content}</span>
    {retry && <button className="text-button" onClick={retry}>Try again</button>}
  </div>
}

export function Empty({ title, description, icon: Icon = Inbox, children }) {
  return <div className="empty-state">
    <span className="empty-icon"><Icon size={25} strokeWidth={1.65} /></span>
    <h3>{title}</h3>{description && <p>{description}</p>}
    {children}
  </div>
}

export function Loading({ children = 'Loading…' }) {
  return <div className="loading" role="status"><LoaderCircle className="spin" size={19} />{children}</div>
}

export function SearchForm({ value = '', onSearch, placeholder = 'Search…', label = 'Search', hero = false }) {
  return <form className={'search-form' + (hero ? ' search-hero' : '')} role="search" onSubmit={event => {
    event.preventDefault()
    onSearch(new FormData(event.currentTarget).get('search').trim())
  }}>
    <Search size={19} aria-hidden="true" /><input key={value} name="search" type="search" aria-label={label} defaultValue={value} placeholder={placeholder} maxLength={150} />
    <button className="button primary" type="submit">Search</button>
  </form>
}

export function Pager({ pagination, change }) {
  if (!pagination || (pagination.total_pages <= 1 && pagination.page <= 1)) return null
  const { page, total_pages } = pagination
  return <nav className="pager" aria-label="Pagination">
    <button className="button secondary" disabled={page <= 1} onClick={() => change(page - 1)}><ChevronLeft size={16} />Previous</button>
    <span>Page {page} of {Math.max(total_pages, 1)}</span>
    <button className="button secondary" disabled={page >= total_pages} onClick={() => change(page + 1)}>Next<ChevronRight size={16} /></button>
  </nav>
}

export function Badge({ tone = 'neutral', children }) {
  return <span className={'badge badge-' + tone}>{children}</span>
}

const tones = { ACTIVE: 'green', RETURNED: 'neutral', PENDING: 'amber', RETURN_PENDING: 'amber', FAILED: 'red' }
const labels = { ACTIVE: 'On loan', RETURNED: 'Returned', PENDING: 'Borrow pending', RETURN_PENDING: 'Return pending', FAILED: 'Failed' }
export const statusOptions = Object.entries(labels)
export const LoanBadge = ({ loan }) => <Badge tone={loan.overdue ? 'red' : tones[loan.status]}>{loan.overdue ? 'Overdue' : labels[loan.status]}</Badge>
export const formatDate = value => value ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value)) : '—'

export function Confirm({ title, description, confirmLabel, onClose, onConfirm, danger }) {
  const dialog = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => { if (element.open) element.close() }
  }, [])
  return <dialog aria-labelledby="confirm-title" ref={dialog} onCancel={event => {
    event.preventDefault()
    if (!busy) onClose()
  }}>
    <div className="modal-inner">
      <button className="icon-button modal-close" disabled={busy} onClick={onClose} aria-label="Close"><X size={20} /></button>
      <h2 id="confirm-title">{title}</h2><p>{description}</p>
      <Feedback error={error} />
      <div className="button-row end">
        <button className="button secondary" disabled={busy} onClick={onClose} autoFocus>Cancel</button>
        <button className={'button ' + (danger ? 'danger' : 'primary')} disabled={busy} onClick={async () => {
          setBusy(true)
          setError(null)
          try { await onConfirm(); onClose() }
          catch (problem) { setError(problem); setBusy(false) }
        }}>{busy ? 'Working…' : confirmLabel}</button>
      </div>
    </div>
  </dialog>
}

const coverIcons = { Fiction: 'orbit', Science: 'rings', Mystery: 'arch', Essays: 'orbit', Nature: 'leaves', History: 'arch' }
const colors = ['moss', 'rust', 'navy', 'plum', 'ochre', 'teal']
const coverColors = { Fiction: 'moss', Science: 'navy', Mystery: 'rust', Essays: 'plum', Nature: 'teal', History: 'ochre' }
export function Cover({ book }) {
  const [failed, setFailed] = useState(null)
  const fallback = [...book.title].reduce((sum, char) => sum + char.charCodeAt(0), 0) % colors.length
  const color = Object.hasOwn(coverColors, book.category) ? coverColors[book.category] : colors[fallback]
  const artwork = Object.hasOwn(coverIcons, book.category) ? coverIcons[book.category] : 'orbit'
  return <div className={'cover-stage stage-' + color}>
    {book.cover_url && failed !== book.cover_url
      ? <img className="cover-image" loading="lazy" alt={'Cover of ' + book.title} src={book.cover_url} referrerPolicy="no-referrer" onError={() => setFailed(book.cover_url)} />
      : <div aria-hidden="true" className={'generated-cover cover-' + color}>
        <span className="cover-category">{book.category}</span>
        <i className={'cover-art art-' + artwork} />
        <strong>{book.title}</strong><small>{book.authors.join(', ')}</small>
      </div>}
  </div>
}

export function BookCard({ book }) {
  return <article className="book-card">
    <Link className="book-link" to={'/books/' + book.id}>
      <Cover book={book} />
      <div className="book-info">
        <span className="book-category">{book.category}</span>
        <h3>{book.title}</h3>
        <p>{book.authors.join(', ')}</p>
        <div className="book-meta">
          <Badge tone={book.available_copies > 0 ? 'green' : 'neutral'}>
            {book.available_copies > 0 ? book.available_copies + (book.available_copies === 1 ? ' copy available' : ' copies available') : 'Unavailable'}
          </Badge>
          <span className="book-details">Details</span>
        </div>
      </div>
    </Link>
  </article>
}
