import { BookOpen, LibraryBig, SlidersHorizontal } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Badge, BookCard, Cover, Empty, Feedback, Loading, Pager, SearchForm, Confirm } from '../components/ui.jsx'
import { useAuth } from '../context/Auth.jsx'
import { useQuery } from '../hooks/useQuery.js'
import { createBorrowKey, shouldResetBorrowKey } from '../services/borrowKey.js'

const heroImage = import.meta.env.BASE_URL + 'library.jpg'
const itemsPath = '/books'
const sortOptions = new Set(['title', '-title', 'newest', 'oldest'])
const queryPage = value => Number.isInteger(Number(value)) ? Math.min(100000, Math.max(1, Number(value))) : 1
const filtersFor = (params) => ({
  search: params.get('search')?.slice(0, 150) || '', category: params.get('category')?.slice(0, 80) || '',
  available: ['true', 'false'].includes(params.get('available')) ? params.get('available') : '',
  sort: sortOptions.has(params.get('sort')) ? params.get('sort') : 'title',
  page: queryPage(params.get('page')), limit: 12,
})
const fetchBooks = (request, signal, query) => request('books', itemsPath, { public: true, signal, query })

function Categories({ data, selected, change }) {
  if (!data?.length) return null
  return <div className="category-row" role="group" aria-label="Filter by category">
    {['', ...data].map(category =>
      <button key={category} className={'chip' + (selected === category ? ' active' : '')}
        aria-pressed={selected === category} onClick={() => change(category)}>
        {category === '' ? <><LibraryBig size={16} /> All categories</> : category}
      </button>)}
  </div>
}

function CatalogResults({ result, change, clear }) {
  if (result.pending) return <div className="book-grid catalog-skeleton" aria-label="Loading books" role="status">
    {Array.from({ length: 4 }, (_, index) => <div key={index}><div /><span /><span /></div>)}
  </div>
  if (result.error) return <div className="panel"><Empty title="Catalog temporarily unavailable" icon={LibraryBig}
    description="The library could not load its books."><button className="button secondary" onClick={result.refresh}>Try again</button></Empty></div>
  return <>
    {result.value.data.length
      ? <div className="book-grid">{result.value.data.map(book => <BookCard key={book.id} book={book} />)}</div>
      : <div className="panel"><Empty title="No books found" description={clear ? 'Try a different search or clear the filters.' : 'New titles will appear here when they are added to the catalog.'} icon={BookOpen}>
        {clear && <button className="button secondary" onClick={clear}>Clear filters</button>}
      </Empty></div>}
    {change && <Pager pagination={result.value.pagination} change={change} />}
  </>
}

export function Home() {
  const navigate = useNavigate()
  const featured = useQuery((request, signal) => fetchBooks(request, signal, { sort: 'newest', limit: 4 }), 'featured')
  const categories = useQuery((request, signal) => request('books', '/books/categories', { signal, public: true }), 'categories')
  function browse(key, value) {
    navigate('/books' + (value ? '?' + new URLSearchParams({ [key]: value }) : ''))
  }
  return <>
    <section className="hero" aria-labelledby="hero-title">
      <div className="hero-photo" style={{ backgroundImage: 'url("' + heroImage + '")' }} />
      <div className="hero-inner">
        <span className="hero-label"><BookOpen size={16} /> The LibraFlow Library</span>
        <h1 id="hero-title">Your next chapter<br /><em>starts here.</em></h1>
        <p>Discover your next great read, borrow from the collection, and keep track of the books you love.</p>
        <SearchForm hero label="Search the catalog" placeholder="Search by title, author, or ISBN" onSearch={value => browse('search', value)} />
      </div>
    </section>
    <section className="featured" aria-labelledby="featured-title">
      <div className="subheading"><div><h2 id="featured-title">Explore the collection</h2><p>Recently added to the library</p></div>
        <Link className="button secondary" to="/books">Browse all books</Link></div>
      <Categories data={categories.value?.data} selected="" change={value => browse('category', value)} />
      <CatalogResults result={featured} />
    </section>
  </>
}

