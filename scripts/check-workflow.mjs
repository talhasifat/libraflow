import assert from 'node:assert/strict'
import { randomBytes, randomUUID } from 'node:crypto'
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

async function api(service, path, { method = 'GET', token, body, key, status = [200] } = {}) {
  const headers = { Accept: 'application/json' }
  if (token) headers.Authorization = 'Bearer ' + token
  if (key) headers['Idempotency-Key'] = key
  if (body) headers['Content-Type'] = 'application/json'
  const response = await fetch(urls[service] + '/api/v1' + path, {
    method, headers, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(15000),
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

const admin = (await api('users', '/auth/login', { method: 'POST', body: { email, password } })).access_token
const suffix = randomUUID().slice(0, 8)
const credentials = { email: 'reader-' + suffix + '@example.test', password: randomBytes(20).toString('hex') }
await api('users', '/auth/register', { method: 'POST', body: { full_name: 'Workflow Reader', ...credentials }, status: [201] })
const member = await api('users', '/auth/login', { method: 'POST', body: credentials })
const title = 'Workflow Atlas ' + suffix
const isbn = '978' + (Number.parseInt(suffix, 16) % 10000000000).toString().padStart(10, '0')
const book = await api('books', '/books', {
  method: 'POST', token: admin, status: [201], body: { isbn, title, authors: ['Workflow Writer'], category: 'Testing', total_copies: 1 },
})
assert((await api('books', '/books?search=' + suffix)).some(item => item.id === book.id))

const key = randomUUID()
const borrow = await api('loans', '/loans/borrow', {
  method: 'POST', token: member.access_token, key, status: [201, 202], body: { book_id: book.id },
})
await waitFor(async () => (await api('loans', '/loans/' + borrow.id, { token: member.access_token })).status === 'ACTIVE', 'active loan')
const repeated = await api('loans', '/loans/borrow', {
  method: 'POST', token: member.access_token, key, body: { book_id: book.id },
})
assert.equal(repeated.id, borrow.id)
assert.equal((await api('books', '/books/' + book.id)).available_copies, 0)
assert((await api('loans', '/loans/me', { token: member.access_token })).some(item => item.id === borrow.id))
assert.equal((await api('loans', '/loans/me/summary', { token: member.access_token })).active, 1)

const notification = type => waitFor(async () => (await api('notifications', '/notifications', { token: member.access_token }))
  .find(item => item.loan_id === borrow.id && item.type === type), type)
const borrowed = await notification('BOOK_BORROWED')
assert.equal((await api('notifications', '/notifications/' + borrowed.id + '/read', { method: 'PATCH', token: member.access_token })).is_read, true)

await api('loans', '/loans/' + borrow.id + '/return', { method: 'POST', token: member.access_token, status: [200, 202] })
await waitFor(async () => (await api('loans', '/loans/' + borrow.id, { token: member.access_token })).status === 'RETURNED', 'completed return')
assert.equal((await api('books', '/books/' + book.id)).available_copies, 1)
await notification('BOOK_RETURNED')
const history = await api('loans', '/loans?user_id=' + member.user.id, { token: admin })
assert(history.some(item => item.id === borrow.id && item.status === 'RETURNED'))
console.log('Verified registration, catalog, borrow, inventory, both RabbitMQ notifications, and return history.')
