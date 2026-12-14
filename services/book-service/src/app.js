import { Types } from 'mongoose'
import { ApiError, httpService, ok, page } from './http.js'
import { reserveCopy, releaseCopy } from './inventory.js'
import { publicBook } from './model.js'
import { paths } from './openapi.js'
import * as schema from './schemas.js'

const base = '/api/v1/books'
const escapeRegex = value => value.replace(/[.*+?^$(){}|[\]\\]/g, '\\$&')
const missing = () => new ApiError(404, 'BOOK_NOT_FOUND', 'Book not found.')
const inactive = () => new ApiError(409, 'BOOK_INACTIVE', 'This book is inactive.')
const sort = { title: { title: 1 }, '-title': { title: -1 }, newest: { created_at: -1 }, oldest: { created_at: 1 } }
const borrowed = { $subtract: ['$total_copies', '$available_copies'] }

function handleIsbn(error) {
  if (error.code === 11000) throw new ApiError(409, 'ISBN_EXISTS', 'A book with this ISBN already exists.')
  throw error
}

export function createApp(books, settings, check) {
  const { app, authenticate, internal, finish, logger } = httpService('book-service', settings, check, paths)
  function librarian(req, _res, next) {
    if (req.actor.role !== 'LIBRARIAN') throw new ApiError(403, 'FORBIDDEN', 'Librarian access is required.')
    next()
  }
  const admin = [authenticate, librarian]
  const optional = (req, res, next) => req.get('Authorization') ? authenticate(req, res, next) : next()

  app.get(base, optional, async (req, res) => {
    const query = schema.list.parse(req.query)
    const includeInactive = query.include_inactive === 'true'
    if (includeInactive && req.actor?.role !== 'LIBRARIAN') throw new ApiError(403, 'FORBIDDEN', 'Librarian access is required.')
    const where = includeInactive ? {} : { is_active: true }
    if (query.category) where.category = query.category
    if (query.available === 'true') Object.assign(where, { is_active: true, available_copies: { $gt: 0 } })
    if (query.available === 'false') where.available_copies = 0
    if (query.search) {
      const pattern = new RegExp(escapeRegex(query.search), 'i')
      const normalized = query.search.replace(/[-\s]/g, '')
      const isbnPattern = /^[0-9Xx]+$/.test(normalized) ? new RegExp(normalized, 'i') : pattern
      where.$or = [{ title: pattern }, { authors: pattern }, { isbn: isbnPattern }]
    }
    const [rows, total] = await Promise.all([
      books.find(where).sort({ ...sort[query.sort], _id: 1 }).skip((query.page - 1) * query.limit).limit(query.limit).lean(),
      books.countDocuments(where),
    ])
    page(res, rows.map(publicBook), total, query)
  })
  app.get(base + '/categories', async (_req, res) => {
    const categories = await books.distinct('category', { is_active: true })
    ok(res, categories.sort((left, right) => left.localeCompare(right)))
  })
  app.get(base + '/summary', ...admin, async (_req, res) => {
    const [result] = await books.aggregate([
      { $match: { is_active: true } },
      { $group: { _id: null, total_books: { $sum: 1 }, available_copies: { $sum: '$available_copies' } } },
      { $project: { _id: 0 } },
    ])
    ok(res, result || { total_books: 0, available_copies: 0 })
  })
  app.get(base + '/:id', optional, async (req, res) => {
    const book = await books.findById(schema.bookId.parse(req.params.id)).lean()
    if (!book || (!book.is_active && req.actor?.role !== 'LIBRARIAN')) throw missing()
    ok(res, publicBook(book))
  })
  app.post(base, ...admin, async (req, res) => {
    const fields = schema.create.parse(req.body)
    try {
      ok(res, publicBook(await books.create({ ...fields, available_copies: fields.total_copies })), 201)
    } catch (error) { handleIsbn(error) }
  })
  app.patch(base + '/:id', ...admin, async (req, res) => {
    const id = schema.bookId.parse(req.params.id)
    const fields = schema.update.parse(req.body)
    const filter = { _id: new Types.ObjectId(id), is_active: true }
    const set = Object.fromEntries(Object.entries(fields).map(([key, value]) => [key, { $literal: value }]))
    if (fields.total_copies !== undefined) {
      filter.$expr = { $lte: [borrowed, fields.total_copies] }
      set.available_copies = { $subtract: [fields.total_copies, borrowed] }
    }
    let book
    try {
      book = await books.findOneAndUpdate(filter, [{ $set: set }], { returnDocument: 'after', updatePipeline: true }).lean()
    } catch (error) { handleIsbn(error) }
    if (!book) {
      const current = await books.findById(id).select('is_active').lean()
      if (!current) throw missing()
      if (!current.is_active) throw inactive()
      throw new ApiError(409, 'COPIES_RESERVED', 'Total copies cannot be less than the number on loan.')
    }
    ok(res, publicBook(book))
  })
  app.delete(base + '/:id', ...admin, async (req, res) => {
    const id = schema.bookId.parse(req.params.id)
    const book = await books.findOneAndUpdate({
      _id: id, is_active: true, $expr: { $eq: ['$total_copies', '$available_copies'] },
    }, { $set: { is_active: false } }, { new: true }).lean()
    if (book) return ok(res, publicBook(book))
    const current = await books.findById(id).lean()
    if (!current) throw missing()
    if (!current.is_active) return ok(res, publicBook(current))
    throw new ApiError(409, 'COPIES_RESERVED', 'All outstanding loans must be returned first.')
  })
  app.get('/internal/books/:id/availability', internal, async (req, res) => {
    const book = await books.findById(schema.bookId.parse(req.params.id)).select('is_active available_copies title').lean()
    if (!book?.is_active) throw missing()
    ok(res, { available_copies: book.available_copies, book_title: book.title })
  })
  app.post('/internal/books/:id/reserve', internal, async (req, res) => {
    ok(res, await reserveCopy(books, schema.bookId.parse(req.params.id), schema.inventory.parse(req.body).loan_id))
  })
  app.post('/internal/books/:id/release', internal, async (req, res) => {
    ok(res, await releaseCopy(books, schema.bookId.parse(req.params.id), schema.inventory.parse(req.body).loan_id))
  })
  return { app: finish(), logger }
}