export function Catalog() {
  const [params, update] = useSearchParams()
  const query = filtersFor(params)
  const result = useQuery((request, signal) => fetchBooks(request, signal, query), JSON.stringify(query))
  const categories = useQuery((request, signal) => request('books', '/books/categories', { signal, public: true }), 'categories')
  function change(name, value) {
    const next = new URLSearchParams(params)
    if (name !== 'page') next.delete('page')
    if (value) next.set(name, value)
    else next.delete(name)
    update(next)
  }
  const filtered = query.search || query.available || query.category
  return <>
    <div className="catalog-heading"><h1>Book catalog</h1><p>Find a title, author, or subject and see which books are ready to borrow.</p></div>
    <div className="catalog-tools">
      <SearchForm value={query.search} label="Search the catalog" placeholder="Search by title, author, or ISBN" onSearch={value => change('search', value)} />
      <label className="inline-field"><SlidersHorizontal size={18} /><span className="sr-only">Availability</span>
        <select value={query.available} onChange={event => change('available', event.target.value)}>
          <option value="">All availability</option><option value="true">Available now</option><option value="false">Unavailable</option>
        </select>
      </label>
      <label className="inline-field"><span className="sr-only">Sort by</span>
        <select value={query.sort} onChange={event => change('sort', event.target.value)}>
          <option value="title">Title A–Z</option><option value="-title">Title Z–A</option>
          <option value="newest">Recently added</option><option value="oldest">Oldest additions</option>
        </select>
      </label>
    </div>
    <Categories data={categories.value?.data} selected={query.category} change={value => change('category', value)} />
    <div className="result-caption" aria-live="polite">{result.value && (result.value.pagination.total + (result.value.pagination.total === 1 ? ' book' : ' books'))}</div>
    <CatalogResults result={result} change={value => change('page', value)} clear={filtered || query.page > 1 ? () => update({}) : undefined} />
  </>
}

export function BookDetail() {
  const { id } = useParams()
  return <BookDetailContent key={id} id={id} />
}

function BookDetailContent({ id }) {
  const { user, request } = useAuth()
  const [confirm, setConfirm] = useState(false)
  const [loan, setLoan] = useState(null)
  const key = useRef(null)
  const result = useQuery((call, signal) => call('books', '/books/' + id, { public: user?.role !== 'LIBRARIAN', signal }), id)
  if (result.pending) return <Loading>Loading book…</Loading>
  if (result.error) return <Feedback error={result.error} retry={result.refresh} />
  const book = result.value.data
  const back = <Link className="text-button breadcrumb" to="/books">Book catalog</Link>
  return <>
    {back}
    <article className="book-detail panel">
      <Cover book={book} />
      <div className="detail-body">
        <span className="book-category">{book.category}</span>
        <h1>{book.title}</h1><p className="detail-author">by {book.authors.join(', ')}</p>
        <Badge tone={book.is_active && book.available_copies ? 'green' : 'neutral'}>
          {!book.is_active ? 'Inactive' : book.available_copies ? book.available_copies + ' of ' + book.total_copies + ' copies available' : 'Currently unavailable'}
        </Badge>
        {book.description && <p className="book-description">{book.description}</p>}
        <dl className="detail-fields">
          <div><dt>ISBN</dt><dd>{book.isbn}</dd></div>
          {book.publisher && <div><dt>Publisher</dt><dd>{book.publisher}</dd></div>}
          {book.publication_year && <div><dt>Published</dt><dd>{book.publication_year}</dd></div>}
        </dl>
        {loan
          ? <><Feedback message={loan.status === 'PENDING' ? 'Your request is pending. Check My loans for confirmation.' : 'The book has been added to your loans.'} />
            <Link className="button primary" to="/member/loans">View my loans</Link></>
          : book.is_active && (user?.role === 'MEMBER'
            ? <button className="button primary" onClick={() => setConfirm(true)} disabled={!book.available_copies}><BookOpen size={17} /> Borrow this book</button>
            : user
              ? <Link className="button primary" to={'/admin/books/' + id + '/edit'}>Manage this book</Link>
              : book.available_copies > 0 && <Link className="button primary" to="/login" state={{ next: '/books/' + id }}>Sign in to borrow</Link>)}
      </div>
    </article>
    {confirm && <Confirm title="Borrow this book?" description={'A copy of ' + book.title + ' will be added to your loans. You can see its due date in My loans.'}
      confirmLabel="Borrow book" onClose={() => setConfirm(false)} onConfirm={async () => {
        key.current ??= createBorrowKey()
        try {
          const { data } = await request('loans', '/loans/borrow', { method: 'POST', body: { book_id: id }, key: key.current })
          setLoan(data)
          result.refresh()
        } catch (error) {
          if (shouldResetBorrowKey(error.status)) key.current = null
          throw error
        }
      }} />}
  </>
}
