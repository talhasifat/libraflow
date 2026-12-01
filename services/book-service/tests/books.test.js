import { generateKeyPairSync, randomUUID } from 'node:crypto'
import jwt from 'jsonwebtoken'
import mongoose from 'mongoose'
import supertest from 'supertest'
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import { createApp } from '../src/app.js'
import { Book, connect } from '../src/model.js'
import { reserveCopy, releaseCopy } from '../src/inventory.js'

const keys = generateKeyPairSync('rsa', { modulusLength: 2048 })
const settings = {
  ...keys, issuer: 'libraflow', audience: 'libraflow-web', internalToken: 'service-test-credential-for-books', logLevel: 'silent', origins: [],
}
const authorization = role => 'Bearer ' + jwt.sign({ role }, keys.privateKey, {
  algorithm: 'RS256', issuer: settings.issuer, audience: settings.audience, subject: randomUUID(), expiresIn: 300,
})
const input = { title: 'The Hidden Atlas', isbn: '9781960000015', category: 'History', authors: ['Daria Hill'], total_copies: 4 }
const bookId = () => new mongoose.Types.ObjectId()
const query = result => {
  const chain = {}
  for (const method of ['sort', 'select', 'skip', 'limit']) chain[method] = vi.fn(() => chain)
  chain.lean = vi.fn(async () => result)
  return chain
}

describe('catalog API with a mocked collection', () => {
  it('enforces librarian authorization and initializes the inventory', async () => {
    const books = { create: vi.fn(async data => ({ ...data, _id: bookId() })) }
    const http = supertest(createApp(books, settings, async () => {}).app)
    await http.post('/api/v1/books').set('Authorization', authorization('MEMBER')).send(input).expect(403)
    const created = await http.post('/api/v1/books').set('Authorization', authorization('LIBRARIAN')).send(input).expect(201)
    expect(created.body.data.available_copies).toBe(4)
    expect(books.create).toHaveBeenCalledTimes(1)
  })

  it('escapes search punctuation and applies bounded pagination', async () => {
    const builder = query([{ ...input, _id: bookId(), is_active: true }])
    const books = { find: vi.fn(() => builder), countDocuments: vi.fn(async () => 3) }
    const http = supertest(createApp(books, settings, async () => {}).app)
    const result = await http.get('/api/v1/books').query({ search: 'Atlas.*', category: 'History', page: 2, limit: 1 }).expect(200)
    expect(books.find.mock.calls[0][0].$or[0].title.test('AtlasX')).toBe(false)
    expect(builder.skip).toHaveBeenCalledWith(1)
    expect(result.body.pagination).toEqual({ page: 2, limit: 1, total: 3, total_pages: 3 })
    await http.get('/api/v1/books').query({ include_inactive: true }).expect(403)
    const docs = await http.get('/openapi.json').expect(200)
    expect(docs.body.paths).toHaveProperty('/internal/books/{id}/reserve')
  })

  it('uses a confirmed rejection and treats a repeated release as successful', async () => {
    const id = bookId()
    const loan = randomUUID()
    const found = { title: 'Atlas', available_copies: 0, is_active: true, reservations: [{ loan_id: loan, rejected: true }] }
    const books = { findOneAndUpdate: vi.fn(() => query(null)), findById: vi.fn(() => query(found)) }
    await expect(reserveCopy(books, id, loan)).rejects.toMatchObject({ code: 'BOOK_UNAVAILABLE' })
    found.reservations = [{ loan_id: loan, released_at: new Date() }]
    found.available_copies = 1
    await expect(releaseCopy(books, id, loan)).resolves.toEqual({ available_copies: 1 })
  })
})

const testUri = process.env.TEST_MONGODB_URI
describe.skipIf(!testUri)('atomic inventory against MongoDB', () => {
  const records = []
  beforeAll(async () => { await connect(testUri); await Book.init() })
  afterAll(async () => {
    if (records.length) await Book.deleteMany({ _id: { $in: records } })
    await mongoose.disconnect()
  })

  it('reserves one final copy, fences the rejected ID, and releases at most once', async () => {
    const isbn = ('978' + Date.now()).slice(0, 13)
    const book = await Book.create({ ...input, isbn, total_copies: 1, available_copies: 1 })
    records.push(book._id)
    const ids = [randomUUID(), randomUUID()]
    const outcomes = await Promise.allSettled(ids.map(loan => reserveCopy(Book, book.id, loan)))
    expect(outcomes.filter(item => item.status === 'fulfilled')).toHaveLength(1)
    const winner = outcomes.findIndex(item => item.status === 'fulfilled')
    const reserved = ids[winner]
    const rejected = ids[1 - winner]
    await expect(reserveCopy(Book, book.id, reserved)).resolves.toMatchObject({ available_copies: 0 })
    await Promise.all([releaseCopy(Book, book.id, reserved), releaseCopy(Book, book.id, reserved)])
    await expect(reserveCopy(Book, book.id, rejected)).rejects.toMatchObject({ code: 'BOOK_UNAVAILABLE' })
    expect((await Book.findById(book.id)).available_copies).toBe(1)
  })
})
