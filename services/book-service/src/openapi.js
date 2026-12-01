import { z } from 'zod'
import * as schema from './schemas.js'

function operation(summary, { auth, body, byId, query, created } = {}) {
  const parameters = byId ? [{ name: 'id', in: 'path', required: true, schema: { type: 'string', pattern: '^[0-9a-fA-F]{24}$' } }] : []
  for (const name of query || []) parameters.push({ name, in: 'query', schema: { type: 'string' } })
  return {
    summary,
    ...(auth ? { security: [{ [auth]: [] }] } : {}),
    ...(parameters.length ? { parameters } : {}),
    ...(body ? { requestBody: { required: true, content: {
      'application/json': { schema: z.toJSONSchema(body, { io: 'input', unrepresentable: 'any' }) },
    } } } : {}),
    responses: {
      [created ? '201' : '200']: { description: 'Successful response', content: { 'application/json': { schema: {
        type: 'object', required: ['success', 'data'], properties: { success: { const: true }, data: {} },
      } } } },
      default: { description: 'Error response', content: { 'application/json': { schema: {
        type: 'object', properties: { success: { const: false }, error: { type: 'object', properties: {
          code: { type: 'string' }, message: { type: 'string' }, request_id: { type: 'string', format: 'uuid' },
        } } },
      } } } },
    },
  }
}
const librarian = { auth: 'bearer' }
const inventory = { auth: 'internal', byId: true, body: schema.inventory }
export const paths = {
  '/api/v1/books': {
    get: operation('Search the catalog', { query: Object.keys(schema.list.shape) }),
    post: operation('Create a catalog entry (librarian)', { ...librarian, body: schema.create, created: true }),
  },
  '/api/v1/books/summary': { get: operation('Get catalog totals (librarian)', librarian) },
  '/api/v1/books/categories': { get: operation('List public catalog categories') },
  '/api/v1/books/{id}': {
    get: operation('Read a catalog entry', { byId: true }),
    patch: operation('Edit a catalog entry (librarian)', { ...librarian, byId: true, body: schema.update }),
    delete: operation('Deactivate a catalog entry (librarian)', { ...librarian, byId: true }),
  },
  '/internal/books/{id}/availability': { get: operation('Check available copies', { auth: 'internal', byId: true }) },
  '/internal/books/{id}/reserve': { post: operation('Reserve a copy for a loan', inventory) },
  '/internal/books/{id}/release': { post: operation('Release a loan reservation', inventory) },
  '/health/live': { get: operation('Process liveness') },
  '/health/ready': { get: operation('Database readiness') },
  '/metrics': { get: operation('Prometheus metrics') },
}
