import { z } from 'zod'
import { pagination } from './http.js'

const isbn = z.string().trim().max(32).transform(s => s.replace(/[-\s]/g, '').toUpperCase())
  .pipe(z.string().regex(/^(?:\d{9}[\dX]|\d{13})$/, 'Enter a 10- or 13-character ISBN.'))
const phrase = (length) => z.string().trim().min(1).max(length)
const cover = z.url({ protocol: /^https?$/ }).max(1000).nullable()
const fields = {
  isbn, title: phrase(200), authors: z.array(phrase(120)).min(1).max(15), category: phrase(80),
  description: z.string().trim().max(5000).optional(), publisher: z.string().trim().max(120).optional(),
  publication_year: z.number().int().min(1).max(9999).nullable().optional(), cover_url: cover.optional(),
  total_copies: z.number().int().min(0).max(100000),
}
export const bookId = z.string().regex(/^[0-9a-fA-F]{24}$/, 'Invalid book identifier.')
export const create = z.strictObject(fields)
export const update = z.strictObject(fields).partial().refine(data => Object.keys(data).length > 0, 'Send at least one book field.')
export const inventory = z.strictObject({ loan_id: z.uuid().transform(value => value.toLowerCase()) })
export const list = z.strictObject({
  ...pagination, search: z.string().trim().max(150).default(''), category: z.string().trim().max(80).optional(),
  available: z.enum(['true', 'false']).optional(), include_inactive: z.enum(['true', 'false']).optional(),
  sort: z.enum(['title', '-title', 'newest', 'oldest']).default('title'),
})
