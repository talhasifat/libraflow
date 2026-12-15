import assert from 'node:assert/strict'
import { randomBytes, randomInt, randomUUID } from 'node:crypto'
import { setTimeout as sleep } from 'node:timers/promises'

const urls = {
  users: process.env.USER_SERVICE_URL || 'http://127.0.0.1:3001',
  books: process.env.BOOK_SERVICE_URL || 'http://127.0.0.1:3002',
  loans: process.env.LOAN_SERVICE_URL || 'http://127.0.0.1:3003',
  notifications: process.env.NOTIFICATION_SERVICE_URL || 'http://127.0.0.1:3004',
}
const email = process.env.LIBRARIAN_EMAIL
const password = process.env.LIBRARIAN_PASSWORD
if (!email || !password) throw new Error('Set LIBRARIAN_EMAIL and LIBRARIAN_PASSWORD for a local test account.')
const smoke = process.env.LIBRAFLOW_DEV_SMOKE === '1'
const passed = check => { if (smoke) console.log(check) }

async function api(service, path, { method = 'GET', token, body, key, status = [200] } = {}) {
  const headers = { Accept: 'application/json' }
  if (token) headers.Authorization = 'Bearer ' + token
  if (key) headers['Idempotency-Key'] = key
  if (body) headers['Content-Type'] = 'application/json'
  const response = await fetch(urls[service] + '/api/v1' + path, {
    method, headers, redirect: 'error', body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(15000),
  })
  const data = await response.json()
  assert(status.includes(response.status), service + ' ' + path + ' returned ' + response.status + ' ' + (data.error?.code || ''))
  return data.data
}

async function waitFor(check, label) {
  for (let count = 0; count < 30; count++) {
    const value = await check()
    if (value) return value
    await sleep(1000)
  }
  throw new Error('Timed out waiting for ' + label)
}

const librarian = await api('users', '/auth/login', { method: 'POST', body: { email, password } })
assert(librarian.user.role === 'LIBRARIAN' && librarian.user.email === email.trim().toLowerCase() && librarian.access_token)
const admin = librarian.access_token
passed('librarian-login')
const suffix = randomUUID().replaceAll('-', '')
const credentials = { email: 'workflow-' + suffix + '@example.test', password: randomBytes(20).toString('hex') }
const registered = await api('users', '/auth/register', { method: 'POST', body: { full_name: 'Workflow Reader', ...credentials }, status: [201] })
assert(registered.user.id && registered.user.email === credentials.email && registered.user.role === 'MEMBER')
passed('member-registration')
const member = await api('users', '/auth/login', { method: 'POST', body: credentials })
assert(member.user.id === registered.user.id && member.user.role === 'MEMBER' && member.access_token)
passed('member-login')
const title = 'Workflow Atlas ' + suffix
const isbn = '978' + randomInt(10000000000).toString().padStart(10, '0')
const book = await api('books', '/books', {
  method: 'POST', token: admin, status: [201], body: { isbn, title, authors: ['Workflow Writer'], category: 'Testing', total_copies: 1 },
})
assert(book.id && book.title === title && book.isbn === isbn && book.total_copies === 1 && book.available_copies === 1)
passed('catalog-create')
assert((await api('books', '/books?search=' + suffix)).some(item => item.id === book.id && item.title === title))
passed('catalog-search')

const key = randomUUID()
const borrow = await api('loans', '/loans/borrow', {
  method: 'POST', token: member.access_token, key, status: [201, 202], body: { book_id: book.id },
})
assert(borrow.id && borrow.book_id === book.id && borrow.user_id === member.user.id)
passed('borrow')
const loanIs = async status => {
  const item = await api('loans', '/loans/' + borrow.id, { token: member.access_token })
  assert(item.id === borrow.id && item.book_id === book.id && item.user_id === member.user.id)
  return item.status === status
}
await waitFor(() => loanIs('ACTIVE'), 'active loan')
passed('active-loan')
const repeated = await api('loans', '/loans/borrow', {
  method: 'POST', token: member.access_token, key, body: { book_id: book.id },
})
assert.equal(repeated.id, borrow.id)
assert.equal(repeated.status, 'ACTIVE')
passed('borrow-idempotency')
assert.equal((await api('books', '/books/' + book.id)).available_copies, 0)
passed('inventory-decrement')
const active = await api('loans', '/loans/me', { token: member.access_token })
assert(active.length === 1 && active[0].id === borrow.id && active[0].status === 'ACTIVE')
assert.equal((await api('loans', '/loans/me/summary', { token: member.access_token })).active, 1)
passed('single-active-loan')

const notification = type => waitFor(async () => (await api('notifications', '/notifications', { token: member.access_token }))
  .find(item => item.loan_id === borrow.id && item.type === type), type)
const borrowed = await notification('BOOK_BORROWED')
assert(borrowed.id && borrowed.is_read === false)
assert.equal((await api('notifications', '/notifications/' + borrowed.id + '/read', { method: 'PATCH', token: member.access_token })).is_read, true)
passed('borrow-notification')

await api('loans', '/loans/' + borrow.id + '/return', { method: 'POST', token: member.access_token, status: [200, 202] })
await waitFor(() => loanIs('RETURNED'), 'completed return')
passed('return')
assert.equal((await api('books', '/books/' + book.id)).available_copies, 1)
passed('inventory-restored')
const returned = await notification('BOOK_RETURNED')
assert(returned.id && returned.id !== borrowed.id)
passed('return-notification')
const history = await api('loans', '/loans?user_id=' + member.user.id, { token: admin })
assert(history.length === 1 && history[0].id === borrow.id && history[0].status === 'RETURNED' && history[0].returned_at)
assert.equal((await api('loans', '/loans/me/summary', { token: member.access_token })).active, 0)
passed('returned-loan-history')
if (!smoke) console.log('Verified registration, catalog, borrow, inventory, both RabbitMQ notifications, and return history.')
